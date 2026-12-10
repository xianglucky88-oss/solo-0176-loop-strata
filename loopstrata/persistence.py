from dataclasses import dataclass
from .barcode import barcode
from .boundary import boundary
from .reduce_columns import reduce_columns


@dataclass(frozen=True)
class Persistence:
    intervals: tuple
    simplex_count: int
    operations: int


def persistence(cells, *, include_zero=False, max_operations=2_000_000):
    if type(max_operations) is not int or max_operations < 0:
        raise ValueError('invalid operation budget')
    matrix = boundary(cells)
    result = reduce_columns(matrix, max_operations=max_operations)
    return Persistence(barcode(matrix, result, include_zero=include_zero),
                       len(matrix.cells), result.operations)
