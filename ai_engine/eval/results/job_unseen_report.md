# Experiment 1 · PPO on held-out JOB templates

Five models proposed orders for **113 queries across 33 templates**. Each model saw only other templates during JOB training. Every decision was fixed before timing began.

The offline cost check admitted **32** changes, rejected 57 on cost and found 24 unchanged plans. Of the admitted changes, 32 had four complete reads with matching output. Another 79 queries completed one shared PostgreSQL read.

**0 output mismatches.** 2 queries had at least one timeout (28a, 29c).

### What did the training update change?

Compared with the pre-JOB B2 policy on identical features, training changed 14 of 113 proposed orders. Of the 32 admitted proposals, 1 differed from B2. This post-run check compares orders only. It cannot isolate the latency benefit of the training update.

## Paired read latency

| Scope | Queries | PG total s | Policy total s | Change in time | Geometric mean | 95% interval | Changed only, faster / similar / slower |
|---|---:|---:|---:|---:|---:|---:|---:|
| Policy including shared defaults | 111 | 286.49 | 295.06 | +2.99% | 0.915× | 0.829–0.982× | 2 / 1 / 29 |
| Changed plans only | 32 | 36.81 | 45.38 | +23.29% | 0.734× | 0.565–0.917× | 2 / 1 / 29 |

A positive change means more time. Ratios divide PostgreSQL by policy time. Above 1× favors the policy. Totals sum one median per query. Faster and slower require more than a 5% difference. Shared defaults add the same measured time to both totals and count as neither wins nor comparisons of separate results.

On the same 32 complete changed queries, the geometric mean was 0.757× with PostgreSQL first and 0.704× with PPO first. Cache state can affect both.

More than 5% faster in both orders — 11a.

## Split audit

| Fold | Held-out templates | Train IDs | Usable rewards | Nonzero rewards | Test IDs | Changed | Matched changes |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | 9, 10, 12, 17, 25, 26 | 91 | 67 | 18 | 22 | 6 | 6 |
| 2 | 2, 3, 6, 20, 21, 30 | 91 | 65 | 23 | 22 | 8 | 8 |
| 3 | 7, 8, 11, 15, 23, 24, 31 | 90 | 67 | 15 | 23 | 8 | 8 |
| 4 | 1, 13, 14, 19, 27, 28, 32 | 90 | 66 | 21 | 23 | 3 | 3 |
| 5 | 4, 5, 16, 18, 22, 29, 33 | 90 | 67 | 15 | 23 | 7 | 7 |

## Interpretation

- This isolates the offline PPO proposal plus its original 1.24 cost cutoff. The live measured guard requires an exact profile and keeps PostgreSQL on a cold query. Search and cardinality profiles were excluded. This experiment cannot establish a cold-start service speedup.
- These are fresh measurements on the same IMDb database. Templates were unseen by the model that predicted them. The research team had already studied JOB. This is grouped cross-validation on a known benchmark, with no independent test of transfer to another database.
- Each changed query ran in both orders. Time covers the local PostgreSQL driver from execute through fetching the single aggregate row. It excludes feature extraction, inference, the two planning probes, the HTTP stack and output hashing. Do not combine with the live benchmark.
- A 50-second timeout or changed output excludes the entire query from ratios and totals. A timeout has no assigned elapsed time. The 95% descriptive interval resamples complete templates 10,000 times. It does not cover model retraining or all sources of runtime variation.

[Reproduction instructions](../README.md#experiment-1-held-out-job-templates) · [Decisions and raw timings](job_unseen.json)

## Individual decisions

A dash denotes an unavailable median or a shared default with no second read. The cost ratio is the estimate for the proposed plan divided by the default estimate.

| JOB | Fold | Decision | Order vs B2 | Cost ratio | PG ms | PPO ms | Result |
|---|---:|---|---|---:|---:|---:|---|
| 1a | 4 | ppo | same | 1.191 | 253.9 | 432.8 | matched |
| 1b | 4 | cost_veto | same | 5.048 | 188.4 | — | shared |
| 1c | 4 | cost_veto | same | 1.321 | 238.2 | — | shared |
| 1d | 4 | cost_veto | same | 1.678 | 209.6 | — | shared |
| 2a | 2 | ppo | same | 1.210 | 390.5 | 616.0 | matched |
| 2b | 2 | ppo | same | 1.210 | 433.8 | 625.9 | matched |
| 2c | 2 | ppo | same | 1.210 | 404.1 | 620.1 | matched |
| 2d | 2 | ppo | same | 1.210 | 534.6 | 744.1 | matched |
| 3a | 2 | ppo | same | 1.214 | 1302.2 | 1758.4 | matched |
| 3b | 2 | ppo | same | 1.109 | 1354.7 | 1177.7 | matched |
| 3c | 2 | cost_veto | changed | 1.789 | 955.4 | — | shared |
| 4a | 5 | ppo | same | 1.064 | 304.5 | 324.5 | matched |
| 4b | 5 | ppo | same | 1.042 | 246.4 | 264.7 | matched |
| 4c | 5 | ppo | same | 1.103 | 323.8 | 386.7 | matched |
| 5a | 5 | ppo | same | 1.002 | 167.6 | 1227.3 | matched |
| 5b | 5 | ppo | same | 1.001 | 148.5 | 865.0 | matched |
| 5c | 5 | ppo | same | 1.225 | 811.3 | 1319.8 | matched |
| 6a | 2 | cost_veto | same | 2.565 | 1417.9 | — | shared |
| 6b | 2 | cost_veto | same | 2.565 | 1456.6 | — | shared |
| 6c | 2 | cost_veto | same | 2.565 | 1194.8 | — | shared |
| 6d | 2 | cost_veto | same | 2.559 | 2899.7 | — | shared |
| 6e | 2 | cost_veto | same | 2.564 | 1485.8 | — | shared |
| 6f | 2 | cost_veto | same | 2.563 | 3241.6 | — | shared |
| 7a | 3 | cost_veto | same | 1.390 | 6306.1 | — | shared |
| 7b | 3 | cost_veto | same | 1.390 | 2845.9 | — | shared |
| 7c | 3 | cost_veto | same | 5.910 | 5088.1 | — | shared |
| 8a | 3 | ppo | same | 1.021 | 1164.0 | 1321.9 | matched |
| 8b | 3 | ppo | same | 1.016 | 1078.7 | 1280.5 | matched |
| 8c | 3 | cost_veto | same | 3.858 | 4403.3 | — | shared |
| 8d | 3 | cost_veto | same | 3.858 | 2686.4 | — | shared |
| 9a | 1 | ppo | changed | 1.111 | 1929.3 | 2230.4 | matched |
| 9b | 1 | ppo | same | 1.071 | 1420.8 | 1616.0 | matched |
| 9c | 1 | ppo | same | 1.127 | 2232.8 | 2418.5 | matched |
| 9d | 1 | cost_veto | same | 1.330 | 3818.5 | — | shared |
| 10a | 1 | ppo | same | 1.049 | 1576.6 | 1728.2 | matched |
| 10b | 1 | ppo | same | 1.092 | 1197.4 | 1953.4 | matched |
| 10c | 1 | ppo | same | 1.097 | 2214.6 | 2426.9 | matched |
| 11a | 3 | ppo | same | 1.120 | 2488.7 | 411.8 | matched |
| 11b | 3 | cost_veto | same | 3.160 | 5427.9 | — | shared |
| 11c | 3 | ppo | same | 1.160 | 5709.5 | 6759.0 | matched |
| 11d | 3 | ppo | same | 1.160 | 308.3 | 537.6 | matched |
| 12a | 1 | cost_veto | changed | 1.243 | 906.7 | — | shared |
| 12b | 1 | cost_veto | changed | 2.161 | 636.4 | — | shared |
| 12c | 1 | cost_veto | changed | 1.359 | 1213.6 | — | shared |
| 13a | 4 | cost_veto | same | 5.687 | 3849.3 | — | shared |
| 13b | 4 | cost_veto | changed | 4.994 | 2085.4 | — | shared |
| 13c | 4 | cost_veto | changed | 4.982 | 2094.9 | — | shared |
| 13d | 4 | cost_veto | changed | 5.110 | 5848.6 | — | shared |
| 14a | 4 | cost_veto | same | 2.573 | 1592.0 | — | shared |
| 14b | 4 | cost_veto | same | 2.548 | 1210.6 | — | shared |
| 14c | 4 | cost_veto | same | 2.579 | 1787.5 | — | shared |
| 15a | 3 | same_plan | same | 1.000 | 901.2 | — | shared |
| 15b | 3 | same_plan | same | 1.000 | 835.9 | — | shared |
| 15c | 3 | same_plan | same | 1.000 | 906.7 | — | shared |
| 15d | 3 | same_plan | same | 1.000 | 1013.6 | — | shared |
| 16a | 5 | cost_veto | same | 2.471 | 1878.1 | — | shared |
| 16b | 5 | cost_veto | same | 2.472 | 5438.0 | — | shared |
| 16c | 5 | cost_veto | same | 2.473 | 2576.8 | — | shared |
| 16d | 5 | cost_veto | same | 2.472 | 2570.2 | — | shared |
| 17a | 1 | cost_veto | same | 2.500 | 5162.3 | — | shared |
| 17b | 1 | cost_veto | same | 2.500 | 4854.8 | — | shared |
| 17c | 1 | cost_veto | same | 2.500 | 3186.5 | — | shared |
| 17d | 1 | cost_veto | same | 2.500 | 4116.0 | — | shared |
| 17e | 1 | cost_veto | same | 2.502 | 4285.8 | — | shared |
| 17f | 1 | cost_veto | same | 2.500 | 7333.6 | — | shared |
| 18a | 5 | cost_veto | same | 1.372 | 2342.7 | — | shared |
| 18b | 5 | ppo | same | 1.236 | 2342.0 | 3421.1 | matched |
| 18c | 5 | cost_veto | same | 1.438 | 4115.2 | — | shared |
| 19a | 4 | cost_veto | changed | 1.382 | 2925.3 | — | shared |
| 19b | 4 | cost_veto | changed | 1.242 | 2191.9 | — | shared |
| 19c | 4 | cost_veto | changed | 1.409 | 3164.9 | — | shared |
| 19d | 4 | cost_veto | changed | 3.302 | 6605.2 | — | shared |
| 20a | 2 | cost_veto | same | 2.724 | 5965.1 | — | shared |
| 20b | 2 | cost_veto | same | 2.724 | 2604.8 | — | shared |
| 20c | 2 | cost_veto | same | 2.620 | 2585.5 | — | shared |
| 21a | 2 | ppo | same | 1.223 | 2532.5 | 2697.0 | matched |
| 21b | 2 | ppo | same | 1.230 | 1149.7 | 1460.4 | matched |
| 21c | 2 | cost_veto | same | 2.624 | 1021.1 | — | shared |
| 22a | 5 | cost_veto | same | 2.439 | 1717.5 | — | shared |
| 22b | 5 | cost_veto | same | 2.439 | 1533.5 | — | shared |
| 22c | 5 | cost_veto | same | 2.465 | 3216.1 | — | shared |
| 22d | 5 | cost_veto | same | 2.486 | 2139.4 | — | shared |
| 23a | 3 | ppo | same | 1.150 | 818.9 | 1442.2 | matched |
| 23b | 3 | ppo | same | 1.155 | 801.2 | 1378.8 | matched |
| 23c | 3 | ppo | same | 1.150 | 827.8 | 1483.7 | matched |
| 24a | 3 | same_plan | same | 1.000 | 3524.7 | — | shared |
| 24b | 3 | same_plan | changed | 1.000 | 3076.9 | — | shared |
| 25a | 1 | cost_veto | same | 1.280 | 2547.3 | — | shared |
| 25b | 1 | cost_veto | same | 1.280 | 2786.9 | — | shared |
| 25c | 1 | cost_veto | same | 1.431 | 3666.6 | — | shared |
| 26a | 1 | same_plan | same | 1.000 | 9965.7 | — | shared |
| 26b | 1 | same_plan | same | 1.000 | 2605.1 | — | shared |
| 26c | 1 | same_plan | same | 1.000 | 26067.3 | — | shared |
| 27a | 4 | same_plan | same | 1.000 | 4773.1 | — | shared |
| 27b | 4 | same_plan | same | 1.000 | 7426.8 | — | shared |
| 27c | 4 | same_plan | same | 1.000 | 1164.0 | — | shared |
| 28a | 4 | same_plan | changed | 1.000 | — | — | timeout |
| 28b | 4 | same_plan | same | 1.000 | 1372.9 | — | shared |
| 28c | 4 | same_plan | same | 1.000 | 1869.2 | — | shared |
| 29a | 5 | same_plan | same | 1.000 | 4329.4 | — | shared |
| 29b | 5 | same_plan | same | 1.000 | 2553.3 | — | shared |
| 29c | 5 | same_plan | same | 1.000 | — | — | timeout |
| 30a | 2 | same_plan | same | 1.000 | 2702.7 | — | shared |
| 30b | 2 | same_plan | same | 1.000 | 2716.5 | — | shared |
| 30c | 2 | same_plan | same | 1.000 | 3026.0 | — | shared |
| 31a | 3 | cost_veto | same | 1.323 | 3434.4 | — | shared |
| 31b | 3 | cost_veto | same | 1.304 | 2732.1 | — | shared |
| 31c | 3 | cost_veto | same | 1.436 | 3575.9 | — | shared |
| 32a | 4 | ppo | same | 1.000 | 157.2 | 154.2 | matched |
| 32b | 4 | ppo | same | 1.000 | 183.6 | 296.9 | matched |
| 33a | 5 | same_plan | same | 1.000 | 518.1 | — | shared |
| 33b | 5 | same_plan | same | 1.000 | 409.8 | — | shared |
| 33c | 5 | same_plan | same | 1.000 | 560.0 | — | shared |
