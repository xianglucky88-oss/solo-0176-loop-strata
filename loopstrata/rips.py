from .cliques import triangles
from .filtration import filtration
from .radius_graph import radius_graph
from .simplex import Simplex


def rips(points, radius, *, metric='euclidean', budget=50_000):
    if type(budget) is not int or not 1 <= budget <= 50_000:
        raise ValueError('invalid simplex budget')
    n, edges = radius_graph(points, radius, metric)
    if n + len(edges) > budget:
        raise ValueError('simplex budget exceeded before expansion')
    cells = [Simplex((i,), 0.0) for i in range(n)]
    cells.extend(Simplex(key, value) for key, value in edges.items())
    for i, j, k in triangles(n, edges):
        if len(cells) == budget:
            raise ValueError('simplex budget exceeded during expansion')
        cells.append(Simplex((i, j, k), max(edges[i, j], edges[i, k], edges[j, k])))
    return filtration(cells)
