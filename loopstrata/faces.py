def faces(vertices):
    if len(vertices) > 1:
        yield from (vertices[:i] + vertices[i + 1:] for i in range(len(vertices)))
