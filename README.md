# Minimum-Cost Verification Grants

Reference implementation and reproducibility checks for **Minimum-Cost Verification Grants for Deciding Whether Two Datasets Share at Least k Distinct Entities**.

Two data holders choose lists of records before seeing any new replies. The approval cost counts every uncredited crossing of the lists, even if the corresponding reply is never read. The planner finds a cheapest single grant that settles the threshold for every matching consistent with the evidence. The experiments also compare one grant with up to two simultaneous grants.

## Run locally

Use Python 3.10 or later with the standard library. Run these commands from the repository root with assertions enabled. No download, model, API key or solver installation is required.

```sh
python example.py
python verify.py --quick
python verify.py
```

The example is Figure 2. The full runner includes the quick checks, verifies the input hashes in [data/SHA256SUMS](data/SHA256SUMS), and writes generated files to `results/`. A failed check exits with a nonzero status. The data files are read-only inputs. Use a fresh checkout for a clean run.

| Figure 2 input | Expected result |
|---|---|
| Every cell answerable, budget 3 | Grant with cost 3 |
| Cell (0, 0) unavailable, same budget | OverBudget with minimum cost 4 |
| Same unavailable cell, class-pair credit | Grant with cost 3 |

## Plan a grant

```python
from grants import plan

result = plan(
    left=[1, 1, 2], right=[1, 2],
    k=2, d=2, budget=3,
    trusted=[(0, 1, False)],
    preliminary=[(1, 1, True), (2, 1, True), (2, 2, True)],
)
print(result.status, result.cost, result.rows, result.columns)
# Grant 3 (0, 2) (0, 1)
```

- Each list maps records to **local identity classes**. Both sides can use the same integer labels. In this example rows 0 and 1 represent the same entity.
- `trusted` contains physical (row index, column index, answer) triples. Indices start at zero. These answers constrain the feasible matchings.
- `credit_cells` lists positions of past checks eligible for credit. It defaults to the positions in `trusted`. Pass a separate list to set billing independently of the trusted answers.
- `credit_mode` is `"exact-record"` (the default), `"class-pair"`, or `"none"`. Exact-record credit applies to the listed cells. Class-pair credit applies to all copies of each listed class pair. With `"none"`, all selected crossings are billed. Existing calls with `class_credit=True` still select class-pair credit.
- `preliminary` contains logical (left class, right class, prediction) triples. Each class pair has at most one preliminary judgment. The allowance `d` bounds unit-cost errors, including errors on pairs fixed by trusted evidence.
- `candidates` optionally restricts possible matches to a set of class pairs. `blocked` lists physical cells unable to answer. Unavailable cells still count toward the bill if their row and column are chosen.
- `Grant` returns one optimal pair of record lists. `Yes` and `No` mean that the existing evidence already decides the threshold. `Conflict` signals inconsistent evidence. `Unavailable` identifies a necessary identity pair with no answerable copy. `OverBudget` reports the minimum cost.
- The guarantee assumes correct local classes, reliable new replies and a true matching within the error allowance. It concerns authorization before observing new replies.

[grants/residual.py](grants/residual.py) implements the verdict-cost shortcut, minimum-cost flow, direct endpoint extraction for the three margin regimes and the residual distance calculation for masked cells. [grants/planner.py](grants/planner.py) handles evidence, credit and record selection. With every cell answerable, the planner takes one representative of each required class. Only exact-record credits can make the choice of representatives affect the bill. For partial availability, the reference code solves the same objective as the paper's integer program by enumerating row subsets and using a weighted cover dynamic program on the other side. Representative and subset search can be exponential. Use the supplied small grids for the exhaustive checks.

## Reproduce individual results

Run any row independently with `python -B -m checks.MODULE`, replacing `MODULE` with its name below.

| Module | Paper location | What it checks |
|---|---|---|
| [verify_single_grant](checks/verify_single_grant.py) | Algorithm 1, Theorems 1–2, Table S12 | Compares planner outputs with independent reply grouping and checks the three credit modes. Covers all 256 labeled 2 × 2 graphs, 90 unmasked and 1,358 masked minima, and 385 complete pair omissions. |
| [reproduce](checks/reproduce.py) | Tables II and S14, Fig. S2 | Recomputes 360 single- and double-grant minima on 30 KISTI tasks at three error allowances. Exports `results/budget.csv`. |
| [verify_abt](checks/verify_abt.py) | Supplement III-A and IV-E, Table S14 | Recomputes the two objectives under both grant shapes on 1,020 eligible Abt–Buy conditions. |
| [table_iv](checks/table_iv.py) | Table IV(a–c) | Recomputes grant choices, minimum costs, replay decisions and read counts for 483 tasks at budgets 4, 8 and 12. Checks the planner against enumeration and writes `results/table_iv.csv`. |
| [check_criterion](checks/check_criterion.py) | Section V-B, Supplement II-C | Compares certification, counting and identification by exhaustive grouping on KISTI and tests the counting criterion on 14,733 small graph conditions. |
| [check_count_lemma](checks/check_count_lemma.py) | Lemma S1 | Tests near-maximum matching recovery on 4 × 4 graphs and count-to-identification implications on weighted 3 × 3 graphs. |
| [verify_lemma_s2](checks/verify_lemma_s2.py) | Lemma S2 | Enumerates the one- and two-grant costs for 20 small instances of the construction. |
| [summarize_timings](checks/summarize_timings.py) | Fig. 7 and Table S6 | Rebuilds four CSV files under `results/timing/` and checks them against the archived figure and table values. |

For KISTI task 21 at threshold 3 and allowance 3, the expected costs for threshold certification and exact counting are **10 and 10** with one grant, **7 and 9** with up to two grants and no extra fee. A budget of eight admits only the verdict in the second setting. Across 90 conditions, crossings erase the advantage in 17 conditions from 14 tasks, and fee-free splitting restores it in all 17. Those conditions reuse the same 30 tasks.

## Scope and provenance

These are simulated approval experiments. The public implementation is a self-contained reference version of the planner. The original timing measurements used separate experimental implementations. The timing module summarizes archived runs, including the batch and Z3 comparisons. It does not time this code. For Table IV, the initial orders are fixed, while grant selection and stopping are recomputed. The simulated reply mask is used only for replay and hindsight.

The release starts from [processed task inputs and archived measurements](data/README.md). The one- and two-grant scripts enumerate plans for the supplied benchmark tasks. The public `plan` function handles a single grant. Raw record preparation, model training, regeneration of scheduling ranks, fresh solver benchmarks and other paper experiments are outside this release.
