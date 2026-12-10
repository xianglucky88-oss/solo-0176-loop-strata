def highest(column):
    """Index of the final nonzero entry, or -1 for an empty column."""
    return column.bit_length() - 1
