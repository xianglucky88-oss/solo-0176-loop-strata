"""Record envelopes, global identities and manifest accounting.

Receipt ids are opaque: they only name what a station should receive and
never encode simplex geometry or map content.  Global simplex identities are
canonical sorted vertex tuples and are shared across stations; a face held
by several stations therefore has exactly one identity.
"""
from dataclasses import dataclass, field

from .chains import normalized_vertices, faces


class ProtocolError(ValueError):
    """Base class for every per-sample protocol/validation failure."""


class Pending(ProtocolError):
    """The manifest is incomplete and the sample is not sealed."""


class MissingRecords(ProtocolError):
    """The sample was sealed while manifest records were absent."""


class IdentityConflict(ProtocolError):
    """The same record identity arrived with different payloads."""


class InvalidComplex(ProtocolError):
    """Simplices are not a closed filtered simplicial complex."""


class InvalidCorrespondence(ProtocolError):
    """The vertex correspondence is illegal or references missing pieces."""


class LateImage(ProtocolError):
    """A required coarse simplex exists but appears after the source scale."""


def global_simplex_id(vertices):
    """Content-derived cross-station identity of a simplex."""
    return normalized_vertices(vertices)


@dataclass(frozen=True)
class SimplexRecord:
    """One simplex envelope. ``resolution`` is 'fine' or 'coarse'."""
    record_id: str
    sample: str
    resolution: str
    vertices: tuple
    scale: float

    @property
    def simplex_id(self):
        return global_simplex_id(self.vertices)

    @property
    def dimension(self):
        return len(self.vertices) - 1


@dataclass(frozen=True)
class VertexMapRecord:
    """A shard of the fine -> coarse vertex correspondence."""
    record_id: str
    sample: str
    pairs: tuple  # tuple of (fine_vertex, coarse_vertex)

    def as_dict(self):
        return dict(self.pairs)


@dataclass(frozen=True)
class Manifest:
    """What a station is expected to receive for one sample.

    Ids only name records; they carry no geometric content.  A station holds
    only its own manifest.  The coordinator tracks receipt states per station
    but never the full simplex list of any resolution.
    """
    sample: str
    station: str
    simplex_record_ids: frozenset
    map_record_ids: frozenset
    sealed: bool = False

    def expected(self):
        return self.simplex_record_ids | self.map_record_ids


@dataclass
class Inbox:
    """Per-station, per-sample receipt ledger."""
    manifest: Manifest
    simplex_records: dict = field(default_factory=dict)
    map_records: dict = field(default_factory=dict)

    def _record_key(self, record):
        if isinstance(record, SimplexRecord):
            return ('simplex', record.record_id)
        if isinstance(record, VertexMapRecord):
            return ('map', record.record_id)
        raise TypeError('unknown record type')

    def admit(self, record):
        """Accept a duplicate, reject a conflicting retransmission.

        Returns one of 'accepted', 'duplicate', 'conflict'.
        """
        if record.sample != self.manifest.sample:
            raise IdentityConflict('record belongs to another sample')
        if isinstance(record, SimplexRecord):
            if record.record_id not in self.manifest.simplex_record_ids:
                raise IdentityConflict('record id is not on this station manifest')
            prior = self.simplex_records.get(record.record_id)
            if prior is not None:
                if prior != record:
                    raise IdentityConflict(f'conflicting simplex record {record.record_id}')
                return 'duplicate'
            self.simplex_records[record.record_id] = record
            return 'accepted'
        if isinstance(record, VertexMapRecord):
            if record.record_id not in self.manifest.map_record_ids:
                raise IdentityConflict('record id is not on this station manifest')
            prior = self.map_records.get(record.record_id)
            if prior is not None:
                if prior != record:
                    raise IdentityConflict(f'conflicting map record {record.record_id}')
                return 'duplicate'
            self.map_records[record.record_id] = record
            return 'accepted'
        raise TypeError('unknown record type')

    def missing_ids(self):
        have = set(self.simplex_records) | set(self.map_records)
        return frozenset(self.manifest.expected() - have)

    def status(self):
        missing = self.missing_ids()
        if missing and not self.manifest.sealed:
            return SampleStatus.AWAITING
        if missing and self.manifest.sealed:
            return SampleStatus.MISSING
        return SampleStatus.READY

    def require_ready(self):
        status = self.status()
        if status is SampleStatus.AWAITING:
            raise Pending(f'{self.manifest.station}: awaiting {sorted(self.missing_ids())}')
        if status is SampleStatus.MISSING:
            raise MissingRecords(
                f'{self.manifest.station}: sealed but missing {sorted(self.missing_ids())}')


from enum import Enum


class SampleStatus(str, Enum):
    AWAITING = 'awaiting'
    READY = 'ready'
    MISSING = 'missing'
    INVALID_COMPLEX = 'invalid_complex'
    INVALID_CORRESPONDENCE = 'invalid_correspondence'
    LATE_IMAGE = 'late_image'

    @property
    def fatal(self):
        return self in (SampleStatus.INVALID_COMPLEX,
                        SampleStatus.INVALID_CORRESPONDENCE,
                        SampleStatus.LATE_IMAGE)


def validate_complex(records):
    """Validate one resolution shard union as a closed filtered complex.

    Shared faces merge by global identity.  Raises InvalidComplex otherwise
    and returns ``{simplex_id: (scale, dimension, record)}`` on success.
    """
    cells = {}
    for record in records:
        if not isinstance(record, SimplexRecord):
            continue
        vertices = normalized_vertices(record.vertices)
        if len(vertices) != len(record.vertices) or not (1 <= len(vertices) <= 3):
            raise InvalidComplex(f'simplex {record.record_id} has invalid vertices')
        if record.dimension not in (0, 1, 2):
            raise InvalidComplex(f'unsupported dimension {record.dimension}')
        identity = global_simplex_id(vertices)
        prior = cells.get(identity)
        if prior is not None:
            if prior[0] != record.scale:
                raise IdentityConflict(
                    f'simplex {identity} carries conflicting scales across shards')
            continue
        cells[identity] = (record.scale, record.dimension, record)
    for identity, (scale, dimension, _) in cells.items():
        if dimension == 0:
            continue
        for face in faces(identity):
            if face not in cells:
                raise InvalidComplex(f'simplex {identity} lacks face {face}')
            face_scale = cells[face][0]
            if face_scale > scale:
                raise InvalidComplex(
                    f'face {face} appears at {face_scale} after {identity} at {scale}')
    return cells
