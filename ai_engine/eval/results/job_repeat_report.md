# Experiment 2 · Repeated JOB benchmark

All eight requests returned the same complete output for **109 of 113** queries. On these queries the average total per round was **725.79 s for PostgreSQL** and **673.54 s for the optimizer** (-7.20%). The 95% template bootstrap interval for the time change was -13.61% to -1.83%. The interval for total time excludes zero on this template sample.

The time change was -9.91% with PostgreSQL first and -3.51% with the optimizer first. Both groups contain the same queries. Shared caches, run order and changes in system load can affect this comparison.

Restricting both experiments to 109 shared query IDs with identical outputs, the time change was -6.14% in the earlier single pass and -7.20% across these four rounds.

## Complete pairs on the common set

PG and Opt both go through the local application. Change measures total Opt time relative to PG. Negative changes and geometric mean speedups (GM) above 1× favor Opt. Totals sum all client requests within a row. The last groups are overlapping breakdowns.

| Group | Pairs | PG s | Opt s | Change | PG median ms | Opt median ms | PG p95 ms | Opt p95 ms | GM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All rounds | 436 | 2903.17 | 2694.15 | -7.20% | 4620.2 | 3764.3 | 22336.6 | 21909.5 | 1.058× |
| Round 1 | 109 | 744.24 | 665.62 | -10.56% | 4823.9 | 3490.1 | 22467.8 | 23712.0 | 1.107× |
| Round 2 | 109 | 694.96 | 672.99 | -3.16% | 4719.6 | 4130.6 | 22698.2 | 21134.3 | 1.019× |
| Round 3 | 109 | 931.15 | 843.79 | -9.38% | 5448.3 | 4280.8 | 28950.8 | 26914.4 | 1.103× |
| Round 4 | 109 | 532.81 | 511.75 | -3.95% | 3518.1 | 3007.2 | 16051.2 | 16191.2 | 1.007× |
| PG first (1 and 3) | 218 | 1675.40 | 1509.41 | -9.91% | 5191.0 | 4059.3 | 23811.3 | 23830.6 | 1.105× |
| Opt first (2 and 4) | 218 | 1227.77 | 1184.73 | -3.51% | 3870.4 | 3677.4 | 20560.6 | 19579.8 | 1.013× |
| All alternatives | 136 | 968.13 | 730.55 | -24.54% | 5515.9 | 3654.3 | 19176.4 | 18120.3 | 1.435× |
| PPO | 16 | 72.42 | 36.54 | -49.54% | 5035.8 | 2470.1 | 6633.4 | 3213.0 | 2.056× |
| Search | 84 | 687.65 | 454.25 | -33.94% | 6715.8 | 3965.4 | 19176.4 | 15058.8 | 1.611× |
| Cardinality | 36 | 208.06 | 239.75 | +15.23% | 3152.7 | 3998.9 | 21731.0 | 21909.5 | 0.933× |
| Default | 300 | 1935.03 | 1963.60 | +1.48% | 3663.5 | 3892.9 | 23276.4 | 23110.6 | 0.921× |
| Default · PG first | 150 | 1111.05 | 1091.61 | -1.75% | 4472.1 | 4174.8 | 25470.2 | 26172.6 | 0.962× |
| Default · Opt first | 150 | 823.98 | 871.99 | +5.83% | 3347.0 | 3724.6 | 21255.3 | 21134.3 | 0.883× |

The 95% interval for GM is 0.978× to 1.151×. Total time gives longer queries more weight. GM weights each paired log ratio equally. Both intervals resample whole JOB templates 10,000 times with seed 1331. All variants and rounds stay together. Four rounds on one machine cannot establish how much timings would vary across machines or days.

## Per-query results

Compare the median of four Opt times with the median of four PG times. A difference of at most 5% counts as similar. The threshold is descriptive.

| Selection | Queries | Faster / similar / slower | Faster in all four rounds |
|---|---:|---|---:|
| All | 109 | 29 / 45 / 35 | 23 |
| Alternative applied in all rounds | 34 | 27 / 1 / 6 | 23 |
| PPO | 4 | 4 / 0 / 0 | 4 |
| Search | 21 | 19 / 0 / 2 | 16 |
| Cardinality | 9 | 4 / 1 / 4 | 3 |
| Default | 75 | 2 / 44 / 29 | 0 |

Default means the guard kept the PostgreSQL plan. Any timing difference here can reflect caching, system load or middleware costs. Only PPO denotes a direct policy choice. Search uses a measured join order and Cardinality uses a row-estimate correction. Mixed indicates a change of method.

## All attempts and exclusions

438 of 452 pairs returned matching complete outputs. All successful outputs agreed within and across rounds for each query.

- PG timed out on 11/452 requests (2.43%).
- Opt timed out on 3/452 requests (0.66%).

Each cell shows PG and Opt in that order, in client seconds. A timeout has no successful result time.

| Excluded JOB | Round 1 | Round 2 | Round 3 | Round 4 |
|---|---|---|---|---|
| 19d | 39.41 / Opt timeout | 14.80 / Opt timeout | 37.58 / Opt timeout | 27.19 / 35.20 |
| 26c | PG timeout / 9.72 | PG timeout / 9.30 | PG timeout / 18.94 | 42.33 / 7.21 |
| 28a | PG timeout / 4.24 | PG timeout / 4.19 | PG timeout / 4.31 | PG timeout / 3.18 |
| 29c | PG timeout / 46.91 | PG timeout / 40.79 | PG timeout / 29.11 | PG timeout / 6.95 |

## Profiles to recheck

- Alternatives more than 5% slower in every round include 14b, 17a.
- Alternatives that timed out include 19d (3/4). Counts cover all four attempts.

Recheck these profiles before reusing them. The experiment leaves the deployed bundle unchanged.

## Median time by stage

On average per round, the change inside JDBC was -69.09 s. All remaining client time changed by +16.84 s. Together these account for the total change.

| Stage | PG ms | Opt ms |
|---|---:|---:|
| Pool wait | 0.008 | 0.007 |
| Selection and guard | — | 112.148 |
| Execute through first JDBC batch | 4568.473 | 3604.705 |
| Remaining fetch and decode | 0.036 | 0.037 |
| JDBC total | 4568.507 | 3604.743 |
| Feedback | — | 16.209 |
| Handler outside JDBC | 45.215 | 185.297 |
| Middleware handler | 4609.385 | 3752.320 |
| Client round trip | 4620.204 | 3764.278 |

The client timer ends after decoding the JSON response. JDBC includes the first batch and subsequent fetch. Handler time includes JDBC. The other handler work includes pool wait and, for Opt, selection and feedback. These overlapping medians cannot be added.

## Scope

- The four rounds ran from 2026-12-26 12:24:45 to 2026-12-26 14:16:44 UTC. Each started a fresh application with the same 12-feature policy and 38 profiles, then warmed each path once outside JOB. The database kept running. Online training was disabled.
- Each round used the same seed 1331 shuffle and the same 50-second statement limit. Timeout and mismatch cases stay outside every timing table. No retries replace measurements.
- The [earlier single pass](job_final_report.md) measured a 6.14% reduction on 109 matching queries. It used one order per query and is excluded from these four rounds. The common sets can differ.
- These known JOB queries return small aggregates. The results do not establish performance on unseen SQL, large result transfers or UI rendering. See [Experiment 1](job_unseen_report.md) for the separate held-out evaluation.

See the [protocol](../README.md#experiment-2-repeated-job-benchmark) and [raw pairs](job_repeat.json).

## Common queries

Each row shows the two four-round medians and the number of individual rounds in each category.

| JOB | Method | PG ms | Opt ms | Change | Faster / similar / slower rounds |
|---|---|---:|---:|---:|---|
| 1a | Default | 590.3 | 708.5 | +20.03% | 0 / 0 / 4 |
| 1b | Default | 421.2 | 614.9 | +45.98% | 0 / 0 / 4 |
| 1c | Default | 485.3 | 621.7 | +28.11% | 0 / 0 / 4 |
| 1d | Default | 435.7 | 621.3 | +42.59% | 0 / 0 / 4 |
| 2a | Cardinality | 980.3 | 805.4 | -17.84% | 3 / 1 / 0 |
| 2b | Cardinality | 1021.3 | 780.6 | -23.56% | 4 / 0 / 0 |
| 2c | Cardinality | 856.3 | 645.2 | -24.65% | 4 / 0 / 0 |
| 2d | Default | 1100.0 | 1223.2 | +11.20% | 0 / 1 / 3 |
| 3a | Default | 3733.2 | 3789.4 | +1.51% | 1 / 3 / 0 |
| 3b | Default | 3308.7 | 3387.3 | +2.38% | 1 / 3 / 0 |
| 3c | Default | 3782.4 | 3970.2 | +4.97% | 0 / 2 / 2 |
| 4a | Default | 591.8 | 719.6 | +21.60% | 0 / 0 / 4 |
| 4b | Default | 474.4 | 610.3 | +28.64% | 0 / 0 / 4 |
| 4c | Default | 605.7 | 836.1 | +38.03% | 0 / 0 / 4 |
| 5a | Default | 1546.6 | 1450.3 | -6.23% | 2 / 0 / 2 |
| 5b | Default | 879.1 | 1043.8 | +18.74% | 0 / 2 / 2 |
| 5c | Default | 2421.8 | 2510.9 | +3.68% | 1 / 2 / 1 |
| 6a | Default | 2844.9 | 2869.7 | +0.87% | 1 / 1 / 2 |
| 6b | Default | 2917.0 | 3381.9 | +15.94% | 0 / 2 / 2 |
| 6c | Default | 2734.6 | 2876.0 | +5.17% | 0 / 2 / 2 |
| 6d | Search | 6299.8 | 4076.1 | -35.30% | 4 / 0 / 0 |
| 6e | Default | 2775.2 | 2862.2 | +3.14% | 0 / 2 / 2 |
| 6f | Default | 6320.9 | 6540.1 | +3.47% | 0 / 2 / 2 |
| 7a | Search | 8620.3 | 3245.1 | -62.35% | 4 / 0 / 0 |
| 7b | Search | 3799.6 | 3546.1 | -6.67% | 2 / 0 / 2 |
| 7c | Cardinality | 20381.1 | 15878.0 | -22.09% | 4 / 0 / 0 |
| 8a | Default | 2632.7 | 2556.8 | -2.88% | 1 / 0 / 3 |
| 8b | Default | 4031.1 | 4156.0 | +3.10% | 0 / 4 / 0 |
| 8c | Default | 11479.5 | 11600.1 | +1.05% | 0 / 3 / 1 |
| 8d | Default | 7558.7 | 7371.4 | -2.48% | 1 / 2 / 1 |
| 9a | Default | 4109.8 | 4091.6 | -0.44% | 2 / 0 / 2 |
| 9b | Default | 2768.8 | 2744.7 | -0.87% | 1 / 3 / 0 |
| 9c | Default | 4219.7 | 4383.8 | +3.89% | 2 / 0 / 2 |
| 9d | Default | 8027.3 | 6894.6 | -14.11% | 2 / 0 / 2 |
| 10a | Default | 2958.1 | 3025.6 | +2.28% | 0 / 2 / 2 |
| 10b | Default | 4916.3 | 5135.4 | +4.46% | 0 / 2 / 2 |
| 10c | Default | 7040.5 | 7054.9 | +0.20% | 0 / 4 / 0 |
| 11a | PPO | 2761.4 | 1049.8 | -61.98% | 4 / 0 / 0 |
| 11b | PPO | 5017.3 | 2389.5 | -52.37% | 4 / 0 / 0 |
| 11c | Search | 6076.3 | 1647.0 | -72.90% | 4 / 0 / 0 |
| 11d | Default | 584.6 | 834.5 | +42.74% | 0 / 0 / 4 |
| 12a | Default | 2465.6 | 2531.3 | +2.67% | 0 / 2 / 2 |
| 12b | Default | 1519.0 | 1679.0 | +10.54% | 1 / 0 / 3 |
| 12c | Default | 3161.2 | 3135.8 | -0.80% | 1 / 0 / 3 |
| 13a | Search | 10615.4 | 6042.8 | -43.08% | 4 / 0 / 0 |
| 13b | PPO | 5229.9 | 3091.6 | -40.89% | 4 / 0 / 0 |
| 13c | PPO | 5537.3 | 2930.1 | -47.08% | 4 / 0 / 0 |
| 13d | Search | 10867.0 | 11808.4 | +8.66% | 3 / 0 / 1 |
| 14a | Search | 3784.4 | 2945.0 | -22.18% | 4 / 0 / 0 |
| 14b | Cardinality | 3152.7 | 4992.9 | +58.37% | 0 / 0 / 4 |
| 14c | Search | 5289.7 | 3097.4 | -41.44% | 4 / 0 / 0 |
| 15a | Default | 1798.5 | 1947.8 | +8.30% | 0 / 1 / 3 |
| 15b | Default | 1731.6 | 1988.2 | +14.82% | 0 / 0 / 4 |
| 15c | Cardinality | 1873.7 | 1935.5 | +3.30% | 0 / 2 / 2 |
| 15d | Default | 1850.6 | 2013.9 | +8.82% | 0 / 1 / 3 |
| 16a | Default | 3293.6 | 3477.2 | +5.58% | 0 / 2 / 2 |
| 16b | Default | 11214.1 | 11595.0 | +3.40% | 0 / 3 / 1 |
| 16c | Default | 4804.1 | 4987.2 | +3.81% | 0 / 2 / 2 |
| 16d | Default | 5280.5 | 5116.0 | -3.12% | 1 / 3 / 0 |
| 17a | Cardinality | 10492.5 | 20744.7 | +97.71% | 0 / 0 / 4 |
| 17b | Search | 8338.9 | 6072.6 | -27.18% | 4 / 0 / 0 |
| 17c | Search | 6715.8 | 4874.2 | -27.42% | 4 / 0 / 0 |
| 17d | Search | 9174.8 | 5495.6 | -40.10% | 4 / 0 / 0 |
| 17e | Default | 10700.9 | 11177.7 | +4.46% | 2 / 1 / 1 |
| 17f | Default | 9627.8 | 9534.4 | -0.97% | 2 / 0 / 2 |
| 18a | Default | 24164.6 | 23915.2 | -1.03% | 0 / 4 / 0 |
| 18b | Default | 11636.0 | 12164.7 | +4.54% | 1 / 2 / 1 |
| 18c | Default | 13442.2 | 13462.7 | +0.15% | 1 / 3 / 0 |
| 19a | Default | 5400.4 | 5513.9 | +2.10% | 0 / 4 / 0 |
| 19b | Default | 21535.1 | 21517.7 | -0.08% | 1 / 2 / 1 |
| 19c | Default | 5643.6 | 5753.4 | +1.95% | 0 / 3 / 1 |
| 20a | Search | 8534.9 | 4397.6 | -48.48% | 4 / 0 / 0 |
| 20b | Cardinality | 4879.0 | 6098.4 | +24.99% | 0 / 1 / 3 |
| 20c | Default | 4850.1 | 5198.0 | +7.17% | 2 / 0 / 2 |
| 21a | Search | 6513.7 | 3581.4 | -45.02% | 4 / 0 / 0 |
| 21b | Search | 3415.4 | 2441.4 | -28.52% | 4 / 0 / 0 |
| 21c | Default | 5264.1 | 5507.5 | +4.62% | 0 / 2 / 2 |
| 22a | Search | 4446.2 | 3879.0 | -12.76% | 3 / 1 / 0 |
| 22b | Default | 3523.5 | 3697.7 | +4.94% | 0 / 1 / 3 |
| 22c | Search | 7172.2 | 3416.9 | -52.36% | 4 / 0 / 0 |
| 22d | Cardinality | 4987.2 | 6601.3 | +32.36% | 1 / 0 / 3 |
| 23a | Default | 1702.5 | 1875.8 | +10.18% | 0 / 1 / 3 |
| 23b | Default | 1703.9 | 1913.6 | +12.30% | 0 / 0 / 4 |
| 23c | Default | 1995.4 | 2213.9 | +10.95% | 2 / 0 / 2 |
| 24a | Default | 6502.2 | 6744.7 | +3.73% | 0 / 4 / 0 |
| 24b | Default | 6471.8 | 6302.4 | -2.62% | 2 / 0 / 2 |
| 25a | Default | 13653.2 | 13835.3 | +1.33% | 0 / 2 / 2 |
| 25b | Default | 13653.0 | 14095.9 | +3.24% | 0 / 4 / 0 |
| 25c | Search | 15849.1 | 7140.7 | -54.95% | 4 / 0 / 0 |
| 26a | Search | 20509.6 | 18991.5 | -7.40% | 2 / 1 / 1 |
| 26b | Default | 4343.4 | 4529.5 | +4.28% | 0 / 2 / 2 |
| 27a | Search | 7177.4 | 3816.7 | -46.82% | 4 / 0 / 0 |
| 27b | Search | 10135.1 | 3590.0 | -64.58% | 4 / 0 / 0 |
| 27c | Default | 4539.3 | 4763.9 | +4.95% | 0 / 2 / 2 |
| 28b | Default | 4772.7 | 5913.6 | +23.90% | 0 / 1 / 3 |
| 28c | Search | 5468.8 | 8003.6 | +46.35% | 2 / 0 / 2 |
| 29a | Default | 6799.6 | 7103.2 | +4.46% | 2 / 0 / 2 |
| 29b | Default | 5887.7 | 6048.6 | +2.73% | 1 / 1 / 2 |
| 30a | Default | 22265.8 | 22070.3 | -0.88% | 1 / 2 / 1 |
| 30b | Default | 25435.7 | 24936.7 | -1.96% | 1 / 2 / 1 |
| 30c | Default | 20111.2 | 20622.3 | +2.54% | 0 / 3 / 1 |
| 31a | Default | 23458.5 | 25734.8 | +9.70% | 1 / 2 / 1 |
| 31b | Default | 24357.3 | 27351.2 | +12.29% | 0 / 1 / 3 |
| 31c | Default | 22402.2 | 21832.2 | -2.54% | 1 / 2 / 1 |
| 32a | Default | 368.7 | 527.5 | +43.06% | 0 / 0 / 4 |
| 32b | Default | 411.1 | 552.7 | +34.47% | 0 / 0 / 4 |
| 33a | Default | 796.0 | 1025.0 | +28.77% | 0 / 0 / 4 |
| 33b | Default | 787.2 | 985.7 | +25.21% | 0 / 0 / 4 |
| 33c | Default | 938.6 | 1091.9 | +16.33% | 0 / 0 / 4 |
