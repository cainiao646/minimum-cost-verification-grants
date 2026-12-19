"""One-grant reference planner. All record indices are zero-based.

The input contains only information available before requesting a grant.
Logical pairs are addressed by class labels, physical cells by record indices.
"""

from dataclasses import dataclass
from itertools import product
from math import inf, prod

from .residual import analyze

Pair = tuple[int, int]


@dataclass(frozen=True)
class Plan:
    status: str
    cost: int | None = None
    rows: tuple[int, ...] = ()
    columns: tuple[int, ...] = ()
    margin: int | None = None
    missing: Pair | None = None


def _groups(labels, active):
    groups = {v: [] for v in sorted(active)}
    for i, v in enumerate(labels):
        if v in groups:
            groups[v].append(i)
    return groups


def _representatives(left, right, credits):
    """Fix the smaller search side, then maximize credits independently opposite it."""
    if prod(map(len, left.values())) > prod(map(len, right.values())):
        cost, cols, rows = _representatives(right, left, {(j, i) for i, j in credits})
        return cost, rows, cols

    def choose(rows):
        def price(j):
            return sum((i, j) not in credits for i in rows)
        cols = tuple(min(group, key=price) for group in right.values())
        return sum(map(price, cols)), tuple(sorted(rows)), tuple(sorted(cols))

    return min(choose(rows) for rows in product(*left.values()))


def _partial(left, right, required, credits, blocked):
    """Exact finite solver for the grant IP when unavailable cells exist.

    For fixed rows, columns in each class must cover its required neighboring
    classes. The per-column price includes every crossing, even blocked cells.
    A subset dynamic program solves each independent weighted cover.
    """
    if sum(map(len, left.values())) > sum(map(len, right.values())):
        cost, cols, rows = _partial(right, left, {(v, u) for u, v in required},
                                   {(j, i) for i, j in credits}, {(j, i) for i, j in blocked})
        return cost, rows, cols

    bit = {u: 1 << k for k, u in enumerate(left)}
    goal = {v: sum(bit[u] for u, w in required if w == v) for v in right}
    row_bit = {i: bit[u] for u, group in left.items() for i in group}
    choices = [[tuple(i for t, i in enumerate(group) if mask >> t & 1)
                for mask in range(1, 1 << len(group))] for group in left.values()]
    best = (inf, (), ())
    for subsets in product(*choices):
        rows = tuple(sorted(i for part in subsets for i in part))
        total, columns = 0, []
        for v, group in right.items():
            dp = {0: (0, ())}
            for j in group:
                cover = 0
                for i in rows:
                    if (i, j) not in blocked:
                        cover |= row_bit[i] & goal[v]
                if not cover:
                    continue
                price = sum((i, j) not in credits for i in rows)
                for mask, (cost, chosen) in list(dp.items()):
                    key = mask | cover
                    dp[key] = min(dp.get(key, (inf, ())), (cost + price, chosen + (j,)))
            if goal[v] not in dp:
                break
            cost, chosen = dp[goal[v]]
            total += cost
            columns.extend(chosen)
        else:
            best = min(best, (total, rows, tuple(sorted(columns))))
    if best[0] == inf:
        raise RuntimeError("No solution despite an available copy of every required pair")
    return best


def plan(left, right, *, k: int, d: int = 0, trusted=(), preliminary=(),
         candidates=None, blocked=(), budget: int | None = None,
         class_credit: bool = False, credit_cells=None,
         credit_mode: str | None = None) -> Plan:
    """Return a minimum-cost single grant or a terminal status.

    left, right: sequences of integer identity-class labels, one per record.
    trusted: triples (row index, column index, bool) that constrain the matching.
    preliminary: triples (left class, right class, bool), at most one per pair.
    candidates: optional iterable of possible class pairs, default all.
    blocked: physical cells unable to return a new reply. They still incur cost.
    credit_cells: positions previously checked, independent of trusted replies.
        None uses the positions in trusted. An empty iterable supplies no credits.
    credit_mode: "none", "exact-record", or "class-pair". A class-pair
        credit applies to every physical copy of the credited identity pair.
    class_credit: legacy way to select "class-pair" when credit_mode is omitted.
    """
    left, right = tuple(left), tuple(right)
    if any(type(v) is not int for v in left + right):
        raise ValueError("Class labels must be integers")
    if type(k) is not int or k < 1 or type(d) is not int or d < 0:
        raise ValueError("Use positive integer k and nonnegative integer d")
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("Use a nonnegative integer budget or None")
    if credit_mode is None:
        credit_mode = "class-pair" if class_credit else "exact-record"
    elif credit_mode not in ("none", "exact-record", "class-pair"):
        raise ValueError('credit_mode must be "none", "exact-record", or "class-pair"')
    elif class_credit and credit_mode != "class-pair":
        raise ValueError('class_credit=True requires credit_mode="class-pair"')
    us, vs = set(left), set(right)

    def validate(u, v):
        if u not in us or v not in vs:
            raise ValueError(f"Unknown identity pair {(u, v)}")

    def pair(i, j):
        if not (type(i) is type(j) is int and 0 <= i < len(left) and 0 <= j < len(right)):
            raise ValueError(f"Invalid physical cell {(i, j)}")
        return left[i], right[j]

    edges = set(product(us, vs)) if candidates is None else {(u, v) for u, v in candidates}
    for e in edges:
        validate(*e)
    blocked = {(i, j) for i, j in blocked}
    for cell in blocked:
        pair(*cell)
    positive, negative, trusted_cells = set(), set(), set()
    for i, j, answer in trusted:
        if type(answer) is not bool:
            raise ValueError("Trusted replies must be Boolean")
        (positive if answer else negative).add(pair(i, j))
        trusted_cells.add((i, j))
    credits = trusted_cells
    if credit_cells is not None:
        credits = set()
        for i, j in credit_cells:
            pair(i, j)
            credits.add((i, j))
    if credit_mode == "none":
        credits = set()
    weights = {}
    for u, v, answer in preliminary:
        validate(u, v)
        if type(answer) is not bool or (u, v) in weights:
            raise ValueError("Supply one Boolean preliminary judgment per judged pair")
        weights[u, v] = -1 if answer else 1

    fixed_u, fixed_v = {u for u, _ in positive}, {v for _, v in positive}
    if (not positive <= edges - negative or len(fixed_u) != len(positive)
            or len(fixed_v) != len(positive)):
        return Plan("Conflict")
    graph = {(u, v) for u, v in edges - negative if u not in fixed_u and v not in fixed_v}
    base = sum(w < 0 for w in weights.values()) + sum(weights.get(e, 0) for e in positive)
    state = analyze(graph, {e: weights.get(e, 0) for e in graph},
                    k - len(positive), base, d, need_pairs=bool(blocked))
    if min(state.d0, state.d1) > d:
        return Plan("Conflict")
    if max(state.d0, state.d1) > d:
        return Plan("Yes" if state.d0 > d else "No", 0)

    h = d - state.z_k
    rows, cols = _groups(left, state.left), _groups(right, state.right)
    credited_pairs = {pair(*cell) for cell in credits} if credit_mode == "class-pair" else set()
    if blocked:
        for u, v in sorted(state.required):
            if all(cell in blocked for cell in product(rows[u], cols[v])):
                return Plan("Unavailable", margin=h, missing=(u, v))
        if credit_mode == "class-pair":
            credits = {(i, j) for u, v in credited_pairs
                       for i in rows.get(u, ()) for j in cols.get(v, ())}
        cost, chosen_i, chosen_j = _partial(rows, cols, state.required, credits, blocked)
    elif credit_mode == "class-pair" or not credits:
        chosen_i = tuple(sorted(group[0] for group in rows.values()))
        chosen_j = tuple(sorted(group[0] for group in cols.values()))
        active_credits = sum(u in rows and v in cols for u, v in credited_pairs)
        cost = len(chosen_i) * len(chosen_j) - active_credits
    else:
        cost, chosen_i, chosen_j = _representatives(rows, cols, credits)
    if budget is not None and cost > budget:
        return Plan("OverBudget", cost, margin=h)
    return Plan("Grant", cost, chosen_i, chosen_j, h)
