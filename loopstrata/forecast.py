"""Per-sample loss curves along a score direction, computed where the sample lives."""
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

from .eps import Eps
from .faces import faces
from .star_loss import complex_cells, finite_loss, loss_and_slope


@dataclass(frozen=True)
class Segment:
    """One linear piece: ``loss(t) = intercept + slope·t`` on ``[start, end]``."""
    start: Fraction
    end: Fraction
    intercept: Fraction
    slope: Fraction


@dataclass(frozen=True)
class SampleProfile:
    """Piecewise-linear loss curve of one sample over ``[0, limit]``."""
    sample_id: object
    dimension: int
    limit: Fraction
    loss: Fraction
    slope: Fraction
    max_step: Fraction
    segments: tuple


def _rational(value, name):
    if (type(value) is bool or not isinstance(value, (int, float))
            or not isfinite(value) or abs(value) > 1000):
        raise ValueError(f'{name} must be finite numbers with absolute value at most 1000')
    return Fraction(value)


def _checked_limit(limit):
    if (type(limit) is bool or not isinstance(limit, (int, float, Fraction))
            or not isfinite(limit) or not 0 < limit <= 1000):
        raise ValueError('limit must be a finite number in (0, 1000]')
    return Fraction(limit)


def _checked_sample(maximal_cells, scores, direction):
    scores, direction = tuple(scores), tuple(direction)
    if len(scores) != len(direction) or not 1 <= len(scores) <= 50_000:
        raise ValueError('vertex budget exceeded')
    base = tuple(_rational(value, 'vertex score') for value in scores)
    dirn = tuple(_rational(value, 'direction entry') for value in direction)
    maximal = []
    for vertices in maximal_cells:
        vertices = tuple(vertices)
        cell = tuple(sorted(set(vertices)))
        if (not cell or len(cell) != len(vertices) or len(cell) > 3
                or any(type(i) is not int or not 0 <= i < len(base) for i in cell)):
            raise ValueError('invalid cell vertices')
        maximal.append(cell)
    return tuple(maximal), base, dirn


def sample_profile(sample_id, maximal_cells, scores, direction, dim, limit, *,
                   perturb=None, max_events=100_000, max_operations=2_000_000):
    """Loss forecast of one sample along ``scores + t·direction`` for t in ``[0, limit]``.

    The complex is fixed; only vertex scores move. The loss is continuous and
    piecewise linear with breakpoints among the vertex-score crossings, and
    the profile enumerates every piece exactly. The result depends only on the
    sample itself, so it can be produced on whatever worker holds the sample.

    With ``perturb=(vertex, sign)`` the profile belongs to
    ``scores + sign·ε·e_vertex`` instead and every number comes back as an
    :class:`Eps`; this is the worker-side half of the batch gradient.
    """
    maximal, base, dirn = _checked_sample(maximal_cells, scores, direction)
    if type(dim) is not int or dim < 0:
        raise ValueError('invalid dimension')
    cap = _checked_limit(limit)
    if perturb is None:
        values, zero = base, Fraction(0)
    else:
        vertex, sign = perturb
        if type(vertex) is not int or not 0 <= vertex < len(base) or sign not in (-1, 1):
            raise ValueError('invalid perturbation')
        values = tuple(Eps(b, sign if i == vertex else 0) for i, b in enumerate(base))
        cap, zero = Eps(cap), Eps(0)
    cells = complex_cells(maximal, len(base))
    events = set()
    for i in range(len(base)):
        for j in range(i + 1, len(base)):
            if dirn[i] != dirn[j]:
                cross = (values[j] - values[i]) / (dirn[i] - dirn[j])
                if zero < cross <= cap:
                    events.add(cross)
    if len(events) > max_events:
        raise ValueError('event budget exceeded')
    bounds = sorted(events | {zero, cap})
    segments = []
    for start, end in zip(bounds, bounds[1:]):
        mid = (start + end) / 2
        here = tuple(values[v] + mid * dirn[v] for v in range(len(base)))
        loss, slope = loss_and_slope(cells, here, dirn, dim, max_operations=max_operations)
        segments.append(Segment(start, end, loss - slope * mid, slope))
    for left, right in zip(segments, segments[1:]):
        if left.intercept + left.slope * left.end != right.intercept + right.slope * right.start:
            raise AssertionError('loss curve is not continuous')
    if segments[0].intercept != finite_loss(cells, values, dim, max_operations=max_operations):
        raise AssertionError('loss at zero mismatch')
    slope0 = segments[0].slope
    max_step = cap
    for segment in segments[1:]:
        if segment.slope != slope0:
            max_step = segment.start
            break
    return SampleProfile(sample_id, dim, Fraction(limit), segments[0].intercept,
                         slope0, max_step, tuple(segments))


def pack_profile(profile):
    """JSON-friendly packet of a sample profile, rationals as ``num/den`` text."""
    return {'sample_id': profile.sample_id, 'dimension': profile.dimension,
            'limit': str(profile.limit), 'loss': str(profile.loss),
            'slope': str(profile.slope), 'max_step': str(profile.max_step),
            'segments': [[str(part) for part in (seg.start, seg.end, seg.intercept, seg.slope)]
                         for seg in profile.segments]}


def unpack_profile(payload):
    """Inverse of :func:`pack_profile`; rejects malformed packets."""
    try:
        return SampleProfile(payload['sample_id'], int(payload['dimension']),
                             Fraction(payload['limit']), Fraction(payload['loss']),
                             Fraction(payload['slope']), Fraction(payload['max_step']),
                             tuple(Segment(*(Fraction(part) for part in segment))
                                   for segment in payload['segments']))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('malformed profile packet') from exc
