from itertools import combinations
from math import isfinite
from .cloud import cloud
from .distance import distance


def radius_graph(points, radius, metric='euclidean'):
    if not isfinite(radius) or radius < 0 or metric not in ('euclidean', 'manhattan'):
        raise ValueError('unsupported radius or metric')
    points = cloud(points)
    weights = {}
    for i, j in combinations(range(len(points)), 2):
        length = distance(points[i], points[j], metric)
        if length <= radius:
            weights[i, j] = length
    return len(points), weights
