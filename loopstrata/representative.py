from .boundary import boundary
from .chains import chain_boundary
from .binary_rank import binary_rank


def check_representative(cells, interval, threshold):
    if not interval.alive_at(threshold):
        raise ValueError('interval is not alive at requested level')
    matrix = boundary(cell for cell in cells if cell.time <= threshold)
    index = {c.vertices: i for i, c in enumerate(matrix.cells)}
    if any(v not in index or len(v) != interval.dimension + 1 for v in interval.representative):
        return False
    bits = 0
    for v in interval.representative:
        bits ^= 1 << index[v]
    higher = [col for c, col in zip(matrix.cells, matrix.columns)
              if c.dimension == interval.dimension + 1]
    return chain_boundary(matrix, bits) == 0 and binary_rank([*higher, bits]) > binary_rank(higher)
