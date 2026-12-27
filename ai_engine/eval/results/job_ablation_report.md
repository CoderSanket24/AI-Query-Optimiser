# Experiment 3 · Which measured plans contribute to performance?

All five configurations returned identical complete rows for **110 of 113 queries**. Total client time on that set was **827.82 s for PostgreSQL** and **751.25 s for the full hybrid** (-9.25%). The 95% template bootstrap interval for that change was -17.38% to -2.31%. The interval excludes zero for this set of templates.

This comparison tests the reviewed release. A configuration can use only the indicated kinds of previously measured plan. The four optimizer configurations all compute the same PPO proposal and run the guard. Search means a saved alternative join order. Cardinality means a row-estimate hint that lets PostgreSQL choose the join order. PostgreSQL mode skips the model.

## Client time on the same queries

Negative changes and geometric mean speedups (GM) above 1× favor the tested configuration. Faster and slower mean a change of more than 5% versus PostgreSQL. The p95 uses nearest rank.

| Configuration | Total s | Change | Median ms | p95 ms | GM | Faster / similar / slower |
|---|---:|---:|---:|---:|---:|---|
| PostgreSQL | 827.82 | — | 4766.0 | 25160.8 | — | — |
| PPO choices only | 812.97 | -1.79% | 4316.7 | 26127.8 | 0.978× | 16 / 48 / 46 |
| Search choices only | 780.56 | -5.71% | 3714.6 | 25923.5 | 1.009× | 26 / 36 / 48 |
| PPO + search | 753.03 | -9.03% | 3673.3 | 25720.5 | 1.064× | 27 / 48 / 35 |
| Full hybrid | 751.25 | -9.25% | 3711.8 | 24637.2 | 1.063× | 30 / 40 / 40 |

The full hybrid GM has a 95% template interval of 0.980× to 1.155×. Each query has equal weight in the mean log ratio. Long queries contribute more to total time.

## Contribution on queries whose plan changed

Each row compares two actual optimizer requests. The control retains the other components. Only common queries whose executed SQL changed between the two configurations contribute. Variations on unchanged SQL therefore cannot count toward a component's savings.

| Added choice | Control → tested | Queries | Control s | Tested s | Time saved s | Change | Faster / similar / slower |
|---|---|---:|---:|---:|---:|---:|---|
| PPO | Search choices only → PPO + search | 4 | 21.28 | 9.79 | +11.49 | -53.97% | 4 / 0 / 0 |
| Search | PPO choices only → PPO + search | 21 | 169.29 | 128.66 | +40.63 | -24.00% | 18 / 1 / 2 |
| Cardinality | PPO + search → Full hybrid | 7 | 34.95 | 28.43 | +6.52 | -18.65% | 5 / 0 / 2 |

These contrasts use different requests and controls. Their savings cannot be added to obtain the overall difference. Each choice family operates on a different query set.

Of the overall time saved relative to PostgreSQL, +75.69 s came from the 32 changed plans and +0.87 s from the 78 queries that kept the original SQL. The latter difference measures timing variation and overhead.

Adding cardinality corrections saved +6.52 s on the affected queries. The 103 unchanged plans contributed -4.74 s to the comparison, leaving a net saving of +1.78 s across all common queries.

- Search took over 5% longer than its control on 13d, 28c.
- Cardinality took over 5% longer than its control on 15c, 20b.

## Coverage and deadlines

Applied counts include timed-out hints. Every configuration attempted all 113 queries. The last column counts timeouts on queries where PostgreSQL mode succeeded.

| Configuration | Applied | Original SQL | Completed | Timeouts | Timeout rate | New timeouts |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 0 | 113 | 110 | 3 | 2.65% | 0 |
| PPO choices only | 4 | 109 | 110 | 3 | 2.65% | 0 |
| Search choices only | 24 | 89 | 113 | 0 | 0.00% | 0 |
| PPO + search | 28 | 85 | 113 | 0 | 0.00% | 0 |
| Full hybrid | 35 | 78 | 113 | 0 | 0.00% | 0 |

Output disagreements among successful requests occurred on 0 queries. A timeout has no successful latency. One timeout or disagreement excludes that query from all common timing comparisons. Times below are client milliseconds.

| JOB | PG | PPO only | Search only | PPO + search | Full |
|---|---:|---:|---:|---:|---:|
| 26c | timeout (original SQL) | timeout (original SQL) | 10004.4 | 9438.5 | 10558.6 |
| 28a | timeout (original SQL) | timeout (original SQL) | 8523.4 | 8181.1 | 8338.0 |
| 29c | timeout (original SQL) | timeout (original SQL) | 23936.9 | 42993.6 | 19837.4 |

## Timing controls

All five paths ran the original SQL on 78 common queries. Differences there include cache effects, middleware work and system load. The JDBC timer covers execution through fetching and decoding. The client timer also includes the local proxy, middleware, model work where applicable and JSON decoding.

| Configuration | JDBC total s | Other client time s | Median selection ms | Median fetch ms | Original SQL subset total s |
|---|---:|---:|---:|---:|---:|
| PostgreSQL | 822.00 | 5.81 | — | 0.040 | 589.45 |
| PPO choices only | 792.05 | 20.92 | 109.21 | 0.040 | 598.17 |
| Search choices only | 758.82 | 21.74 | 106.06 | 0.039 | 593.33 |
| PPO + search | 730.63 | 22.39 | 112.13 | 0.040 | 579.62 |
| Full hybrid | 727.98 | 23.27 | 110.52 | 0.040 | 588.58 |

## Measurement limits

- Capture ran from 2026-12-27 10:13:29 to 2026-12-27 11:27:03 UTC. Five interleaved passes issued 565 timed requests. Each statement ran once in each configuration. Application state restarted between passes. PostgreSQL kept its caches.
- The reviewed release retains 4 direct PPO choices, 24 alternative orders and 7 row corrections. The earlier four-round evidence informed that review. This experiment measures the updated policy on a known workload. It cannot establish generalization or the value of retraining PPO.
- The intervals use 10,000 bootstrap draws of whole numeric JOB templates with seed 1331. They describe variation across these templates. There is only one timing per configuration per query, and the results do not quantify run-to-run variance.
- Outputs are small aggregates. Timing ends before UI rendering. The original SQL path still passes through the middleware. A 50-second statement limit applied to every configuration.

See the [protocol](../README.md#experiment-3-component-ablation) and [request records](job_ablation.json).

## Common queries

Client milliseconds per configuration. The last column identifies the plan used by the full hybrid.

| JOB | PG | PPO only | Search only | PPO + search | Full | Full method |
|---|---:|---:|---:|---:|---:|---|
| 1a | 594.8 | 780.2 | 699.7 | 751.7 | 742.8 | Default |
| 1b | 425.7 | 595.3 | 576.2 | 601.8 | 600.1 | Default |
| 1c | 505.5 | 658.5 | 672.8 | 654.1 | 602.0 | Default |
| 1d | 451.7 | 565.2 | 596.7 | 634.9 | 533.7 | Default |
| 2a | 1127.4 | 1099.6 | 1087.4 | 1101.3 | 927.9 | Cardinality |
| 2b | 1216.4 | 1161.4 | 1080.2 | 1269.6 | 774.9 | Cardinality |
| 2c | 952.4 | 1052.1 | 1053.0 | 1036.3 | 724.9 | Cardinality |
| 2d | 1166.6 | 1325.0 | 1299.6 | 1207.4 | 1761.7 | Default |
| 3a | 3050.2 | 3069.8 | 2981.7 | 3026.3 | 3179.0 | Default |
| 3b | 1499.9 | 1717.4 | 6096.6 | 1668.1 | 1682.9 | Default |
| 3c | 2157.0 | 2262.7 | 2248.7 | 2181.9 | 2215.2 | Default |
| 4a | 604.3 | 767.2 | 691.7 | 692.5 | 721.3 | Default |
| 4b | 479.4 | 698.6 | 630.9 | 602.2 | 669.1 | Default |
| 4c | 624.0 | 890.4 | 795.2 | 850.5 | 778.5 | Default |
| 5a | 453.3 | 504.6 | 469.8 | 491.1 | 463.7 | Default |
| 5b | 301.8 | 435.8 | 1069.7 | 431.0 | 414.1 | Default |
| 5c | 2152.8 | 2944.2 | 2777.9 | 2894.0 | 2247.1 | Default |
| 6a | 3274.5 | 3094.3 | 3033.0 | 3152.3 | 4470.7 | Default |
| 6b | 3080.1 | 3325.2 | 3294.8 | 3177.8 | 3220.1 | Default |
| 6c | 2913.3 | 3316.5 | 2931.0 | 2886.7 | 3113.4 | Default |
| 6d | 6358.5 | 6466.5 | 4941.3 | 4201.6 | 4131.2 | Search |
| 6e | 3036.4 | 3273.5 | 2943.1 | 3011.3 | 2941.1 | Default |
| 6f | 7074.2 | 7021.5 | 6695.4 | 6851.2 | 7053.4 | Default |
| 7a | 9396.9 | 9161.2 | 4401.7 | 3838.8 | 4656.2 | Search |
| 7b | 5085.2 | 4318.2 | 3424.5 | 4280.4 | 4839.9 | Search |
| 7c | 19868.0 | 19553.8 | 20935.2 | 19276.8 | 14351.0 | Cardinality |
| 8a | 2476.2 | 2757.4 | 2690.1 | 2548.2 | 2692.6 | Default |
| 8b | 4089.8 | 4315.1 | 4335.6 | 4113.0 | 4199.2 | Default |
| 8c | 10958.6 | 11638.1 | 11583.7 | 11368.3 | 12021.5 | Default |
| 8d | 8056.4 | 8144.8 | 8249.7 | 8265.0 | 7969.6 | Default |
| 9a | 3944.8 | 4115.3 | 4565.6 | 4526.0 | 4170.9 | Default |
| 9b | 2595.5 | 2930.6 | 2940.6 | 2895.6 | 2958.4 | Default |
| 9c | 3900.7 | 4403.4 | 4776.3 | 5725.9 | 4115.4 | Default |
| 9d | 13267.9 | 8801.5 | 9613.5 | 9251.0 | 9177.9 | Default |
| 10a | 3027.4 | 2978.5 | 3179.7 | 3034.9 | 3129.9 | Default |
| 10b | 4926.7 | 5234.2 | 5272.7 | 5094.8 | 5103.0 | Default |
| 10c | 7565.4 | 7920.7 | 7761.4 | 7558.9 | 7446.4 | Default |
| 11a | 2966.3 | 990.2 | 2852.0 | 1056.9 | 1065.4 | PPO |
| 11b | 5093.1 | 2539.1 | 5331.9 | 2371.1 | 2425.3 | PPO |
| 11c | 6354.1 | 6450.3 | 1801.2 | 1711.7 | 1702.4 | Search |
| 11d | 591.7 | 755.3 | 784.2 | 826.4 | 854.7 | Default |
| 12a | 2393.6 | 2703.1 | 2535.1 | 2727.9 | 2661.2 | Default |
| 12b | 2426.4 | 2549.7 | 2432.5 | 2403.9 | 2496.2 | Default |
| 12c | 3054.0 | 3122.6 | 3069.1 | 3063.8 | 3202.6 | Default |
| 13a | 10843.9 | 10853.2 | 6370.3 | 6146.3 | 7311.9 | Search |
| 13b | 5644.4 | 3196.9 | 6008.0 | 3349.6 | 3339.0 | PPO |
| 13c | 5731.7 | 3175.4 | 7089.0 | 3017.2 | 3880.6 | PPO |
| 13d | 13032.1 | 10625.3 | 21081.7 | 18147.6 | 13517.2 | Search |
| 14a | 4007.8 | 4132.3 | 3031.4 | 3130.7 | 3259.7 | Search |
| 14b | 3151.8 | 3384.6 | 3404.1 | 3569.6 | 3625.8 | Default |
| 14c | 5054.7 | 5319.1 | 3054.5 | 3132.7 | 3426.9 | Search |
| 15a | 2001.2 | 2080.5 | 2137.1 | 2066.6 | 2041.6 | Default |
| 15b | 1792.7 | 2018.5 | 2006.7 | 2032.0 | 1969.7 | Default |
| 15c | 1931.1 | 2067.9 | 2160.8 | 2053.2 | 2222.5 | Cardinality |
| 15d | 1966.2 | 2126.6 | 2142.9 | 2160.4 | 2238.8 | Default |
| 16a | 3676.9 | 3589.5 | 3637.7 | 3551.2 | 4037.4 | Default |
| 16b | 12336.4 | 11909.3 | 11691.1 | 12340.5 | 11852.2 | Default |
| 16c | 5069.1 | 5052.7 | 5212.8 | 5132.3 | 5210.0 | Default |
| 16d | 5277.7 | 5309.6 | 5449.4 | 5212.9 | 5316.6 | Default |
| 17a | 10112.7 | 10232.1 | 14083.5 | 10078.6 | 10582.0 | Default |
| 17b | 10647.6 | 10602.6 | 6905.9 | 6450.8 | 6527.9 | Search |
| 17c | 7111.9 | 7434.7 | 4888.2 | 4901.1 | 5032.7 | Search |
| 17d | 7179.2 | 7724.1 | 7383.2 | 5652.3 | 5498.6 | Search |
| 17e | 10542.2 | 9588.1 | 10415.5 | 10466.3 | 10343.9 | Default |
| 17f | 25160.8 | 17257.1 | 11219.1 | 10631.0 | 11607.4 | Default |
| 18a | 23040.0 | 21712.7 | 22475.8 | 23960.7 | 21997.1 | Default |
| 18b | 11044.7 | 11720.9 | 11201.2 | 11689.5 | 12322.6 | Default |
| 18c | 12942.5 | 19755.6 | 13282.6 | 13708.8 | 13173.7 | Default |
| 19a | 27979.8 | 28638.6 | 31844.0 | 28742.0 | 35031.7 | Default |
| 19b | 21637.2 | 20808.4 | 21432.8 | 20498.7 | 21150.2 | Default |
| 19c | 35605.6 | 32526.0 | 28798.8 | 30082.3 | 30248.2 | Default |
| 19d | 36746.0 | 42920.6 | 42436.7 | 37611.1 | 38341.6 | Default |
| 20a | 21242.3 | 9377.9 | 4649.0 | 4449.4 | 4530.4 | Search |
| 20b | 5240.0 | 5441.0 | 5384.9 | 5213.8 | 6155.6 | Cardinality |
| 20c | 5714.5 | 5881.9 | 6034.5 | 5688.2 | 7644.8 | Default |
| 21a | 4337.9 | 4641.8 | 3707.0 | 3724.9 | 3568.3 | Search |
| 21b | 2427.1 | 2662.5 | 2594.5 | 2521.1 | 2617.5 | Search |
| 21c | 2447.5 | 2525.4 | 2561.2 | 2496.5 | 2514.8 | Default |
| 22a | 4163.9 | 4271.7 | 3722.2 | 3682.5 | 3558.7 | Search |
| 22b | 3619.3 | 3883.2 | 3645.0 | 3710.1 | 3684.9 | Default |
| 22c | 7816.2 | 7366.0 | 3635.0 | 3635.6 | 3597.3 | Search |
| 22d | 5145.7 | 5229.5 | 5116.2 | 5002.1 | 3276.5 | Cardinality |
| 23a | 1738.8 | 1986.9 | 1924.4 | 1919.3 | 1927.2 | Default |
| 23b | 1799.0 | 2051.4 | 1931.5 | 1999.9 | 1957.5 | Default |
| 23c | 2254.4 | 2535.4 | 2331.7 | 2373.9 | 2496.6 | Default |
| 24a | 7262.7 | 7097.3 | 7325.8 | 7451.7 | 7342.8 | Default |
| 24b | 6958.9 | 6296.8 | 6429.5 | 6307.6 | 6543.8 | Default |
| 25a | 13673.2 | 13294.5 | 13355.6 | 13680.6 | 13503.6 | Default |
| 25b | 13590.6 | 13670.3 | 13780.8 | 14636.0 | 13628.3 | Default |
| 25c | 16240.4 | 14339.2 | 7070.0 | 7313.4 | 8116.6 | Search |
| 26a | 21911.7 | 22884.1 | 15295.4 | 20925.3 | 17095.6 | Search |
| 26b | 5107.3 | 4907.7 | 4896.4 | 4715.7 | 4853.5 | Default |
| 27a | 6085.6 | 6250.5 | 3627.4 | 3695.6 | 3751.8 | Search |
| 27b | 9545.5 | 9660.2 | 3653.2 | 3664.2 | 3738.7 | Search |
| 27c | 2459.7 | 2537.0 | 2718.7 | 2598.5 | 2628.1 | Default |
| 28b | 3402.0 | 3368.5 | 3114.1 | 3350.3 | 3377.2 | Default |
| 28c | 4605.3 | 4746.4 | 13899.2 | 13456.1 | 13047.9 | Search |
| 29a | 7491.3 | 7675.9 | 7808.0 | 7751.9 | 7343.9 | Default |
| 29b | 6395.1 | 6311.4 | 6344.3 | 6392.5 | 6226.9 | Default |
| 30a | 22921.1 | 23841.4 | 24421.3 | 23968.6 | 24637.2 | Default |
| 30b | 26140.3 | 26567.1 | 26340.8 | 25813.5 | 26228.2 | Default |
| 30c | 20691.7 | 22897.8 | 22174.7 | 21580.1 | 20948.3 | Default |
| 31a | 24941.5 | 26127.8 | 25923.5 | 25720.5 | 24395.6 | Default |
| 31b | 27710.8 | 27931.9 | 26866.5 | 27481.6 | 28911.2 | Default |
| 31c | 22511.6 | 22023.6 | 21926.9 | 22866.7 | 22446.3 | Default |
| 32a | 427.0 | 511.4 | 458.4 | 549.0 | 609.6 | Default |
| 32b | 428.9 | 578.3 | 612.1 | 611.7 | 648.8 | Default |
| 33a | 835.6 | 1210.4 | 1094.2 | 1081.8 | 1122.3 | Default |
| 33b | 784.3 | 1025.6 | 1012.0 | 948.4 | 1080.9 | Default |
| 33c | 940.0 | 1185.0 | 1128.0 | 1215.6 | 1175.7 | Default |
