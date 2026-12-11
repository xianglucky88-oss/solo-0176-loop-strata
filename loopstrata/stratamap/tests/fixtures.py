"""Deterministic fixtures shared by the stratamap test workflows."""


def square_fine():
    """Fine square: one H1 class born at 1, filled by two triangles at 2."""
    return [
        ((0,), 0), ((1,), 0), ((2,), 0), ((3,), 0),
        ((0, 1), 1), ((1, 2), 1), ((2, 3), 1), ((0, 3), 1),
        ((0, 2), 2), ((0, 1, 2), 2), ((0, 2, 3), 2),
    ], {0: 'a', 1: 'b', 2: 'c', 3: 'd'}


def square_coarse_preserved():
    """Coarse square that keeps the loop and fills it at the same scale."""
    return [
        (('a',), 0), (('b',), 0), (('c',), 0), (('d',), 0),
        (('a', 'b'), 1), (('b', 'c'), 1), (('c', 'd'), 1), (('a', 'd'), 1),
        (('a', 'c'), 2), (('a', 'b', 'c'), 2), (('a', 'c', 'd'), 2),
    ]


def square_coarse_collapsed():
    """Two coarse vertices; every fine edge collapses onto one edge."""
    return [
        (('a',), 0), (('b',), 0),
        (('a', 'b'), 1),
    ], {0: 'a', 1: 'b', 2: 'a', 3: 'b'}


def two_loop_fine():
    """Two disjoint fine squares; only the first one is filled in."""
    cells = [
        ((0,), 0), ((1,), 0), ((2,), 0), ((3,), 0),
        ((4,), 0), ((5,), 0), ((6,), 0), ((7,), 0),
        ((0, 1), 1), ((1, 2), 1), ((2, 3), 1), ((0, 3), 1),
        ((4, 5), 1), ((5, 6), 1), ((6, 7), 1), ((4, 7), 1),
        ((0, 2), 2), ((0, 1, 2), 2), ((0, 2, 3), 2),
    ]
    vertex_map = {0: 'a', 1: 'b', 2: 'c', 3: 'd',
                  4: 'a', 5: 'b', 6: 'c', 7: 'd'}
    return cells, vertex_map


def two_loop_coarse():
    return [
        (('a',), 0), (('b',), 0), (('c',), 0), (('d',), 0),
        (('a', 'b'), 1), (('b', 'c'), 1), (('c', 'd'), 1), (('a', 'd'), 1),
        (('a', 'c'), 2), (('a', 'b', 'c'), 2), (('a', 'c', 'd'), 2),
    ]


SQUARE_LOOP = ((0, 1), (1, 2), (2, 3), (0, 3))
