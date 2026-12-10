from dataclasses import dataclass
from .pivot import highest


@dataclass(frozen=True)
class Reduction:
    births: dict[int, int]
    deaths: dict[int, int]
    operations: int


def reduce_column(index, column, reducers, budget):
    """Reduce a new boundary and apply the same operations to its chain."""
    chain = 1 << index
    low = highest(column)
    operations = 0
    while low in reducers:
        if operations == budget:
            raise ValueError('boundary reduction operation budget exceeded')
        prior, prior_chain = reducers[low]
        column ^= prior
        chain ^= prior_chain
        operations += 1
        low = highest(column)
    return low, column, chain, operations


def reduce_columns(matrix, *, max_operations=2_000_000):
    reducers, births, deaths = {}, {}, {}
    operations = 0
    for i, original in enumerate(matrix.columns):
        low, column, chain, cost = reduce_column(i, original, reducers, max_operations - operations)
        operations += cost
        if column:
            reducers[low] = (column, chain)
            deaths[low] = i
        else:
            births[i] = chain
    return Reduction(births, deaths, operations)
