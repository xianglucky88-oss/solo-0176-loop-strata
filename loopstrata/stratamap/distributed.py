"""Shard-aware distributed column reduction over GF(2).

Generic reducer for an ordinary filtered boundary matrix and for the mapping
cone matrix.  Each column has one owning station and each row term names the
station holding that entry.  Elimination exchanges only the single local
reducer fragment for one pivot; no station ever receives a full boundary
matrix or a complete simplex inventory.

Pairing mirrors :mod:`loopstrata.stratamap.gf2` exactly:

* a column reduced to zero is a **birth** column and keeps its witness;
* a column keeping a nonzero pivot row is a reducer and kills the birth named
  by that pivot row, i.e. the distributed analogue of ``deaths[low] = i``.
"""
from dataclasses import dataclass, field


@dataclass
class MatrixColumn:
    column_id: str
    owner: str
    # (row_id, holder_station) terms; row_id is a global content identity.
    terms: tuple
    scale: float
    tie_key: tuple


@dataclass
class ShardState:
    """Persistent state one station is allowed to retain."""
    station: str
    owned_columns: dict = field(default_factory=dict)
    # pivot row -> (reduced chain tuple, witness frozenset of column ids)
    local_reducers: dict = field(default_factory=dict)
    # Transient scratch for the column currently being reduced; always reset.
    scratch: object = None
    operations: int = 0


class DistributedReducer:
    """Event-driven simulation of sharded Gaussian elimination.

    The coordinator sees only opaque ids, ordering scales and endpoint
    announcements.  ``row_rank`` gives each row its rank in the shared total
    order so elimination always pivots on the highest-ranked row.
    ``row_column_map`` maps a pivot row to the birth column id it indexes;
    when omitted, row and column ids are assumed to name the same cells.
    """

    def __init__(self, columns, stations, row_rank, row_column_map=None,
                 *, max_operations=10_000_000):
        self.columns = {column.column_id: column for column in columns}
        self.order = sorted(columns, key=lambda c: (c.scale, c.tie_key, c.column_id))
        self.station_names = tuple(sorted(stations))
        self.states = {name: ShardState(name) for name in self.station_names}
        self.row_rank = row_rank
        self.row_column_map = dict(row_column_map or {})
        self.max_operations = max_operations
        self.messages = []
        self.announcements = []
        self.births = {}
        self.deaths = {}
        # pivot row -> station holding its reducer; routing metadata only.
        self._pivot_station = {}
        for column in columns:
            self.states[column.owner].owned_columns[column.column_id] = column

    def run(self):
        for column in self.order:
            self._reduce_column(column)
        return self

    def _reduce_column(self, column):
        owner = self.states[column.owner]
        chain = self._materialize(column)
        witness = frozenset((column.column_id,))
        owner.scratch = (column.column_id, chain, witness)
        while True:
            pivot = self._pivot_row(chain)
            if pivot is None:
                # Zero column: birth carrying its witness combination.
                self.births[column.column_id] = witness
                self.announcements.append(('birth', column.column_id, column.scale))
                owner.scratch = None
                return
            holder_name = self._pivot_station.get(pivot)
            if holder_name is None:
                # Fresh nonzero pivot: store the reducer fragment.  The pivot
                # row names the birth column whose class dies here.
                owner.local_reducers[pivot] = (chain, witness)
                self._pivot_station[pivot] = column.owner
                self.announcements.append(('pivot', column.column_id, pivot, column.owner))
                birth_column = self._birth_for_row(pivot)
                if birth_column is not None and birth_column not in self.deaths:
                    self.deaths[birth_column] = column.column_id
                    self.announcements.append(
                        ('death', birth_column, column.column_id, column.scale))
                owner.scratch = None
                return
            holder = self.states[holder_name]
            reducer_chain, reducer_witness = holder.local_reducers[pivot]
            self._exchange_fragment(owner, holder, pivot)
            chain = self._xor(chain, reducer_chain)
            witness = self._xor_sets(witness, reducer_witness)
            owner.operations += 1
            if owner.operations > self.max_operations:
                raise ValueError('distributed reduction operation budget exceeded')
            owner.scratch = (column.column_id, chain, witness)

    def _birth_for_row(self, pivot_row):
        if pivot_row in self.row_column_map:
            return self.row_column_map[pivot_row]
        # Default shared-id convention: the row id is itself the column id.
        return pivot_row if pivot_row in self.columns else None

    def _materialize(self, column):
        return tuple(row_id for row_id, _holder in column.terms)

    def _pivot_row(self, chain):
        return max(chain, key=lambda row_id: self.row_rank(row_id)) if chain else None

    def _exchange_fragment(self, owner_state, holder_state, pivot):
        self.messages.append({
            'kind': 'fragment_request',
            'from': owner_state.station,
            'to': holder_state.station,
            'pivot': pivot,
            'payload': 'single reducer fragment',
        })

    @staticmethod
    def _xor(chain, reducer):
        return tuple(sorted(set(chain).symmetric_difference(set(reducer))))

    @staticmethod
    def _xor_sets(left, right):
        return frozenset(left).symmetric_difference(right)
