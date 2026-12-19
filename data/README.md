# Data guide and attribution

All grants and budgets in this repository are simulated. The files contain local class labels, bit patterns, orders, expected numbers and elapsed times. They omit names of individuals, paper titles, text features, raw catalog rows and external record identifiers. Task indices locate examples within the experiments. They are not identifiers for entities and should not be joined across files.

## Input sources

- **Author linkage.** The KISTI conditions use the KISTI portion of [S2AND](https://github.com/allenai/S2AND/blob/main/docs/data.md), Subramanian et al., *S2AND: A Benchmark and Evaluation System for Author Name Disambiguation* (2021). This work contains information from S2AND made available under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). See the [dataset licensing statement](https://github.com/allenai/S2AND/blob/main/README.md#licensing). The fixtures retain local groupings and simulated evidence. Predicted judgments are frozen model outputs.
- **Product linkage.** Abt–Buy comes from the [Leipzig entity resolution benchmarks](https://pubs.dbs.uni-leipzig.de/research/projects/benchmark-datasets-for-entity-resolution). See [Köpcke, Thor and Rahm, PVLDB 2010](https://doi.org/10.14778/1920841.1920904). The study restricted the reference linkage to one-to-one components. The files encode abstract tasks derived from these components. The original product database and source-to-target identifier map are excluded.
- **Electoral and legislative linkage.** The task construction in Supplement II-A uses [New Zealand election results](https://www.electionresults.govt.nz/electionresults_2023/successful-candidates.html), [Australian Electoral Commission results](https://results.aec.gov.au/31496/Website/Downloads/HouseMembersElectedDownload-31496.csv), [U.S. House roll calls](https://clerk.house.gov/Votes/201795) and [Voteview](https://voteview.com/articles/data_help_members). Only derived task structures and simulated replies are included.

The repository does not grant a license to third-party source databases. Consult the respective providers for access and reuse terms.

## File formats

Physical positions on each 4 × 6 grid use zero-based row-major indices. Position `6*i + j` corresponds to row `i`, column `j`. In a bitmask, the least significant bit is position zero.

| File | Contents |
|---|---|
| [kisti.json](kisti.json) | The fixed 30-task evaluation cohort. Each task has two local class vectors, four trusted replies and up to eight preliminary predictions. Unused reference labels and the other 11 evaluation tasks were removed. Eligibility is fixed as described in Supplement II-A. |
| [kisti_costs.csv](kisti_costs.csv) | Expected costs. D denotes threshold certification, C exact counting and I identification. The suffix 1 or 2 is the maximum number of simultaneous grants. The allowance is d and the boundary margin is h. |
| [masks.csv](masks.csv) and [omissions.csv](omissions.csv) | Masked cells with expected costs, and whole-pair omissions with feasibility indicators at d = 1. |
| [products.json](products.json) | 258 eligible product grids. Only trusted bits, preliminary decisions and conditions are retained. Each condition has fields [d, number of feasible matchings, D1, C1, D2, C2]. Costs are checked after solving. |
| [policy_tasks.json](policy_tasks.json) | Three groups of 87, 135 and 261 tasks, shuffled within each group. Local class indices, trusted replies, simulated reply masks and five read orders are supplied. The selector has no access to the simulated reply mask. |
| [timing/](timing/) | Archived cold starts, stress completion status, warm samples, two order-balanced runs and four target CSV files. Public trial identifiers were replaced by sequential indices. The runner never treats local elapsed time as a paper result. |

The 135 author tasks in Table IV use trusted replies only. The 30 tasks in Table II form a separate fixed cohort drawn from the 41 descriptive evaluation tasks after the 94-task calibration split. The three allowances for each task are repeated conditions. The post hoc product conditions also reuse grids.

## Policy implementations

Table IV uses one-round adaptations of [progressive entity matching schedules](https://doi.org/10.1145/3709715), [value of information](https://doi.org/10.1145/1376616.1376701), [EC²](https://proceedings.neurips.cc/paper/2010/hash/1e6e0a04d20f50967c64dac2d639a577-Abstract.html) and [group-based query selection](https://doi.org/10.1109/TIT.2011.2169296). Scores refer to the joint replies to a grant. Threshold and All matchings use different ambiguity objectives. The code implements these adaptations using the frozen orders and evidence specified in the study.
