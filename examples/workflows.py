"""Deterministic demonstrations through the public APIs."""
from contextlib import contextmanager
from loopstrata import *


SQUARE = ((0, 0), (1, 0), (1, 1), (0, 1))


@contextmanager
def rejected():
    """Verify that a demo's invalid input raises ValueError."""
    try:
        yield
    except ValueError:
        return
    raise AssertionError('expected ValueError')


def demo_circle():
    from math import sqrt
    cells = rips(SQUARE, 2)
    ring, = long_intervals(persistence(cells).intervals, .001, 1)
    assert ring.birth == 1.0 and ring.death == sqrt(2) and len(ring.representative) == 4
    with rejected():
        rips(SQUARE, 2, budget=9)
    return {'birth': ring.birth, 'death': ring.death, 'edges': ring.representative}


def demo_censored():
    ring, = long_intervals(persistence(rips(SQUARE, 1.1)).intervals, .01, 1)
    assert ring.death is None and ring.alive_at(1.1)
    with rejected():
        rips(SQUARE, -1)
    return {'death': ring.death, 'birth': ring.birth}


def demo_lower():
    cells = lower_star((-.25, 2, .75), ((0, 1, 2),))
    result = persistence(cells, include_zero=True)
    assert any(x.birth == x.death == 2 and x.dimension == 1 for x in result.intervals)
    with rejected():
        lower_star((0, 1, 2), ((0, 1, 1),))
    return {'cells': len(cells), 'bars': len(result.intervals)}


def demo_curve():
    data = persistence(rips(SQUARE, 2), include_zero=True).intervals
    levels = (1.5, 1, 0, 1.5)
    result = betti_curve(data, levels)
    assert result == tuple((t, betti(data, t)) for t in levels) and result[1][1] == (1, 1, 0)
    with rejected():
        betti_curve(data, (float('inf'),))
    return result


def demo_rank():
    cells = rips(SQUARE, 2)
    fit = persistence(cells)
    checks = [audit_at(cells, fit, t) for t in (.5, 1, 1.5)]
    assert all(v['consistent'] for v in checks)
    with rejected():
        persistence(cells, max_operations=-1)
    return checks


def demo_support():
    cells = rips(SQUARE, 2)
    ring, = long_intervals(persistence(cells).intervals, .01, 1)
    assert check_representative(cells, ring, 1.2)
    with rejected():
        check_representative(cells, ring, 2)
    return {'support': ring.representative}


def demo_metric():
    from math import inf, sqrt
    a = persistence(rips(SQUARE, 2)).intervals
    b = persistence(rips(SQUARE, 2, metric='manhattan')).intervals
    result = bottleneck(a, b, 1)
    assert abs(result - .5) < 1e-12 and bottleneck(a, a, 1) == 0
    assert bottleneck(a, persistence(rips(SQUARE, 1.1)).intervals, 1) == inf
    return {'distance': result, 'euclidean_death': sqrt(2)}


def demo_landmark():
    points = SQUARE + ((0.03, 0.02), (0.99, 0.98))
    report = landmark_study(points, 4, 2)
    assert report['covering_radius'] < .1 and report['landmark_cells'] < report['full_cells']
    with rejected():
        landmarks(points, 7)
    return report


def demo_ties():
    cells = rips(((0, 0), (0, 0), (2, 0)), 2)
    groups = components_at(cells, 0)
    assert groups == ((0, 1), (2,)) and betti(persistence(cells).intervals, 0)[0] == 2
    with rejected():
        rips(((0,), (0, 2)), 2)
    return groups


def demo_window():
    cells = rips(SQUARE, 2)
    partial = persistence(restrict_cells(cells, 1))
    assert betti(partial.intervals, 1) == betti(persistence(cells).intervals, 1)
    with rejected():
        persistence(cells, max_operations=0)
    return {'partial_cells': partial.simplex_count, 'at_cut': betti(partial.intervals, 1)}


def demo_filtration_stream():
    from itertools import combinations
    from loopstrata import PersistenceStream, persistence
    from loopstrata.simplex import Simplex

    vertices = [Simplex((v,), 0) for v in range(3)]
    edges = [Simplex(edge, 1) for edge in combinations(range(3), 2)]
    face = Simplex((0, 1, 2), 2)
    stream = PersistenceStream()
    stream.append(0, vertices)
    open_loop = stream.append(1, reversed(edges))
    assert open_loop.betti == (1, 1, 0)
    sealed = stream.append(2, [face])
    assert sealed.betti == (1, 0, 0) and stream.snapshot() == persistence([*vertices, *edges, face])
    birth, _ = sealed.pairings[0]
    proof = stream.death_evidence(birth)
    assert proof.filling == (face.vertices,) and set(proof.boundary) == {edge.vertices for edge in edges}
    stream.rollback(open_loop.checkpoint)
    assert stream.death_evidence(birth) is None
    with rejected():
        stream.append(2, [Simplex((0, 1, 3), 2)])
    assert stream.checkpoint is open_loop.checkpoint


def demo_stratamap():
    """Sharded fine/coarse map persistence, continuation ranks and cycle query."""
    from loopstrata.stratamap import (
        Coordinator, CycleQuery, SampleStatus,
    )
    from loopstrata.stratamap.sharding import (
        shard_complex, shard_vertex_map, build_manifests,
    )
    from loopstrata.stratamap.tests import fixtures

    fine, vertex_map = fixtures.two_loop_fine()
    coarse = fixtures.two_loop_coarse()
    sample, stations = 'stratamap-demo', ('s1', 's2', 's3')
    coordinator = Coordinator(stations)
    fine_shards = shard_complex(sample, 'fine', fine, stations)
    coarse_shards = shard_complex(sample, 'coarse', coarse, stations)
    map_shards = shard_vertex_map(sample, vertex_map, stations)
    manifests = build_manifests(
        sample, stations,
        {s: fine_shards[s] + coarse_shards[s] for s in stations},
        map_shards)
    for station in stations:
        coordinator.declare(manifests[station])
        for record in fine_shards[station] + coarse_shards[station] + map_shards[station]:
            coordinator.deliver(record)
    coordinator.seal_sample(sample)
    run = coordinator.run_sample(sample)
    assert run.status is SampleStatus.READY
    counts = coordinator.continuation(sample, 1.0, 3.0)
    assert (counts.kernel_continued, counts.image_continued) == (1, 0)
    query = coordinator.inspect_cycle(
        sample, CycleQuery(sample, 2.5, fixtures.SQUARE_LOOP))
    from loopstrata.stratamap.query import QueryOutcome
    assert query.outcome is QueryOutcome.FILLED and query.filling_faces
    return {
        'kernel_bars': [(b.birth, b.death) for b in run.result.kernel_bars],
        'image_bars': [(b.birth, b.death) for b in run.result.image_bars],
        'continuation': (counts.kernel_continued, counts.image_continued),
        'query': query.outcome.value,
    }


DEMOS = {
    'filtration_stream': demo_filtration_stream,
    'circle': demo_circle,
    'censored': demo_censored,
    'lower': demo_lower,
    'curve': demo_curve,
    'rank': demo_rank,
    'support': demo_support,
    'metric': demo_metric,
    'landmark': demo_landmark,
    'ties': demo_ties,
    'window': demo_window,
    'stratamap': demo_stratamap,
}


def main():
    from argparse import ArgumentParser

    parser = ArgumentParser(description='Run one or all deterministic workflow examples.')
    parser.add_argument('workflow', choices=(*DEMOS, 'all'))
    selected = parser.parse_args().workflow
    names = DEMOS.keys() if selected == 'all' else (selected,)
    for name in names:
        DEMOS[name]()
        print(f'{name}: OK')


if __name__ == '__main__':
    main()
