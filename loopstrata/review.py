"""Review several federated point clouds without ever pooling coordinates.

Each sample is assembled from independently authorized storage sites.  Its Rips
complex uses exact integer squared distances, so the review is stable under any
legal reordering of sites, relation grants, or packet arrival.  A bad sample is
rejected on its own and never hides another sample's review.
"""

from collections.abc import Iterable, Mapping
from itertools import combinations

from .betti import betti
from .coordinates import AuthorizationError, build_request, collect, is_int
from .geometry import build_geometry, check_geometry_authorization, relation_views
from .persistence import persistence
from .simplex import Simplex

MIN_SIMPLEX_BUDGET = 1
MAX_SIMPLEX_BUDGET = 12_000
DEFAULT_MAX_OPERATIONS = 2_000_000
DEFAULT_SCALE = 0

STATUS_REVIEWED = 'reviewed'
STATUS_PENDING = 'pending'
STATUS_REJECTED = 'rejected'
STATUS_INVALID = 'invalid_authorization'
STATUS_BUDGET = 'budget_exceeded'
STATUSES = (STATUS_REVIEWED, STATUS_PENDING, STATUS_REJECTED, STATUS_INVALID, STATUS_BUDGET)

BUDGET_SIMPLEX = 'simplex'
BUDGET_OPERATIONS = 'operations'

_FIELDS = ('sample', 'status', 'reason', 'budget', 'limit', 'simplex_count', 'operations',
           'counts', 'betti', 'intervals', 'bars', 'simplices', 'coordinate_views',
           'geometry_views')


class SampleReview(Mapping):
    """One sample's verdict, readable both as a mapping and as attributes."""

    __slots__ = _FIELDS + ('_data',)

    def __init__(self, sample, status, reason=None, *, budget=None, limit=None,
                 simplex_count=None, operations=None, counts=None, betti=None,
                 intervals=(), simplices=(), coordinate_views=None, geometry_views=None):
        object.__setattr__(self, 'sample', sample)
        object.__setattr__(self, 'status', status)
        object.__setattr__(self, 'reason', reason)
        object.__setattr__(self, 'budget', budget)
        object.__setattr__(self, 'limit', limit)
        object.__setattr__(self, 'simplex_count', simplex_count)
        object.__setattr__(self, 'operations', operations)
        object.__setattr__(self, 'counts', dict(counts or {}))
        object.__setattr__(self, 'betti', dict(betti or {}))
        object.__setattr__(self, 'intervals', tuple(intervals))
        object.__setattr__(self, 'simplices', tuple(simplices))
        object.__setattr__(self, 'coordinate_views', dict(coordinate_views or {}))
        object.__setattr__(self, 'geometry_views', dict(geometry_views or {}))
        object.__setattr__(self, 'bars', tuple(
            (item.dimension, item.birth, item.death) for item in self.intervals))
        object.__setattr__(self, '_data', {name: getattr(self, name) for name in _FIELDS})

    def __getitem__(self, key):
        if not isinstance(key, str):
            return self.count_at(key)
        return self._data[key]

    def __contains__(self, key):
        return key in self._data

    def __iter__(self):
        return iter(_FIELDS)

    def __len__(self):
        return len(_FIELDS)

    def __eq__(self, other):
        if isinstance(other, SampleReview):
            return self._data == other._data
        if isinstance(other, Mapping):
            return self._data == dict(other)
        return NotImplemented

    def __hash__(self):
        return hash((self.sample, self.status))

    def __setattr__(self, name, value):
        raise AttributeError('sample reviews are immutable')

    @property
    def ok(self):
        return self.status == STATUS_REVIEWED

    @property
    def complete(self):
        return self.status in (STATUS_REVIEWED, STATUS_BUDGET)

    @property
    def counts_at(self):
        return tuple((scale, *row) for scale, row in sorted(self.counts.items()))

    def count_at(self, scale):
        """Cumulative point, edge, and triangle counts at one exact scale."""
        latest = (0, 0, 0)
        for value in sorted(self.counts):
            if value <= scale:
                latest = self.counts[value]
        return latest

    def __repr__(self):
        return f'SampleReview(sample={self.sample!r}, status={self.status!r})'


def _field(sample, *names, default=None):
    if isinstance(sample, Mapping):
        for name in names:
            if name in sample:
                return sample[name]
        return default
    for name in names:
        if hasattr(sample, name):
            return getattr(sample, name)
    return default


def _sample_id(sample, index):
    value = _field(sample, 'id', 'sample', 'sample_id', 'name')
    return index if value is None else value


def _points(sample):
    value = _field(sample, 'points', 'cloud', 'ids')
    if value is None:
        raise ValueError('sample points are not declared')
    if isinstance(value, Mapping):
        declared = []
        for point_id, spec in value.items():
            if isinstance(spec, Mapping):
                declared.append({'id': point_id, **spec})
            elif isinstance(spec, Iterable) and not isinstance(spec, (str, bytes)):
                declared.append({'id': point_id, 'positions': tuple(spec)})
            else:
                declared.append({'id': point_id})
        return tuple(declared)
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ValueError('sample points must be a sequence')
    points = tuple(value)
    positions = _field(sample, 'positions', 'axes', 'coordinate_positions')
    if positions is not None and not any(isinstance(point, Mapping) for point in points):
        return tuple({'id': point, 'positions': positions} for point in points)
    return points


def _reject(sample_id, status, reason):
    return SampleReview(sample_id, status, reason)


def _canonical_ids(ids):
    try:
        return tuple(sorted(ids))
    except TypeError as error:
        raise ValueError('point ids must be mutually comparable') from error


def _canonical_pair(pair):
    return tuple(sorted(pair))


def _rows(ids, values, positions):
    return {point: tuple(values[point][position] for position in positions) for point in ids}


def _pair_scales(ordered, rows):
    return {(left, right): sum((x - y) ** 2 for x, y in zip(rows[left], rows[right]))
            for left, right in combinations(ordered, 2)}


def _complex(ordered, rows, max_scale, budget):
    """Return pair scales, eligible edges, and cells unless over budget first.

    Simplices carry point ids, matching what the standalone persistence query
    receives for the same confirmed simplices and exact scales.
    """
    scales = _pair_scales(ordered, rows)
    eligible = {pair: value for pair, value in scales.items() if value <= max_scale}
    rank = {point: index for index, point in enumerate(ordered)}
    adjacency = [set() for _ in ordered]
    for left, right in eligible:
        a, b = rank[left], rank[right]
        adjacency[a].add(b)
        adjacency[b].add(a)
    triangles = []
    for a in range(len(ordered)):
        for b in adjacency[a]:
            if b <= a:
                continue
            for c in adjacency[a] & adjacency[b]:
                if c > b:
                    triangles.append(tuple(ordered[v] for v in (a, b, c)))
    count = len(ordered) + len(eligible) + len(triangles)
    if count > budget:
        return scales, eligible, None, count
    cells = [Simplex((point,), 0) for point in ordered]
    cells.extend(Simplex(pair, value) for pair, value in sorted(eligible.items(),
                                                               key=lambda item: item[0]))
    for triple in triangles:
        first, second, third = (triple[0], triple[1]), (triple[0], triple[2]), (triple[1], triple[2])
        value = max(eligible[first], eligible[second], eligible[third])
        cells.append(Simplex(triple, value))
    return scales, eligible, cells, count


def _counts(cells):
    """Cumulative point, edge, and triangle counts at each realized scale."""
    running, result = [0, 0, 0], {}
    for cell in sorted(cells, key=lambda item: (item.time, item.dimension)):
        running[cell.dimension] += 1
        result[cell.time] = tuple(running)
    return result


def _levels(sample, fallback, cells):
    value = _field(sample, 'levels', 'query_scales', 'betti_scales')
    if value is None:
        value = fallback
    if value is None:
        return tuple(sorted({cell.time for cell in cells}))
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ValueError('Betti query scales must be a sequence')
    result = tuple(value)
    for level in result:
        if isinstance(level, bool) or not isinstance(level, (int, float)):
            raise ValueError('Betti query scales must be finite numbers')
        if level != level or level in (float('inf'), float('-inf')):
            raise ValueError('Betti queries require finite levels')
    return result


def review_sample(sample, *, index=0, max_scale=None, budget=None, max_operations=None,
                  levels=None, report_views=False):
    """Review one sample and return its verdict.

    Unsealed samples stay pending; a missing or conflicting coordinate, an
    unauthorized relation, or a broken site scope rejects only this sample.
    Budget overruns name the budget that ran out and expose no review results.
    """
    sample_id = _sample_id(sample, index)
    points = _points(sample)
    sealed = _field(sample, 'sealed', default=True)
    if not isinstance(sealed, bool):
        raise ValueError('seal flag must be boolean')
    scale = _field(sample, 'max_scale', 'radius', 'scale', 'maximum_scale')
    if scale is None:
        scale = DEFAULT_SCALE if max_scale is None else max_scale
    if not is_int(scale) or scale < 0:
        raise ValueError('maximum scale must be a nonnegative integer')
    simplex_budget = _field(sample, 'budget', 'simplex_budget')
    if simplex_budget is None:
        simplex_budget = MAX_SIMPLEX_BUDGET if budget is None else budget
    if (not is_int(simplex_budget) or not MIN_SIMPLEX_BUDGET <= simplex_budget
            <= MAX_SIMPLEX_BUDGET):
        raise ValueError('invalid simplex budget')
    operation_budget = _field(sample, 'max_operations', 'operations',
                              'operation_budget', 'persistence_budget')
    if operation_budget is None:
        operation_budget = DEFAULT_MAX_OPERATIONS if max_operations is None else max_operations
    if not is_int(operation_budget) or operation_budget < 0:
        raise ValueError('invalid operation budget')

    try:
        request = build_request(
            points,
            _field(sample, 'dimensions', 'dimension', 'positions_count'),
            _field(sample, 'sites', 'coordinate_sites', 'site_scopes', 'holders'))
    except AuthorizationError as error:
        return _reject(sample_id, STATUS_INVALID, str(error))
    except ValueError as error:
        return _reject(sample_id, STATUS_REJECTED, str(error))

    outcome = collect(request, _field(sample, 'packets', 'coordinates',
                                      'coordinate_packets', 'incoming', default=()),
                      sealed=sealed)
    if sealed and outcome.rejected:
        return _reject(sample_id, STATUS_REJECTED, outcome.reason)
    if outcome.pending:
        return _reject(sample_id, STATUS_PENDING, outcome.reason)

    ids = tuple(request.ids)
    try:
        ordered = _canonical_ids(ids)
    except ValueError as error:
        return _reject(sample_id, STATUS_REJECTED, str(error))
    rows = _rows(ordered, outcome.values, request.positions)

    try:
        geometry = build_geometry(
            ids, scale,
            pairs=_field(sample, 'pairs', 'pair_sites'),
            triples=_field(sample, 'triples', 'triangle_sites', 'triple_sites'),
            relations=_field(sample, 'relations', 'geometry', 'geometry_sites'))
    except ValueError as error:
        return _reject(sample_id, STATUS_REJECTED, str(error))
    # The grant table alone decides adjacency privacy, before any geometry runs.
    try:
        check_geometry_authorization(geometry)
    except AuthorizationError as error:
        return _reject(sample_id, STATUS_INVALID, str(error))

    scales, eligible, cells, count = _complex(ordered, rows, scale, simplex_budget)

    if cells is None:
        return SampleReview(sample_id, STATUS_BUDGET, 'simplex budget exceeded',
                            budget=BUDGET_SIMPLEX, limit=simplex_budget,
                            simplex_count=count)
    try:
        result = persistence(cells, max_operations=operation_budget)
    except ValueError as error:
        if 'budget' not in str(error):
            raise
        return SampleReview(sample_id, STATUS_BUDGET, str(error),
                            budget=BUDGET_OPERATIONS, limit=operation_budget,
                            simplex_count=count)

    intervals = tuple(item for item in result.intervals if item.dimension <= 1)
    query_levels = _levels(sample, levels, cells)
    curve = {level: betti(intervals, level)[:2] for level in query_levels}
    pair_scale = {tuple(sorted(pair)): value for pair, value in scales.items()}
    return SampleReview(
        sample_id, STATUS_REVIEWED, None,
        simplex_count=count, operations=result.operations,
        counts=_counts(cells), betti=curve, intervals=intervals,
        simplices=tuple((cell.dimension, cell.vertices, cell.time) for cell in cells),
        coordinate_views=outcome.views if report_views else {},
        geometry_views=(relation_views(geometry, pair_scale, eligible)
                        if report_views else {}))


def review_samples(samples, *, max_scale=None, budget=None, max_operations=None,
                   levels=None, report_views=False):
    """Review every sample independently and return one verdict per sample."""
    if isinstance(samples, (str, bytes, Mapping)) or not isinstance(samples, Iterable):
        raise ValueError('samples must be a sequence')
    return tuple(review_sample(sample, index=index, max_scale=max_scale, budget=budget,
                               max_operations=max_operations, levels=levels,
                               report_views=report_views)
                 for index, sample in enumerate(samples))


review = review_samples
federated = review_samples
review_clouds = review_samples
