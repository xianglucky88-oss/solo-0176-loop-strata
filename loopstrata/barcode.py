from .bitindices import indices
from .interval import Interval


def barcode(matrix, reduction, *, include_zero=False):
    result = []
    for i, chain in reduction.births.items():
        born = matrix.cells[i]
        dead = matrix.cells[reduction.deaths[i]] if i in reduction.deaths else None
        if include_zero or dead is None or born.time != dead.time:
            result.append(Interval(born.dimension, born.time, dead.time if dead else None,
                                   born.vertices, dead.vertices if dead else None,
                                   tuple(matrix.cells[j].vertices for j in indices(chain))))
    return tuple(result)
