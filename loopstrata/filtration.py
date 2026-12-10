from math import isfinite
from .faces import faces


def filtration(simplices):
    ordered = tuple(sorted(simplices, key=lambda s: (s.time, s.dimension, s.vertices)))
    if len(ordered) > 50_000:
        raise ValueError('simplex budget exceeded')
    seen = set()
    for cell in ordered:
        if (not 1 <= len(cell.vertices) <= 3 or not isfinite(cell.time)
                or tuple(sorted(set(cell.vertices))) != cell.vertices or cell.vertices in seen):
            raise ValueError('invalid or repeated simplex')
        if any(face not in seen for face in faces(cell.vertices)):
            raise ValueError('simplex appears before a face or a face is absent')
        seen.add(cell.vertices)
    return ordered
