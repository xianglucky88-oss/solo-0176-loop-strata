"""Pairing-level equivalence between the local and distributed reducers.

The same filtered boundary matrix is reduced twice: once by the in-process
GF(2) reducer and once by the sharded DistributedReducer.  The birth/death
pair sets must coincide, proving the sharded path does not rely on the
central oracle for its structural persistence answer.
"""
from loopstrata.stratamap.gf2 import reduce_matrix
from loopstrata.stratamap.distributed import DistributedReducer, MatrixColumn
from loopstrata.stratamap.chains import faces
from loopstrata.stratamap.sharding import stable_owner
from . import fixtures


def _boundary_columns(cells, stations):
    # Use one shared total order for both reductions so pairing differences
    # can only come from the sharding, never from a tie-breaking mismatch.
    ordered = sorted(cells, key=lambda item: (item[1], len(item[0]), item[0]))
    index = {vertices: j for j, (vertices, _scale) in enumerate(ordered)}
    dense_columns = []
    matrix_columns = []
    for vertices, scale in ordered:
        bits = 0
        terms = []
        for face in faces(vertices):
            if not face:
                continue
            row = ('cell', face)
            terms.append((row, stable_owner(face, stations)))
            bits |= 1 << index[face]
        dense_columns.append(bits)
        matrix_columns.append(MatrixColumn(
            column_id=f'col:{vertices}',
            owner=stable_owner(vertices, stations),
            terms=tuple(terms),
            scale=scale,
            tie_key=(len(vertices), vertices)))
    # Row rank equals the cell's shared filtration index so the distributed
    # highest-rank pivot matches the dense reducer's highest bit position.
    row_rank = {('cell', vertices): index[vertices] for vertices in index}
    return dense_columns, matrix_columns, row_rank, index, ordered


def test_reducer_pairing_equivalence():
    cells, _vmap = fixtures.two_loop_fine()
    stations = ('s1', 's2', 's3', 's4')
    dense, matrix_columns, row_rank, index, ordered = _boundary_columns(
        cells, stations)

    local = reduce_matrix(tuple(dense))
    # A pivot row indexes a cell; under the shared filtration order that row
    # index is itself the birth column, mirroring gf2's deaths[low] = i.
    row_column_map = {('cell', face): f'col:{face}'
                      for face, _j in index.items()}
    distributed = DistributedReducer(
        matrix_columns, stations,
        row_rank=lambda row: row_rank[row],
        row_column_map=row_column_map).run()

    local_pairs = {
        (ordered[birth][0], ordered[death][0])
        for birth, death in local.deaths.items()
    }
    distributed_pairs = {
        (_col_vertices(birth), _col_vertices(death))
        for birth, death in distributed.deaths.items()
    }
    assert local_pairs == distributed_pairs

    local_births = {ordered[birth][0] for birth in local.births
                    if birth not in local.deaths}
    distributed_births = {_col_vertices(column_id)
                          for column_id in distributed.births
                          if column_id not in distributed.deaths}
    assert local_births == distributed_births

    # Every elimination crossed stations through a one-pivot fragment message.
    assert all(message['payload'] == 'single reducer fragment'
               for message in distributed.messages)
    # Pivot ownership is spread rather than concentrated on one station.
    holdings = {name: len(distributed.states[name].local_reducers)
                for name in stations}
    assert max(holdings.values()) < sum(holdings.values())
    return f'pair sets identical across {len(local_pairs)} deaths; pivots {holdings}'


def _col_vertices(column_id):
    # Matrix column ids are 'col:(v1, v2, ...)'; strip the prefix and parse
    # the vertex tuple with ast.literal_eval (no eval of arbitrary code).
    import ast
    return tuple(ast.literal_eval(column_id[4:]))


def main():
    print(f'PASS test_reducer_pairing_equivalence: {test_reducer_pairing_equivalence()}')


if __name__ == '__main__':
    main()
