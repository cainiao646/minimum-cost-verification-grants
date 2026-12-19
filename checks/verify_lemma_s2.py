"""Independently verify the Supplementary Lemma S2 construction for n <= 5."""
import argparse
from itertools import combinations, combinations_with_replacement
import json
from pathlib import Path


def construction(n, k, confirmed):
    size = n - confirmed
    threshold = k - confirmed
    t = threshold // 2
    u = threshold - t
    a = size - u
    b = size - t

    def cell(i, j):
        return 1 << (n * i + j)

    positive = negative = candidates = hard = 0
    for i in range(n):
        for j in range(n):
            bit = cell(i, j)
            if i >= size or j >= size:
                if i == j:
                    hard |= bit
            elif i < a and j >= b:
                candidates |= bit
                if i < t:
                    if i == j - b:
                        positive |= bit
                else:
                    negative |= bit
            elif i >= a and j < b:
                candidates |= bit
                if j < u:
                    if i - a == j:
                        positive |= bit
                else:
                    negative |= bit
            elif i < t and j < u:
                candidates |= bit

    worlds = []

    def enumerate_matchings(i, occupied, mask):
        if i == size:
            cost = (positive & ~mask).bit_count() + (negative & mask).bit_count()
            if cost <= 2:
                worlds.append(mask | hard)
            return
        enumerate_matchings(i + 1, occupied, mask)
        for j in range(size):
            edge = cell(i, j)
            if edge & candidates and not (occupied >> j) & 1:
                enumerate_matchings(i + 1, occupied | 1 << j, mask | edge)

    enumerate_matchings(0, 0, 0)
    assert any(M.bit_count() < k for M in worlds)
    assert any(M.bit_count() == k for M in worlds)
    assert (positive | hard) in worlds
    outcomes = [lambda M: M.bit_count() >= k, int.bit_count, lambda M: M]
    masks = []
    for outcome in outcomes:
        differences = {m ^ p for m, p in combinations(worlds, 2) if outcome(m) != outcome(p)}
        required = sum(diff for diff in differences if diff.bit_count() == 1)
        assert required and all(diff & required for diff in differences)
        masks.append(required)

    # Confirm the structural characterization using only enumerated disagreement sets.
    block_mask = sum(cell(i, j) for i in range(size) for j in range(size) if (i < a) != (j < b))
    assert masks == [block_mask, candidates, candidates]
    rectangles = [0]
    for rows in range(1, 1 << n):
        indices = [i for i in range(n) if rows >> i & 1]
        for cols in range(1, 1 << n):
            rectangles.append(sum(cols << (n * i) for i in indices))

    def minimum(plans):
        lowest = [n * n + 1] * 3
        for plan in plans:
            cost = plan.bit_count()
            for i, need in enumerate(masks):
                if cost < lowest[i] and (plan & need) == need:
                    lowest[i] = cost
        return lowest

    one = minimum(rectangles)
    two = minimum(l | r for l, r in combinations_with_replacement(rectangles, 2))
    assert one == [size ** 2] * 3
    verdict = a * t + u * b
    assert two == [verdict, verdict + t * b, verdict + t * b]
    gap = two[1] - two[0]
    assert 9 * gap >= 2 * size * threshold
    assert 2 * gap <= size * threshold
    return dict(n=n, k=k, confirmed=confirmed, worlds=len(worlds),
                single=one, two=two, gap=gap,
                rectangles=len(rectangles),
                rectangle_pairs=len(rectangles) * (len(rectangles) + 1) // 2)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('results/lemma_s2_checks.json'))
    args = parser.parse_args()
    results = [construction(n, k, s) for n in range(2, 6) for k in range(2, n + 1)
               for s in range(k - 1)]
    bundle = dict(cases=len(results), feasible_matchings=sum(r['worlds'] for r in results),
                  rectangle_pairs=sum(r['rectangle_pairs'] for r in results), results=results)
    assert len(results) == 20 and bundle['rectangle_pairs'] == 4789816
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(bundle, indent=2) + '\n', encoding='utf-8')
    print({k: v for k, v in bundle.items() if k != 'results'})


if __name__ == '__main__':
    main()
