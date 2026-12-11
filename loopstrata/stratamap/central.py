"""Central (oracle) map persistence for degree one over GF(2).

Given a fine filtered complex K, a coarse filtered complex L and a simplicial
vertex map g: K -> L on a shared scale axis, this module computes

* kernel bars  : fine H1 classes whose image under g_* is zero, with the
                 (birth, death) interval at which the kernel class exists;
* image bars   : coarse H1 classes inherited from the fine H1 classes.

The construction is the standard mapping cone of g with one total event
order.  At equal scales coarse cells enter before fine cells, so the
half-open interval convention [birth, death) remains well defined when a
fine cycle is killed at the very same scale at which its coarse image lands.
"""
from dataclasses import dataclass

from .chains import normalized_vertices, faces, collapse_vertices
from .gf2 import reduce_matrix, reduce_chain, support, solve_with_boundary


@dataclass(frozen=True)
class Bar:
    birth: float
    death: float | None  # None means alive at the filtration cutoff
    kind: str            # 'kernel' or 'image'

    def alive_at(self, scale):
        return self.birth <= scale and (self.death is None or scale < self.death)


@dataclass(frozen=True)
class MapPersistence:
    kernel_bars: tuple
    image_bars: tuple
    fine_bars: tuple
    coarse_bars: tuple
    # Witness material retained for independent rank recomputation and
    # cycle-query work; it is only used inside a trusted local computation.
    cone: object


def _index_cells(cells):
    """cells: iterable of (vertices, scale); return validated maps."""
    indexed = {}
    for vertices, scale in cells:
        vertices = normalized_vertices(vertices)
        if vertices in indexed and indexed[vertices] != scale:
            raise ValueError(f'conflicting scale for simplex {vertices}')
        indexed[vertices] = scale
    return indexed


class MappingCone:
    """Total-order mapping cone of a simplicial map between 2-complexes.

    Row/column ids are integers into ``order``.  Each entry remembers its
    origin ('fine'/'coarse'), cone degree and filtration scale, which lets
    bar extraction separate kernel and cokernel pieces.
    """

    def __init__(self, fine_cells, coarse_cells, vertex_map):
        self.fine = _index_cells(fine_cells)
        self.coarse = _index_cells(coarse_cells)
        self.vertex_map = dict(vertex_map)
        self._validate_map()
        self.order = self._build_order()
        self.by_id = {entry['id']: entry for entry in self.order}
        self.columns, self.entry_scale = self._build_columns()
        self.reduction = reduce_matrix(self.columns)

    # ------------------------------------------------------------------ setup
    def _validate_map(self):
        for vertex in self.fine:
            if len(vertex) != 1:
                continue
            if vertex[0] not in self.vertex_map:
                raise ValueError(f'fine vertex {vertex} has no map image')
            target = (self.vertex_map[vertex[0]],)
            if target not in self.coarse:
                raise ValueError(f'image vertex {target} is absent from the coarse complex')
        for vertices, scale in self.fine.items():
            image = collapse_vertices(vertices, self.vertex_map)
            if image is None:
                continue
            if image not in self.coarse:
                raise ValueError(f'image simplex {image} of {vertices} is absent')
            if self.coarse[image] > scale:
                raise LateImageError(
                    f'image {image} appears at {self.coarse[image]} after source scale {scale}')

    def _build_order(self):
        events = []
        for vertices, scale in self.coarse.items():
            events.append((scale, 0, len(vertices), vertices, 'coarse'))
        for vertices, scale in self.fine.items():
            events.append((scale, 1, len(vertices), vertices, 'fine'))
        events.sort()
        order = []
        for scale, _, dim_plus_one, vertices, origin in events:
            source_dim = dim_plus_one - 1
            # Cone degree: coarse degree d stays d; fine degree d shifts to d+1.
            cone_degree = source_dim if origin == 'coarse' else source_dim + 1
            order.append({
                'id': len(order),
                'origin': origin,
                'vertices': vertices,
                'scale': scale,
                'source_dim': source_dim,
                'cone_degree': cone_degree,
            })
        return order

    def _entry_id(self, origin, vertices):
        wanted = (origin, vertices)
        for entry in self.order:
            if (entry['origin'], entry['vertices']) == wanted:
                return entry['id']
        raise KeyError(wanted)

    def _build_columns(self):
        columns = [0] * len(self.order)
        scales = [None] * len(self.order)
        for entry in self.order:
            i = entry['id']
            scales[i] = entry['scale']
            column = 0
            if entry['origin'] == 'coarse':
                for face in faces(entry['vertices']):
                    if face:
                        column |= 1 << self._entry_id('coarse', face)
            else:
                # Fine cone generator in degree d+1 carries the fine
                # boundary in degree d+1 and the chain map image in degree d.
                for face in faces(entry['vertices']):
                    if face:
                        column |= 1 << self._entry_id('fine', face)
                image = collapse_vertices(entry['vertices'], self.vertex_map)
                if image is not None:
                    column |= 1 << self._entry_id('coarse', image)
            columns[i] = column
        return tuple(columns), tuple(scales)

    # ------------------------------------------------------------- extraction
    def _bars_from_reduction(self, cone_degree):
        """Bars of cone homology in one cone degree, split by origin.

        Births are zero columns; a birth paired at the same scale produces a
        zero-length interval which is filtered out, matching the repository's
        half-open [birth, death) convention.
        """
        bars = []
        for born_index, combination in self.reduction.births.items():
            entry = self.by_id[born_index]
            if entry['cone_degree'] != cone_degree:
                continue
            death_index = self.reduction.deaths.get(born_index)
            death_scale = None if death_index is None else self.by_id[death_index]['scale']
            if death_scale is not None and death_scale == entry['scale']:
                continue
            bars.append({
                'birth_id': born_index,
                'death_id': death_index,
                'birth': entry['scale'],
                'death': death_scale,
                'origin': entry['origin'],
                'combination': combination,
            })
        return bars

    def kernel_and_coker_bars(self, source_dim):
        """Cone degree source_dim+1 = coker f_d  (+) ker f_{d-1}.

        For source degree one this yields coker f_1 in cone degree 1 and
        ker f_1 in cone degree 2.  We split the combined bars by projecting
        each born representative onto the coarse/cokernel summand and
        checking whether that projection vanishes in cone homology.
        """
        cone_degree = source_dim + 1
        raw = self._bars_from_reduction(cone_degree)
        kernel, coker = [], []
        for bar in raw:
            # The birth combination is a chain of cone generators; project it
            # onto the coarse summand of the relevant cone degree.
            projected = 0
            for row in support(bar['combination']):
                entry = self.by_id[row]
                if entry['origin'] == 'coarse' and entry['cone_degree'] == cone_degree:
                    projected |= 1 << row
            is_zero, _ = reduce_chain(projected, self.reduction.reducers)
            target = kernel if is_zero else coker
            target.append(Bar(bar['birth'], bar['death'],
                              'kernel' if is_zero else 'coker'))
        return tuple(kernel), tuple(coker)

    def plain_bars(self, origin, source_dim):
        """Ordinary persistence bars of one complex in one source dimension."""
        cells = self.fine if origin == 'fine' else self.coarse
        events = sorted((scale, len(vertices), vertices)
                        for vertices, scale in cells.items())
        entries = [{'id': j, 'vertices': vertices, 'scale': scale,
                    'source_dim': len(vertices) - 1}
                   for j, (scale, _, vertices) in enumerate(events)]
        local_index = {entry['vertices']: entry['id'] for entry in entries}
        columns = []
        for entry in entries:
            column = 0
            for face in faces(entry['vertices']):
                if face:
                    column |= 1 << local_index[face]
            columns.append(column)
        reduction = reduce_matrix(tuple(columns))
        bars = []
        for born_local in reduction.births:
            born = entries[born_local]
            if born['source_dim'] != source_dim:
                continue
            death_local = reduction.deaths.get(born_local)
            death_scale = None if death_local is None else entries[death_local]['scale']
            if death_scale is not None and death_scale == born['scale']:
                continue
            bars.append(Bar(born['scale'], death_scale, origin))
        return tuple(bars)

    # --------------------------------------------------------------- solving
    def image_of_fine_chain(self, fine_simplex_set):
        """Chain map g on a fine 1-chain given as edge vertex tuples."""
        image_edges = []
        for edge in fine_simplex_set:
            image = collapse_vertices(edge, self.vertex_map)
            if image is not None:
                image_edges.append(image)
        return frozenset(image_edges)

    def coarse_edge_chain_bitset(self, edge_set):
        chain = 0
        for edge in edge_set:
            chain |= 1 << self._entry_id('coarse', normalized_vertices(edge))
        return chain

    def fine_edge_chain_bitset(self, edge_set):
        chain = 0
        for edge in edge_set:
            chain |= 1 << self._entry_id('fine', normalized_vertices(edge))
        return chain

    def solve_coarse_filling(self, coarse_edge_set):
        """Return coarse 2-simplices x with boundary x = given edge chain.

        Assumes the chain is already known to be null-homologous in the coarse
        complex at its cutoff.
        """
        target = 0
        for edge in coarse_edge_set:
            target |= 1 << self._entry_id('coarse', normalized_vertices(edge))
        # Use only coarse triangle columns as the boundary operator B2.
        triangle_columns = {}
        for entry in self.order:
            if entry['origin'] != 'coarse' or entry['source_dim'] != 2:
                continue
            column = 0
            for face in faces(entry['vertices']):
                column |= 1 << self._entry_id('coarse', face)
            triangle_columns[entry['id']] = column
        ordered_triangles = sorted(triangle_columns)
        local_reducers = {}
        # Reduce triangle columns to obtain solvers in local coordinates.
        reducers = {}
        for local_j, triangle_id in enumerate(ordered_triangles):
            column = triangle_columns[triangle_id]
            combo = 1 << local_j
            low = column.bit_length() - 1 if column else None
            while low is not None and low in reducers:
                prior_column, prior_combo = reducers[low]
                column ^= prior_column
                combo ^= prior_combo
                low = column.bit_length() - 1 if column else None
            if low is not None:
                reducers[low] = (column, combo)
        local_solution = solve_with_boundary(target, reducers)
        return tuple(self.by_id[ordered_triangles[j]]['vertices']
                     for j in support(local_solution))


class LateImageError(ValueError):
    """Raised inside the cone builder; mapped to protocol-level LateImage."""


def _multiset_difference(left, right):
    """Multiset subtraction of (birth, death) endpoint tuples."""
    pool = list(right)
    out = []
    for bar in left:
        key = (bar.birth, bar.death)
        for j, candidate in enumerate(pool):
            if (candidate.birth, candidate.death) == key:
                del pool[j]
                break
        else:
            out.append(bar)
    if pool:
        raise AssertionError('image barcode subtraction left unmatched cokernel bars')
    return tuple(out)


def map_persistence(fine_cells, coarse_cells, vertex_map):
    """Compute kernel/image H1 barcodes for one sample.

    ``fine_cells`` / ``coarse_cells`` are iterables of ``(vertices, scale)``.
    ``vertex_map`` maps every fine vertex id to a coarse vertex id.  Several
    fine vertices may share an image.
    """
    cone = MappingCone(fine_cells, coarse_cells, vertex_map)
    fine_bars = cone.plain_bars('fine', 1)
    coarse_bars = cone.plain_bars('coarse', 1)
    kernel_bars, coker_bars = cone.kernel_and_coker_bars(1)
    # Exact sequence of persistence modules 0 -> im f1 -> H1(L) -> coker -> 0
    # splits over a field: B(im) = B(H1(L)) \ B(coker) as multisets.
    image_bars = _multiset_difference(coarse_bars, coker_bars)
    _sanity_identities(fine_bars, coarse_bars, kernel_bars, image_bars, coker_bars)
    return MapPersistence(tuple(sorted(kernel_bars, key=lambda b: (b.birth, b.death is None, b.death))),
                          tuple(sorted(image_bars, key=lambda b: (b.birth, b.death is None, b.death))),
                          fine_bars, coarse_bars, cone)


def _sanity_identities(fine_bars, coarse_bars, kernel_bars, image_bars, coker_bars):
    def count(bars):
        return len(bars)

    if count(fine_bars) != count(kernel_bars) + count(image_bars):
        raise AssertionError('fine H1 barcode does not split into kernel and image parts')
    if count(coarse_bars) != count(image_bars) + count(coker_bars):
        raise AssertionError('coarse H1 barcode does not split into image and cokernel parts')
