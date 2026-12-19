"""Enumerate the one- and two-grant costs for the fixed KISTI cohort."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


if not __debug__:
    raise SystemExit("Run without -O so all checks are active.")
parser = argparse.ArgumentParser(description="Replay the KISTI approval minima and budget results.")
parser.add_argument("--budget-output", type=Path, default=Path("results/budget.csv"), help="Write the fixed-cohort budget profile to CSV.")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1] / "data"
frames = json.loads((root / "kisti.json").read_text(encoding="utf-8"))
with (root / "kisti_costs.csv").open(encoding="utf-8-sig", newline="") as data:
    expected = {(int(row["task"]), int(row["d"])): row for row in csv.DictReader(data)}
assert len(frames) == 30 and len(expected) == 90

# Bit positions in a record mask index the 24 physical cells. A logical mask
# uses class labels instead. Multiple records can have the same logical bit.
rectangles = [0] + [sum(cols << (6*i) for i in range(4) if rows >> i & 1)
                    for cols in range(1, 64) for rows in range(1, 16)]
assert len(set(rectangles)) == 946


def matchings(frame):
    left, right = frame["groups"]
    bits = [1 << (6*i+j) for i in left for j in right]
    hard = {bits[i]: v for i, v in frame["initial"]}
    soft = {bits[x["cell"]]: x["predicted"] for x in frame["logistic_judgments"]}
    assert len(soft) == len(frame["logistic_judgments"])
    positive, negative = [sum(e for e, v in soft.items() if v == flag)
                          for flag in (True, False)]

    def visit(rows, available, m):
        if not rows:
            if all(bool(m & e) == v for e, v in hard.items()):
                yield m, ((positive & ~m) | (negative & m)).bit_count()
            return
        i, *rest = rows
        yield from visit(rest, available, m)
        for j in available:
            yield from visit(rest, available - {j}, m | (1 << (6*i+j)))

    return bits, dict(visit(sorted(set(left)), set(right), 0))


def least(worlds, count, threshold=3):
    # Necessary by deleting one edge. Independently check sufficiency
    # by grouping all feasible matchings on their observed replies.
    required = 0
    for m in worlds:
        if count or m.bit_count() == threshold:
            s = m
            while s:
                bit = s & -s
                if m ^ bit in worlds:
                    required |= bit
                s ^= bit
    labels = {(m & required, m.bit_count() if count else m.bit_count() >= threshold)
              for m in worlds}
    assert len(labels) == len({m & required for m in worlds})
    return required


def prices(bits, frame):
    # Direct enumeration of physical grants and every pair of grants.
    # Remove credited cells from the bill and charge repeated cells once.
    credited = sum(1 << i for i, _ in frame["initial"])
    plans = [(g & ~credited, sum({bits[i] for i in range(24) if g >> i & 1}))
             for g in rectangles]
    single, double = {}, {}
    for i, (x, X) in enumerate(plans):
        single[X] = min(single.get(X, 25), x.bit_count())
        for y, Y in plans[i:]:
            key = X | Y
            cost = (x | y).bit_count()
            if cost < double.get(key, 25):
                double[key] = cost
    return single, double


rows = {}
for key, frame in frames.items():
    t = int(key)
    bits, worlds = matchings(frame)
    assert len({m.bit_count() >= 3 for m, c in worlds.items() if c <= 1}) == 2
    bills = prices(bits, frame)
    for d in (1, 2, 3):
        W = {m for m, c in worlds.items() if c <= d}
        h = d - min(worlds[m] for m in W if m.bit_count() == 3)
        q, qc = least(W, False), least(W, True)
        assert len({m & qc for m in W}) == len(W)
        costs = tuple(min(cost for mask, cost in bill.items() if mask & target == target)
                      for bill in bills for target in (q, qc))
        ref = expected[t, d]
        assert costs == tuple(int(ref[k]) for k in ("D1", "C1", "D2", "C2"))
        assert h == int(ref["h"])
        assert q & qc == q
        rows[t, d] = (h, q != qc, *costs)
        if t == 21:
            print("Task 21: d, h, worlds, distinct replies, D1 C1 D2 C2:",
                  d, h, len(W), len({m & q for m in W}), *costs)

assert rows.keys() == expected.keys()
print("Verified", 4*len(rows), "approval minima. D is decision and C is counting.")
for d in (1, 2, 3):
    group = [r for (task, limit), r in rows.items() if limit == d]
    print("d =", d, "n =", len(group), "D1 C1 D2 C2",
          [sum(r[j] for r in group) for j in range(2, 6)],
          "affordable at 8", [sum(r[j] <= 8 for r in group) for j in range(2, 6)],
          "strict savings", sum(r[2] < r[3] for r in group), sum(r[4] < r[5] for r in group))

if args.budget_output is not None:
    args.budget_output.parent.mkdir(parents=True, exist_ok=True)
    profile = []
    for d in (1, 2, 3):
        cohort = {task: row for (task, allowance), row in rows.items() if allowance == d}
        assert len(cohort) == 30
        for budget in range(21):
            for max_grants, cert_column, count_column in ((1, 2, 3), (2, 4, 5)):
                cert = {task for task, row in cohort.items() if row[cert_column] <= budget}
                count = {task for task, row in cohort.items() if row[count_column] <= budget}
                assert count <= cert
                gained = sorted(cert - count)
                profile.append((d, budget, max_grants, len(cert), len(count), len(gained),
                                ' '.join(map(str, gained))))
    one_grant = {budget: gained for d, budget, grants, _, _, gained, _ in profile
                 if d == 1 and grants == 1}
    assert sum(one_grant.values()) == 38 and (one_grant[4], one_grant[8]) == (5, 3)
    with args.budget_output.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(('d', 'budget', 'max_grants', 'affordable_certification',
                         'affordable_counting', 'certification_only', 'certification_only_tasks'))
        writer.writerows(profile)

erased = {k: r for k, r in rows.items() if r[1] and r[2] == r[3]}
assert len(erased) == 17 and len({k[0] for k in erased}) == 14
assert all(r[4] < r[5] for r in erased.values())
assert [sum(min(r[2], r[4]+f) < min(r[3], r[5]+f) for r in erased.values())
        for f in range(6)] == [17, 12, 8, 4, 1, 0]
assert sum(r[4] <= 8 < min(r[2], r[5]) for r in erased.values()) == 6
assert rows[21, 3][2:] == (10, 10, 7, 9)
print("One-grant ties despite fewer required pairs:", len(erased),
      "distinct tasks:", len({k[0] for k in erased}))
print("Newly affordable verdict only (cap 8) in this subgroup:",
      sum(r[4] <= 8 < min(r[2], r[5]) for r in erased.values()))
print("Strict savings in this subgroup for fees 0 through 5:",
      [sum(min(r[2], r[4]+f) < min(r[3], r[5]+f) for r in erased.values()) for f in range(6)])
print("Margins 0, 1, 2 or more:", sorted(Counter(min(2, r[0]) for r in rows.values()).items()))

# Supplement Figure S2. Check every oppositely labeled pair, then price
# every observable grant pattern from the same frozen task.
frame = frames["23"]
bits, worlds = matchings(frame)
worlds = {m for m, errors in worlds.items() if errors <= 1}
assert len(worlds) == 14
bills = prices(bits, frame)
for threshold, count, expected_costs in ((2, False, (8, 6)), (4, False, (8, 5)), (4, True, (8, 6))):
    def outcome(m):
        return m.bit_count() if count else m.bit_count() >= threshold
    differences = {a ^ b for a in worlds for b in worlds if outcome(a) != outcome(b)}
    costs = tuple(min(cost for mask, cost in bill.items()
                      if all(mask & diff for diff in differences)) for bill in bills)
    assert costs == expected_costs
    print("Figure S2:", "count" if count else f"k={threshold}", costs)
