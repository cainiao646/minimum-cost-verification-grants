"""Recompute the Table IV grant and stopping metrics from task-local inputs."""

import csv
import json
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations, permutations, product
from math import fsum, log2
from pathlib import Path

from grants import plan


ROOT = Path(__file__).resolve().parents[1]
BUDGETS = (4, 8, 12)
SCHEDULES = ("Edge-centric", "Breadth-first", "Depth-first", "Hybrid")
POLICIES = ("VPI", "GISA", "EC2 per pair", "EC2 total", "All matchings", "Threshold")
COHORTS = ("Electoral and legislative", "KISTI authors", "Abt-Buy products")
CELLS = tuple(1 << cell for cell in range(24))
RECTANGLES = tuple(
    sum(bit for cell, bit in enumerate(CELLS)
        if rows & (1 << (cell // 6)) and cols & (1 << (cell % 6)))
    for rows in range(1, 16) for cols in range(1, 64)
)


@lru_cache(maxsize=None)
def matching_masks(rows, columns):
    copies = defaultdict(int)
    for edge, bit in zip(product(rows, columns), CELLS, strict=True):
        copies[edge] |= bit
    row_classes = sorted(set(rows))
    column_classes = sorted(set(columns))
    return tuple(
        (sum(copies[edge] for edge in zip(left, right)), size >= 3)
        for size in range(min(len(row_classes), len(column_classes)) + 1)
        for left in combinations(row_classes, size)
        for right in permutations(column_classes, size)
    )


@lru_cache(maxsize=None)
def entropy_mass(yes, no):
    """Binary entropy multiplied by the number of worlds in the bucket."""
    total = yes + no
    return -(yes * log2(yes / total) + no * log2(no / total)) if yes and no else 0.0


def joint_scores(worlds, grant):
    buckets = defaultdict(lambda: [0, 0])
    for mask, verdict in worlds:
        buckets[mask & grant][verdict] += 1
    counts = list(buckets.values())
    ambiguity = sum(no * yes for no, yes in counts)
    ec2_residual = sum((no + yes) * no * yes for no, yes in counts)
    all_residual = sum((no + yes) * (no + yes - 1) // 2 for no, yes in counts)
    return (sum(max(no, yes) for no, yes in counts),
            -fsum(entropy_mass(no, yes) for no, yes in counts),
            ec2_residual, all_residual, ambiguity)


def ranked_coverage(grant, edge_copies, unchecked, varying, weights, fixed_weights):
    local_weights = {}
    for cell, bit in enumerate(CELLS):
        edge = edge_copies[cell]
        if grant & bit and edge in unchecked:
            local_weights[edge] = max(weights[cell], local_weights.get(edge, 0))
    return (
        sum(local_weights.values()),
        sum(weight for edge, weight in local_weights.items() if edge in varying),
        sum(fixed_weights[edge] for edge in local_weights if edge in varying),
    )


def select_grants(worlds, candidates, edge_copies, initial, orders):
    unchecked = set(edge_copies) - {
        edge for edge, bit in zip(edge_copies, CELLS) if bit & initial
    }
    union, intersection = 0, (1 << 24) - 1
    for mask, _ in worlds:
        union |= mask
        intersection &= mask
    varying = {edge for edge, bit in zip(edge_copies, CELLS) if bit & (union ^ intersection)}
    schedule_weights = {}
    for schedule in SCHEDULES:
        weights = {cell: 24 - rank for rank, cell in enumerate(orders[schedule])}
        fixed = defaultdict(int)
        for cell, edge in enumerate(edge_copies):
            fixed[edge] = max(fixed[edge], weights[cell])
        schedule_weights[schedule] = (weights, fixed)

    yes = sum(verdict for _, verdict in worlds)
    total = len(worlds)
    base_ec2 = total * yes * (total - yes)
    best = defaultdict(dict)
    for grant in candidates:
        cost = grant.bit_count()
        if cost > max(BUDGETS):
            break
        vpi, gisa, ec2, all_pairs, ambiguity = joint_scores(worlds, grant)
        gain = base_ec2 - ec2
        scores = dict(zip(POLICIES, (vpi, gisa, gain / cost if cost else 0,
                                     gain, -all_pairs, -ambiguity), strict=True))
        for schedule, (weights, fixed) in schedule_weights.items():
            for adaptation, score in enumerate(
                ranked_coverage(grant, edge_copies, unchecked, varying, weights, fixed)
            ):
                scores[schedule, adaptation] = score
        for budget in BUDGETS:
            if cost > budget:
                continue
            for name, score in scores.items():
                # Candidates visit cost, row mask, and column mask in tie order.
                tolerance = 1e-12 * total if name == "GISA" else 0
                if name not in best[budget] or score > best[budget][name][0] + tolerance:
                    best[budget][name] = (score, grant)
    return {budget: {name: grant for name, (_, grant) in row.items()}
            for budget, row in best.items()}


def reads_until_decision(grant, order, opposite_differences):
    seen = reads = 0
    for cell in order:
        bit = CELLS[cell]
        if bit & grant:
            seen |= bit
            reads += 1
            if all(seen & difference for difference in opposite_differences):
                break
    return reads


def evaluate(task, totals, common):
    rows, columns = (tuple(classes) for classes in task["classes"])
    trusted = task["trusted"]
    initial = sum(CELLS[cell] for cell, _ in trusted)
    positive = sum(CELLS[cell] for cell, reply in trusted if reply)
    assert len(trusted) == initial.bit_count() == 4
    worlds = tuple((mask, verdict) for mask, verdict in matching_masks(rows, columns)
                   if mask & initial == positive)
    yes = [mask for mask, verdict in worlds if verdict]
    no = [mask for mask, verdict in worlds if not verdict]
    assert yes and no

    def sufficient(grant):
        return {mask & grant for mask in yes}.isdisjoint(mask & grant for mask in no)

    # Deduplication preserves the first rectangle in row/column tie order.
    candidates = sorted(dict.fromkeys([0, *(rectangle & ~initial for rectangle in RECTANGLES)]),
                        key=int.bit_count)
    minimum = next(grant.bit_count() for grant in candidates if sufficient(grant))
    # An independent check of the optimal cost on the 483 reliable-only tasks.
    # Neither grant selection nor this comparison uses the simulated reply mask.
    exact = plan(rows, columns, k=3,
                 trusted=[(*divmod(cell, 6), reply) for cell, reply in trusted])
    assert exact.status == "Grant" and exact.cost == minimum
    assert sufficient(sum(1 << (6 * i + j) for i in exact.rows for j in exact.columns))
    orders = task["orders"]
    for order in orders.values():
        assert sorted(order) == list(range(24))
    choices = select_grants(worlds, candidates, tuple(product(rows, columns)), initial, orders)

    # Only replay and the hindsight ceiling use simulated replies.
    reply = task["simulated_reply_mask"]
    assert reply in yes or reply in no
    differences = [reply ^ mask for mask in (no if reply in yes else yes)]
    hindsight = next(grant.bit_count() for grant in candidates
                     if all(grant & difference for difference in differences))
    for budget in BUDGETS:
        affordable = minimum <= budget
        totals[budget, "Tasks"]["affordable"] += affordable
        totals[budget, "Tasks"]["shortfall"] += not affordable
        totals[budget, "Tasks"]["hindsight"] += not affordable and hindsight <= budget
        for policy, grant in choices[budget].items():
            cost = grant.bit_count()
            assert cost <= budget and not (grant & initial)
            guarantee = sufficient(grant)
            assert not guarantee or affordable
            is_r2 = isinstance(policy, tuple) and policy[1] == 2
            is_matched = policy in POLICIES and policy != "EC2 per pair"
            if is_r2 or is_matched:
                assert guarantee == affordable
                assert not guarantee or cost == minimum
            record = totals[budget, policy]
            record["guarantees"] += guarantee
            record["at_minimum"] += guarantee and cost == minimum
            if not affordable:
                record["decisions"] += all(grant & difference for difference in differences)
                if budget == 8:
                    order_name = policy[0] if isinstance(policy, tuple) else "Shared"
                    record["approved"] += cost
                    record["reads"] += reads_until_decision(grant, orders[order_name], differences)
            if budget == 8 and isinstance(policy, tuple) and policy[1] == 1 and guarantee:
                common[policy[0]]["tasks"] += 1
                common[policy[0]]["threshold"] += choices[budget]["Threshold"].bit_count()
                common[policy[0]]["approved"] += cost


# Manuscript values in cohort order. Each shortfall row gives decisions at
# budgets 4, 8 and 12, followed by approved and read pairs at budget 8.
EXPECTED_TASKS = (
    ((11, 30, 59), (76, 57, 28), (36, 51, 28)),
    ((26, 64, 97), (109, 71, 38), (62, 58, 38)),
    ((0, 14, 31), (261, 247, 230), (94, 180, 230)),
)
EXPECTED_RANKINGS = (
    ((14, 29, 30), "Edge-centric", (29, 162, 169)),
    ((44, 63, 64), "Hybrid", (63, 307, 335)),
    ((1, 14, 14), "Edge-centric", (14, 100, 100)),
)
EXPECTED_SHORTFALL = (
    ((17, 24, 17, 438, 364), (14, 22, 13, 431, 377), (16, 25, 18, 424, 386),
     (20, 31, 17, 434, 353), (18, 32, 22, 415, 373), (23, 30, 24, 435, 388),
     (2, 1, 0, 57, 57), (18, 29, 17, 446, 405), (16, 29, 17, 447, 410),
     (18, 30, 17, 444, 401)),
    ((27, 20, 16, 546, 527), (23, 20, 15, 542, 514), (24, 23, 14, 533, 511),
     (26, 25, 23, 545, 508), (30, 39, 25, 490, 462), (42, 34, 25, 524, 497),
     (9, 2, 0, 71, 71), (37, 33, 25, 557, 532), (33, 32, 27, 558, 532),
     (39, 33, 23, 555, 530)),
    ((40, 78, 121, 1948, 1536), (40, 68, 109, 1948, 1646), (13, 64, 106, 1971, 1792),
     (33, 63, 118, 1973, 1757), (0, 60, 94, 1932, 1830), (13, 63, 101, 1964, 1851),
     (5, 0, 0, 247, 247), (13, 60, 97, 1975, 1867), (16, 57, 97, 1976, 1876),
     (13, 60, 100, 1975, 1867)),
)
TABLE_POLICIES = (*((name, 2) for name in SCHEDULES), *POLICIES)


def check_cohort(index, totals, common):
    for metric, expected in zip(("affordable", "shortfall", "hindsight"),
                                EXPECTED_TASKS[index], strict=True):
        actual = tuple(totals[budget, "Tasks"][metric] for budget in BUDGETS)
        assert actual == expected, (COHORTS[index], metric, actual, expected)
    expected_ec2 = (1, 3, 0)[index]
    for budget in BUDGETS:
        ec2 = totals[budget, "EC2 per pair"]
        assert ec2["guarantees"] == ec2["at_minimum"] == expected_ec2
    rankings, schedule, expected_common = EXPECTED_RANKINGS[index]
    actual = tuple(
        max(totals[8, (name, adaptation)]["guarantees"] for name in SCHEDULES)
        for adaptation in range(3)
    )
    assert actual == rankings, (COHORTS[index], "ranking guarantees", actual, rankings)
    assert tuple(common[schedule][field] for field in ("tasks", "threshold", "approved")) == expected_common
    for policy, expected in zip(TABLE_POLICIES, EXPECTED_SHORTFALL[index], strict=True):
        actual = (*(totals[budget, policy]["decisions"] for budget in BUDGETS),
                  totals[8, policy]["approved"], totals[8, policy]["reads"])
        assert actual == expected, (COHORTS[index], policy, actual, expected)


def main():
    cohorts = json.loads((ROOT / "data" / "policy_tasks.json").read_text(encoding="utf-8"))
    output = []
    for index, (cohort, tasks, expected_count) in enumerate(
        zip(COHORTS, cohorts, (87, 135, 261), strict=True)
    ):
        assert len(tasks) == expected_count
        totals = defaultdict(Counter)
        common = defaultdict(Counter)
        for task in tasks:
            evaluate(task, totals, common)
        check_cohort(index, totals, common)
        for (budget, policy), metrics in totals.items():
            if isinstance(policy, tuple):
                schedule, adaptation = policy
                policy = f"{schedule} R{adaptation}"
            output.extend((cohort, budget, policy, metric, value)
                          for metric, value in metrics.items())
        for schedule, metrics in common.items():
            output.extend((cohort, 8, f"{schedule} R1 common tasks", metric, value)
                          for metric, value in metrics.items())

    destination = ROOT / "results" / "table_iv.csv"
    destination.parent.mkdir(exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("cohort", "budget", "policy", "metric", "value"))
        writer.writerows(output)
    print("Verified Table IV on 483 tasks across budgets 4, 8 and 12.")
    print("Wrote results/table_iv.csv")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    main()
