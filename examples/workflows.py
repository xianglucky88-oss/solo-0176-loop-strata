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


def demo_topo_step():
    from fractions import Fraction

    # Tetrahedron skeleton missing face (0,1,2): the loop (0,1,2) is born at
    # vertex 2's score and killed by the three faces at vertex 3's score.
    skeleton = ((0, 1), (1, 2), (0, 2), (2, 3), (1, 3), (0, 3),
                (0, 1, 3), (0, 2, 3), (1, 2, 3))
    ring = TopoSample('ring', skeleton, (0, 1, 2, 5), (0, 0, 1, 0))
    twin = TopoSample('twin', skeleton, (0, 1, 2, 6), (0, 0, .5, 0))
    report = topo_step((ring, twin), 2, 1, 10)
    # ring: loss(t) = 5 - (2 + t) = 3 - t until vertices 2 and 3 cross at t = 3.
    first, second = report.samples
    assert (first.loss, first.slope, first.max_step) == (3, -1, 3)
    assert (second.loss, second.slope, second.max_step) == (4, Fraction(-1, 2), 8)
    # Batch mean (7 - 1.5t)/2 first departs from its linear prediction at t = 3.
    assert report.batch.loss == Fraction(7, 2) and report.batch.slope == Fraction(-3, 4)
    assert report.batch.max_step == 3 and report.batch.selected == ('ring', 'twin')
    # The step 3 = (s_3 - s_2)/(d_2 - d_3), so the gradient is +1/-1 on ring's
    # vertices 3 and 2 and zero elsewhere; every number is an exact rational.
    assert report.gradient[('ring', 3)] == 1 and report.gradient[('ring', 2)] == -1
    assert all(partial == 0 for key, partial in report.gradient.items() if key[0] == 'twin')
    # Sharding, reordering, duplicates and padding packets change nothing.
    packets = [pack_profile(sample_profile(s.sample_id, s.maximal_cells, s.scores,
                                           s.direction, 1, 10))
               for s in (ring, twin)]
    merged = batch_forecast([None, packets[1], None, packets[0], packets[1]], 2)
    assert (merged.loss, merged.slope, merged.max_step, merged.selected) == (
        report.batch.loss, report.batch.slope, report.batch.max_step, report.batch.selected)
    # Nearly simultaneous events in different samples stay exactly distinct.
    near = TopoSample('near', skeleton, (0, 1, 2, 5 + 1e-9), (0, 0, 1, 0))
    split = topo_step((ring, near), 2, 1, 10)
    assert split.batch.max_step == 3
    assert split.samples[1].max_step == Fraction(5 + 1e-9) - 2
    # A limit exactly on the first kink makes the step non-differentiable.
    edge = topo_step((ring,), 1, 1, 3)
    assert edge.batch.max_step == 3 and edge.gradient is None
    # A barcode swap whose loss stays on the prediction must not cut the step:
    # vertices 0 and 1 cross at t = 1 (their H0 pairing swaps) while the H1
    # loss keeps slope 0, so the step runs on to the real kink at t = 2.
    swap = sample_profile('swap', skeleton, (0, 1, 2, 5), (1, 0, 0, 0), 1, 10)
    assert len(swap.segments) == 4 and swap.max_step == 2
    # A zero direction keeps every loss constant and the gradient vanishes.
    still = topo_step((TopoSample('still', skeleton, (0, 1, 2, 5), (0, 0, 0, 0)),), 1, 1, 10)
    assert still.batch.max_step == 10 and set(still.gradient.values()) == {0}
    # A selection swap that keeps the batch loss on the prediction must not cut
    # the step either: 'apex' ties 'ring' on [0, 2], kinks at t = 2 and yields
    # the top spot, and the batch slope stays -1 until t = 3. The tie makes
    # the step jump under perturbation, so the gradient is non-differentiable.
    apex = TopoSample('apex', skeleton, (0, 5, 3, 8), (0, 1, 2, 0))
    relay = topo_step((apex, ring), 1, 1, 10)
    assert relay.batch.max_step == 3 and relay.batch.selected == ('apex',)
    assert relay.gradient is None
    with rejected():
        topo_step((ring,), 1, 1, 0)
    with rejected():
        topo_step((ring,), 2, 1, 10)
    with rejected():
        topo_step((TopoSample('bad', skeleton, (0, 1, 2, 1001), (0, 0, 1, 0)),), 1, 1, 10)
    return {'batch_loss': str(report.batch.loss), 'max_step': str(report.batch.max_step)}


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


DEMOS = {
    'filtration_stream': demo_filtration_stream,
    'topo_step': demo_topo_step,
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
