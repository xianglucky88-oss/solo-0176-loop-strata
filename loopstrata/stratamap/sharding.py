"""Caller-side sharding helpers.

These helpers run *before* distribution: the caller cuts a complete sample
into per-station envelopes and opaque manifests.  After this point no station
is ever given another station's shard, and the coordinator only handles
manifest ids, scales and routing metadata.
"""
import hashlib

from .records import SimplexRecord, VertexMapRecord, Manifest, global_simplex_id


def stable_owner(identity, stations):
    """Deterministic identity -> station routing without a global table."""
    digest = hashlib.sha256(repr(identity).encode('utf-8')).digest()
    index = int.from_bytes(digest[:8], 'big') % len(stations)
    return stations[index]


def shard_complex(sample, resolution, cells, stations):
    """cells: iterable of (vertices, scale). Returns station -> records."""
    shards = {station: [] for station in stations}
    for vertices, scale in cells:
        identity = global_simplex_id(vertices)
        owner = stable_owner(identity, stations)
        record = SimplexRecord(
            record_id=f'{sample}:{resolution}:{identity}',
            sample=sample, resolution=resolution,
            vertices=identity, scale=scale)
        shards[owner].append(record)
    return shards


def shard_vertex_map(sample, vertex_map, stations, *, chunk=1):
    items = tuple(sorted(vertex_map.items()))
    shards = {station: [] for station in stations}
    for start in range(0, len(items), chunk):
        block = items[start:start + chunk]
        identity = tuple(block)
        owner = stable_owner(('map', identity), stations)
        record = VertexMapRecord(
            record_id=f'{sample}:map:{start}', sample=sample, pairs=tuple(block))
        shards[owner].append(record)
    return shards


def build_manifests(sample, stations, simplex_shards, map_shards):
    manifests = {}
    for station in stations:
        manifests[station] = Manifest(
            sample=sample, station=station,
            simplex_record_ids=frozenset(r.record_id for r in simplex_shards[station]),
            map_record_ids=frozenset(r.record_id for r in map_shards[station]))
    return manifests
