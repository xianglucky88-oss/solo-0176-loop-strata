from math import dist, fsum


def distance(left, right, metric):
    if metric == 'euclidean':
        return dist(left, right)
    if metric == 'manhattan':
        return fsum(abs(a - b) for a, b in zip(left, right))
    raise ValueError('unknown metric')
