# Cost guard simulation and spill check

Source: `eval/results/dry_run.csv`, `eval/results/raw.csv`, and the plan-matching convention documented in `cost_signal_report.md`. Offline analysis only; no database or services were used. The input CSVs were not modified.

## Method

- For each query, the guard ratio is `agent_greedy hinted cost / query_validation unhinted cost`. The hint is selected when that ratio is at most threshold `c`; otherwise the default is selected with speedup 1.0.
- Measured plan times use `phase=measured`, `hint_reused=False`, one row per `(query_id, plan_id, repeat)`. Physical-plan medians are mapped to hinted orders by fingerprint. If greedy and default fingerprints match, measured speedup is forced to 1.0.
- Speedup is `default median exec_ms / agent_greedy order median exec_ms`. Query-bootstrap intervals use 10,000 resamples of 56 query speedups, percentile 2.5/97.5 bounds, seed 7654321 (the analysis convention).
- Noise-aware outcomes use the existing band `max(5%, 2 × default-plan CV)`: win above `1 + band`, loss below `1/(1 + band)`, tie otherwise. Default CV is sample SD / mean across measured default-plan runs.
- Leave-one-table-set-out selects the threshold with the highest geometric-mean speedup on the other table sets; ties choose the smaller threshold. The selected threshold is applied only to the held-out set.

Coverage: **56 queries**, **224 hinted query/order pairs**, **11 table sets**. Direct measured groups: 236 query/fingerprint plan groups.

## A. Cost guard by threshold

| Threshold c | Geometric-mean speedup | Query-bootstrap 95% CI | Hints used | Worst slowdown | Win / tie / loss (noise-aware) |
|---:|---:|---:|---:|---:|---:|
| 1.00 | 0.9655× | [0.8999, 1.0000] | 37/56 | 7.155× | 0 / 55 / 1 |
| 1.02 | 0.9609× | [0.8914, 1.0000] | 38/56 | 7.155× | 0 / 55 / 1 |
| 1.05 | 0.9592× | [0.8893, 1.0000] | 39/56 | 7.155× | 0 / 55 / 1 |
| 1.10 | 0.9769× | [0.8902, 1.0542] | 43/56 | 7.155× | 1 / 53 / 2 |
| 1.20 | 0.9700× | [0.8841, 1.0472] | 45/56 | 7.155× | 1 / 53 / 2 |
| 1.30 | 0.9700× | [0.8841, 1.0472] | 45/56 | 7.155× | 1 / 53 / 2 |
| 1.50 | 0.9251× | [0.8166, 1.0234] | 48/56 | 10.028× | 1 / 51 / 4 |
| 2.00 | 0.7893× | [0.6749, 0.9113] | 56/56 | 10.028× | 1 / 43 / 12 |

### Leave-one-table-set-out selection

Each row shows the threshold selected from the remaining table sets, then applied to the listed held-out table set.

| Held-out table set | Queries | Selected c | Training geometric mean |
|---|---:|---:|---:|
| `{ci,n}` | 4 | 1.10 | 0.9751× |
| `{mc,cn}` | 4 | 1.10 | 0.9751× |
| `{mk,k}` | 4 | 1.10 | 0.9751× |
| `{t,ci,mk,k}` | 8 | 1.10 | 1.0277× |
| `{t,ci,n}` | 8 | 1.10 | 0.9731× |
| `{t,ci}` | 4 | 1.10 | 0.9751× |
| `{t,mc,cn}` | 4 | 1.10 | 0.9751× |
| `{t,mc}` | 4 | 1.10 | 0.9751× |
| `{t,mk,k}` | 8 | 1.10 | 0.9731× |
| `{t,mk,mc,cn}` | 4 | 1.00 | 0.9629× |
| `{t,mk}` | 4 | 1.10 | 0.9751× |

**Pooled out-of-sample result:**

| Queries | Geometric-mean speedup | Query-bootstrap 95% CI | Hints used | Worst slowdown | Win / tie / loss (noise-aware) |
|---:|---:|---:|---:|---:|---:|
| 56 | 0.9543× | [0.8830, 0.9978] | 41/56 | 7.155× | 0 / 54 / 2 |

### Eight lowest measured agent_greedy speedups at c = 1.10

Sorted by the potential measured agent_greedy speedup before fallback; “guard result” is 1.0 when rejected.

| Query | Agent cost / default cost | Measured speedup | Guard action | Guard result |
|---|---:|---:|---|---:|
| T14-4 | 1.4562 | 0.100× | rejected | 1.000× |
| T09-4 | 0.9967 | 0.140× | used | 0.140× |
| T07-4 | 1.6941 | 0.209× | rejected | 1.000× |
| T04-1 | 1.6398 | 0.279× | rejected | 1.000× |
| T04-2 | 1.6382 | 0.288× | rejected | 1.000× |
| T04-3 | 1.6338 | 0.310× | rejected | 1.000× |
| T04-4 | 1.6238 | 0.317× | rejected | 1.000× |
| T07-1 | 1.6141 | 0.394× | rejected | 1.000× |

## B. Spill check: T03, T13, T14

For each query, the default fingerprint comes from the `default` dry-run row; the fastest hinted order is the lowest measured median among valid hinted orders, ties broken by lower hinted cost and then fingerprint/order. Buffer values use measured, parser-version-2, non-reused direct physical-plan rows, deduplicated by query, fingerprint, and repeat. Counts are medians.

| Query | Plan | Order | Median exec ms | Shared read blocks | Temp read blocks | Temp written blocks |
|---|---|---|---:|---:|---:|---:|
| T03-1 | default | `—` | 374.971 | 52482 | 0 | 0 |
| T03-1 | fastest hinted | `mc t` | 374.971 | 52482 | 0 | 0 |
| T03-2 | default | `—` | 1729.932 | 54644 | 0 | 0 |
| T03-2 | fastest hinted | `t mc` | 463.834 | 54644 | 3771 | 3771 |
| T03-3 | default | `—` | 332.095 | 54077 | 0 | 0 |
| T03-3 | fastest hinted | `mc t` | 332.095 | 54077 | 0 | 0 |
| T03-4 | default | `—` | 2055.495 | 54362 | 0 | 0 |
| T03-4 | fastest hinted | `t mc` | 495.740 | 54080 | 3859 | 3859 |
| T13-1 | default | `—` | 423.942 | 54159 | 0 | 0 |
| T13-1 | fastest hinted | `mc t cn` | 423.942 | 54159 | 0 | 0 |
| T13-2 | default | `—` | 1796.722 | 54442 | 0 | 0 |
| T13-2 | fastest hinted | `t mc cn` | 616.685 | 57903 | 4558 | 4558 |
| T13-3 | default | `—` | 114.396 | 16568 | 0 | 0 |
| T13-3 | fastest hinted | `t mc cn` | 113.123 | 18639 | 0 | 0 |
| T13-4 | default | `—` | 109.965 | 18166 | 0 | 0 |
| T13-4 | fastest hinted | `mc t cn` | 109.965 | 18166 | 0 | 0 |
| T14-1 | default | `—` | 960.988 | 78506 | 0 | 0 |
| T14-1 | fastest hinted | `mk t mc cn` | 941.530 | 78654 | 4449 | 4449 |
| T14-2 | default | `—` | 3504.633 | 78936 | 0 | 0 |
| T14-2 | fastest hinted | `mk t mc cn` | 962.553 | 82324 | 4855 | 4855 |
| T14-3 | default | `—` | 116.307 | 18056 | 0 | 0 |
| T14-3 | fastest hinted | `t mc mk cn` | 112.727 | 18733 | 0 | 0 |
| T14-4 | default | `—` | 112.355 | 18639 | 0 | 0 |
| T14-4 | fastest hinted | `mc t mk cn` | 114.161 | 18542 | 0 | 0 |

**Temp-block pattern:** default plans have non-zero temp blocks for **0/12** queries; fastest hinted plans have non-zero temp blocks for **5/12**. The pattern “slow default spills, fast hinted plan does not” holds for **0/12** queries.
