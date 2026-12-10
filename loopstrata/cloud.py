from math import isfinite


def cloud(rows):
    points = tuple(tuple(map(float, row)) for row in rows)
    if not points or len(points) > 600 or not 1 <= len(points[0]) <= 64:
        raise ValueError('unsupported cloud shape')
    if any(len(row) != len(points[0]) or any(not isfinite(v) or abs(v) > 1e100 for v in row)
           for row in points):
        raise ValueError('cloud must have finite, equal-length coordinates')
    return points
