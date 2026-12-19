"""Check the planner against feasible matchings, without using residual costs."""
import csv
from functools import cache
from itertools import product
import json
from pathlib import Path

from grants import plan

DATA = Path(__file__).resolve().parents[1] / "data"


def records(name):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def masks(n, m):
    """Include the empty grant once, followed by all nonempty rectangles."""
    yield 0
    for rows in range(1, 1 << n):
        for cols in range(1, 1 << m):
            yield sum(cols << (m * i) for i in range(n) if rows >> i & 1)


def prepare(frame):
    left, right = frame["groups"]
    cells = list(product(left, right))
    trusted = [(*divmod(i, 6), value) for i, value in frame["initial"]]
    soft = [(*cells[x["cell"]], x["predicted"]) for x in frame["logistic_judgments"]]
    return dict(left=left, right=right, trusted=trusted, preliminary=soft, k=3)


def oracle(data, d):
    """A grant suffices iff no reply vector occurs on both sides of k."""
    left, right = data["left"], data["right"]
    n, m = len(left), len(right)
    us, vs = sorted(set(left)), sorted(set(right))
    candidates = data.get("candidates", set(product(us, vs)))
    initial = data.get("trusted", ())
    cells = list(product(left, right))
    mode = data.get("credit_mode")
    if mode is None:
        mode = "class-pair" if data.get("class_credit") else "exact-record"
    credits = data.get("credit_cells")
    if credits is None:
        credits = {(i, j) for i, j, _ in initial}
    if mode == "none":
        credits = set()
    elif mode == "class-pair":
        pairs = {(left[i], right[j]) for i, j in credits}
        credits = {divmod(index, m) for index, pair in enumerate(cells) if pair in pairs}
    credited = sum(1 << (i * m + j) for i, j in set(credits))
    worlds = [set(), set()]
    for values in product([None] + vs, repeat=len(us)):
        edges = {(u, v) for u, v in zip(us, values) if v is not None}
        if len({v for _, v in edges}) != len(edges) or not edges <= candidates:
            continue
        if any(((left[i], right[j]) in edges) != value for i, j, value in initial):
            continue
        if sum(((u, v) in edges) != value for u, v, value in data["preliminary"]) > d:
            continue
        physical = sum(1 << i for i, edge in enumerate(cells) if edge in edges)
        worlds[len(edges) >= data["k"]].add(physical)

    def sufficient(scope):
        return {w & scope for w in worlds[0]}.isdisjoint(w & scope for w in worlds[1])

    def price(scope):
        return (scope & ~credited).bit_count()

    # Once we know which grants suffice, a mask can only remove possibilities.
    possible = sorted((g for g in masks(n, m) if sufficient(g)), key=price)

    def compare(removed=(), budget=None):
        block = sum(1 << i for i in removed)
        result = plan(**data, d=d, blocked=[divmod(i, m) for i in removed], budget=budget)
        if not all(worlds):
            expected = "Yes" if worlds[1] else "No" if worlds[0] else "Conflict"
            assert result.status == expected
            assert result.cost == (None if expected == "Conflict" else 0)
            return result
        best = next((g for g in possible if sufficient(g & ~block)), None)
        if best is None:
            assert result.status == "Unavailable" and result.cost is None
        elif budget is not None and price(best) > budget:
            assert result.status == "OverBudget" and result.cost == price(best)
        else:
            scope = sum(1 << (m * i + j) for i in result.rows for j in result.columns)
            assert result.status == "Grant" and sufficient(scope & ~block)
            assert price(scope) == result.cost == price(best), result
        return result

    return compare


def check_boundaries():
    # A preliminary error on a fixed edge still uses one unit of allowance.
    case = dict(left=[7], right=[7], k=1, trusted=[(0, 0, True)],
                preliminary=[(7, 7, False)])
    assert plan(**case).status == "Conflict"
    assert plan(**case, d=1).status == "Yes"
    assert plan([3], [3], k=2).status == "No"
    assert plan([1], [2, 3], k=1, trusted=[(0, 0, True), (0, 1, True)]).status == "Conflict"
    # Both copies of one class can be necessary in the same grant.
    partial = plan([11, 11], [4, 5], k=1, blocked=[(0, 1), (1, 0)])
    assert (partial.status, partial.cost) == ("Grant", 4)
    assert plan([1], [2], k=1, budget=0).status == "OverBudget"
    assert plan([1], [2], k=1, blocked=[(0, 0)]).missing == (1, 2)


def check_small_graphs():
    for labels in product(range(4), repeat=4):
        # 0 absent, 1 unjudged, 2 preliminary nonmatch, 3 preliminary match.
        data = dict(left=[0, 1], right=[0, 1],
                    candidates={divmod(i, 2) for i, v in enumerate(labels) if v},
                    preliminary=[(*divmod(i, 2), v == 3) for i, v in enumerate(labels) if v >= 2])
        for k, d in product((1, 2), range(5)):
            compare = oracle(dict(data, k=k), d)
            compare()
            compare((0,))
    print("All 256 labeled 2 x 2 graphs, two thresholds, five allowances, full and masked: OK")


def check_credit_modes():
    unknown = dict(left=[0], right=[2], k=1, preliminary=[], credit_cells=[(0, 0)])
    compare = oracle(unknown, 0)
    result = compare(budget=0)
    assert (result.status, result.cost) == ("Grant", 0)
    assert compare((0,)).status == "Unavailable"
    try:
        plan(**dict(unknown, credit_cells=[(0, 1)]))
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for invalid credit cell")

    case = dict(left=[0, 1], right=[2, 3], k=1, trusted=[(0, 0, False)], preliminary=[])
    assert oracle(case, 0)(budget=3).cost == 3
    for options in (dict(credit_mode="none"), dict(credit_cells=[])):
        result = oracle(dict(case, **options), 0)(budget=3)
        assert (result.status, result.cost) == ("OverBudget", 4)

    # One identity has two physical copies. Enumerate credit sets that include
    # trusted crossings, unknown crossings, and mixtures of the two.
    cells = tuple(product(range(3), range(2)))
    credit_sets = [None] + [tuple(cell for index, cell in enumerate(cells) if bits >> index & 1)
                            for bits in range(1 << len(cells))]
    masks_to_check = ((), (0,), (2,), (0, 3), (0, 2), (1, 3, 5))
    for answer, k, credits in product((False, True), (1, 2), credit_sets):
        case = dict(left=[0, 0, 1], right=[2, 3], k=k, trusted=[(2, 0, answer)],
                    preliminary=[], credit_cells=credits)
        for mode in ("none", "exact-record", "class-pair"):
            compare = oracle(dict(case, credit_mode=mode), 0)
            for removed in masks_to_check:
                compare(removed)
        for removed in masks_to_check:
            blocked = [divmod(index, 2) for index in removed]
            assert plan(**case, blocked=blocked) == plan(**case, blocked=blocked,
                                                         credit_mode="exact-record")
            assert plan(**case, blocked=blocked, class_credit=True) == plan(
                **case, blocked=blocked, credit_mode="class-pair")

    for mode in ("none", "exact-record", "invalid"):
        try:
            plan(**case, class_credit=True, credit_mode=mode)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected ValueError for class_credit=True and {mode=}")
    print("All subsets of six physical credits, default credits, and legacy modes with masks: OK")


def check_frames():
    frames = json.loads((DATA / "kisti.json").read_text(encoding="utf-8"))
    tasks = {int(key): prepare(frame) for key, frame in frames.items()}

    @cache
    def checker(task, d):
        return oracle(tasks[task], d)

    full = records("kisti_costs.csv")
    masked = records("masks.csv")
    omitted = records("omissions.csv")
    assert (len(full), len(masked), len(omitted)) == (90, 1358, 385)
    for row in full:
        result = checker(int(row["task"]), int(row["d"]))()
        assert result.cost == int(row["D1"]) and result.margin == int(row["h"])
    for row in masked:
        result = checker(int(row["task"]), 1)(tuple(map(int, row["cells"].split())))
        assert result.cost == int(row["expected"])
    unavailable = 0
    for row in omitted:
        result = checker(int(row["task"]), 1)(tuple(map(int, row["cells"].split())))
        assert (result.status == "Grant") == bool(int(row["possible"]))
        unavailable += result.status == "Unavailable"
    assert unavailable == 249
    print("All 90 unmasked and 1,358 masked minima verified. Unavailable: 249 / 385.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    check_boundaries()
    check_small_graphs()
    check_credit_modes()
    check_frames()
