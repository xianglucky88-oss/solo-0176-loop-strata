"""Chain bookkeeping over global simplex identities, coefficient field GF(2)."""
from collections import Counter


def normalized_vertices(vertices):
    return tuple(sorted(set(vertices)))


def faces(vertices):
    """All codimension-one faces of a simplex, as sorted vertex tuples."""
    vertices = normalized_vertices(vertices)
    return tuple(vertices[:i] + vertices[i + 1:] for i in range(len(vertices)))


def boundary_chain(simplex_vertices):
    """Set of oriented-irrelevant boundary faces; orientation is moot over Z2."""
    return frozenset(faces(simplex_vertices))


def xor_sets(left, right):
    return frozenset(left.symmetric_difference(right))


def chain_boundary(chain, boundary_lookup):
    """Boundary of a chain given as a set of simplex vertex tuples."""
    result = Counter()
    for simplex in chain:
        for face in boundary_lookup(simplex):
            result[face] += 1
    return frozenset(face for face, count in result.items() if count % 2)


def is_closed(chain, boundary_lookup):
    return not chain_boundary(chain, boundary_lookup)


def collapse_vertices(vertices, vertex_map):
    """Image of a vertex tuple under a simplicial map.

    Returns None when the image degenerates to fewer vertices than the
    source dimension supports (an edge onto one vertex, a triangle onto an
    edge or vertex, ...).
    """
    image = normalized_vertices(vertex_map[v] for v in vertices)
    if len(image) != len(vertices):
        return None
    return image
