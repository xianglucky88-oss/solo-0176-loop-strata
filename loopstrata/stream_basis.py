"""Prepare a whole filtration level against the current reduced prefix."""
from collections import ChainMap
from dataclasses import dataclass
from itertools import islice
from math import isfinite

from .faces import faces
from .reduce_columns import reduce_column


@dataclass(frozen=True)
class ReducedLevel:
    cells: tuple
    columns: tuple[int, ...]
    index: dict
    reducers: dict
    births: dict[int, int]
    deaths: dict[int, int]
    operations: int


def prepare_level(values, time, index, reducers, size, max_operations):
    cells = tuple(islice(values, 12_001 - size))
    if not cells or size + len(cells) > 12_000:
        raise ValueError('a nonempty level within the simplex budget is required')
    if not isfinite(time) or any(s.time != time for s in cells):
        raise ValueError('all simplices must share one finite filtration level')
    new_index, new_reducers, births, deaths = {}, {}, {}, {}
    available = ChainMap(new_index, index)
    usable = ChainMap(new_reducers, reducers)
    columns, ops = [], 0
    ordered = tuple(sorted(cells, key=lambda s: (s.dimension, s.vertices)))
    for i, cell in enumerate(ordered, size):
        vertices = cell.vertices
        if (not 1 <= len(vertices) <= 3 or tuple(sorted(set(vertices))) != vertices
                or vertices in available):
            raise ValueError('invalid or repeated simplex')
        boundary = tuple(faces(vertices))
        if any(face not in available for face in boundary):
            raise ValueError('simplex appears before a face or a face is absent')
        original = sum(1 << available[face] for face in boundary)
        low, column, chain, cost = reduce_column(i, original, usable, max_operations - ops)
        columns.append(original)
        new_index[vertices] = i
        ops += cost
        if column:
            new_reducers[low] = (column, chain)
            deaths[low] = i
        else:
            births[i] = chain
    return ReducedLevel(ordered, tuple(columns), new_index, new_reducers, births, deaths, ops)
