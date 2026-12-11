"""Federated multi-cloud review: exact Rips counts, barcodes and Betti numbers.

Run ``python3 -m examples.workflows federated`` for the end-to-end demo.
"""

from loopstrata.coordinates import CoordinatePacket

# Four square corners, two integer coordinates each.
XY = {0: (0, 0), 1: (2, 0), 2: (2, 2), 3: (0, 2)}

POINTS = tuple({'id': i, 'positions': (0, 1), 'sites': {'west': (0,), 'north': (1,)}}
               for i in XY)

# Storage sites hand out one coordinate position per point; neither site ever
# sees a whole coordinate row, so no single site can rebuild the cloud.
PACKETS = (tuple(CoordinatePacket('west', i, 0, x) for i, (x, _) in XY.items())
           + tuple(CoordinatePacket('north', i, 1, y) for i, (_, y) in XY.items()))

SQUARE_SAMPLE = {
    'id': 'square',
    'points': POINTS,
    'packets': PACKETS,
    'max_scale': 8,
    'pairs': {'west': [(0, 1), (1, 2)], 'north': [(2, 3), (3, 0)]},
    'triples': {'closure': [(0, 1, 2), (0, 2, 3)]},
    'levels': [0, 4, 8],
}
