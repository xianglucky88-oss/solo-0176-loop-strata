from .bottleneck import bottleneck
from .landmark import landmarks
from .rips import rips
from .persistence import persistence


def landmark_study(points, count, radius, *, metric='euclidean'):
    points = tuple(tuple(p) for p in points)
    chosen, covering = landmarks(points, count, metric=metric)
    full = persistence(rips(points, radius, metric=metric))
    small = persistence(rips(tuple(points[i] for i in chosen), radius, metric=metric))
    return {'landmarks': chosen, 'covering_radius': covering,
            'distances': tuple(bottleneck(full.intervals, small.intervals, d) for d in (0, 1)),
            'full_cells': full.simplex_count, 'landmark_cells': small.simplex_count}
