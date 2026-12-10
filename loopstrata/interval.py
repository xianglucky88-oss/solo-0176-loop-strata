from dataclasses import dataclass
from math import inf


@dataclass(frozen=True)
class Interval:
    dimension: int
    birth: float
    death: float | None
    birth_cell: tuple[int, ...]
    death_cell: tuple[int, ...] | None
    representative: tuple[tuple[int, ...], ...]

    @property
    def lifetime(self):
        return inf if self.death is None else self.death - self.birth

    def alive_at(self, value):
        return self.birth <= value and (self.death is None or value < self.death)
