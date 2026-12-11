"""Order- and duplication-immune merging of per-sample forecasts."""
from dataclasses import dataclass

from .eps import Eps
from .forecast import SampleProfile, Segment, unpack_profile


@dataclass(frozen=True)
class BatchForecast:
    """Loss, one-sided rate and greatest predictable step of the batch loss."""
    loss: object
    slope: object
    max_step: object
    selected: tuple


def _lift_segment(segment):
    # Slopes are always plain rationals (sums of direction entries); only the
    # breakpoints and intercepts pick up an infinitesimal under perturbation.
    return Segment(Eps(segment.start), Eps(segment.end),
                   Eps(segment.intercept), segment.slope)


def _merge(ids, segments, k, cap):
    """Scan the equal-weight mean of the k largest sample losses on [0, cap].

    Works over plain rationals and over :class:`Eps` alike. The outcome depends
    only on the given profiles, never on their order: ties inside the top-k
    boundary are broken by sample id, which cannot change the mean itself.
    Returns ``(loss, slope, max_step, selected)``.
    """
    count = len(ids)
    pointers = [0] * count
    t = cap - cap
    head = None
    while True:
        alpha, beta, level = [], [], []
        for i in range(count):
            segment = segments[i][pointers[i]]
            alpha.append(segment.intercept)
            beta.append(segment.slope)
            level.append(segment.intercept + segment.slope * t)
        order = sorted(range(count), key=lambda i: (-level[i], -beta[i], repr(ids[i])))
        top = order[:k]
        slope = sum(beta[i] for i in top) / k
        if head is None:
            head = (sum(level[i] for i in top) / k, slope,
                    tuple(sorted((ids[i] for i in top), key=repr)))
        elif slope != head[1]:
            return head[0], head[1], t, head[2]
        nxt = cap
        for i in range(count):
            end = segments[i][pointers[i]].end
            if end < nxt:
                nxt = end
        inside = set(top)
        for i in top:
            for j in range(count):
                if j in inside or beta[i] == beta[j]:
                    continue
                cross = (alpha[j] - alpha[i]) / (beta[i] - beta[j])
                if t < cross < nxt:
                    nxt = cross
        if nxt == cap:
            return head[0], head[1], cap, head[2]
        t = nxt
        for i in range(count):
            while segments[i][pointers[i]].end <= t:
                pointers[i] += 1


def batch_forecast(packets, k):
    """Merge worker packets into the batch forecast.

    Packets may arrive in any order, may repeat and may be interleaved with
    ``None`` padding; none of that changes the selection or the forecast.
    Packets disagreeing about one sample id are rejected, and every packet
    must share one dimension and one limit.
    """
    profiles = {}
    for packet in packets:
        if packet is None:
            continue
        if isinstance(packet, dict):
            packet = unpack_profile(packet)
        if not isinstance(packet, SampleProfile):
            raise ValueError('invalid packet')
        earlier = profiles.setdefault(packet.sample_id, packet)
        if earlier is not packet and earlier != packet:
            raise ValueError('conflicting packets for one sample')
    if type(k) is not int or not 1 <= k <= len(profiles):
        raise ValueError('invalid batch size')
    dims = {profile.dimension for profile in profiles.values()}
    caps = {profile.limit for profile in profiles.values()}
    if len(dims) != 1 or len(caps) != 1:
        raise ValueError('inconsistent packet horizons')
    ids = tuple(profiles)
    segments = tuple(profiles[sample_id].segments for sample_id in ids)
    loss, slope, max_step, selected = _merge(ids, segments, k, caps.pop())
    return BatchForecast(loss, slope, max_step, selected)
