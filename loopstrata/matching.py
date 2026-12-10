def perfect_matching(edges):
    assigned = {}
    for source in range(len(edges)):
        queue, parent, visited, route = [source], {}, {source}, {}
        for left in queue:
            for right in edges[left]:
                if right in parent:
                    continue
                parent[right] = left
                if right not in assigned:
                    while True:
                        claimant = parent[right]
                        assigned[right] = claimant
                        if claimant == source:
                            break
                        right = route[claimant]
                    break
                replacement = assigned[right]
                if replacement not in visited:
                    visited.add(replacement)
                    route[replacement] = right
                    queue.append(replacement)
            else:
                continue
            break
        else:
            return False
    return True
