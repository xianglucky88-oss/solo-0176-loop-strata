"""Cross-station fine cycle inspection at a declared scale.

Outcomes are deliberately distinguishable:

* NOT_YET_BORN     the fine cycle is not a closed chain / not present yet;
* ZERO_IMAGE       the simplicial map collapses the cycle to a zero chain
                   (every edge collapses, so the image has no edges);
* FILLED           the image cycle is null-homologous at the scale, and a
                   filling face chain whose boundary equals the image is
                   returned so each holder station can verify it;
* NONZERO_CLASS    the image still represents a nonzero coarse H1 class.
"""
from dataclasses import dataclass
from enum import Enum

from .chains import normalized_vertices, chain_boundary, faces, collapse_vertices


class QueryOutcome(str, Enum):
    NOT_YET_BORN = 'not_yet_born'
    ZERO_IMAGE = 'zero_image'
    FILLED = 'filled'
    NONZERO_CLASS = 'nonzero_class'
    INVALID_CYCLE = 'invalid_cycle'


@dataclass(frozen=True)
class CycleQuery:
    sample: str
    scale: float
    fine_edges: tuple  # tuple of fine edge vertex tuples forming the cycle


@dataclass(frozen=True)
class QueryResult:
    outcome: QueryOutcome
    image_edges: tuple
    filling_faces: tuple | None
    reason: str


def query_cycle(cone, query: CycleQuery):
    fine_edges = tuple(normalized_vertices(edge) for edge in query.fine_edges)
    if len(set(fine_edges)) != len(fine_edges):
        return QueryResult(QueryOutcome.INVALID_CYCLE, (), None,
                           'cycle contains a repeated edge')
    fine_present = {
        entry['vertices']: entry
        for entry in cone.order
        if entry['origin'] == 'fine' and entry['source_dim'] == 1
    }
    missing = [edge for edge in fine_edges if edge not in fine_present]
    if missing:
        return QueryResult(QueryOutcome.NOT_YET_BORN, (), None,
                           f'fine edges not present in complex: {missing}')
    not_born = [edge for edge in fine_edges
                if fine_present[edge]['scale'] > query.scale]
    if not_born:
        return QueryResult(QueryOutcome.NOT_YET_BORN, (), None,
                           f'fine edges appear after query scale: {not_born}')

    # The caller claims a closed fine loop; verify closure from the fine
    # boundary data rather than trusting the claim.
    fine_boundary = lambda simplex: faces(simplex)
    fine_chain = frozenset(fine_edges)
    if chain_boundary(fine_chain, fine_boundary):
        return QueryResult(QueryOutcome.INVALID_CYCLE, (), None,
                           'submitted edges do not form a closed fine cycle')

    # Build the image chain with GF(2) multiplicities: distinct fine edges
    # mapping onto the same coarse edge cancel in pairs.  Degenerate edges
    # (both endpoints onto one coarse vertex) contribute nothing.
    image_counts = {}
    for edge in fine_edges:
        image = collapse_vertices(edge, cone.vertex_map)
        if image is not None:
            image_counts[image] = image_counts.get(image, 0) + 1
    image_edges = tuple(sorted(edge for edge, count in image_counts.items()
                               if count % 2))
    if not image_edges:
        return QueryResult(QueryOutcome.ZERO_IMAGE, (), None,
                           'the fine cycle maps to the zero coarse chain')

    coarse_edges = {
        entry['vertices']: entry
        for entry in cone.order
        if entry['origin'] == 'coarse' and entry['source_dim'] == 1
    }
    late = [edge for edge in image_edges
            if edge not in coarse_edges or coarse_edges[edge]['scale'] > query.scale]
    if late:
        # The image needs coarse simplices that do not exist yet: the class
        # cannot have been filled at this scale.
        return QueryResult(QueryOutcome.NONZERO_CLASS, tuple(image_edges), None,
                           f'image edges absent or later than query scale: {late}')

    # Check whether the image is itself a closed coarse cycle.  If it is not
    # closed it cannot be a homology class at all (this would indicate an
    # illegal correspondence elsewhere).
    coarse_boundary = lambda simplex: faces(simplex)
    if chain_boundary(frozenset(image_edges), coarse_boundary):
        return QueryResult(QueryOutcome.INVALID_CYCLE, tuple(image_edges), None,
                           'image chain is not a closed coarse cycle')

    # Decide null-homology inside the coarse subcomplex at query.scale using
    # only triangles present by then.
    triangles = [
        entry['vertices'] for entry in cone.order
        if entry['origin'] == 'coarse' and entry['source_dim'] == 2
        and entry['scale'] <= query.scale
    ]
    edge_index = {edge: j for j, edge in enumerate(image_edges)}
    triangle_columns = []
    for triangle in triangles:
        column = 0
        for face in faces(triangle):
            if face in edge_index:
                column |= 1 << edge_index[face]
        if column:
            triangle_columns.append((triangle, column))
    target = sum(1 << j for j in range(len(image_edges)))
    reducers = {}
    witness = {}
    for triangle, column in triangle_columns:
        low = highest_bit(column)
        tracked = column
        # Track the triangle combination through elimination so a solution
        # can be reconstructed when the target lands in the image.
        combination = _single_bit(triangle_columns, triangle)
        while low is not None and low in reducers:
            tracked ^= reducers[low][0]
            combination ^= witness[low]
            low = highest_bit(tracked)
        if low is not None:
            reducers[low] = (tracked, triangle)
            witness[low] = combination
    # Solve B2 x = target.
    chain = target
    solution = 0
    low = highest_bit(chain)
    while low is not None and low in reducers:
        chain ^= reducers[low][0]
        solution ^= witness[low]
        low = highest_bit(chain)
    if chain != 0:
        return QueryResult(QueryOutcome.NONZERO_CLASS, tuple(image_edges), None,
                           'no triangle combination fills the image cycle')
    filling = tuple(triangle_columns[j][0] for j in bits(solution))
    # Independent boundary check before returning.
    produced = chain_boundary(frozenset(filling), coarse_boundary)
    if produced != frozenset(image_edges):
        raise AssertionError('filling chain boundary does not equal image cycle')
    return QueryResult(QueryOutcome.FILLED, tuple(image_edges), filling,
                       'image cycle is filled by the returned face chain')


def highest_bit(chain):
    return None if not chain else chain.bit_length() - 1


def bits(chain):
    out = []
    while chain:
        low = chain & -chain
        out.append(low.bit_length() - 1)
        chain ^= low
    return out


def _single_bit(triangle_columns, triangle):
    for j, (candidate, _) in enumerate(triangle_columns):
        if candidate == triangle:
            return 1 << j
    raise KeyError(triangle)
