from dataclasses import dataclass
from .faces import faces
from .filtration import filtration


@dataclass(frozen=True)
class Boundary:
    cells: tuple
    columns: tuple[int, ...]


def boundary(cells):
    cells = filtration(cells)
    if len(cells) > 12_000:
        raise ValueError('dense bitset reduction budget exceeded')
    index = {cell.vertices: i for i, cell in enumerate(cells)}
    return Boundary(cells, tuple(sum(1 << index[f] for f in faces(cell.vertices)) for cell in cells))
