def point_cost(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def diagonal_cost(a):
    return (a[1] - a[0]) / 2
