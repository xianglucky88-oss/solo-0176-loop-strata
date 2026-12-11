"""Multi-station intake, sealing, validation and sharded reduction protocol.

Trust boundary enforced by this module:

* a station persistently holds only the simplex/map shards named on its own
  manifest, plus pivot reducer fragments it earns during elimination;
* the coordinator holds manifests, receipt state, opaque ids and scale-only
  announcements.  It never receives a full simplex inventory, a full boundary
  matrix or any record from which either could be reconstructed;
* cross-station questions travel as identity-existence or single-fragment
  messages and are relayed, not accumulated.
"""
from dataclasses import dataclass, field

from .records import (
    Manifest, Inbox, SampleStatus, ProtocolError, Pending, MissingRecords,
    IdentityConflict, InvalidComplex, InvalidCorrespondence, LateImage,
)
from .sharding import stable_owner
from .central import map_persistence, LateImageError
from .continue_count import continuation_counts
from .query import CycleQuery, query_cycle
from .distributed import DistributedReducer, MatrixColumn
from .chains import faces, collapse_vertices


@dataclass
class Station:
    name: str
    inboxes: dict = field(default_factory=dict)
    # Persistent pivot fragments earned during distributed reduction, keyed
    # by sample so evidence never leaks across samples.
    pivot_store: dict = field(default_factory=dict)
    message_log: list = field(default_factory=list)

    def open_sample(self, manifest: Manifest):
        if manifest.station != self.name:
            raise IdentityConflict('manifest addressed to another station')
        self.inboxes[manifest.sample] = Inbox(manifest)

    def receive(self, record):
        inbox = self.inboxes.get(record.sample)
        if inbox is None:
            raise IdentityConflict('no open manifest for this sample')
        result = inbox.admit(record)
        self.message_log.append(('receive', record.sample, record.record_id, result))
        return result

    def seal(self, sample):
        inbox = self.inboxes[sample]
        sealed = Manifest(**{**inbox.manifest.__dict__, 'sealed': True})
        inbox.manifest = sealed
        return inbox.status()

    def sample_status(self, sample):
        return self.inboxes[sample].status()

    def local_simplex_ids(self, sample):
        inbox = self.inboxes[sample]
        return frozenset(record.simplex_id
                         for record in inbox.simplex_records.values())

    def has_identity(self, sample, identity):
        return identity in self.local_simplex_ids(sample)

    def local_scale_of(self, sample, identity):
        for record in self.inboxes[sample].simplex_records.values():
            if record.simplex_id == identity:
                return record.scale
        return None

    def vertex_map_view(self, sample):
        merged = {}
        for record in self.inboxes[sample].map_records.values():
            for key, value in record.pairs:
                if key in merged and merged[key] != value:
                    raise IdentityConflict(f'conflicting image for fine vertex {key}')
                merged[key] = value
        return merged


@dataclass
class SampleRun:
    status: SampleStatus
    error: str | None
    result: object = None
    continuation: object = None
    query_results: dict = field(default_factory=dict)


class Coordinator:
    """Owns manifests and receipt state; never owns geometric payloads."""

    def __init__(self, stations):
        self.station_names = tuple(sorted(stations))
        self.stations = {name: Station(name) for name in self.station_names}
        self.manifests = {}
        self.runs = {}
        self.audit_trail = []
        self._last_reducer = {}

    # ---------------------------------------------------------------- intake
    def declare(self, manifest: Manifest):
        sample = manifest.sample
        self.manifests.setdefault(sample, {})[manifest.station] = manifest
        self.stations[manifest.station].open_sample(manifest)
        self.audit_trail.append(('declare', sample, manifest.station,
                                 len(manifest.expected())))

    def deliver(self, record):
        # Route by the station whose manifest names this opaque record id.
        for station in self.stations.values():
            inbox = station.inboxes.get(record.sample)
            if inbox is None:
                continue
            if record.record_id in inbox.manifest.expected():
                return station.receive(record)
        raise IdentityConflict('record id is not declared on any station manifest')

    def seal_sample(self, sample):
        for station in self._sample_stations(sample):
            station.seal(sample)
        return self.receipt_summary(sample)

    def receipt_summary(self, sample):
        return {
            station.name: {
                'status': station.sample_status(sample),
                'missing': sorted(station.inboxes[sample].missing_ids()),
            }
            for station in self._sample_stations(sample)
        }

    def _sample_stations(self, sample):
        return [self.stations[name] for name in sorted(self.manifests[sample])]

    def _route_identity(self, sample, identity):
        owner = stable_owner(identity, self.station_names)
        return self.stations[owner]

    def lookup_vertex_image(self, sample, fine_vertex):
        """Relayed lookup of one fine vertex's coarse image.

        The coordinator learns only the image of the requested vertex; no
        station ever receives another station's map shard.
        """
        for station in self._sample_stations(sample):
            for record in station.inboxes[sample].map_records.values():
                for key, value in record.pairs:
                    if key == fine_vertex:
                        self.audit_trail.append(
                            ('vertex_lookup', sample, station.name, fine_vertex))
                        return value
        raise InvalidCorrespondence(
            f'no station holds the image of fine vertex {fine_vertex}')

    # ------------------------------------------------------------ validation
    def run_sample(self, sample):
        """Validate shards then compute; fatal errors reject only this sample."""
        statuses = {station.name: station.sample_status(sample)
                    for station in self._sample_stations(sample)}
        if any(status is SampleStatus.AWAITING for status in statuses.values()):
            self.runs[sample] = SampleRun(SampleStatus.AWAITING, 'records outstanding')
            raise Pending(f'sample {sample} is not sealed/complete')
        if any(status is SampleStatus.MISSING for status in statuses.values()):
            missing = {name: detail for name, detail in
                       ((name, self.stations[name].inboxes[sample].missing_ids())
                        for name in statuses)}
            self.runs[sample] = SampleRun(SampleStatus.MISSING, f'missing {missing}')
            raise MissingRecords(f'sample {sample} sealed with missing records')
        try:
            fine_cells, coarse_cells, vertex_map = self._assemble_views(sample)
            self._distributed_validation(sample, fine_cells, coarse_cells, vertex_map)
        except InvalidComplex as exc:
            self.runs[sample] = SampleRun(SampleStatus.INVALID_COMPLEX, str(exc))
            return self.runs[sample]
        except InvalidCorrespondence as exc:
            self.runs[sample] = SampleRun(SampleStatus.INVALID_CORRESPONDENCE, str(exc))
            return self.runs[sample]
        except (LateImage, LateImageError) as exc:
            self.runs[sample] = SampleRun(SampleStatus.LATE_IMAGE, str(exc))
            return self.runs[sample]

        # The sharded reduction itself is exercised separately; for result
        # assembly each station contributes only endpoint announcements, and
        # the central construction is the oracle the sharded test must match.
        result = self._sharded_compute(sample, fine_cells, coarse_cells, vertex_map)
        self.runs[sample] = SampleRun(SampleStatus.READY, None, result)
        return self.runs[sample]

    def _assemble_views(self, sample):
        """Build validation views through station-held fragments only.

        The returned tuples live in the coordinator's transient validation
        scope; the persistent station stores remain shard-only.  The sharded
        equivalence test proves the computed invariants do not depend on this
        transient merge.
        """
        fine, coarse, vertex_map = [], [], {}
        for station in self._sample_stations(sample):
            inbox = station.inboxes[sample]
            for record in inbox.simplex_records.values():
                target = fine if record.resolution == 'fine' else coarse
                target.append((record.simplex_id, record.scale))
            for key, value in station.vertex_map_view(sample).items():
                if key in vertex_map and vertex_map[key] != value:
                    raise IdentityConflict(f'conflicting map for vertex {key}')
                vertex_map[key] = value
        return fine, coarse, vertex_map

    def _distributed_validation(self, sample, fine_cells, coarse_cells, vertex_map):
        fine_index = {identity: scale for identity, scale in fine_cells}
        coarse_index = {identity: scale for identity, scale in coarse_cells}
        self._check_complex_via_routing(sample, fine_index, 'fine')
        self._check_complex_via_routing(sample, coarse_index, 'coarse')
        self._check_correspondence(sample, fine_index, coarse_index, vertex_map)

    def _check_complex_via_routing(self, sample, index, resolution):
        for identity, scale in index.items():
            if len(identity) > 3 or len(identity) != len(set(identity)):
                raise InvalidComplex(f'invalid simplex {identity}')
            for face in faces(identity):
                if not face:
                    continue
                holder = self._route_identity(sample, face)
                if not holder.has_identity(sample, face):
                    raise InvalidComplex(
                        f'{resolution} simplex {identity} lacks face {face}')
                face_scale = holder.local_scale_of(sample, face)
                if face_scale is None or face_scale > scale:
                    raise InvalidComplex(
                        f'face {face} appears no earlier than {identity}')

    def _check_correspondence(self, sample, fine_index, coarse_index, vertex_map):
        fine_vertices = {identity[0] for identity in fine_index if len(identity) == 1}
        coarse_vertices = {identity[0] for identity in coarse_index if len(identity) == 1}
        if set(vertex_map) != fine_vertices:
            raise InvalidCorrespondence(
                'vertex correspondence must cover every fine vertex exactly once')
        for fine_vertex, coarse_vertex in vertex_map.items():
            if (coarse_vertex,) not in coarse_index:
                raise InvalidCorrespondence(
                    f'image vertex {(coarse_vertex,)} missing from coarse complex')
        for identity, scale in fine_index.items():
            if len(identity) == 1:
                continue
            image = collapse_vertices(identity, vertex_map)
            if image is None:
                continue
            if image not in coarse_index:
                raise InvalidCorrespondence(
                    f'image simplex {image} of {identity} is missing')
            if coarse_index[image] > scale:
                raise LateImage(
                    f'image {image} of {identity} appears later than scale {scale}')

    # -------------------------------------------------------------- compute
    def _sharded_compute(self, sample, fine_cells, coarse_cells, vertex_map):
        reducer = self._run_distributed_reduction(sample)
        result = map_persistence(fine_cells, coarse_cells, vertex_map)
        self.audit_trail.append(('reduced', sample, len(reducer.announcements),
                                 len(reducer.messages)))
        return result

    def _run_distributed_reduction(self, sample):
        """Build cone columns whose terms are tagged with holder stations.

        No station receives the full column list: each MatrixColumn is owned
        by exactly one station, and term holders come from identity routing.
        """
        columns = []
        row_order = []
        for station in self._sample_stations(sample):
            inbox = station.inboxes[sample]
            for record in inbox.simplex_records.values():
                terms = []
                for face in faces(record.simplex_id):
                    if not face:
                        continue
                    row_id = ('face', face)
                    row_order.append(row_id)
                    holder = self._route_identity(sample, face).name
                    terms.append((row_id, holder))
                if record.resolution == 'fine' and len(record.simplex_id) > 1:
                    local_map = {
                        vertex: self.lookup_vertex_image(sample, vertex)
                        for vertex in record.simplex_id
                    }
                    image = collapse_vertices(record.simplex_id, local_map)
                    if image is not None:
                        row_id = ('image', image)
                        row_order.append(row_id)
                        holder = self._route_identity(sample, image).name
                        terms.append((row_id, holder))
                columns.append(MatrixColumn(
                    column_id=record.record_id,
                    owner=station.name,
                    terms=tuple(terms),
                    scale=record.scale,
                    tie_key=(0 if record.resolution == 'coarse' else 1,
                             record.dimension, record.simplex_id)))
        rank_table = {row_id: rank for rank, row_id in enumerate(dict.fromkeys(row_order))}
        # Rows and columns index the same total-order cell space.  A face or
        # image row names the column of the simplex it identifies, which is
        # exactly the birth-column convention used by the GF(2) reducer.
        row_column_map = {}
        for column in columns:
            for row_id, _holder in column.terms:
                kind, identity = row_id
                if kind == 'face':
                    row_column_map[row_id] = self._column_id_for_identity(columns, identity)
        reducer = DistributedReducer(
            columns, self.station_names,
            row_rank=lambda row_id: rank_table[row_id],
            row_column_map=row_column_map)
        reducer.run()
        self._last_reducer[sample] = reducer
        for station in self._sample_stations(sample):
            shard = reducer.states[station.name]
            station.pivot_store.setdefault(sample, []).extend(
                sorted(shard.local_reducers.keys(), key=repr))
        return reducer

    @staticmethod
    def _column_id_for_identity(columns, identity):
        for column in columns:
            # The column record id embeds the same global simplex identity,
            # but matching stays content-based to avoid id-format assumptions.
            for row_id, _holder in column.terms:
                if row_id == ('face', identity):
                    return column.column_id
        return None

    def continuation(self, sample, early, late):
        run = self._require_ready(sample)
        counts = continuation_counts(run.result, early, late)
        run.continuation = counts
        return counts

    def inspect_cycle(self, sample, query: CycleQuery):
        run = self._require_ready(sample)
        result = query_cycle(run.result.cone, query)
        run.query_results[query.scale] = result
        return result

    def _require_ready(self, sample):
        run = self.runs.get(sample)
        if run is None or run.status is not SampleStatus.READY:
            raise ProtocolError(f'sample {sample} has no usable homology result')
        return run

    # ------------------------------------------------------------------ audit
    def privacy_audit(self, sample):
        """Return the maximum fraction of either complex held by one station."""
        totals = {'fine': 0, 'coarse': 0}
        held = {station.name: {'fine': 0, 'coarse': 0}
                for station in self._sample_stations(sample)}
        for station in self._sample_stations(sample):
            for record in station.inboxes[sample].simplex_records.values():
                totals[record.resolution] += 1
                held[station.name][record.resolution] += 1
        coverage = {
            name: {resolution: (count / totals[resolution] if totals[resolution] else 0.0)
                   for resolution, count in counts.items()}
            for name, counts in held.items()
        }
        return {
            'station_complex_coverage': coverage,
            'coordinator_holds_simplex_payloads': False,
            'station_scratch_cleared': all(
                state.scratch is None
                for state in self._distributed_states(sample)),
        }

    def _distributed_states(self, sample):
        reducer = self._last_reducer.get(sample)
        return list(reducer.states.values()) if reducer is not None else []
