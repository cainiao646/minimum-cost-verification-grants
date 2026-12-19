"""Residual matching and endpoint analysis for Algorithm 1."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import inf

Edge = tuple[int, int]
Cost = int | float
Network = list[dict[int, int]]

_SOURCE = 0
_SINK = 1


@dataclass
class ResidualAnalysis:
    """Verdict costs, boundary cost, and indispensable pairs or endpoints."""

    d0: Cost
    d1: Cost
    z_k: int | None
    left: set[int]
    right: set[int]
    required: set[Edge] | None


def _network(
    left: dict[int, int],
    right: dict[int, int],
    weights: dict[Edge, int],
    matching: set[Edge],
) -> Network:
    residual: Network = [{} for _ in range(2 + len(left) + len(right))]
    matched_left = {u for u, _ in matching}
    matched_right = {v for _, v in matching}
    for u, i in left.items():
        if u in matched_left:
            residual[i][_SOURCE] = 0
        else:
            residual[_SOURCE][i] = 0
    for v, j in right.items():
        if v in matched_right:
            residual[_SINK][j] = 0
        else:
            residual[j][_SINK] = 0
    for (u, v), cost in weights.items():
        i, j = left[u], right[v]
        if (u, v) in matching:
            residual[j][i] = -cost
        else:
            residual[i][j] = cost
    return residual


def _breadth_first_path(residual: Network) -> list[int]:
    parent = [-1] * len(residual)
    parent[_SOURCE] = _SOURCE
    queue = deque([_SOURCE])
    while queue and parent[_SINK] == -1:
        u = queue.popleft()
        for v in residual[u]:
            if parent[v] == -1:
                parent[v] = u
                queue.append(v)
    return parent


def _bellman_ford(
    residual: Network, start: int | None
) -> tuple[list[Cost], list[int]]:
    # An implicit zero-cost super-source gives feasible dual potentials.
    distance: list[Cost] = [0 if start is None else inf] * len(residual)
    if start is not None:
        distance[start] = 0
    parent = [-1] * len(residual)
    for _ in range(len(residual) - 1):
        changed = False
        for u, outgoing in enumerate(residual):
            for v, cost in outgoing.items():
                candidate = distance[u] + cost
                if candidate < distance[v]:
                    distance[v] = candidate
                    parent[v] = u
                    changed = True
        if not changed:
            break
    return distance, parent


def _augment(residual: Network, parent: list[int]) -> int:
    v = _SINK
    cost = 0
    while v != _SOURCE:
        u = parent[v]
        arc_cost = residual[u].pop(v)
        residual[v][u] = -arc_cost
        cost += arc_cost
        v = u
    return cost


def _matching(
    residual: Network, edges: dict[Edge, int], left: dict[int, int], right: dict[int, int]
) -> set[Edge]:
    return {(u, v) for u, v in edges if left[u] in residual[right[v]]}


def _components(graph: Network) -> list[int]:
    """Find strongly connected components by iterative Kosaraju passes."""
    order: list[int] = []
    seen: set[int] = set()
    for root in range(len(graph)):
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(graph[root]))]
        while stack:
            u, neighbors = stack[-1]
            v = next(neighbors, None)
            if v is None:
                order.append(u)
                stack.pop()
            elif v not in seen:
                seen.add(v)
                stack.append((v, iter(graph[v])))

    reverse = _reverse(graph)
    component = [-1] * len(graph)
    for root in reversed(order):
        if component[root] != -1:
            continue
        pending = [root]
        component[root] = root
        while pending:
            for v in reverse[pending.pop()]:
                if component[v] == -1:
                    component[v] = root
                    pending.append(v)
    return component


def _reverse(graph: Network) -> Network:
    reverse: Network = [{} for _ in graph]
    for u, outgoing in enumerate(graph):
        for v, cost in outgoing.items():
            reverse[v][u] = cost
    return reverse


def _within_one(graph: Network, start: int) -> dict[int, int]:
    """Visit vertices at distance at most one using two cost buckets."""
    buckets = [deque([start]), deque()]
    reached: dict[int, int] = {}
    for distance, bucket in enumerate(buckets):
        while bucket:
            u = bucket.popleft()
            if u in reached:
                continue
            reached[u] = distance
            for v, cost in graph[u].items():
                if distance + cost <= 1 and v not in reached:
                    buckets[distance + cost].append(v)
    return reached


def _floyd_warshall(residual: Network) -> list[list[Cost]]:
    size = len(residual)
    distance: list[list[Cost]] = [[inf] * size for _ in residual]
    for u, outgoing in enumerate(residual):
        distance[u][u] = 0
        for v, cost in outgoing.items():
            distance[u][v] = cost
    for middle_index, middle in enumerate(distance):
        for row in distance:
            to_middle = row[middle_index]
            if to_middle == inf:
                continue
            for v, from_middle in enumerate(middle):
                row[v] = min(row[v], to_middle + from_middle)
    return distance


def _endpoints(pairs: set[Edge]) -> tuple[set[int], set[int]]:
    return {u for u, _ in pairs}, {v for _, v in pairs}


def _direct_endpoints(
    residual: Network,
    matching: set[Edge],
    left: dict[int, int],
    right: dict[int, int],
    weights: dict[Edge, int],
    slack: int,
) -> tuple[set[int], set[int]]:
    if slack >= 2:
        return set(left), set(right)

    potential, _ = _bellman_ford(residual, None)
    reduced = [
        {v: int(cost + potential[u] - potential[v]) for v, cost in outgoing.items()}
        for u, outgoing in enumerate(residual)
    ]
    if slack == 0:
        zero = [{v: 0 for v, cost in outgoing.items() if cost == 0} for outgoing in reduced]
        component = _components(zero)
        return _endpoints({
            (u, v)
            for (u, v), weight in weights.items()
            if weight >= 0
            and (
                (u, v) in matching
                or (right[v] in zero[left[u]] and component[left[u]] == component[right[v]])
            )
        })

    matched_left, matched_right = _endpoints(matching)
    to_source = _within_one(_reverse(reduced), _SOURCE)
    from_sink = _within_one(reduced, _SINK)
    return (
        matched_left | {u for u, i in left.items() if i in reduced[_SOURCE]
                        and reduced[_SOURCE][i] + to_source.get(i, 2) <= 1},
        matched_right | {v for v, j in right.items() if _SINK in reduced[j]
                         and reduced[j][_SINK] + from_sink.get(j, 2) <= 1},
    )


def analyze(
    edges: set[Edge],
    weights: dict[Edge, int],
    r: int,
    base_cost: int,
    d: int,
    *,
    need_pairs: bool = False,
) -> ResidualAnalysis:
    """Analyze a hard-pruned graph with residual threshold r and allowance d.

    The two verdict costs include the constant base_cost. For ambiguous
    verdicts, z_k is the minimum cost at residual cardinality r. With
    need_pairs, required contains every indispensable identity pair.
    """
    active_left, active_right = _endpoints(edges)
    left = {u: i for i, u in enumerate(sorted(active_left), start=2)}
    right = {v: j for j, v in enumerate(sorted(active_right), start=2 + len(left))}
    weights = {edge: weights[edge] for edge in sorted(edges)}
    negative = {edge: -1 for edge, cost in weights.items() if cost == -1}
    empty: set[Edge] = set()
    negative_residual = _network(left, right, negative, empty)
    p = 0
    while (parent := _breadth_first_path(negative_residual))[_SINK] != -1:
        _augment(negative_residual, parent)
        p += 1

    d0 = inf if r <= 0 else base_cost - min(p, r - 1)
    d1: Cost = base_cost - p
    if r > p:
        # The optimum cost is nondecreasing after p. Reuse the flow at r
        # for the boundary analysis when both verdicts fit the allowance.
        matching = _matching(negative_residual, negative, left, right)
        residual = _network(left, right, weights, matching)
        for _ in range(p, r):
            distance, parent = _bellman_ford(residual, _SOURCE)
            if distance[_SINK] == inf:
                d1 = inf
                break
            d1 += _augment(residual, parent)

    if d0 > d or d1 > d:
        return ResidualAnalysis(d0, d1, None, set(), set(), set() if need_pairs else None)

    if r <= p:
        negative_matching = _matching(negative_residual, negative, left, right)
        matching = set(sorted(negative_matching)[:r])
        residual = _network(left, right, weights, matching)
        z_k = base_cost - r
    else:
        matching = _matching(residual, weights, left, right)
        z_k = int(d1)

    if need_pairs:
        distance = _floyd_warshall(residual)
        required: set[Edge] = set()
        for (u, v), weight in weights.items():
            forced_cost = z_k
            if (u, v) not in matching:
                forced_cost += weight + distance[right[v]][left[u]]
            if forced_cost + max(0, -weight) <= d:
                required.add((u, v))
        required_left, required_right = _endpoints(required)
        return ResidualAnalysis(d0, d1, z_k, required_left, required_right, required)

    required_left, required_right = _direct_endpoints(
        residual, matching, left, right, weights, d - z_k
    )
    return ResidualAnalysis(d0, d1, z_k, required_left, required_right, None)
