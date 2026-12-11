"""Independent classes continued from an early scale to a late scale.

The required quantity is the rank of the *transition* map between the two
scale slices, never the difference (or min) of the two slice dimensions.

Two independent calculations are performed and required to agree:

1. bar span  : count kernel/image intervals alive at both scales;
2. slice rank: build the actual cycle spaces Z1, boundary spaces B1 and the
   simplicial map at each slice, then row-reduce over GF(2) to obtain the
   rank of the continued subspace in one shared edge-coordinate system.
"""
from dataclasses import dataclass

from .gf2 import highest
from .chains import faces, collapse_vertices


@dataclass(frozen=True)
class ContinuationCounts:
    early: float
    late: float
    kernel_continued: int
    image_continued: int
    fine_slice_dim_early: int
    fine_slice_dim_late: int
    coarse_slice_dim_early: int
    coarse_slice_dim_late: int


def _bars_spanning(bars, early, late):
    if late < early:
        raise ValueError('late scale precedes early scale')
    return sum(1 for bar in bars if bar.alive_at(early) and bar.alive_at(late))


def continuation_counts(map_persistence_result, early, late):
    result = map_persistence_result
    kernel_via_bars = _bars_spanning(result.kernel_bars, early, late)
    image_via_bars = _bars_spanning(result.image_bars, early, late)
    rank = _rank_based_counts(result.cone, early, late)
    kernel_via_rank, image_via_rank, fine_e, fine_l, coarse_e, coarse_l = rank
    if kernel_via_bars != kernel_via_rank:
        raise AssertionError('kernel bar-span and transition-rank counts disagree')
    if image_via_bars != image_via_rank:
        raise AssertionError('image bar-span and transition-rank counts disagree')
    return ContinuationCounts(early, late, kernel_via_bars, image_via_bars,
                              fine_e, fine_l, coarse_e, coarse_l)


# ----------------------------------------------------------------- slice math
class Slice:
    """One filtered complex restricted to ``scale``, with explicit GF(2)
    cycle/boundary spaces in a stable edge coordinate system."""

    def __init__(self, cone, origin, scale):
        self.origin = origin
        self.scale = scale
        self.vertices = sorted(
            entry['vertices'][0] for entry in cone.order
            if entry['origin'] == origin and entry['source_dim'] == 0
            and entry['scale'] <= scale)
        self.edges = sorted(
            entry['vertices'] for entry in cone.order
            if entry['origin'] == origin and entry['source_dim'] == 1
            and entry['scale'] <= scale)
        self.triangles = sorted(
            entry['vertices'] for entry in cone.order
            if entry['origin'] == origin and entry['source_dim'] == 2
            and entry['scale'] <= scale)
        self.edge_index = {edge: j for j, edge in enumerate(self.edges)}
        self.vertex_index = {vertex: j for j, vertex in enumerate(self.vertices)}
        self.boundary_vectors = self._boundary_vectors()
        self.cycle_vectors = self._cycle_vectors()
        self.betti1 = _rank(self.cycle_vectors, len(self.edges)) - _rank(
            self.boundary_vectors, len(self.edges))

    def _boundary_vectors(self):
        vectors = []
        for triangle in self.triangles:
            vector = 0
            for face in faces(triangle):
                vector |= 1 << self.edge_index[face]
            vectors.append(vector)
        return vectors

    def _cycle_vectors(self):
        # Z1 = nullspace of the vertex-boundary map over the present edges.
        vertex_boundary = []
        for edge in self.edges:
            vector = 0
            for vertex in edge:
                vector |= 1 << self.vertex_index[vertex]
            vertex_boundary.append(vector)
        reducers = {}
        nullspace = []
        for j, column in enumerate(vertex_boundary):
            combination = 1 << j
            low = highest(column)
            while low is not None and low in reducers:
                reduced_column, reduced_combo = reducers[low]
                column ^= reduced_column
                combination ^= reduced_combo
                low = highest(column)
            if low is None:
                nullspace.append(combination)
            else:
                reducers[low] = (column, combination)
        return nullspace


def _rank(vectors, width):
    reducers = {}
    for vector in vectors:
        low = highest(vector)
        while low is not None and low in reducers:
            vector ^= reducers[low]
            low = highest(vector)
        if low is not None:
            reducers[low] = vector
    return len(reducers)


def _mod_boundaries_rank(vectors, boundaries, width):
    """Rank of span(vectors) modulo the boundary subspace."""
    boundary_reducers = {}
    for column in boundaries:
        low = highest(column)
        while low is not None and low in boundary_reducers:
            column ^= boundary_reducers[low]
            low = highest(column)
        if low is not None:
            boundary_reducers[low] = column
    projected = []
    for vector in vectors:
        low = highest(vector)
        while low is not None and low in boundary_reducers:
            vector ^= boundary_reducers[low]
            low = highest(vector)
        if vector:
            projected.append(vector)
    return _rank(projected, width)


def _map_edge_vector(cone, source_slice, target_slice, vector):
    """Apply the simplicial map to an edge-chain vector (degenerate edges drop)."""
    output = 0
    for j in _bits(vector):
        edge = source_slice.edges[j]
        image = collapse_vertices(edge, cone.vertex_map)
        if image is not None and image in target_slice.edge_index:
            output ^= 1 << target_slice.edge_index[image]
    return output


def _bits(vector):
    out = []
    while vector:
        low = vector & -vector
        out.append(low.bit_length() - 1)
        vector ^= low
    return out


def _rank_based_counts(cone, early, late):
    fine_e = Slice(cone, 'fine', early)
    fine_l = Slice(cone, 'fine', late)
    coarse_e = Slice(cone, 'coarse', early)
    coarse_l = Slice(cone, 'coarse', late)

    # ---- kernel continuation -------------------------------------------------
    # The kernel part of the barcode tracks fine cycle classes whose chain
    # image under g collapses to the zero chain (or becomes a fine-internal
    # class with no independent coarse image).  At the slice level we select
    # fine cycles whose edge-chain image is literally zero; these are the
    # chain-level kernel generators whose continuation matches the kernel
    # barcode under the mapping-cone split.
    kernel_early = []
    for cycle in fine_e.cycle_vectors:
        image = _map_edge_vector(cone, fine_e, coarse_e, cycle)
        if image == 0:
            kernel_early.append(cycle)
    # If no chain-level kernel generator exists but the kernel barcode is
    # non-empty, the kernel class is represented by a *difference* of fine
    # cycles with identical coarse images.  Build those differences directly.
    if not kernel_early:
        kernel_early = _kernel_differences(cone, fine_e, coarse_e)
    # Continue the representatives into the late fine slice and quotient by
    # the late fine boundaries; the surviving rank is the kernel continuation.
    kernel_moved = [_reexpress(cycle, fine_e, fine_l) for cycle in kernel_early]
    kernel_rank = _mod_boundaries_rank(
        kernel_moved, fine_l.boundary_vectors, len(fine_l.edges))

    # ---- image continuation --------------------------------------------------
    # The image subspace at the early slice, expressed in coarse coordinates.
    image_early = [_map_edge_vector(cone, fine_e, coarse_e, cycle)
                   for cycle in fine_e.cycle_vectors]
    image_early = [vector for vector in image_early if vector]
    # Continue through the coarse inclusion into the late slice.
    image_moved = [_reexpress(vector, coarse_e, coarse_l) for vector in image_early]
    image_rank = _mod_boundaries_rank(
        image_moved, coarse_l.boundary_vectors, len(coarse_l.edges))

    return (kernel_rank, image_rank,
            fine_e.betti1, fine_l.betti1, coarse_e.betti1, coarse_l.betti1)


def _reexpress(vector, source_slice, target_slice):
    """Re-express an edge-chain vector in a larger slice's edge coordinates."""
    output = 0
    for j in _bits(vector):
        edge = source_slice.edges[j]
        if edge not in target_slice.edge_index:
            raise AssertionError('edge present early cannot disappear later')
        output ^= 1 << target_slice.edge_index[edge]
    return output


def _kernel_differences(cone, fine_slice, coarse_slice):
    """Fine cycle pairs with identical coarse images; their XOR maps to zero.

    This recovers kernel classes that are invisible as single zero-image
    cycles, including the common downsampling case where two fine loops both
    represent the same surviving coarse loop.
    """
    images = {}
    differences = []
    for cycle in fine_slice.cycle_vectors:
        image = _map_edge_vector(cone, fine_slice, coarse_slice, cycle)
        if image in images:
            differences.append(cycle ^ images[image])
        else:
            images[image] = cycle
    return differences
