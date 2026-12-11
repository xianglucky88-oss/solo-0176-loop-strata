"""Exact lower-star losses on a fixed complex over an ordered rational domain."""
from .boundary import Boundary
from .faces import faces
from .reduce_columns import reduce_columns
from .simplex import Simplex


def complex_cells(maximal_cells, vertex_count):
    """All vertex cells plus the given cells and their faces, as sorted tuples."""
    cells = {(i,) for i in range(vertex_count)}
    for vertices in maximal_cells:
        cells.add(vertices)
        cells.update(faces(vertices))
    if len(cells) > 50_000:
        raise ValueError('simplex budget exceeded')
    return tuple(sorted(cells))


def _ordered_cells(cells, values):
    timed = tuple(Simplex(vertices, max(values[i] for i in vertices)) for vertices in cells)
    ordered = tuple(sorted(timed, key=lambda cell: (cell.time, cell.dimension, cell.vertices)))
    if len(ordered) > 12_000:
        raise ValueError('dense bitset reduction budget exceeded')
    seen = set()
    for cell in ordered:
        if any(face not in seen for face in faces(cell.vertices)):
            raise ValueError('simplex appears before a face or a face is absent')
        seen.add(cell.vertices)
    return ordered


def _finite_pairs(cells, values, dim, max_operations):
    ordered = _ordered_cells(cells, values)
    index = {cell.vertices: i for i, cell in enumerate(ordered)}
    matrix = Boundary(ordered, tuple(sum(1 << index[face] for face in faces(cell.vertices))
                                     for cell in ordered))
    reduction = reduce_columns(matrix, max_operations=max_operations)
    for i in reduction.births:
        born = matrix.cells[i]
        if born.dimension == dim and i in reduction.deaths:
            dead = matrix.cells[reduction.deaths[i]]
            if born.time != dead.time:
                yield born, dead


def _peak(cell, values):
    """Vertex carrying the cell value; tied vertices share one direction entry."""
    return max(cell.vertices, key=lambda vertex: (values[vertex], vertex))


def finite_loss(cells, values, dim, *, max_operations=2_000_000):
    """Sum of the lengths of all finite intervals in the given dimension."""
    return sum((dead.time - born.time
                for born, dead in _finite_pairs(cells, values, dim, max_operations)), 0)


def loss_and_slope(cells, values, direction, dim, *, max_operations=2_000_000):
    """Loss and its rate of change along ``direction`` inside one linear piece.

    Between two consecutive vertex-score crossings every cell value is carried
    by one fixed vertex, so the loss is linear with slope equal to the sum of
    ``direction[peak(death cell)] - direction[peak(birth cell)]`` over the
    finite intervals of the requested dimension.
    """
    loss = slope = 0
    for born, dead in _finite_pairs(cells, values, dim, max_operations):
        loss += dead.time - born.time
        slope += direction[_peak(dead, values)] - direction[_peak(born, values)]
    return loss, slope
