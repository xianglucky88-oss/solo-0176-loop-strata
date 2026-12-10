from .unionfind import Components


def components_at(cells, threshold):
    cells = tuple(c for c in cells if c.time <= threshold)
    groups = Components(c.vertices[0] for c in cells if c.dimension == 0)
    for cell in cells:
        if cell.dimension == 1:
            groups.join(*cell.vertices)
    members = {}
    for v in sorted(groups.parent):
        members.setdefault(groups.root(v), []).append(v)
    return tuple(sorted(map(tuple, members.values())))
