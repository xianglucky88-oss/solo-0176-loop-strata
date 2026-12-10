from .betti import betti
from .binary_rank import binary_rank
from .boundary import boundary
from .connectivity import components_at
from .euler import euler_at


def audit_at(cells, result, threshold):
    sampled = boundary(c for c in cells if c.time <= threshold)
    counts = [0, 0, 0]
    columns = [[], [], []]
    for c, column in zip(sampled.cells, sampled.columns):
        counts[c.dimension] += 1
        columns[c.dimension].append(column)
    rank = [*(binary_rank(c) for c in columns), 0]
    direct = tuple(counts[d] - rank[d] - rank[d + 1] for d in range(3))
    curve = betti(result.intervals, threshold)
    euler = euler_at(sampled.cells, threshold)
    connected = len(components_at(sampled.cells, threshold))
    return {'barcode': curve, 'direct': direct, 'euler': euler, 'components': connected,
            'consistent': direct == curve and connected == curve[0]
                          and euler == curve[0] - curve[1] + curve[2]}
