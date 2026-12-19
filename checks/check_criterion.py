"""Check the strict one-grant counting criterion by exhaustive reply grouping."""

import csv
import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'data'


def rectangles(n_rows, n_cols):
    return {sum(cols << (n_cols * i) for i in range(n_rows) if rows >> i & 1)
            for rows in range(1 << n_rows) for cols in range(1 << n_cols)}


def feasible_matchings(frame):
    left, right = frame['groups']
    cells = list(product(left, right))
    edges = sorted(set(cells))
    hard = {cells[i]: reply for i, reply in frame['initial']}
    soft = {cells[j['cell']]: j['predicted'] for j in frame['logistic_judgments']}
    assert len(soft) == len(frame['logistic_judgments'])
    preferred = {edge for edge, predicted in soft.items() if predicted}
    for size in range(min(len(set(left)), len(set(right))) + 1):
        for matching in combinations(edges, size):
            if len({edge[0] for edge in matching}) != size:
                continue
            if len({edge[1] for edge in matching}) != size:
                continue
            if any((edge in matching) != reply for edge, reply in hard.items()):
                continue
            errors = sum((edge in matching) != predicted for edge, predicted in soft.items())
            answers = sum(1 << i for i, edge in enumerate(cells) if edge in matching)
            yield errors, size, answers, frozenset(preferred.intersection(matching))


def kisti_conditions():
    input_frames = json.loads((ROOT / 'kisti.json').read_text(encoding='utf-8'))
    frames = {int(task): frame for task, frame in input_frames.items()}
    with (ROOT / 'kisti_costs.csv').open(encoding='utf-8-sig', newline='') as data:
        costs = {(int(r['task']), int(r['d'])): r for r in csv.DictReader(data)}
    assert len(costs) == 90 and len({task for task, _ in costs}) == 30
    scopes = rectangles(4, 6)
    assert len(scopes) == 946
    histogram = Counter()
    for task in sorted({task for task, _ in costs}):
        frame = frames[task]
        matches = list(feasible_matchings(frame))
        credits = sum(1 << i for i, _ in frame['initial'])
        priced_scopes = [(r, (r & ~credits).bit_count()) for r in scopes]
        minimum_errors = min(errors for errors, _, _, _ in matches)
        maxima = len({preferred for errors, _, _, preferred in matches
                      if errors == minimum_errors})
        for allowance in (1, 2, 3):
            key = (task, allowance)
            worlds = [(answer, size) for err, size, answer, _ in matches if err <= allowance]
            ref = costs[key]
            assert len(worlds) == int(ref['n_worlds'])
            expected = [int(ref['D1']), int(ref['C1']), int(ref['I1'])]
            best = [25, 25, 25]
            for scope, cost in priced_scopes:
                replies = len({answer & scope for answer, _ in worlds})
                verdicts = {(answer & scope, size >= 3) for answer, size in worlds}
                counts = {(answer & scope, size) for answer, size in worlds}
                if len(verdicts) == replies:
                    best[0] = min(best[0], cost)
                if len(counts) == replies:
                    best[1] = min(best[1], cost)
                if len(worlds) == replies:
                    best[2] = min(best[2], cost)
            assert best == expected, (key, best, expected)
            slack = allowance - minimum_errors
            assert (best[1] < best[2]) == (slack == 0 and maxima > 1), key
            histogram[allowance, slack, maxima] += 1
    assert histogram == {(1, 1, 1): 30, (2, 2, 1): 30, (3, 3, 1): 30}
    return histogram


def small_graph_conditions():
    # Each 2 x 3 cell is absent, unjudged, predicted nonmatch, or predicted match.
    # Every class has one record, every present edge can be answered, and there are no credits.
    scopes = rectangles(2, 3)
    matchings = [m for m in range(64) if (m & 7).bit_count() <= 1
                 and (m >> 3).bit_count() <= 1 and not (m & (m >> 3))]
    histogram = Counter()
    examples = {}
    for labels in product(range(4), repeat=6):
        missing, _, nonmatch, match = [sum(1 << i for i, kind in enumerate(labels) if kind == label)
                                       for label in range(4)]
        feasible = [(m, (match & ~m).bit_count() + (m & nonmatch).bit_count())
                    for m in matchings if not m & missing]
        maximum_preferred = max((m & match).bit_count() for m, _ in feasible)
        maxima = len({m & match for m, _ in feasible if (m & match).bit_count() == maximum_preferred})
        minimum_errors = match.bit_count() - maximum_preferred
        assert minimum_errors == min(errors for _, errors in feasible)
        for allowance in range(minimum_errors, (nonmatch | match).bit_count() + 1):
            worlds = [m for m, errors in feasible if errors <= allowance]
            count_cost = min(r.bit_count() for r in scopes
                             if len({m & r for m in worlds}) == len({(m & r, m.bit_count()) for m in worlds}))
            id_cost = min(r.bit_count() for r in scopes if len({m & r for m in worlds}) == len(worlds))
            assert (count_cost < id_cost) == (allowance == minimum_errors and maxima > 1)
            if allowance > minimum_errors:
                group = 'positive_slack'
            elif maxima == 1:
                group = 'zero_unique'
            else:
                group = 'zero_multiple'
            histogram[group] += 1
            examples.setdefault(group, [labels, allowance, count_cost, id_cost])
    assert histogram == {'zero_unique': 2997, 'positive_slack': 10637, 'zero_multiple': 1099}
    return histogram, examples


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run with assertions enabled.')
    kisti = kisti_conditions()
    small_graphs, examples = small_graph_conditions()
    print('Independent one-grant reply grouping verified in', sum(kisti.values()), 'KISTI conditions.')
    print('2 x 3 graph-allowance cases:', sum(small_graphs.values()), dict(small_graphs))
    report = {'single_KISTI_90': [[*key, value] for key, value in sorted(kisti.items())],
              'keys': ['d', 'eta', 'maxima', 'conditions'],
              'exhaustive_2x3': dict(small_graphs), 'total': sum(small_graphs.values()),
              'examples': examples}
    Path('results').mkdir(exist_ok=True)
    (Path('results') / 'criterion.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
