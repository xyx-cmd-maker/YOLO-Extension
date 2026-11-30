## AMD64 - within-cell mean/median ratio (median over sessions)

| variant | 1 | 4 | 8 | 16 | 32 | 64 | 128 | 300 |
|---|---|---|---|---|---|---|---|---|
| json_greedy | 1.0124 | 1.0105 | 1.0080 | 1.0078 | 1.0082 | 1.0160 | 1.0041 | 1.0057 |
| bin_greedy | 1.1255 | 1.0227 | 1.0090 | 1.0075 | 1.0073 | 1.0068 | 1.0030 | 1.0055 |
| bin_grid | 1.0264 | 1.0141 | 1.0096 | 1.0058 | 1.0055 | 1.0041 | 1.0046 | 1.0025 |

- ratio range 1.0025 to 1.1255; median 1.0077
- largest sd/median: json_greedy n=128 0.030, json_greedy n=300 0.028

- p95/median at n=128 / n=300: json-greedy 1.025/1.044; bin-greedy 1.032/1.039; bin-grid 1.030/1.025

## A78AE - within-cell mean/median ratio (median over sessions)

| variant | 1 | 4 | 8 | 16 | 32 | 64 | 128 | 300 |
|---|---|---|---|---|---|---|---|---|
| json_greedy | 1.0022 | 1.0042 | 1.0038 | 1.0040 | 1.0034 | 1.0023 | 1.0018 | 1.0007 |
| bin_greedy | 1.0044 | 1.0039 | 1.0017 | 1.0033 | 1.0082 | 1.0021 | 1.0009 | 1.0009 |
| bin_grid | 1.0054 | 1.0029 | 1.0022 | 1.0021 | 1.0075 | 1.0021 | 1.0017 | 1.0003 |

- ratio range 1.0003 to 1.0082; median 1.0022
- largest sd/median: json_greedy n=128 0.008, json_greedy n=300 0.004

- p95/median at n=128 / n=300: json-greedy 1.013/1.006; bin-greedy 1.011/1.005; bin-grid 1.011/1.006

## Effect on the published capacity verdicts

A verdict at median-based load $L$ becomes $L \cdot r$ with $r$ = mean/median at that size.

| host | workload | impl | median-based | mean-based | still < 100%? | verdict change |
|---|---|---|---|---|---|---|
| AMD64 | W2 | json | 14.34% | 14.47% | yes | same |
| AMD64 | W2 | bin | 8.26% | 8.30% | yes | same |
| AMD64 | W2 | grid | 5.33% | 5.35% | yes | same |
| AMD64 | W3 | json | 86.20% | 86.61% | yes | same |
| AMD64 | W3 | bin | 66.81% | 67.08% | yes | same |
| AMD64 | W3 | grid | 22.47% | 22.55% | yes | same |
| AMD64 | W4 | json | 242.67% | 244.06% | no | same |
| AMD64 | W4 | bin | 199.40% | 200.50% | no | same |
| AMD64 | W4 | grid | 56.62% | 56.76% | yes | same |
| A78AE | W2 | json | 14.34% | 14.37% | yes | same |
| A78AE | W2 | bin | 8.26% | 8.27% | yes | same |
| A78AE | W2 | grid | 5.33% | 5.34% | yes | same |
| A78AE | W3 | json | 86.20% | 86.32% | yes | same |
| A78AE | W3 | bin | 66.81% | 66.87% | yes | same |
| A78AE | W3 | grid | 22.47% | 22.50% | yes | same |
| A78AE | W4 | json | 242.67% | 242.85% | no | same |
| A78AE | W4 | bin | 199.40% | 199.57% | no | same |
| A78AE | W4 | grid | 56.62% | 56.64% | yes | same |

verdict changes across all 18 cells: **0** (none)

## Effect on Table 4.2 (AMD64 only, since the published table is the AMD64 curve)

| cameras | impl | published (median) | mean-based | shift |
|---|---|---|---|---|
| 5 | json | 297.6 | 295.9 | -1.7 |
| 5 | bin | >300 | >300 | n/a |
| 5 | grid | >300 | >300 | n/a |
| 6 | json | 262.4 | 261.0 | -1.4 |
| 6 | bin | >300 | >300 | n/a |
| 6 | grid | >300 | >300 | n/a |
| 8 | json | 218.3 | 217.2 | -1.1 |
| 8 | bin | 250.2 | 249.0 | -1.2 |
| 8 | grid | >300 | >300 | n/a |
| 12 | json | 174.2 | 173.4 | -0.8 |
| 12 | bin | 199.8 | 199.0 | -0.8 |
| 12 | grid | >300 | >300 | n/a |

The thresholds move by the same ratio, so the *ordering* and every '>300' cell are
unchanged; only the numbers move.
