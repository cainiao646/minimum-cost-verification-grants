"""Run the three versions of the worked example in Figure 2."""
from grants import plan


def main():
    # Physical rows i1, i2 are copies of u1. In Python, i1 has index 0.
    data = dict(left=[1, 1, 2], right=[1, 2], k=2, d=2, budget=3,
                trusted=[(0, 1, False)],
                preliminary=[(1, 1, True), (2, 1, True), (2, 2, True)])
    full = plan(**data)
    partial = plan(**data, blocked=[(0, 0)])
    pooled = plan(**data, blocked=[(0, 0)], class_credit=True)
    print("All cells available: ", full)
    print("Cell (0, 0) blocked: ", partial)
    print("Class-pair credit:   ", pooled)
    assert (full.status, full.cost, full.rows, full.columns) == ("Grant", 3, (0, 2), (0, 1))
    assert (partial.status, partial.cost) == ("OverBudget", 4)
    assert (pooled.status, pooled.cost) == ("Grant", 3)


if __name__ == "__main__":
    main()
