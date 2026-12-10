def triangles(size, edges):
    forward = [set() for _ in range(size)]
    for i, j in edges:
        forward[i].add(j)
    for i, j in sorted(edges):
        for k in sorted(forward[i] & forward[j]):
            yield i, j, k
