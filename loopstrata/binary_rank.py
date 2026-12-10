def binary_rank(columns):
    """Rank by independent forward elimination using the first set bit."""
    rows = {}
    for column in columns:
        while column:
            pivot = column & -column
            if pivot not in rows:
                rows[pivot] = column
                break
            column ^= rows[pivot]
    return len(rows)
