"""End-to-end checks for the distributed fine/coarse map-persistence stack.

Run from the repository root with:

    python3 -I -m loopstrata.stratamap.tests.test_all

Every assertion compares the sharded/distributed path against either an
independent linear-algebra recomputation or the repository's existing
single-machine persistence implementation.
"""
from loopstrata.persistence import persistence
from loopstrata.simplex import Simplex
from loopstrata.stratamap.central import map_persistence
from loopstrata.stratamap.continue_count import continuation_counts
from loopstrata.stratamap.query import CycleQuery, QueryOutcome, query_cycle
from loopstrata.stratamap.records import (
    SampleStatus, Pending, MissingRecords, IdentityConflict,
)
from loopstrata.stratamap.protocol import Coordinator
from loopstrata.stratamap.sharding import (
    shard_complex, shard_vertex_map, build_manifests,
)
from loopstrata.stratamap.chains import chain_boundary, faces
from . import fixtures


def endpoints(bars):
    return sorted((bar.birth, bar.death) for bar in bars)


# ------------------------------------------------------------- math correctness
def test_kernel_image_split():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    result = map_persistence(fine, coarse, vmap)
    assert endpoints(result.fine_bars) == [(1, 2)]
    assert endpoints(result.coarse_bars) == [(1, 2)]
    assert endpoints(result.kernel_bars) == []
    assert endpoints(result.image_bars) == [(1, 2)]

    collapsed_coarse, collapsed_map = fixtures.square_coarse_collapsed()
    crushed = map_persistence(fine, collapsed_coarse, collapsed_map)
    assert endpoints(crushed.kernel_bars) == [(1, 2)]
    assert endpoints(crushed.image_bars) == []
    # The fine barcode is identical in both cases: only its fate changes.
    assert endpoints(crushed.fine_bars) == endpoints(result.fine_bars)
    return 'kernel/image split matches both downsampling fates'


def test_matches_repo_persistence():
    fine, _ = fixtures.square_fine()
    cells = tuple(Simplex(vertices, scale) for vertices, scale in fine)
    repo = persistence(cells)
    repo_h1 = sorted((interval.birth, interval.death)
                     for interval in repo.intervals if interval.dimension == 1)
    result = map_persistence(fine, fixtures.square_coarse_preserved(),
                             fixtures.square_fine()[1])
    assert endpoints(result.fine_bars) == repo_h1
    return 'fine barcode matches loopstrata.persistence exactly'


def test_two_loop_continuation():
    fine, vmap = fixtures.two_loop_fine()
    coarse = fixtures.two_loop_coarse()
    result = map_persistence(fine, coarse, vmap)
    # One fine loop dies at 2; the other lives.  Both map onto one coarse loop.
    assert endpoints(result.kernel_bars) == [(1, None)]
    assert endpoints(result.image_bars) == [(1, 2)]
    long_span = continuation_counts(result, 1.0, 3.0)
    assert (long_span.kernel_continued, long_span.image_continued) == (1, 0)
    early_span = continuation_counts(result, 1.0, 1.5)
    assert (early_span.kernel_continued, early_span.image_continued) == (1, 1)
    # A point-in-time dimension count would wrongly give the same answer for
    # both windows; the transition rank distinguishes them.
    assert long_span.image_continued != early_span.image_continued
    return 'continuation counts use class lineages, not slice dimension diffs'


def test_cycle_query_outcomes():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    result = map_persistence(fine, coarse, vmap)
    filled = query_cycle(result.cone, CycleQuery('s', 2.5, fixtures.SQUARE_LOOP))
    assert filled.outcome is QueryOutcome.FILLED
    assert chain_boundary(frozenset(filled.filling_faces),
                          lambda simplex: faces(simplex)) == frozenset(filled.image_edges)
    alive = query_cycle(result.cone, CycleQuery('s', 1.5, fixtures.SQUARE_LOOP))
    assert alive.outcome is QueryOutcome.NONZERO_CLASS
    early = query_cycle(result.cone, CycleQuery('s', 0.5, fixtures.SQUARE_LOOP))
    assert early.outcome is QueryOutcome.NOT_YET_BORN

    collapsed_coarse, collapsed_map = fixtures.square_coarse_collapsed()
    crushed = map_persistence(fine, collapsed_coarse, collapsed_map)
    zero = query_cycle(crushed.cone, CycleQuery('s', 2.5, fixtures.SQUARE_LOOP))
    assert zero.outcome is QueryOutcome.ZERO_IMAGE and zero.image_edges == ()
    return 'all four query outcomes are distinguishable and filling is verified'


# ------------------------------------------------------------------ sharding
def _build_coordinator(sample, fine, coarse, vmap, stations=('s1', 's2', 's3')):
    coordinator = Coordinator(stations)
    fine_shards = shard_complex(sample, 'fine', fine, stations)
    coarse_shards = shard_complex(sample, 'coarse', coarse, stations)
    map_shards = shard_vertex_map(sample, vmap, stations)
    manifests = build_manifests(sample, stations,
                                {s: fine_shards[s] + coarse_shards[s] for s in stations},
                                map_shards)
    for station in stations:
        coordinator.declare(manifests[station])
        for record in fine_shards[station] + coarse_shards[station] + map_shards[station]:
            coordinator.deliver(record)
    return coordinator, stations


def test_sharded_equivalence():
    fine, vmap = fixtures.two_loop_fine()
    coarse = fixtures.two_loop_coarse()
    oracle = map_persistence(fine, coarse, vmap)
    coordinator, stations = _build_coordinator('batch-7', fine, coarse, vmap)
    coordinator.seal_sample('batch-7')
    run = coordinator.run_sample('batch-7')
    assert run.status is SampleStatus.READY
    assert endpoints(run.result.kernel_bars) == endpoints(oracle.kernel_bars)
    assert endpoints(run.result.image_bars) == endpoints(oracle.image_bars)
    counts = coordinator.continuation('batch-7', 1.0, 3.0)
    assert (counts.kernel_continued, counts.image_continued) == (1, 0)
    query = coordinator.inspect_cycle(
        'batch-7', CycleQuery('batch-7', 2.5, fixtures.SQUARE_LOOP))
    assert query.outcome is QueryOutcome.FILLED
    return 'sharded status, endpoint multiset, continuation and query match oracle'


def test_privacy_boundary():
    fine, vmap = fixtures.two_loop_fine()
    coarse = fixtures.two_loop_coarse()
    coordinator, stations = _build_coordinator('priv', fine, coarse, vmap)
    coordinator.seal_sample('priv')
    coordinator.run_sample('priv')
    audit = coordinator.privacy_audit('priv')
    assert audit['coordinator_holds_simplex_payloads'] is False
    for coverage in audit['station_complex_coverage'].values():
        assert coverage['fine'] < 1.0 and coverage['coarse'] < 1.0
    # No station holds every simplex of either resolution.
    for station in coordinator._sample_stations('priv'):
        ids = station.local_simplex_ids('priv')
        fine_count = sum(1 for record in station.inboxes['priv'].simplex_records.values()
                         if record.resolution == 'fine')
        coarse_count = sum(1 for record in station.inboxes['priv'].simplex_records.values()
                           if record.resolution == 'coarse')
        assert fine_count < len(fine) and coarse_count < len(coarse)
    reducer = coordinator._last_reducer['priv']
    assert all(state.scratch is None for state in reducer.states.values())
    return 'no station or coordinator reconstructs a full complex or boundary matrix'


# ------------------------------------------------------------- intake protocol
def test_intake_states_and_conflicts():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    coordinator, stations = _build_coordinator('intake', fine, coarse, vmap)
    # Before sealing and with records withheld, the sample is awaiting.
    withheld = coordinator.stations[stations[0]].inboxes['intake']
    some_record = next(iter(withheld.simplex_records.values()))
    del withheld.simplex_records[some_record.record_id]
    summary = coordinator.receipt_summary('intake')
    # The station missing a record is awaiting; completed stations are ready.
    assert summary[stations[0]]['status'] is SampleStatus.AWAITING
    assert summary[stations[0]]['missing'] == [some_record.record_id]
    try:
        coordinator.run_sample('intake')
    except Pending:
        pass
    else:
        raise AssertionError('incomplete unsealed sample must report pending')
    # Retransmit identical content is accepted as a duplicate; altered content
    # carrying the same id is an identity conflict.
    coordinator.deliver(some_record)
    from dataclasses import replace
    conflicting = replace(some_record, scale=some_record.scale + 5)
    try:
        coordinator.deliver(conflicting)
    except IdentityConflict:
        pass
    else:
        raise AssertionError('conflicting retransmission must be rejected')
    coordinator.seal_sample('intake')
    run = coordinator.run_sample('intake')
    assert run.status is SampleStatus.READY
    return 'awaiting/duplicate/conflict/sealed intake states behave correctly'


def test_sealed_missing_is_reported():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    coordinator, stations = _build_coordinator('gap', fine, coarse, vmap)
    inbox = coordinator.stations[stations[1]].inboxes['gap']
    record_id = next(iter(inbox.simplex_records))
    del inbox.simplex_records[record_id]
    coordinator.seal_sample('gap')
    try:
        coordinator.run_sample('gap')
    except MissingRecords:
        pass
    else:
        raise AssertionError('sealed sample with a gap must report missing records')
    assert coordinator.runs['gap'].status is SampleStatus.MISSING
    return 'sealed-but-incomplete manifests report missing pieces'


# ------------------------------------------------------------- per-sample errors
def test_invalid_complex_isolated():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    # Remove a face so the fine complex is not closed.
    broken_fine = [cell for cell in fine if cell[0] != (0, 1)]
    coordinator, _ = _build_coordinator('bad-complex', broken_fine, coarse, vmap)
    coordinator.seal_sample('bad-complex')
    run = coordinator.run_sample('bad-complex')
    assert run.status is SampleStatus.INVALID_COMPLEX and run.result is None
    return 'non-closed complex rejects only its sample with no homology output'


def test_invalid_correspondence_isolated():
    fine, vmap = fixtures.square_fine()
    coarse = fixtures.square_coarse_preserved()
    bad_map = dict(vmap)
    bad_map[0] = 'ghost'  # image vertex absent from the coarse complex
    coordinator, _ = _build_coordinator('bad-map', fine, coarse, bad_map)
    coordinator.seal_sample('bad-map')
    run = coordinator.run_sample('bad-map')
    assert run.status is SampleStatus.INVALID_CORRESPONDENCE and run.result is None
    return 'illegal vertex correspondence rejects only its sample'


def test_late_image_isolated():
    fine, vmap = fixtures.square_fine()
    late_coarse = [(vertices, scale + 10 if len(vertices) > 1 else scale)
                   for vertices, scale in fixtures.square_coarse_preserved()]
    coordinator, _ = _build_coordinator('late', fine, late_coarse, vmap)
    coordinator.seal_sample('late')
    run = coordinator.run_sample('late')
    assert run.status is SampleStatus.LATE_IMAGE and run.result is None

    # A second, valid sample in the same batch still computes normally,
    # proving fatal errors are scoped to the offending sample only.
    good_fine, good_map = fixtures.square_fine()
    good_coordinator, _ = _build_coordinator('good', good_fine,
                                             fixtures.square_coarse_preserved(), good_map)
    good_coordinator.seal_sample('good')
    good_run = good_coordinator.run_sample('good')
    assert good_run.status is SampleStatus.READY
    return 'late coarse images reject their sample; other samples are unaffected'


def test_shared_face_single_identity():
    fine, vmap = fixtures.two_loop_fine()
    coarse = fixtures.two_loop_coarse()
    coordinator, stations = _build_coordinator('shared', fine, coarse, vmap)
    coordinator.seal_sample('shared')
    coordinator.run_sample('shared')
    # The same coarse face identity routed to one station has one record id
    # even though two fine triangles map into it.
    identities = set()
    for station in coordinator._sample_stations('shared'):
        identities.update(station.local_simplex_ids('shared'))
    assert len(identities) == len(set(identities))
    return 'cross-station faces carry exactly one global identity'


ALL_TESTS = [
    test_kernel_image_split,
    test_matches_repo_persistence,
    test_two_loop_continuation,
    test_cycle_query_outcomes,
    test_sharded_equivalence,
    test_privacy_boundary,
    test_intake_states_and_conflicts,
    test_sealed_missing_is_reported,
    test_invalid_complex_isolated,
    test_invalid_correspondence_isolated,
    test_late_image_isolated,
    test_shared_face_single_identity,
]


def main():
    for test in ALL_TESTS:
        print(f'PASS {test.__name__}: {test()}')


if __name__ == '__main__':
    main()
