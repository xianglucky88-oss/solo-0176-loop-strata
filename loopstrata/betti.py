def betti(intervals, level):
    counts = [0, 0, 0]
    for item in intervals:
        if item.alive_at(level):
            counts[item.dimension] += 1
    return tuple(counts)
