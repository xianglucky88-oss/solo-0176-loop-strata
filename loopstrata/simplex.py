from dataclasses import dataclass


@dataclass(frozen=True)
class Simplex:
    vertices: tuple[int, ...]
    time: float

    @property
    def dimension(self):
        return len(self.vertices) - 1
