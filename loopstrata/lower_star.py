from .faces import faces
from .filtration import filtration
from .simplex import Simplex


def lower_star(values, maximal_cells):
    """Assign each cell the maximum of its vertex values and include its faces."""
    values = tuple(map(float, values))
    if not 1 <= len(values) <= 50_000:
        raise ValueError('vertex budget exceeded')
    cells = {(i,) for i in range(len(values))}
    for vertices in maximal_cells:
        vertices = tuple(vertices)
        v = tuple(sorted(set(vertices)))
        if (v == () or len(v) != len(vertices) or len(v) > 3
                or any(type(i) is not int or not 0 <= i < len(values) for i in v)):
            raise ValueError('invalid cell vertices')
        cells.add(v)
        cells.update(faces(v))
        if len(cells) > 50_000:
            raise ValueError('simplex budget exceeded')
    return filtration(Simplex(v, max(values[i] for i in v)) for v in cells)
