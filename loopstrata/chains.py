from functools import reduce
from operator import xor
from .bitindices import indices


def chain_boundary(matrix, chain):
    if chain < 0 or chain.bit_length() > len(matrix.columns):
        raise ValueError('chain contains unknown simplex')
    return reduce(xor, (matrix.columns[i] for i in indices(chain)), 0)
