"""Deterministic demonstrations through the public APIs."""
from contextlib import contextmanager

from loopstrata import *
from loopstrata.coordinates import CoordinatePacket
from loopstrata.simplex import Simplex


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


def demo_federated():
    """Review two clouds whose coordinates never meet at one site."""
    xy = {0: (0, 0), 1: (2, 0), 2: (2, 2), 3: (0, 2)}
    points = tuple({'id': i, 'positions': (0, 1), 'sites': {'west': (0,), 'north': (1,)}}
                   for i in xy)
    packets = (tuple(CoordinatePacket('west', i, 0, x) for i, (x, _) in xy.items())
               + tuple(CoordinatePacket('north', i, 1, y) for i, (_, y) in xy.items()))
    square = {'id': 'square', 'points': points, 'packets': packets, 'max_scale': 8,
              'pairs': {'west': [(0, 1), (1, 2)], 'north': [(2, 3), (3, 0)]},
              'triples': {'east': [(0, 1, 2)], 'south': [(0, 2, 3)]},
              'levels': [0, 4, 8]}
    ring = {'id': 'ring', 'points': points, 'packets': packets, 'max_scale': 4,
            'pairs': {'west': [(0, 1), (1, 2)], 'north': [(2, 3), (3, 0)]},
            'triples': {'east': [(0, 1, 2)], 'south': [(0, 2, 3)]},
            'levels': [4]}
    censored = {**square, 'id': 'censored', 'sealed': False, 'packets': packets[:-1]}
    clash = {**square, 'id': 'clash',
             'packets': packets + (CoordinatePacket('north', 1, 1, 5),)}
    greedy = {**square, 'id': 'greedy',
              'pairs': {'west': [(0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3)]},
              'triples': {}}
    overrun = {**square, 'id': 'overrun', 'budget': 10}
    hoarder = {**square, 'id': 'hoarder',
               'points': tuple({'id': i, 'positions': (0, 1),
                                'sites': {'west': (0, 1), 'north': (1,)}}
                               for i in xy)}
    starved = {**square, 'id': 'starved', 'max_operations': 0}

    verdicts = review_samples((square, ring, censored, clash, greedy, overrun,
                               hoarder, starved))
    by = {verdict['sample']: verdict for verdict in verdicts}
    assert by['square'].status == 'reviewed'
    assert by['square'].counts_at == ((0, 4, 0, 0), (4, 4, 4, 0), (8, 4, 6, 4))
    assert by['square'].bars == ((0, 0, None), (0, 0, 4), (0, 0, 4), (0, 0, 4), (1, 4, 8))
    assert by['ring'].betti[4] == (1, 1) and by['square'].betti[8] == (1, 0)
    assert by['censored'].status == 'pending'
    assert by['clash'].status == 'rejected' and 'disagree' in by['clash'].reason
    assert by['greedy'].status == 'invalid_authorization'
    assert by['hoarder'].status == 'invalid_authorization'
    assert by['overrun'].status == 'budget_exceeded'
    assert by['overrun'].budget == 'simplex' and by['overrun'].counts == {}
    assert by['starved'].status == 'budget_exceeded' and by['starved'].budget == 'operations'

    # The operation-budget verdict must match the standalone persistence query
    # on the very same confirmed simplices with exact integer scales.
    cells = [Simplex((i,), 0) for i in range(4)]
    for pair in ((0, 1), (1, 2), (2, 3), (0, 3), (0, 2), (1, 3)):
        cells.append(Simplex(pair, 4))
    for triple in ((0, 1, 2), (0, 2, 3)):
        cells.append(Simplex(triple, 8))
    for limit in (0, 1, 2, 3, 100):
        verdict = review_sample({**square, 'max_operations': limit})
        try:
            persistence(cells, max_operations=limit)
        except ValueError as error:
            assert 'budget' in str(error) and verdict.status == 'budget_exceeded'
            assert verdict.budget == 'operations'
        else:
            assert verdict.status == 'reviewed' and verdict.operations is not None

    reordered = tuple(reversed(square['packets']))
    swapped = {**square, 'pairs': {'north': [(2, 3), (3, 0)], 'west': [(0, 1), (1, 2)]},
               'packets': reordered}
    again = review_sample(swapped)
    assert (again.counts_at, again.bars, again.betti) == (
        by['square'].counts_at, by['square'].bars, by['square'].betti)

    with rejected():
        review_sample({**square, 'max_operations': -1})
    return {'statuses': {name: verdict.status for name, verdict in by.items()},
            'bars': by['square'].bars}


def demo_filtration_stream():
    from loopstrata import PersistenceStream, persistence
    from loopstrata.simplex import Simplex
    from itertools import combinations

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
    'federated': demo_federated,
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
