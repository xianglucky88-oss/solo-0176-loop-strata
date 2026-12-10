from .cloud import cloud
from .distance import distance


def landmarks(points, count, *, metric='euclidean', start=0):
    points = cloud(points)
    if not 1 <= count <= len(points) or not 0 <= start < len(points):
        raise ValueError('landmark request out of bounds')
    chosen = [start]
    covered = [distance(p, points[start], metric) for p in points]
    covered[start] = -1
    while len(chosen) < count:
        nxt = max(range(len(points)), key=covered.__getitem__)
        chosen.append(nxt)
        covered[nxt] = -1
        for i, p in enumerate(points):
            if covered[i] >= 0:
                covered[i] = min(covered[i], distance(p, points[nxt], metric))
    return tuple(chosen), max(0, *covered)
