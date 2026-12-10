from math import isfinite


def betti_curve(intervals, levels):
    intervals, levels = tuple(intervals), tuple(levels)
    if any(not isfinite(x) for x in levels):
        raise ValueError('Betti queries require finite levels')
    events = []
    for item in intervals:
        events.append((item.birth, item.dimension, 1))
        if item.death is not None:
            events.append((item.death, item.dimension, -1))
    events.sort()
    counts, result, cursor = [0, 0, 0], [None] * len(levels), 0
    for i in sorted(range(len(levels)), key=levels.__getitem__):
        while cursor < len(events) and events[cursor][0] <= levels[i]:
            _, dimension, delta = events[cursor]
            counts[dimension] += delta
            cursor += 1
        result[i] = (levels[i], tuple(counts))
    return tuple(result)
