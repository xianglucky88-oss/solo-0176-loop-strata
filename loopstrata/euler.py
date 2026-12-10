def euler_at(cells, threshold):
    return sum((-1) ** c.dimension for c in cells if c.time <= threshold)
