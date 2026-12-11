"""Collect exact integer coordinates from independent storage sites.

A sample declares, for every point, the coordinate positions it must receive
and the sites allowed to hold each position.  Packets may arrive in any order;
an identical value for one position is counted once, a different value is a
conflict.  An unsealed sample is only pending.  Once sealed, missing or
conflicting positions reject that sample alone.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

MIN_POINTS = 4
MAX_POINTS = 120
MIN_POSITIONS = 2
MAX_POSITIONS = 64
MAX_COORDINATE = 1 << 60
_STATUSES = ('reviewed', 'pending', 'rejected', 'invalid_authorization', 'budget_exceeded')


class AuthorizationError(ValueError):
    """The declared site scopes violate the coordinate privacy contract."""


@dataclass(frozen=True)
class CoordinatePacket:
    site: object
    point: object
    position: int
    value: int


@dataclass(frozen=True)
class CoordinateRequest:
    ids: tuple
    positions: tuple
    scopes: dict
    sites: tuple = ()

    def allowed(self, site, point, position):
        return position in self.scopes.get(point, {}).get(site, frozenset())

    def complete_site(self, site):
        positions = frozenset(self.positions)
        return all(self.scopes.get(point, {}).get(site, frozenset()) == positions
                   for point in self.ids)


@dataclass
class CoordinateResult:
    sealed: bool
    complete: bool
    pending: bool
    rejected: bool
    reason: str | None
    values: dict
    views: dict
    request: CoordinateRequest | None = None

    @property
    def status(self):
        if self.rejected:
            return 'rejected'
        return 'reviewed' if self.complete else 'pending'


def is_int(value):
    return type(value) is int


def _point_id(point, index):
    if isinstance(point, Mapping):
        for key in ('id', 'point', 'point_id', 'name'):
            if key in point:
                return point[key]
        return index
    return point


def _as_positions(value):
    if isinstance(value, bool):
        return 'all' if value else frozenset()
    if is_int(value):
        return frozenset((value,))
    if value is None:
        return 'all'
    if isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
        return frozenset(value)
    raise ValueError('coordinate positions must be integers')


def _declared_positions(point):
    if not isinstance(point, Mapping):
        return None
    for key in ('positions', 'axes', 'dimensions', 'coordinates'):
        value = point.get(key)
        if value is None or isinstance(value, Mapping):
            continue
        if isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
            return tuple(value)
        raise ValueError('point positions must be a sequence')
    return None


def _merge(scopes, point, site, positions, universe):
    chosen = universe if positions == 'all' else positions
    if any(position not in universe for position in chosen):
        raise ValueError('site scope names an undeclared coordinate position')
    scopes.setdefault(point, {}).setdefault(site, set()).update(chosen)


def _apply_point_sites(scopes, point_id, point, universe):
    if not isinstance(point, Mapping):
        return
    raw = None
    for key in ('sites', 'coordinate_sites', 'site_positions', 'holders'):
        if key in point:
            raw = point[key]
            break
    if raw is None:
        return
    if isinstance(raw, Mapping):
        for site, positions in raw.items():
            _merge(scopes, point_id, site, _as_positions(positions), universe)
    elif isinstance(raw, (str, bytes)):
        _merge(scopes, point_id, raw, 'all', universe)
    elif isinstance(raw, Iterable):
        for site in raw:
            _merge(scopes, point_id, site, 'all', universe)
    else:
        raise ValueError('point site declaration is unsupported')


def _apply_sample_sites(scopes, sample_sites, ids, universe):
    """Accept site -> point -> positions or site -> positions declarations."""
    if not isinstance(sample_sites, Mapping):
        raise ValueError('sample coordinate sites must be a mapping')
    id_set = set(ids)
    for key, value in sample_sites.items():
        if key in id_set and isinstance(value, Mapping) and value:
            for site, positions in value.items():
                _merge(scopes, key, site, _as_positions(positions), universe)
        elif isinstance(value, Mapping) and value and all(point in id_set for point in value):
            for point, positions in value.items():
                _merge(scopes, point, key, _as_positions(positions), universe)
        else:
            chosen = _as_positions(value)
            for point in ids:
                _merge(scopes, point, key, chosen, universe)


def build_request(points, dimensions=None, sample_sites=None):
    """Validate point declarations and build their coordinate request."""
    if not isinstance(points, Iterable) or isinstance(points, (str, bytes, Mapping)):
        raise ValueError('points must be a sequence')
    points = tuple(points)
    if not MIN_POINTS <= len(points) <= MAX_POINTS:
        raise ValueError('unsupported sample point count')
    ids = tuple(_point_id(point, index) for index, point in enumerate(points))
    for point_id in ids:
        try:
            hash(point_id)
        except TypeError as error:
            raise ValueError('point ids must be hashable') from error
    if len(set(ids)) != len(ids):
        raise ValueError('point ids must be unique')

    declared = [_declared_positions(point) for point in points]
    present = [row for row in declared if row is not None]
    if present:
        if any(row is None for row in declared):
            raise ValueError('point coordinate positions are not declared')
        if any(row != present[0] for row in present):
            raise ValueError('all points must expect the same coordinate positions')
        if dimensions is not None:
            raise ValueError('declare positions either per point or per sample, not both')
        universe = present[0]
    else:
        if dimensions is None:
            raise ValueError('point coordinate positions are not declared')
        universe = tuple(range(dimensions))

    if not MIN_POSITIONS <= len(universe) <= MAX_POSITIONS:
        raise ValueError('unsupported coordinate dimension')
    if len(set(universe)) != len(universe) or any(not is_int(p) for p in universe):
        raise ValueError('coordinate positions must be distinct integers')
    universe = tuple(universe)

    scopes = {point: {} for point in ids}
    for point_id, point in zip(ids, points):
        _apply_point_sites(scopes, point_id, point, universe)
    if sample_sites is not None:
        _apply_sample_sites(scopes, sample_sites, ids, universe)

    sites = sorted({site for row in scopes.values() for site in row},
                   key=lambda item: (type(item).__name__, repr(item)))
    if len(sites) < 2:
        raise AuthorizationError('sample features must be split across at least two sites')
    for point in ids:
        if not scopes[point]:
            raise ValueError('a point has no authorized coordinate site')

    request = CoordinateRequest(ids, universe, scopes, tuple(sites))
    for site in sites:
        if request.complete_site(site):
            raise AuthorizationError('a coordinate site may not hold complete sample coordinates')
    return request


def request_for(sample):
    """Build a coordinate request from a mapping or attribute-style sample."""
    def field(*names):
        if isinstance(sample, Mapping):
            return next((sample[name] for name in names if name in sample), None)
        return next((getattr(sample, name) for name in names if hasattr(sample, name)), None)

    points = field('points', 'cloud', 'ids')
    if points is None:
        raise ValueError('sample points are not declared')
    if isinstance(points, (str, bytes)) or not isinstance(points, Iterable):
        raise ValueError('sample points must be a sequence')
    return build_request(tuple(points), field('dimensions', 'dimension'),
                         field('sites', 'coordinate_sites', 'site_scopes'))


def _packet_from_mapping(value):
    site = value.get('site', value.get('station', value.get('node', value.get('source'))))
    point = value.get('point', value.get('point_id', value.get('id')))
    position = value.get('position', value.get('axis', value.get('dimension')))
    coordinate = value.get('value', value.get('coordinate'))
    if site is None or point is None or position is None or coordinate is None:
        raise ValueError('coordinate packet is missing a field')
    return CoordinatePacket(site, point, position, coordinate)


def packets(source):
    """Normalize packets from dataclasses, mappings, or 4-tuples."""
    if source is None:
        return ()
    if isinstance(source, CoordinatePacket):
        return (source,)
    if isinstance(source, Mapping):
        result = []
        for site, payload in source.items():
            if not isinstance(payload, Mapping):
                raise ValueError('unsupported coordinate packet shape')
            for point, coordinates in payload.items():
                if (isinstance(point, tuple) and len(point) == 2 and is_int(point[1])
                        and not isinstance(coordinates, (Mapping, list))):
                    result.append(CoordinatePacket(site, point[0], point[1], coordinates))
                elif isinstance(coordinates, Mapping):
                    for position, value in coordinates.items():
                        result.append(CoordinatePacket(site, point, position, value))
                elif isinstance(coordinates, Iterable) and not isinstance(coordinates, (str, bytes)):
                    for position, value in enumerate(coordinates):
                        result.append(CoordinatePacket(site, point, position, value))
                else:
                    raise ValueError('unsupported coordinate packet shape')
        return tuple(result)
    if isinstance(source, Iterable) and not isinstance(source, (str, bytes)):
        result = []
        for item in source:
            if isinstance(item, CoordinatePacket):
                result.append(item)
            elif isinstance(item, Mapping):
                result.append(_packet_from_mapping(item))
            elif isinstance(item, (tuple, list)) and len(item) == 4:
                result.append(CoordinatePacket(*item))
            else:
                raise ValueError('unsupported coordinate packet')
        return tuple(result)
    raise ValueError('unsupported coordinate packet source')


def _key(packet):
    return (type(packet.site).__name__, repr(packet.site), type(packet.point).__name__,
            repr(packet.point), repr(packet.position))


def _scan(packets, request, values):
    """Merge every well-formed packet; never lets one bad packet hide another."""
    problems = []
    for packet in sorted(packets, key=_key):
        if packet.point not in request.scopes:
            problems.append('coordinate packet names an unknown point')
        elif packet.position not in request.positions:
            problems.append('coordinate packet names an undeclared position')
        elif packet.site not in request.scopes[packet.point]:
            problems.append('coordinate packet comes from an unauthorized site')
        elif not request.allowed(packet.site, packet.point, packet.position):
            problems.append('coordinate site is not allowed to hold this position')
        elif not is_int(packet.value) or abs(packet.value) > MAX_COORDINATE:
            problems.append('coordinate value is not a bounded integer')
        else:
            key = (packet.point, packet.position)
            if key in values and values[key] != packet.value:
                problems.append('coordinate sites disagree on a value')
            else:
                values[key] = packet.value
    return problems[0] if problems else None


def _view(request, values, site):
    return {
        point: {position: values[(point, position)] for position in request.positions
                if position in request.scopes[point].get(site, ())}
        for point in request.ids
        if request.scopes[point].get(site)
    }


def collect(request, incoming=(), *, sealed=True):
    """Merge packets and report whether the sample is ready for topology.

    Identical values at one position collapse to a single count.  Until the
    sample is sealed an incomplete merge is only pending.  After sealing a
    missing or conflicting position rejects that sample, and no resolved
    coordinates or site views are exposed.
    """
    if not isinstance(sealed, bool):
        raise ValueError('seal flag must be boolean')
    values = {}
    reason = _scan(packets(incoming), request, values)
    missing = [(point, position) for point in request.ids for position in request.positions
               if (point, position) not in values]
    if not sealed:
        return CoordinateResult(False, False, True, False, reason, {}, {}, request)
    if reason is None and missing:
        point, position = missing[0]
        reason = f'missing coordinate for point {point!r} position {position}'
    if reason is not None:
        return CoordinateResult(sealed, False, False, True, reason, {}, {}, request)
    resolved = {point: {position: values[(point, position)] for position in request.positions}
                for point in request.ids}
    return CoordinateResult(True, True, False, False, None, resolved,
                            {site: _view(request, values, site) for site in request.sites},
                            request)
