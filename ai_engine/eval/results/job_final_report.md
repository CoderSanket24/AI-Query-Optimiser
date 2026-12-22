# Final JOB evaluation

On 2026-12-22 UTC the two paths returned identical complete output for **109 of 113 queries**. The optimizer applied an alternative to 34 matched queries. The guard suspended 19 profiles after execution.

Across matched requests, total client time changed from **669.43 s** to **628.35 s** (-6.14%). The geometric mean of the paired time ratios was **1.076×** with a 95% template bootstrap interval of 0.992–1.170×.

Among matched alternatives, 28 were faster, 2 were within 5% and 4 were slower. The interval includes parity, so this run does not establish a consistent overall advantage.

## End-to-end measurements

PG denotes the PostgreSQL baseline through the same middleware. Opt includes model selection, guard checks, the database read and feedback. Values above 1× favor the optimizer. Total time gives expensive queries greater weight. The geometric mean weights each log ratio equally.

| Group | Pairs | PG total s | Opt total s | PG median ms | Opt median ms | PG p95 ms | Opt p95 ms | GM | Faster / similar / slower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| All | 109 | 669.43 | 628.35 | 4901.0 | 3664.0 | 18871.7 | 17345.0 | 1.076× | 34 / 33 / 42 |
| PPO | 4 | 19.28 | 9.78 | 5295.0 | 2759.4 | 5793.3 | 3205.7 | 2.073× | 4 / 0 / 0 |
| Search | 21 | 172.15 | 122.62 | 7078.0 | 4032.5 | 11514.6 | 17246.6 | 1.562× | 19 / 1 / 1 |
| Cardinality | 9 | 52.41 | 68.62 | 3210.6 | 3498.3 | 18871.7 | 32678.9 | 1.037× | 5 / 1 / 3 |
| Default | 75 | 425.58 | 427.32 | 3819.1 | 3975.9 | 22254.1 | 15819.8 | 0.940× | 6 / 31 / 38 |
| PostgreSQL first | 55 | 359.80 | 306.92 | 4838.5 | 3498.3 | 22300.7 | 21905.6 | 1.171× | 21 / 24 / 10 |
| Optimizer first | 54 | 309.63 | 321.43 | 5041.2 | 4625.6 | 14445.6 | 17345.0 | 0.987× | 13 / 9 / 32 |

The last two groups split the same pairs by request order. Default means that the guard kept PostgreSQL. Timing differences in that group include caching, system load and middleware overhead. They provide no evidence of a better join order. Only PPO represents direct policy choices.

Request order matters. The two order groups contain different queries and can also differ in cache state. Repeat both orders for every query to isolate that effect.

## Where time went

| Median stage in ms | PG | Opt |
|---|---:|---:|
| Pool wait | 0.007 | 0.008 |
| Plan selection | — | 125.694 |
| First JDBC batch | 4841.060 | 3397.538 |
| Fetch and decode | 0.037 | 0.036 |
| JDBC total | 4841.145 | 3397.578 |
| Feedback | — | 16.822 |
| Middleware total | 4895.142 | 3659.207 |
| Client round trip | 4900.981 | 3664.038 |

JDBC includes both batch and fetch intervals. Handler time includes JDBC. The client timer ends after decoding JSON through the local proxy. Overlapping intervals cannot be added. Selection covers extraction, filtered row estimation, inference HTTP time and the guard.

## Interpretation and limits

- Each query ran once per mode after one separate warm-up pair. The seeded schedule alternates which path runs first. Cache state was shared across requests. Check the two order groups for sensitivity.
- Faster and slower mean a change of more than 5% relative to PG. This descriptive band is not a significance test. The p95 uses the nearest rank. The interval resamples whole JOB templates 10,000 times and cannot measure run-to-run noise.
- The workload includes queries used in training or calibration. It measures the deployed policy on this workload. Generalization to unseen SQL and large result transfers remains untested. JOB uses small aggregate outputs.
- Exact equality covers ordered labels, types, nulls and cell text. Unmatched, failed and preview pairs remain listed and are excluded from paired statistics. No retries replace original measurements.
- The earlier 56-query study and offline plan-selection measurements used different timing boundaries.

See the [run instructions](../README.md#final-job-benchmark) and [machine-readable results](job_final.json).

## All queries

Times are client milliseconds. A suspension changes the next eligible request. The current measurement stays in its original group.

| JOB | First | Plan | PG ms | Opt ms | Output | Guard |
|---|---|---|---:|---:|---|---|
| 1a | optimized | Default | 613.9 | 817.7 | matched | unprofiled |
| 1b | postgres | Default | 435.8 | 612.6 | matched | unprofiled |
| 1c | optimized | Default | 498.3 | 677.5 | matched | unprofiled |
| 1d | postgres | Default | 524.9 | 688.1 | matched | unprofiled |
| 2a | postgres | Cardinality | 1135.0 | 786.7 | matched | measured_faster |
| 2b | postgres | Cardinality | 1244.9 | 765.2 | matched | measured_faster |
| 2c | postgres | Cardinality | 877.3 | 632.6 | matched | measured_faster |
| 2d | optimized | Default | 1248.6 | 1336.6 | matched | unprofiled |
| 3a | postgres | Default | 3150.8 | 3211.0 | matched | unprofiled |
| 3b | postgres | Default | 5585.5 | 2681.7 | matched | unprofiled |
| 3c | optimized | Default | 2321.1 | 2391.8 | matched | unprofiled |
| 4a | optimized | Default | 574.9 | 730.3 | matched | unprofiled |
| 4b | optimized | Default | 474.9 | 633.5 | matched | unprofiled |
| 4c | postgres | Default | 726.3 | 771.7 | matched | unprofiled |
| 5a | optimized | Default | 2005.9 | 918.8 | matched | unprofiled |
| 5b | postgres | Default | 939.5 | 944.4 | matched | unprofiled |
| 5c | postgres | Default | 2423.9 | 2637.8 | matched | unprofiled |
| 6a | optimized | Default | 2854.4 | 4532.1 | matched | unprofiled |
| 6b | postgres | Default | 3003.8 | 3127.4 | matched | unprofiled |
| 6c | postgres | Default | 2877.3 | 2912.4 | matched | unprofiled |
| 6d | postgres | Search | 6733.0 | 4733.6 | matched | measured_faster (suspended) |
| 6e | optimized | Default | 2837.1 | 3161.6 | matched | unprofiled |
| 6f | postgres | Default | 7240.2 | 7010.5 | matched | unprofiled |
| 7a | postgres | Search | 9567.1 | 3591.5 | matched | measured_faster |
| 7b | postgres | Search | 4043.9 | 3227.4 | matched | measured_faster |
| 7c | optimized | Cardinality | 18871.7 | 17345.0 | matched | measured_faster (suspended) |
| 8a | postgres | Default | 2668.5 | 2658.7 | matched | unprofiled |
| 8b | optimized | Default | 4121.4 | 4169.5 | matched | unprofiled |
| 8c | optimized | Default | 12572.2 | 12373.7 | matched | unprofiled |
| 8d | optimized | Default | 8246.2 | 8737.1 | matched | unprofiled |
| 9a | optimized | Default | 4141.1 | 4555.2 | matched | unprofiled |
| 9b | postgres | Default | 2733.8 | 2784.5 | matched | unprofiled |
| 9c | optimized | Default | 4081.9 | 5670.7 | matched | unprofiled |
| 9d | optimized | Default | 6591.5 | 9440.4 | matched | unprofiled |
| 10a | postgres | Default | 3008.9 | 3238.4 | matched | unprofiled |
| 10b | optimized | Default | 5218.9 | 5274.8 | matched | unprofiled |
| 10c | postgres | Default | 7854.5 | 8045.3 | matched | unprofiled |
| 11a | postgres | PPO | 2900.2 | 1055.1 | matched | measured_faster |
| 11b | optimized | PPO | 5044.2 | 2462.8 | matched | measured_faster |
| 11c | optimized | Search | 6535.3 | 1739.1 | matched | measured_faster |
| 11d | postgres | Default | 617.6 | 827.4 | matched | unprofiled |
| 12a | postgres | Default | 2703.1 | 2529.3 | matched | unprofiled |
| 12b | optimized | Default | 2369.0 | 2478.6 | matched | unprofiled |
| 12c | optimized | Default | 2912.0 | 3252.0 | matched | unprofiled |
| 13a | postgres | Search | 10787.8 | 6175.0 | matched | measured_faster (suspended) |
| 13b | optimized | PPO | 5545.8 | 3205.7 | matched | measured_faster (suspended) |
| 13c | postgres | PPO | 5793.3 | 3056.0 | matched | measured_faster (suspended) |
| 13d | optimized | Search | 11514.6 | 17246.6 | matched | measured_faster (suspended) |
| 14a | postgres | Search | 3865.4 | 2875.1 | matched | measured_faster (suspended) |
| 14b | optimized | Cardinality | 3210.6 | 5056.7 | matched | measured_faster (suspended) |
| 14c | postgres | Search | 4797.6 | 2999.4 | matched | measured_faster |
| 15a | postgres | Default | 1953.0 | 2013.3 | matched | unprofiled |
| 15b | optimized | Default | 1758.1 | 2029.6 | matched | unprofiled |
| 15c | postgres | Cardinality | 1981.4 | 1954.7 | matched | measured_faster (suspended) |
| 15d | postgres | Default | 1974.4 | 2024.4 | matched | unprofiled |
| 16a | postgres | Default | 3483.4 | 3559.1 | matched | unprofiled |
| 16b | postgres | Default | 11938.0 | 11906.6 | matched | unprofiled |
| 16c | optimized | Default | 4816.2 | 4990.1 | matched | unprofiled |
| 16d | postgres | Default | 5420.4 | 5396.8 | matched | unprofiled |
| 17a | optimized | Cardinality | 14445.6 | 32678.9 | matched | measured_faster (suspended) |
| 17b | postgres | Search | 10744.7 | 6691.2 | matched | measured_faster |
| 17c | optimized | Search | 7078.0 | 5467.9 | matched | measured_faster |
| 17d | optimized | Search | 7745.0 | 6075.1 | matched | measured_faster |
| 17e | optimized | Default | 10457.9 | 10789.6 | matched | unprofiled |
| 17f | postgres | Default | 22254.1 | 11155.7 | matched | unprofiled |
| 18a | optimized | Default | 25026.3 | 25285.8 | matched | unprofiled |
| 18b | optimized | Default | 5264.6 | 5600.1 | matched | unprofiled |
| 18c | postgres | Default | 15828.9 | 15819.8 | matched | unprofiled |
| 19a | optimized | Default | 5110.5 | 5363.6 | matched | unprofiled |
| 19b | postgres | Default | 35153.6 | 37073.4 | matched | unprofiled |
| 19c | postgres | Default | 8492.2 | 6488.7 | matched | unprofiled |
| 19d | postgres | Cardinality | 40802.9 | timeout | incomplete | measured_faster (suspended) |
| 20a | optimized | Search | 10649.2 | 4696.0 | matched | measured_faster (suspended) |
| 20b | optimized | Cardinality | 5246.4 | 5904.7 | matched | measured_faster (suspended) |
| 20c | postgres | Default | 5975.3 | 4676.6 | matched | unprofiled |
| 21a | optimized | Search | 6658.0 | 3559.7 | matched | measured_faster |
| 21b | optimized | Search | 3247.4 | 2645.2 | matched | measured_faster (suspended) |
| 21c | optimized | Default | 2450.5 | 2597.3 | matched | unprofiled |
| 22a | postgres | Search | 4838.5 | 3706.7 | matched | measured_faster (suspended) |
| 22b | postgres | Default | 3819.1 | 3975.9 | matched | unprofiled |
| 22c | optimized | Search | 7213.5 | 3327.1 | matched | measured_faster |
| 22d | postgres | Cardinality | 5401.1 | 3498.3 | matched | measured_faster (suspended) |
| 23a | postgres | Default | 1725.5 | 1931.1 | matched | unprofiled |
| 23b | optimized | Default | 1747.8 | 2022.3 | matched | unprofiled |
| 23c | optimized | Default | 1811.7 | 2479.1 | matched | unprofiled |
| 24a | postgres | Default | 11403.5 | 11394.3 | matched | unprofiled |
| 24b | optimized | Default | 6262.4 | 6764.9 | matched | unprofiled |
| 25a | postgres | Default | 14067.2 | 13871.3 | matched | unprofiled |
| 25b | optimized | Default | 13117.1 | 14521.3 | matched | unprofiled |
| 25c | optimized | Search | 10946.8 | 9417.4 | matched | measured_faster (suspended) |
| 26a | postgres | Search | 22300.7 | 21905.6 | matched | measured_faster (suspended) |
| 26b | optimized | Default | 4599.7 | 5169.6 | matched | unprofiled |
| 26c | postgres | Search | timeout | 10257.6 | incomplete | measured_faster |
| 27a | postgres | Search | 6264.9 | 4032.5 | matched | measured_faster |
| 27b | postgres | Search | 10485.3 | 3664.0 | matched | measured_faster |
| 27c | postgres | Default | 4901.0 | 4790.0 | matched | unprofiled |
| 28a | optimized | Search | timeout | 4328.6 | incomplete | measured_faster |
| 28b | optimized | Default | 5038.2 | 5550.3 | matched | unprofiled |
| 28c | optimized | Search | 6136.5 | 4846.8 | matched | measured_faster (suspended) |
| 29a | optimized | Default | 13441.9 | 14498.4 | matched | unprofiled |
| 29b | optimized | Default | 6126.6 | 6602.1 | matched | unprofiled |
| 29c | optimized | Search | timeout | 46274.1 | incomplete | measured_faster |
| 30a | postgres | Default | 5261.3 | 5428.2 | matched | unprofiled |
| 30b | postgres | Default | 5292.9 | 5567.8 | matched | unprofiled |
| 30c | optimized | Default | 6224.1 | 6644.7 | matched | unprofiled |
| 31a | postgres | Default | 26464.3 | 25352.4 | matched | unprofiled |
| 31b | postgres | Default | 6033.6 | 6069.5 | matched | unprofiled |
| 31c | postgres | Default | 7179.6 | 7236.0 | matched | unprofiled |
| 32a | optimized | Default | 370.8 | 476.0 | matched | unprofiled |
| 32b | optimized | Default | 385.2 | 648.3 | matched | unprofiled |
| 33a | optimized | Default | 1037.7 | 1481.9 | matched | unprofiled |
| 33b | optimized | Default | 808.5 | 1088.1 | matched | unprofiled |
| 33c | postgres | Default | 926.5 | 1154.8 | matched | unprofiled |
