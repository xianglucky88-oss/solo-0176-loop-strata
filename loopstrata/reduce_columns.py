from dataclasses import dataclass
from .pivot import highest


@dataclass(frozen=True)
class Reduction:
    births: dict[int, int]
    deaths: dict[int, int]
    operations: int


def reduce_columns(matrix, *, max_operations=2_000_000):
    reducers, births, deaths = {}, {}, {}
    operations = 0
    for i, column in enumerate(matrix.columns):
        chain = 1 << i
        low = highest(column)
        while low in reducers:
            operations += 1
            if operations > max_operations:
                raise ValueError('boundary reduction operation budget exceeded')
            prior, prior_chain = reducers[low]
            column ^= prior
            chain ^= prior_chain
            low = highest(column)
        if column:
            reducers[low] = (column, chain)
            deaths[low] = i
        else:
            births[i] = chain
    return Reduction(births, deaths, operations)
