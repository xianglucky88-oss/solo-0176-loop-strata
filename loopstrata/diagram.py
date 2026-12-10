def by_dimension(intervals, dimension):
    finite, essential = [], []
    for row in intervals:
        if dimension == row.dimension:
            if row.death is None:
                essential.append(row.birth)
            elif row.death > row.birth:
                finite.append((row.birth, row.death))
    return tuple(sorted(finite)), tuple(sorted(essential))
