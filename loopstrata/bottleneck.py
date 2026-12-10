from math import inf
from bisect import bisect_left
from .diagram import by_dimension
from .diagram_cost import point_cost, diagonal_cost
from .matching import perfect_matching


def bottleneck(left, right, dimension):
    a, x = by_dimension(left, dimension)
    b, y = by_dimension(right, dimension)
    if len(x) != len(y):
        return inf
    if len(a) + len(b) > 240:
        raise ValueError('diagram comparison budget exceeded')
    essential = max((abs(i - j) for i, j in zip(x, y)), default=0.0)
    costs = [[point_cost(i, j) for j in b] for i in a]
    ad, bd = list(map(diagonal_cost, a)), list(map(diagonal_cost, b))
    candidates = sorted({0, essential, *ad, *bd, *(v for row in costs for v in row)})

    def feasible(limit):
        if limit < essential:
            return False
        diagonal = list(range(len(b), len(a) + len(b)))
        edges = [[j for j, v in enumerate(row) if v <= limit]
                 + ([len(b) + i] if ad[i] <= limit else []) for i, row in enumerate(costs)]
        edges += [([j] if value <= limit else []) + diagonal for j, value in enumerate(bd)]
        return perfect_matching(edges)

    return candidates[bisect_left(candidates, True, key=feasible)]
