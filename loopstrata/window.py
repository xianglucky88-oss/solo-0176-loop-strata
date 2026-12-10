def restrict_cells(cells, threshold):
    return tuple(c for c in cells if c.time <= threshold)


def long_intervals(intervals, minimum, dimension=None):
    if minimum < 0:
        raise ValueError('minimum persistence must be nonnegative')
    return tuple(i for i in intervals if i.lifetime >= minimum
                 and (dimension is None or dimension == i.dimension))
