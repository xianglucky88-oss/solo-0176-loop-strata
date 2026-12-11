"""Distribute exact pairwise and triple geometry relations across sites.

Edges are defined only by exact squared Euclidean distance and the sample's
maximum integer scale; relation authorization never changes the complex, it
only decides which geometry site may inspect a relation.  A station able to
inspect every point pair, or every actual edge, would hold the complete
adjacency list, so such an authorization is rejected as invalid.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import combinations

from .coordinates import AuthorizationError, is_int

RELATION_SIZES = (2, 3)


@dataclass(frozen=True)
class GeometryRequest:
    ids: tuple
    pairs: dict
    triples: dict
    sites: tuple
    max_scale: int


def pairs_of(triple):
    return tuple(tuple(sorted(pair)) for pair in combinations(triple, 2))


def _is_relation(value, arity, id_set):
    return (isinstance(value, (tuple, list)) and len(value) == arity
            and len(set(value)) == arity and all(v in id_set for v in value))


def _site_list(value):
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        return (value,)
    return tuple(value)


def _add(relations, relation, sites, order):
    key = tuple(sorted(relation, key=order.__getitem__))
    bucket = relations.setdefault(key, set())
    for site in _site_list(sites):
        try:
            hash(site)
        except TypeError as error:
            raise ValueError('geometry sites must be hashable') from error
        bucket.add(site)


def _entries(source, arity, ids, order):
    """Yield (relation, sites) from either declaration shape."""
    id_set = set(ids)
    if isinstance(source, Mapping):
        if source and all(_is_relation(key, arity, id_set) for key in source):
            for relation, sites in source.items():
                yield tuple(relation), sites
            return
        for site, value in source.items():
            if _is_relation(value, arity, id_set):
                yield tuple(value), site
            elif isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
                for relation in value:
                    if not _is_relation(relation, arity, id_set):
                        raise ValueError('geometry relation names unknown point ids')
                    yield tuple(relation), site
            else:
                raise ValueError('unsupported geometry relation declaration')
        return
    if isinstance(source, Iterable) and not isinstance(source, (str, bytes)):
        for item in source:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise ValueError('geometry entry must pair a relation with its sites')
            relation, sites = item
            if not _is_relation(relation, arity, id_set):
                raise ValueError('geometry relation names unknown point ids')
            yield tuple(relation), sites
        return
    raise ValueError('unsupported geometry relation declaration')


def _ingest(source, arity, ids, order, found):
    for relation, sites in _entries(source, arity, ids, order):
        _add(found, relation, sites, order)


def build_geometry(ids, max_scale, *, pairs=None, triples=None, relations=None):
    ids = tuple(ids)
    if not is_int(max_scale) or max_scale < 0:
        raise ValueError('maximum scale must be a nonnegative integer')
    order = {point: index for index, point in enumerate(ids)}
    found = {}
    if pairs is not None:
        _ingest(pairs, 2, ids, order, found)
    if triples is not None:
        _ingest(triples, 3, ids, order, found)
    if relations is not None:
        if not isinstance(relations, Mapping):
            raise ValueError('combined relations must be a mapping')
        if any(key in ('pairs', 'triples') for key in relations):
            if 'pairs' in relations:
                _ingest(relations['pairs'], 2, ids, order, found)
            if 'triples' in relations:
                _ingest(relations['triples'], 3, ids, order, found)
            leftovers = {k: v for k, v in relations.items() if k not in ('pairs', 'triples')}
            if leftovers:
                raise ValueError('mixed geometry declaration')
        else:
            for relation, sites in relations.items():
                if not isinstance(relation, (tuple, list)) or len(relation) not in RELATION_SIZES:
                    raise ValueError('geometry relation names unknown point ids')
                _ingest({tuple(relation): sites}, len(relation), ids, order, found)
    pair_map = {key: frozenset(value) for key, value in found.items() if len(key) == 2}
    triple_map = {key: frozenset(value) for key, value in found.items() if len(key) == 3}
    sites = sorted({site for value in found.values() for site in value},
                   key=lambda item: (type(item).__name__, repr(item)))
    return GeometryRequest(ids, pair_map, triple_map, tuple(sites), max_scale)


def visible_pairs(geometry):
    """Map each geometry site to the point pairs its relations expose."""
    queryable = {site: set() for site in geometry.sites}
    for pair, sites in geometry.pairs.items():
        for site in sites:
            queryable[site].add(pair)
    for triple, sites in geometry.triples.items():
        for pair in pairs_of(triple):
            for site in sites:
                queryable[site].add(pair)
    return queryable


def forbidden_site(geometry, eligible_pairs=None):
    """Return the site that could query every point pair's eligibility.

    A granted triple exposes the three pairs it contains, so a site's reach is
    the union of its explicit pair grants and the pairs of its triples.  If
    that union covers every point pair, the site could read the whole
    adjacency status table and the sample's authorization is invalid.
    """
    everything = len(geometry.ids) * (len(geometry.ids) - 1) // 2
    if not everything:
        return None
    for site, visible in visible_pairs(geometry).items():
        if len(visible) >= everything:
            return site
    return None


def check_geometry_authorization(geometry, eligible_pairs=None):
    site = forbidden_site(geometry, eligible_pairs)
    if site is not None:
        raise AuthorizationError(
            f'geometry site {site!r} could obtain the complete adjacency list')


def relation_views(geometry, pair_scale, eligible_pairs):
    """Per-site relation report: eligibility and exact squared scale."""
    eligible = set(eligible_pairs)
    views = {}
    for site in geometry.sites:
        pairs, triples = {}, {}
        for pair, sites in geometry.pairs.items():
            if site in sites:
                pairs[pair] = {'eligible': pair in eligible,
                               'scale': pair_scale.get(pair)}
        for triple, sites in geometry.triples.items():
            if site not in sites:
                continue
            involved = pairs_of(triple)
            for pair in involved:
                pairs.setdefault(pair, {'eligible': pair in eligible,
                                        'scale': pair_scale.get(pair)})
            if all(pair in eligible for pair in involved):
                triples[triple] = {'eligible': True,
                                   'scale': max(pair_scale[pair] for pair in involved)}
            else:
                triples[triple] = {'eligible': False, 'scale': None}
        views[site] = {'pairs': pairs, 'triples': triples}
    return views
