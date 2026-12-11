"""Sparse linear algebra over GF(2).

Chains are Python ints used as bitsets over an explicit row index range.
Everything here is dimension agnostic; callers supply ordered row ids.
"""
from dataclasses import dataclass


def bit(chain, row):
    return (chain >> row) & 1


def xor_chain(chain, other):
    return chain ^ other


def support(chain):
    """Row indices whose coefficient is one, low index first."""
    out = []
    while chain:
        low = chain & -chain
        out.append(low.bit_length() - 1)
        chain ^= low
    return tuple(out)


def from_support(rows):
    chain = 0
    for row in rows:
        chain |= 1 << row
    return chain


def highest(chain):
    return None if not chain else chain.bit_length() - 1


def matrix_rank(columns, *, row_count):
    """Rank of a matrix given as an iterable of column bitsets."""
    reducers = {}
    for column in columns:
        low = highest(column)
        while low is not None and low in reducers:
            column ^= reducers[low]
            low = highest(column)
        if low is not None:
            reducers[low] = column
    return len(reducers)


def solve_homogeneous(boundary_columns, *, row_count):
    """Return nullspace basis columns of a boundary matrix A (A x = 0)."""
    # R = A V tracked through standard column reduction; zero columns of R
    # are combinations V e_j whose image under A is zero.
    reducers = {}
    basis = []
    for j, column in enumerate(boundary_columns):
        combo = 1 << j
        low = highest(column)
        while low is not None and low in reducers:
            prior_column, prior_combo = reducers[low]
            column ^= prior_column
            combo ^= prior_combo
            low = highest(column)
        if low is None:
            basis.append(combo)
        else:
            reducers[low] = (column, combo)
    return tuple(basis)


def image_span_rank(vectors):
    return matrix_rank(vectors, row_count=max((highest(v) or 0) + 1 for v in vectors) if vectors else 0)


@dataclass(frozen=True)
class Reduction:
    """Column reduction matching the repository's persistence convention.

    A column reduced to *zero* is a **birth** column (a cycle with no
    remaining boundary); a column keeping a nonzero pivot is a **death**
    column and ``deaths[birth_index]`` names the zero column whose class it
    killed.  This is the same convention used by
    :mod:`loopstrata.reduce_columns`, kept deliberately consistent so the
    distributed engine and the existing single-machine library agree.
    """
    reducers: dict
    births: dict
    deaths: dict
    operations: int


def reduce_matrix(columns, *, max_operations=10_000_000):
    """Persistence reduction equivalent in pairing to
    :func:`loopstrata.reduce_columns.reduce_columns`.

    Reducer pivots are row indices that also name birth columns: when column
    ``i`` keeps a nonzero lowest row ``low``, that row's birth class dies, so
    the pair is ``deaths[low] = i``.  Zero columns are births.  Each reducer
    additionally stores the combination of original columns producing it,
    which solving and the mapping-cone kernel/cokernel split rely on.
    """
    reducers = {}
    births = {}
    deaths = {}
    operations = 0
    for index, original in enumerate(columns):
        column = original
        combination = 1 << index
        low = highest(column)
        while low is not None and low in reducers:
            if operations == max_operations:
                raise ValueError('boundary reduction operation budget exceeded')
            reduced_column, reduced_combo = reducers[low]
            column ^= reduced_column
            combination ^= reduced_combo
            operations += 1
            low = highest(column)
        if low is None:
            births[index] = combination
        else:
            reducers[low] = (column, combination)
            if low not in deaths:
                deaths[low] = index
    return Reduction(reducers, births, deaths, operations)


def reduce_chain(chain, reducers):
    """Reduce a chain against reducer columns; return (zero?, combination).

    The returned combination is over the *original* columns whose reduced
    forms were stored in reducers.
    """
    combination = 0
    low = highest(chain)
    while low is not None and low in reducers:
        _column, prior_combo = reducers[low]
        chain ^= _column
        combination ^= prior_combo
        low = highest(chain)
    return low is None, combination


def solve_with_boundary(target, boundary_reducers):
    """Solve B x = target when target is known to lie in im B.

    Returns x as a bitset over original boundary columns, using the tracked
    combinations stored during reduction.
    """
    chain = target
    solution = 0
    low = highest(chain)
    while low is not None:
        if low not in boundary_reducers:
            raise ValueError('target is not in the boundary image')
        reduced_column, combination = boundary_reducers[low]
        chain ^= reduced_column
        solution ^= combination
        low = highest(chain)
    return solution
