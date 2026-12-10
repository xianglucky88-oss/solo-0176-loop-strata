"""Append and roll back complete levels without recomputing earlier columns."""
from dataclasses import dataclass

from .barcode import barcode
from .boundary import Boundary
from .bitindices import indices
from .persistence import Persistence
from .reduce_columns import Reduction
from .stream_basis import prepare_level


@dataclass(frozen=True, eq=False)
class LevelCheckpoint:
    level: float | None
    simplex_count: int
    operations: int


@dataclass(frozen=True)
class LevelChange:
    checkpoint: LevelCheckpoint
    births: tuple[tuple[int, ...], ...]
    pairings: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...]
    betti: tuple[int, int, int]


@dataclass(frozen=True)
class DeathEvidence:
    killer: tuple[int, ...]
    filling: tuple[tuple[int, ...], ...]
    boundary: tuple[tuple[int, ...], ...]


class PersistenceStream:
    """A mutable, single-owner Rips or lower-star column reduction.

    Append levels in increasing order, supplying every tied cell in one call.
    A failed append has no effect. Rollback accepts only checkpoints on the
    current branch; a replacement level can then be submitted.
    """

    def __init__(self, *, max_operations=2_000_000):
        if type(max_operations) is not int or max_operations < 0:
            raise ValueError('invalid operation budget')
        self._limit = max_operations
        self._cells, self._columns = [], []
        self._index, self._reducers, self._births, self._deaths = {}, {}, {}, {}
        self._betti = [0, 0, 0]
        self._checkpoints = [LevelCheckpoint(None, 0, 0)]
        self._journal = []

    @property
    def checkpoint(self):
        return self._checkpoints[-1]

    def append(self, level, cells):
        previous = self.checkpoint
        if previous.level is not None and level <= previous.level:
            raise ValueError('stream levels must be strictly increasing')
        batch = prepare_level(iter(cells), level, self._index, self._reducers, previous.simplex_count,
                              self._limit - previous.operations)
        self._cells.extend(batch.cells)
        self._columns.extend(batch.columns)
        self._index.update(batch.index)
        self._reducers.update(batch.reducers)
        self._births.update(batch.births)
        self._deaths.update(batch.deaths)
        born = tuple(self._cells[index] for index in batch.births)
        died = tuple((self._cells[index], self._cells[end]) for index, end in batch.deaths.items())
        for cell in born:
            self._betti[cell.dimension] += 1
        for cell, _ in died:
            self._betti[cell.dimension] -= 1
        checkpoint = LevelCheckpoint(level, len(self._cells), previous.operations + batch.operations)
        self._checkpoints.append(checkpoint)
        self._journal.append(batch)
        return LevelChange(checkpoint, tuple(cell.vertices for cell in born),
                           tuple((cell.vertices, end.vertices) for cell, end in died), tuple(self._betti))

    def rollback(self, checkpoint):
        if checkpoint not in self._checkpoints:
            raise ValueError('checkpoint is foreign or has been rolled back')
        while self.checkpoint is not checkpoint:
            batch = self._journal.pop()
            self._checkpoints.pop()
            for index in batch.deaths:
                self._betti[self._cells[index].dimension] += 1
                del self._deaths[index], self._reducers[index]
            for index in batch.births:
                self._betti[self._cells[index].dimension] -= 1
                del self._births[index]
            for vertices in batch.index:
                del self._index[vertices]
            del self._cells[self.checkpoint.simplex_count:]
            del self._columns[self.checkpoint.simplex_count:]

    def death_evidence(self, birth_cell):
        """Return the reduced boundary and actual filling chain for a dead pivot."""
        birth = self._index.get(birth_cell)
        if birth not in self._deaths:
            return None
        column, chain = self._reducers[birth]
        return DeathEvidence(self._cells[self._deaths[birth]].vertices,
                             tuple(self._cells[index].vertices for index in indices(chain)),
                             tuple(self._cells[index].vertices for index in indices(column)))

    def snapshot(self, *, include_zero=False):
        matrix = Boundary(tuple(self._cells), tuple(self._columns))
        reduction = Reduction(self._births, self._deaths, self.checkpoint.operations)
        return Persistence(barcode(matrix, reduction, include_zero=include_zero),
                           self.checkpoint.simplex_count, self.checkpoint.operations)
