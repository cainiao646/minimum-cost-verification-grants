"""Recompute Table S14 costs on the frozen eligible product conditions."""
from functools import cache
from itertools import product
import json
from pathlib import Path

from .verify_single_grant import masks

DATA = Path(__file__).resolve().parents[1] / "data"
RECTANGLES = set(masks(4, 6))
UNIONS = {a | b for a in RECTANGLES for b in RECTANGLES}


def matchings():
    for values in product(range(-1, 6), repeat=4):
        used = [j for j in values if j >= 0]
        if len(used) == len(set(used)):
            yield sum(1 << (6*i + j) for i, j in enumerate(values) if j >= 0)


def essential(worlds, k=None):
    """Apply the deletion criterion and verify sufficiency by projection."""
    required = 0
    for w in worlds:
        if k is not None and w.bit_count() != k:
            continue
        mask = w
        while mask:
            bit = mask & -mask
            if w ^ bit in worlds:
                required |= bit
            mask ^= bit
    outcomes = {(w & required, w.bit_count() if k is None else w.bit_count() >= k)
                for w in worlds}
    assert len(outcomes) == len({w & required for w in worlds})
    return required


@cache
def cheapest(required, credit):
    def bill(space):
        return min((g & ~credit).bit_count() for g in space if g & required == required)
    return bill(RECTANGLES), bill(UNIONS)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    frames = json.loads((DATA / "products.json").read_text(encoding="utf-8"))
    candidates = list(matchings())
    assert len(candidates) == 1045 and len(frames) == 258
    assert len(RECTANGLES) == 946 and len(UNIONS) == 179656
    totals = [0] * 4
    conditions = erased = restored = 0
    for key, frame in frames.items():
        credit = frame["credits"]
        errors = {w: sum(((w >> i) & 1) != y for i, y in frame["judgments"])
                  for w in candidates if w & credit == frame["trusted_positive"]}
        for d, size, *expected in frame["conditions"]:
            worlds = {w for w, error in errors.items() if error <= d}
            assert len(worlds) == size and len({w.bit_count() >= 3 for w in worlds}) == 2
            decision = essential(worlds, 3)
            count = essential(worlds)
            d1, d2 = cheapest(decision, credit)
            c1, c2 = cheapest(count, credit)
            assert [d1, c1, d2, c2] == expected, (key, d)
            conditions += 1
            totals = [a + b for a, b in zip(totals, [d1, c1, d2, c2])]
            if decision != count and d1 == c1:
                erased += 1
                restored += d2 < c2
            if key == "96" and d == 1:
                winners = [g for g in UNIONS if g & decision == decision
                           and (g & ~credit).bit_count() == d2]
                assert d2 == 15 and len(winners) == 4
                for g in winners:
                    assert (len({w & g for w in worlds}) == 25) == bool(g & (1 << 19))
    assert (conditions, erased, restored) == (1020, 7, 6)
    assert totals == [16757, 16757, 15474, 15482]
    print("Table S14: 1,020 product conditions. D1 C1 D2 C2:", totals)
    print("Extra crossings erased savings in seven cases. Two grants restored six.")


if __name__ == "__main__":
    main()
