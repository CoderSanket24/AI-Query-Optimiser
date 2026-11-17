# Join-order evaluation summary

**Workload note:** Workload parameters were chosen by calibrating the default plan only.

**Note:** Checkpoint under test was trained on other queries; train/test labels are not meaningful.

Measured rows with fingerprints: 3254; paired query-arm medians: 448.
Checkpoint train_count: agent=1176.
All comparisons use hint-used rows only. Same-plan cases are forced ties because measurements are reused by physical plan.
The ±5% tie band is smaller than the noise floor when the median default-plan CV exceeds 0.05.
Shared-buffer summaries ignore raw rows without buffer_parser_version=2; rerun measurements to populate corrected counters.

## agent_greedy vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7893 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6749, 0.9113] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.6271, 0.9627] | 56/14 |
| Win / tie / loss (+/-5% band only) | 1 / 39 / 16 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 43 / 12 | 56/14 |
| Same-plan query pairs tied by construction | 36 | 56/14 |
| Same-plan hint variants tied by construction | 36/56 | 56/14 |
| Worst single-query slowdown | 10.0282x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 168329.384 ms | 56/14 |
| Median / P95 / P99 arm time | 559.196 / 13177.019 / 13591.724 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000707626; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5155 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3619, 0.7294] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 16 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 12 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 10.0282x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 139013.641 ms | 20/5 |
| Median / P95 / P99 arm time | 4321.391 / 13568.671 / 13612.473 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000707626; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7981 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6593, 0.9364] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 0 / 17 / 7 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 20 / 4 | 24/6 |
| Same-plan query pairs tied by construction | 16 | 24/6 |
| Same-plan hint variants tied by construction | 16/24 | 24/6 |
| Worst single-query slowdown | 3.5824x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 88407.454 ms | 24/6 |
| Median / P95 / P99 arm time | 2571.726 / 12999.133 / 13139.628 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 8; templates: 2.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5084 | 8/2 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3433, 0.7486] | 8/2 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 8/2 |
| Win / tie / loss (+/-5% band only) | 0 / 1 / 7 | 8/2 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 4 / 4 | 8/2 |
| Same-plan query pairs tied by construction | 0 | 8/2 |
| Same-plan hint variants tied by construction | 0/8 | 8/2 |
| Worst single-query slowdown | 3.5824x | 8/2 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 8/2 |
| Total time (sum of per-query arm medians) | 67142.644 ms | 8/2 |
| Median / P95 / P99 arm time | 8347.704 / 13127.210 / 13156.187 ms | 8/2 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 8/2 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.5 | 8/2 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7827 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6189, 0.9671] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.5891, 0.9697] | 32/8 |
| Win / tie / loss (+/-5% band only) | 1 / 22 / 9 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 23 / 8 | 32/8 |
| Same-plan query pairs tied by construction | 20 | 32/8 |
| Same-plan hint variants tied by construction | 20/32 | 32/8 |
| Worst single-query slowdown | 10.0282x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 79921.930 ms | 32/8 |
| Median / P95 / P99 arm time | 512.044 / 13374.385 / 13605.556 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0341797; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5203 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3062, 0.8840] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 9 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 3 / 8 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 71870.997 ms | 12/3 |
| Median / P95 / P99 arm time | 4035.362 / 13591.724 / 13617.083 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0341797; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 1.0000 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [1.0000, 1.0000] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 0 / 24 / 0 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 24 / 0 | 24/6 |
| Same-plan query pairs tied by construction | 24 | 24/6 |
| Same-plan hint variants tied by construction | 24/24 | 24/6 |
| Worst single-query slowdown | 1.0000x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 22475.329 ms | 24/6 |
| Median / P95 / P99 arm time | 444.299 / 3212.869 / 3488.590 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 1; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 1; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 0; templates: 0.

No paired queries in this cohort.

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6410 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4959, 0.8138] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 0 / 12 / 8 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 12 / 8 | 20/5 |
| Same-plan query pairs tied by construction | 12 | 20/5 |
| Same-plan hint variants tied by construction | 12/20 | 20/5 |
| Worst single-query slowdown | 4.7791x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 110358.783 ms | 20/5 |
| Median / P95 / P99 arm time | 736.637 / 13568.671 / 13612.473 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 8; templates: 2.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3290 | 8/2 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2748, 0.3905] | 8/2 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 8/2 |
| Win / tie / loss (+/-5% band only) | 0 / 0 / 8 | 8/2 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 0 / 8 | 8/2 |
| Same-plan query pairs tied by construction | 0 | 8/2 |
| Same-plan hint variants tied by construction | 0/8 | 8/2 |
| Worst single-query slowdown | 4.7791x | 8/2 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 8/2 |
| Total time (sum of per-query arm medians) | 103518.369 ms | 8/2 |
| Median / P95 / P99 arm time | 13111.686 / 13603.251 / 13619.389 ms | 8/2 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 8/2 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.5 | 8/2 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6954 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4108, 1.1215] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 8 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 4 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 35495.272 ms | 12/3 |
| Median / P95 / P99 arm time | 3738.405 / 4750.749 / 5163.667 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6954 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4108, 1.1215] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 8 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 4 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 35495.272 ms | 12/3 |
| Median / P95 / P99 arm time | 3738.405 / 4750.749 / 5163.667 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### agent_greedy template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 1.0000 |
| T02 | {t,mk} | train | 4 | 1.0000 |
| T03 | {t,mc} | train | 4 | 1.0000 |
| T04 | {t,ci,n} | train | 4 | 0.2982 |
| T05 | {t,mk,k} | train | 4 | 1.0000 |
| T06 | {t,ci,mk,k} | train | 4 | 0.8668 |
| T07 | {t,ci,n} | test | 4 | 0.3630 |
| T08 | {t,mk,k} | test | 4 | 1.0000 |
| T09 | {t,ci,mk,k} | test | 4 | 0.4964 |
| T10 | {ci,n} | test | 4 | 1.0000 |
| T11 | {mk,k} | test | 4 | 1.0000 |
| T12 | {mc,cn} | test | 4 | 1.0000 |
| T13 | {t,mc,cn} | test | 4 | 1.0000 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.7816 |

## agent_sampled vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7990 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6908, 0.9139] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.6716, 0.9280] | 56/14 |
| Win / tie / loss (+/-5% band only) | 3 / 29 / 24 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 36 / 17 | 56/14 |
| Same-plan query pairs tied by construction | 26 | 56/14 |
| Same-plan hint variants tied by construction | 100/168 | 56/14 |
| Worst single-query slowdown | 10.0282x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 139462.263 ms | 56/14 |
| Median / P95 / P99 arm time | 864.110 / 8260.396 / 13946.092 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000498768; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.0195312; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 30; templates: 9.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6578 | 30/9 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5142, 0.8327] | 30/9 |
| Template-cluster bootstrap 95% CI | [0.5424, 0.8196] | 30/9 |
| Win / tie / loss (+/-5% band only) | 3 / 3 / 24 | 30/9 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 10 / 17 | 30/9 |
| Same-plan query pairs tied by construction | 0 | 30/9 |
| Same-plan hint variants tied by construction | 22/90 | 30/9 |
| Worst single-query slowdown | 10.0282x | 30/9 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 30/9 |
| Total time (sum of per-query arm medians) | 117410.219 ms | 30/9 |
| Median / P95 / P99 arm time | 3256.422 / 12201.171 / 14165.822 ms | 30/9 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000498768; zero log-ratios discarded (zero_method='wilcox') | 30/9 |
| Exact template sign-flip p-value | 0.03125; minimum attainable=0.00390625 | 30/9 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7796 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6628, 0.9062] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 1 / 10 / 13 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 15 / 8 | 24/6 |
| Same-plan query pairs tied by construction | 10 | 24/6 |
| Same-plan hint variants tied by construction | 41/72 | 24/6 |
| Worst single-query slowdown | 3.7635x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 75988.621 ms | 24/6 |
| Median / P95 / P99 arm time | 2408.945 / 9939.702 / 13519.058 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00402832; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 14; templates: 4.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6526 | 14/4 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5217, 0.8208] | 14/4 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 14/4 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 13 | 14/4 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 5 / 8 | 14/4 |
| Same-plan query pairs tied by construction | 0 | 14/4 |
| Same-plan hint variants tied by construction | 11/42 | 14/4 |
| Worst single-query slowdown | 3.7635x | 14/4 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 14/4 |
| Total time (sum of per-query arm medians) | 59108.584 ms | 14/4 |
| Median / P95 / P99 arm time | 3985.137 / 11890.466 / 13906.818 ms | 14/4 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00402832; zero log-ratios discarded (zero_method='wilcox') | 14/4 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.125 | 14/4 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8139 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6488, 0.9962] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.6341, 0.9894] | 32/8 |
| Win / tie / loss (+/-5% band only) | 2 / 19 / 11 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 21 / 9 | 32/8 |
| Same-plan query pairs tied by construction | 16 | 32/8 |
| Same-plan hint variants tied by construction | 59/96 | 32/8 |
| Worst single-query slowdown | 10.0282x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 63473.643 ms | 32/8 |
| Median / P95 / P99 arm time | 559.196 / 7433.212 / 11686.250 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0479126; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.125; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 16; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6624 | 16/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4318, 0.9766] | 16/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 16/5 |
| Win / tie / loss (+/-5% band only) | 2 / 3 / 11 | 16/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 5 / 9 | 16/5 |
| Same-plan query pairs tied by construction | 0 | 16/5 |
| Same-plan hint variants tied by construction | 11/48 | 16/5 |
| Worst single-query slowdown | 10.0282x | 16/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 16/5 |
| Total time (sum of per-query arm medians) | 58301.635 ms | 16/5 |
| Median / P95 / P99 arm time | 2120.174 / 9018.517 / 12656.335 ms | 16/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0479126; zero log-ratios discarded (zero_method='wilcox') | 16/5 |
| Exact template sign-flip p-value | 0.1875; minimum attainable=0.0625 | 16/5 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 1.0146 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.9718, 1.0748] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 1 / 22 / 1 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 22 / 1 | 24/6 |
| Same-plan query pairs tied by construction | 22 | 24/6 |
| Same-plan hint variants tied by construction | 68/72 | 24/6 |
| Worst single-query slowdown | 1.2576x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 21670.941 ms | 24/6 |
| Median / P95 / P99 arm time | 468.392 / 3212.869 / 3488.590 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 1; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 1; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 2; templates: 1.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 1.1898 | 2/1 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.7952, 1.7804] | 2/1 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 2/1 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 1 | 2/1 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 0 / 1 | 2/1 |
| Same-plan query pairs tied by construction | 0 | 2/1 |
| Same-plan hint variants tied by construction | 2/6 | 2/1 |
| Worst single-query slowdown | 1.2576x | 2/1 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 2/1 |
| Total time (sum of per-query arm medians) | 1626.077 ms | 2/1 |
| Median / P95 / P99 arm time | 813.039 / 1120.371 / 1147.690 ms | 2/1 |
| Query Wilcoxon signed-rank p-value on log ratios | 1; zero log-ratios discarded (zero_method='wilcox') | 2/1 |
| Exact template sign-flip p-value | 1; minimum attainable=1 | 2/1 |

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7426 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6234, 0.8762] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 5 / 14 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 10 / 9 | 20/5 |
| Same-plan query pairs tied by construction | 4 | 20/5 |
| Same-plan hint variants tied by construction | 32/60 | 20/5 |
| Worst single-query slowdown | 3.7635x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 67113.425 ms | 20/5 |
| Median / P95 / P99 arm time | 951.595 / 13608.045 / 14250.334 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00335693; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.125; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 16; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6894 | 16/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5676, 0.8377] | 16/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 16/5 |
| Win / tie / loss (+/-5% band only) | 1 / 1 / 14 | 16/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 6 / 9 | 16/5 |
| Same-plan query pairs tied by construction | 0 | 16/5 |
| Same-plan hint variants tied by construction | 20/48 | 16/5 |
| Worst single-query slowdown | 3.7635x | 16/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 16/5 |
| Total time (sum of per-query arm medians) | 65106.244 ms | 16/5 |
| Median / P95 / P99 arm time | 2212.401 / 13777.068 / 14284.138 ms | 16/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00335693; zero log-ratios discarded (zero_method='wilcox') | 16/5 |
| Exact template sign-flip p-value | 0.125; minimum attainable=0.0625 | 16/5 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5597 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3364, 0.9353] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 9 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 4 / 7 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/36 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 50677.897 ms | 12/3 |
| Median / P95 / P99 arm time | 4024.434 / 8866.505 / 10199.945 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5597 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3364, 0.9353] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 9 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 4 / 7 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/36 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 50677.897 ms | 12/3 |
| Median / P95 / P99 arm time | 4024.434 / 8866.505 / 10199.945 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### agent_sampled template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 1.0000 |
| T02 | {t,mk} | train | 4 | 1.0000 |
| T03 | {t,mc} | train | 4 | 1.0908 |
| T04 | {t,ci,n} | train | 4 | 0.6040 |
| T05 | {t,mk,k} | train | 4 | 0.5725 |
| T06 | {t,ci,mk,k} | train | 4 | 0.5951 |
| T07 | {t,ci,n} | test | 4 | 0.7114 |
| T08 | {t,mk,k} | test | 4 | 0.7981 |
| T09 | {t,ci,mk,k} | test | 4 | 0.3770 |
| T10 | {ci,n} | test | 4 | 1.0000 |
| T11 | {mk,k} | test | 4 | 1.0000 |
| T12 | {mc,cn} | test | 4 | 1.0000 |
| T13 | {t,mc,cn} | test | 4 | 1.1505 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.7816 |

## agent_untrained_greedy vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5179 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4272, 0.6277] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.3638, 0.7270] | 56/14 |
| Win / tie / loss (+/-5% band only) | 7 / 13 / 36 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 23 / 30 | 56/14 |
| Same-plan query pairs tied by construction | 8 | 56/14 |
| Same-plan hint variants tied by construction | 8/56 | 56/14 |
| Worst single-query slowdown | 19.5548x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 277076.758 ms | 56/14 |
| Median / P95 / P99 arm time | 2085.670 / 16645.044 / 17249.465 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 2.50565e-08; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.00585938; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 48; templates: 12.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4641 | 48/12 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3772, 0.5702] | 48/12 |
| Template-cluster bootstrap 95% CI | [0.3232, 0.6810] | 48/12 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 36 | 48/12 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 30 | 48/12 |
| Same-plan query pairs tied by construction | 0 | 48/12 |
| Same-plan hint variants tied by construction | 0/48 | 48/12 |
| Worst single-query slowdown | 19.5548x | 48/12 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 48/12 |
| Total time (sum of per-query arm medians) | 270796.978 ms | 48/12 |
| Median / P95 / P99 arm time | 2239.025 / 16767.086 / 17261.416 ms | 48/12 |
| Query Wilcoxon signed-rank p-value on log ratios | 2.50565e-08; zero log-ratios discarded (zero_method='wilcox') | 48/12 |
| Exact template sign-flip p-value | 0.00585938; minimum attainable=0.000488281 | 48/12 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4405 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3479, 0.5697] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 0 / 8 / 16 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 8 / 16 | 24/6 |
| Same-plan query pairs tied by construction | 8 | 24/6 |
| Same-plan hint variants tied by construction | 8/24 | 24/6 |
| Worst single-query slowdown | 4.7263x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 152823.016 ms | 24/6 |
| Median / P95 / P99 arm time | 4907.878 / 16491.408 / 16557.138 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 3.05176e-05; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.125; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 16; templates: 4.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.2924 | 16/4 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2561, 0.3358] | 16/4 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 16/4 |
| Win / tie / loss (+/-5% band only) | 0 / 0 / 16 | 16/4 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 0 / 16 | 16/4 |
| Same-plan query pairs tied by construction | 0 | 16/4 |
| Same-plan hint variants tied by construction | 0/16 | 16/4 |
| Worst single-query slowdown | 4.7263x | 16/4 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 16/4 |
| Total time (sum of per-query arm medians) | 146543.236 ms | 16/4 |
| Median / P95 / P99 arm time | 8560.962 / 16530.845 / 16561.183 ms | 16/4 |
| Query Wilcoxon signed-rank p-value on log ratios | 3.05176e-05; zero log-ratios discarded (zero_method='wilcox') | 16/4 |
| Exact template sign-flip p-value | 0.125; minimum attainable=0.125 | 16/4 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5847 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4395, 0.7570] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.3545, 0.9116] | 32/8 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 20 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 14 | 32/8 |
| Same-plan query pairs tied by construction | 0 | 32/8 |
| Same-plan hint variants tied by construction | 0/32 | 32/8 |
| Worst single-query slowdown | 19.5548x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 124253.742 ms | 32/8 |
| Median / P95 / P99 arm time | 745.563 / 17012.638 / 17285.318 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00114433; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.09375; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5847 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4395, 0.7570] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.3545, 0.9116] | 32/8 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 20 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 14 | 32/8 |
| Same-plan query pairs tied by construction | 0 | 32/8 |
| Same-plan hint variants tied by construction | 0/32 | 32/8 |
| Worst single-query slowdown | 19.5548x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 124253.742 ms | 32/8 |
| Median / P95 / P99 arm time | 745.563 / 17012.638 / 17285.318 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00114433; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.09375; minimum attainable=0.0078125 | 32/8 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8711 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.7500, 0.9921] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 5 / 11 / 8 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 19 / 4 | 24/6 |
| Same-plan query pairs tied by construction | 8 | 24/6 |
| Same-plan hint variants tied by construction | 8/24 | 24/6 |
| Worst single-query slowdown | 2.5596x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 40651.503 ms | 24/6 |
| Median / P95 / P99 arm time | 444.299 / 7893.565 / 8037.022 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.231201; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.625; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 16; templates: 4.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8130 | 16/4 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6567, 0.9853] | 16/4 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 16/4 |
| Win / tie / loss (+/-5% band only) | 5 / 3 / 8 | 16/4 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 11 / 4 | 16/4 |
| Same-plan query pairs tied by construction | 0 | 16/4 |
| Same-plan hint variants tied by construction | 0/16 | 16/4 |
| Worst single-query slowdown | 2.5596x | 16/4 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 16/4 |
| Total time (sum of per-query arm medians) | 34371.723 ms | 16/4 |
| Median / P95 / P99 arm time | 318.135 / 7971.331 / 8047.129 ms | 16/4 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.231201; zero log-ratios discarded (zero_method='wilcox') | 16/4 |
| Exact template sign-flip p-value | 0.625; minimum attainable=0.125 | 16/4 |

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3249 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2541, 0.4345] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 17 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 17 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 6.4913x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 153107.575 ms | 20/5 |
| Median / P95 / P99 arm time | 2272.219 / 17189.709 / 17303.245 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 9.53674e-06; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3249 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2541, 0.4345] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 17 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 17 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 6.4913x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 153107.575 ms | 20/5 |
| Median / P95 / P99 arm time | 2272.219 / 17189.709 / 17303.245 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 9.53674e-06; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3982 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2438, 0.6257] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 9 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 19.5548x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 83317.680 ms | 12/3 |
| Median / P95 / P99 arm time | 9273.593 / 11140.419 / 11909.557 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00244141; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3982 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2438, 0.6257] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 9 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 19.5548x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 83317.680 ms | 12/3 |
| Median / P95 / P99 arm time | 9273.593 / 11140.419 / 11909.557 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00244141; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### agent_untrained_greedy template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 0.4175 |
| T02 | {t,mk} | train | 4 | 1.0000 |
| T03 | {t,mc} | train | 4 | 1.0000 |
| T04 | {t,ci,n} | train | 4 | 0.2330 |
| T05 | {t,mk,k} | train | 4 | 0.2228 |
| T06 | {t,ci,mk,k} | train | 4 | 0.3373 |
| T07 | {t,ci,n} | test | 4 | 0.2807 |
| T08 | {t,mk,k} | test | 4 | 0.2582 |
| T09 | {t,ci,mk,k} | test | 4 | 0.2111 |
| T10 | {ci,n} | test | 4 | 0.9644 |
| T11 | {mk,k} | test | 4 | 0.9052 |
| T12 | {mc,cn} | test | 4 | 1.1988 |
| T13 | {t,mc,cn} | test | 4 | 0.9614 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.8869 |

## heur_large vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7893 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6749, 0.9113] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.6271, 0.9627] | 56/14 |
| Win / tie / loss (+/-5% band only) | 1 / 39 / 16 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 43 / 12 | 56/14 |
| Same-plan query pairs tied by construction | 36 | 56/14 |
| Same-plan hint variants tied by construction | 36/56 | 56/14 |
| Worst single-query slowdown | 10.0282x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 168329.384 ms | 56/14 |
| Median / P95 / P99 arm time | 559.196 / 13177.019 / 13591.724 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000707626; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5155 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3619, 0.7294] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 16 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 12 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 10.0282x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 139013.641 ms | 20/5 |
| Median / P95 / P99 arm time | 4321.391 / 13568.671 / 13612.473 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000707626; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7981 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6593, 0.9364] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 0 / 17 / 7 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 20 / 4 | 24/6 |
| Same-plan query pairs tied by construction | 16 | 24/6 |
| Same-plan hint variants tied by construction | 16/24 | 24/6 |
| Worst single-query slowdown | 3.5824x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 88407.454 ms | 24/6 |
| Median / P95 / P99 arm time | 2571.726 / 12999.133 / 13139.628 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 8; templates: 2.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5084 | 8/2 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3433, 0.7486] | 8/2 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 8/2 |
| Win / tie / loss (+/-5% band only) | 0 / 1 / 7 | 8/2 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 4 / 4 | 8/2 |
| Same-plan query pairs tied by construction | 0 | 8/2 |
| Same-plan hint variants tied by construction | 0/8 | 8/2 |
| Worst single-query slowdown | 3.5824x | 8/2 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 8/2 |
| Total time (sum of per-query arm medians) | 67142.644 ms | 8/2 |
| Median / P95 / P99 arm time | 8347.704 / 13127.210 / 13156.187 ms | 8/2 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 8/2 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.5 | 8/2 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.7827 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6189, 0.9671] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.5891, 0.9697] | 32/8 |
| Win / tie / loss (+/-5% band only) | 1 / 22 / 9 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 23 / 8 | 32/8 |
| Same-plan query pairs tied by construction | 20 | 32/8 |
| Same-plan hint variants tied by construction | 20/32 | 32/8 |
| Worst single-query slowdown | 10.0282x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 79921.930 ms | 32/8 |
| Median / P95 / P99 arm time | 512.044 / 13374.385 / 13605.556 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0341797; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5203 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3062, 0.8840] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 9 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 3 / 8 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 71870.997 ms | 12/3 |
| Median / P95 / P99 arm time | 4035.362 / 13591.724 / 13617.083 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0341797; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 1.0000 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [1.0000, 1.0000] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 0 / 24 / 0 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 24 / 0 | 24/6 |
| Same-plan query pairs tied by construction | 24 | 24/6 |
| Same-plan hint variants tied by construction | 24/24 | 24/6 |
| Worst single-query slowdown | 1.0000x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 22475.329 ms | 24/6 |
| Median / P95 / P99 arm time | 444.299 / 3212.869 / 3488.590 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 1; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 1; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 0; templates: 0.

No paired queries in this cohort.

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6410 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4959, 0.8138] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 0 / 12 / 8 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 12 / 8 | 20/5 |
| Same-plan query pairs tied by construction | 12 | 20/5 |
| Same-plan hint variants tied by construction | 12/20 | 20/5 |
| Worst single-query slowdown | 4.7791x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 110358.783 ms | 20/5 |
| Median / P95 / P99 arm time | 736.637 / 13568.671 / 13612.473 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 8; templates: 2.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3290 | 8/2 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2748, 0.3905] | 8/2 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 8/2 |
| Win / tie / loss (+/-5% band only) | 0 / 0 / 8 | 8/2 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 0 / 8 | 8/2 |
| Same-plan query pairs tied by construction | 0 | 8/2 |
| Same-plan hint variants tied by construction | 0/8 | 8/2 |
| Worst single-query slowdown | 4.7791x | 8/2 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 8/2 |
| Total time (sum of per-query arm medians) | 103518.369 ms | 8/2 |
| Median / P95 / P99 arm time | 13111.686 / 13603.251 / 13619.389 ms | 8/2 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0078125; zero log-ratios discarded (zero_method='wilcox') | 8/2 |
| Exact template sign-flip p-value | 0.5; minimum attainable=0.5 | 8/2 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6954 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4108, 1.1215] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 8 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 4 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 35495.272 ms | 12/3 |
| Median / P95 / P99 arm time | 3738.405 / 4750.749 / 5163.667 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6954 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4108, 1.1215] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 3 / 8 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 7 / 4 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 10.0282x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 35495.272 ms | 12/3 |
| Median / P95 / P99 arm time | 3738.405 / 4750.749 / 5163.667 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0424805; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### heur_large template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 1.0000 |
| T02 | {t,mk} | train | 4 | 1.0000 |
| T03 | {t,mc} | train | 4 | 1.0000 |
| T04 | {t,ci,n} | train | 4 | 0.2982 |
| T05 | {t,mk,k} | train | 4 | 1.0000 |
| T06 | {t,ci,mk,k} | train | 4 | 0.8668 |
| T07 | {t,ci,n} | test | 4 | 0.3630 |
| T08 | {t,mk,k} | test | 4 | 1.0000 |
| T09 | {t,ci,mk,k} | test | 4 | 0.4964 |
| T10 | {ci,n} | test | 4 | 1.0000 |
| T11 | {mk,k} | test | 4 | 1.0000 |
| T12 | {mc,cn} | test | 4 | 1.0000 |
| T13 | {t,mc,cn} | test | 4 | 1.0000 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.7816 |

## heur_small vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5461 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4497, 0.6648] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.3901, 0.7623] | 56/14 |
| Win / tie / loss (+/-5% band only) | 9 / 5 / 42 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 5 / 15 / 36 | 56/14 |
| Same-plan query pairs tied by construction | 0 | 56/14 |
| Same-plan hint variants tied by construction | 0/56 | 56/14 |
| Worst single-query slowdown | 19.5548x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 224645.706 ms | 56/14 |
| Median / P95 / P99 arm time | 2085.670 / 10500.429 / 11590.628 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.11723e-06; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.00537109; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5461 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4497, 0.6648] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.3901, 0.7623] | 56/14 |
| Win / tie / loss (+/-5% band only) | 9 / 5 / 42 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 5 / 15 / 36 | 56/14 |
| Same-plan query pairs tied by construction | 0 | 56/14 |
| Same-plan hint variants tied by construction | 0/56 | 56/14 |
| Worst single-query slowdown | 19.5548x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 224645.706 ms | 56/14 |
| Median / P95 / P99 arm time | 2085.670 / 10500.429 / 11590.628 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.11723e-06; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.00537109; minimum attainable=0.00012207 | 56/14 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4609 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3584, 0.6312] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 2 / 0 / 22 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 0 / 22 | 24/6 |
| Same-plan query pairs tied by construction | 0 | 24/6 |
| Same-plan hint variants tied by construction | 0/24 | 24/6 |
| Worst single-query slowdown | 4.7263x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 125765.299 ms | 24/6 |
| Median / P95 / P99 arm time | 4907.878 / 10144.778 / 11662.987 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000962615; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4609 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3584, 0.6312] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 2 / 0 / 22 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 0 / 22 | 24/6 |
| Same-plan query pairs tied by construction | 0 | 24/6 |
| Same-plan hint variants tied by construction | 0/24 | 24/6 |
| Worst single-query slowdown | 4.7263x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 125765.299 ms | 24/6 |
| Median / P95 / P99 arm time | 4907.878 / 10144.778 / 11662.987 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000962615; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.03125 | 24/6 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6202 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4723, 0.7889] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.3939, 0.9263] | 32/8 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 20 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 14 | 32/8 |
| Same-plan query pairs tied by construction | 0 | 32/8 |
| Same-plan hint variants tied by construction | 0/32 | 32/8 |
| Worst single-query slowdown | 19.5548x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 98880.407 ms | 32/8 |
| Median / P95 / P99 arm time | 745.563 / 10617.732 / 11100.427 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00154797; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.09375; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6202 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4723, 0.7889] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.3939, 0.9263] | 32/8 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 20 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 14 | 32/8 |
| Same-plan query pairs tied by construction | 0 | 32/8 |
| Same-plan hint variants tied by construction | 0/32 | 32/8 |
| Worst single-query slowdown | 19.5548x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 98880.407 ms | 32/8 |
| Median / P95 / P99 arm time | 745.563 / 10617.732 / 11100.427 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00154797; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.09375; minimum attainable=0.0078125 | 32/8 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8357 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6613, 1.0835] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 7 / 3 / 14 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 11 / 10 | 24/6 |
| Same-plan query pairs tied by construction | 0 | 24/6 |
| Same-plan hint variants tied by construction | 0/24 | 24/6 |
| Worst single-query slowdown | 2.5596x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 40202.781 ms | 24/6 |
| Median / P95 / P99 arm time | 488.889 / 7893.565 / 8037.022 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.107383; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.40625; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8357 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.6613, 1.0835] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 7 / 3 / 14 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 11 / 10 | 24/6 |
| Same-plan query pairs tied by construction | 0 | 24/6 |
| Same-plan hint variants tied by construction | 0/24 | 24/6 |
| Worst single-query slowdown | 2.5596x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 40202.781 ms | 24/6 |
| Median / P95 / P99 arm time | 488.889 / 7893.565 / 8037.022 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.107383; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.40625; minimum attainable=0.03125 | 24/6 |

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3962 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3103, 0.5189] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 17 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 17 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 4.8027x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 101125.245 ms | 20/5 |
| Median / P95 / P99 arm time | 2272.219 / 10951.916 / 11128.273 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.90735e-05; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3962 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.3103, 0.5189] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 17 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 17 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 0/20 | 20/5 |
| Worst single-query slowdown | 4.8027x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 101125.245 ms | 20/5 |
| Median / P95 / P99 arm time | 2272.219 / 10951.916 / 11128.273 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.90735e-05; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3982 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2438, 0.6257] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 9 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 19.5548x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 83317.680 ms | 12/3 |
| Median / P95 / P99 arm time | 9273.593 / 11140.419 / 11909.557 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00244141; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3982 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2438, 0.6257] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 2 / 9 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/12 | 12/3 |
| Worst single-query slowdown | 19.5548x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 83317.680 ms | 12/3 |
| Median / P95 / P99 arm time | 9273.593 / 11140.419 / 11909.557 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.00244141; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### heur_small template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 0.4175 |
| T02 | {t,mk} | train | 4 | 0.4545 |
| T03 | {t,mc} | train | 4 | 1.7152 |
| T04 | {t,ci,n} | train | 4 | 0.3921 |
| T05 | {t,mk,k} | train | 4 | 0.2228 |
| T06 | {t,ci,mk,k} | train | 4 | 0.3373 |
| T07 | {t,ci,n} | test | 4 | 0.4502 |
| T08 | {t,mk,k} | test | 4 | 0.2582 |
| T09 | {t,ci,mk,k} | test | 4 | 0.2111 |
| T10 | {ci,n} | test | 4 | 0.9644 |
| T11 | {mk,k} | test | 4 | 0.9052 |
| T12 | {mc,cn} | test | 4 | 1.1988 |
| T13 | {t,mc,cn} | test | 4 | 0.9614 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.8869 |

## random_k vs default

Counts and intervals below are reported for all paired queries and for queries where at least one arm fingerprint differs from default.

### all queries -- all paired queries

Queries: 56; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5927 | 56/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5083, 0.6891] | 56/14 |
| Template-cluster bootstrap 95% CI | [0.4808, 0.7374] | 56/14 |
| Win / tie / loss (+/-5% band only) | 7 / 8 / 41 | 56/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 18 / 35 | 56/14 |
| Same-plan query pairs tied by construction | 3 | 56/14 |
| Same-plan hint variants tied by construction | 48/168 | 56/14 |
| Worst single-query slowdown | 12.3990x | 56/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 56/14 |
| Total time (sum of per-query arm medians) | 207464.451 ms | 56/14 |
| Median / P95 / P99 arm time | 1115.840 / 13025.692 / 15475.170 ms | 56/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.2157e-07; zero log-ratios discarded (zero_method='wilcox') | 56/14 |
| Exact template sign-flip p-value | 0.00134277; minimum attainable=0.00012207 | 56/14 |

### all queries -- different-plan queries

Queries: 53; templates: 14.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5754 | 53/14 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4902, 0.6689] | 53/14 |
| Template-cluster bootstrap 95% CI | [0.4705, 0.7167] | 53/14 |
| Win / tie / loss (+/-5% band only) | 7 / 5 / 41 | 53/14 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 3 / 15 / 35 | 53/14 |
| Same-plan query pairs tied by construction | 0 | 53/14 |
| Same-plan hint variants tied by construction | 39/159 | 53/14 |
| Worst single-query slowdown | 12.3990x | 53/14 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 53/14 |
| Total time (sum of per-query arm medians) | 204792.783 ms | 53/14 |
| Median / P95 / P99 arm time | 1154.519 / 13064.110 / 15522.319 ms | 53/14 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.2157e-07; zero log-ratios discarded (zero_method='wilcox') | 53/14 |
| Exact template sign-flip p-value | 0.00134277; minimum attainable=0.00012207 | 53/14 |

### train templates -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.5294 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4409, 0.6439] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 1 / 2 / 21 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 5 / 18 | 24/6 |
| Same-plan query pairs tied by construction | 2 | 24/6 |
| Same-plan hint variants tied by construction | 27/72 | 24/6 |
| Worst single-query slowdown | 4.2672x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 115128.323 ms | 24/6 |
| Median / P95 / P99 arm time | 3285.409 / 12005.800 / 15404.247 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.19209e-05; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.03125 | 24/6 |

### train templates -- different-plan queries

Queries: 22; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4997 | 22/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4175, 0.6066] | 22/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 22/6 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 21 | 22/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 3 / 18 | 22/6 |
| Same-plan query pairs tied by construction | 0 | 22/6 |
| Same-plan hint variants tied by construction | 21/66 | 22/6 |
| Worst single-query slowdown | 4.2672x | 22/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 22/6 |
| Total time (sum of per-query arm medians) | 112975.019 ms | 22/6 |
| Median / P95 / P99 arm time | 5117.516 / 12183.910 / 15485.579 ms | 22/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 1.19209e-05; zero log-ratios discarded (zero_method='wilcox') | 22/6 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.03125 | 22/6 |

### test templates -- all paired queries

Queries: 32; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6451 | 32/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5164, 0.7928] | 32/8 |
| Template-cluster bootstrap 95% CI | [0.4850, 0.8533] | 32/8 |
| Win / tie / loss (+/-5% band only) | 6 / 6 / 20 | 32/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 13 / 17 | 32/8 |
| Same-plan query pairs tied by construction | 1 | 32/8 |
| Same-plan hint variants tied by construction | 21/96 | 32/8 |
| Worst single-query slowdown | 12.3990x | 32/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 32/8 |
| Total time (sum of per-query arm medians) | 92336.128 ms | 32/8 |
| Median / P95 / P99 arm time | 824.709 / 13076.916 / 14287.389 ms | 32/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000418397; zero log-ratios discarded (zero_method='wilcox') | 32/8 |
| Exact template sign-flip p-value | 0.0390625; minimum attainable=0.0078125 | 32/8 |

### test templates -- different-plan queries

Queries: 31; templates: 8.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.6360 | 31/8 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.5027, 0.7869] | 31/8 |
| Template-cluster bootstrap 95% CI | [0.4812, 0.8480] | 31/8 |
| Win / tie / loss (+/-5% band only) | 6 / 5 / 20 | 31/8 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 12 / 17 | 31/8 |
| Same-plan query pairs tied by construction | 0 | 31/8 |
| Same-plan hint variants tied by construction | 18/93 | 31/8 |
| Worst single-query slowdown | 12.3990x | 31/8 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 31/8 |
| Total time (sum of per-query arm medians) | 91817.764 ms | 31/8 |
| Median / P95 / P99 arm time | 890.752 / 13089.722 / 14302.891 ms | 31/8 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000418397; zero log-ratios discarded (zero_method='wilcox') | 31/8 |
| Exact template sign-flip p-value | 0.0390625; minimum attainable=0.0078125 | 31/8 |

### n_tables=2 -- all paired queries

Queries: 24; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8492 | 24/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.7421, 0.9715] | 24/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 24/6 |
| Win / tie / loss (+/-5% band only) | 5 / 7 / 12 | 24/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 14 / 8 | 24/6 |
| Same-plan query pairs tied by construction | 3 | 24/6 |
| Same-plan hint variants tied by construction | 31/72 | 24/6 |
| Worst single-query slowdown | 2.4409x | 24/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 24/6 |
| Total time (sum of per-query arm medians) | 35294.943 ms | 24/6 |
| Median / P95 / P99 arm time | 496.510 / 6214.412 / 7243.264 ms | 24/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0350561; zero log-ratios discarded (zero_method='wilcox') | 24/6 |
| Exact template sign-flip p-value | 0.34375; minimum attainable=0.03125 | 24/6 |

### n_tables=2 -- different-plan queries

Queries: 21; templates: 6.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.8296 | 21/6 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.7123, 0.9660] | 21/6 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 21/6 |
| Win / tie / loss (+/-5% band only) | 5 / 4 / 12 | 21/6 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 2 / 11 / 8 | 21/6 |
| Same-plan query pairs tied by construction | 0 | 21/6 |
| Same-plan hint variants tied by construction | 22/63 | 21/6 |
| Worst single-query slowdown | 2.4409x | 21/6 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 21/6 |
| Total time (sum of per-query arm medians) | 32623.275 ms | 21/6 |
| Median / P95 / P99 arm time | 482.037 / 6258.111 / 7281.646 ms | 21/6 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.0350561; zero log-ratios discarded (zero_method='wilcox') | 21/6 |
| Exact template sign-flip p-value | 0.34375; minimum attainable=0.03125 | 21/6 |

### n_tables=3 -- all paired queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4990 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4066, 0.6199] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 1 / 18 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 3 / 16 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 17/60 | 20/5 |
| Worst single-query slowdown | 4.5845x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 97157.503 ms | 20/5 |
| Median / P95 / P99 arm time | 1305.957 / 14846.519 / 16040.956 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 5.34058e-05; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=3 -- different-plan queries

Queries: 20; templates: 5.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.4990 | 20/5 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.4066, 0.6199] | 20/5 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 20/5 |
| Win / tie / loss (+/-5% band only) | 1 / 1 / 18 | 20/5 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 1 / 3 / 16 | 20/5 |
| Same-plan query pairs tied by construction | 0 | 20/5 |
| Same-plan hint variants tied by construction | 17/60 | 20/5 |
| Worst single-query slowdown | 4.5845x | 20/5 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 20/5 |
| Total time (sum of per-query arm medians) | 97157.503 ms | 20/5 |
| Median / P95 / P99 arm time | 1305.957 / 14846.519 / 16040.956 ms | 20/5 |
| Query Wilcoxon signed-rank p-value on log ratios | 5.34058e-05; zero log-ratios discarded (zero_method='wilcox') | 20/5 |
| Exact template sign-flip p-value | 0.0625; minimum attainable=0.0625 | 20/5 |

### n_tables=4 -- all paired queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3846 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2627, 0.5472] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 1 / 11 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/36 | 12/3 |
| Worst single-query slowdown | 12.3990x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 75012.004 ms | 12/3 |
| Median / P95 / P99 arm time | 6501.774 / 12582.878 / 12885.905 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000976562; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### n_tables=4 -- different-plan queries

Queries: 12; templates: 3.

| Statistic | Value | n (queries/templates) |
|---|---:|---:|
| Geometric mean speedup (default / arm) | 0.3846 | 12/3 |
| Query bootstrap 95% CI (10,000 draws; main CI) | [0.2627, 0.5472] | 12/3 |
| Template-cluster bootstrap 95% CI | n/a (fewer than 8 templates) | 12/3 |
| Win / tie / loss (+/-5% band only) | 1 / 0 / 11 | 12/3 |
| Win / tie / loss (noise-aware max(5%, 2x default CV)) | 0 / 1 / 11 | 12/3 |
| Same-plan query pairs tied by construction | 0 | 12/3 |
| Same-plan hint variants tied by construction | 0/36 | 12/3 |
| Worst single-query slowdown | 12.3990x | 12/3 |
| Timeout outcomes (including skipped repeats) | 0; skipped=0 | 12/3 |
| Total time (sum of per-query arm medians) | 75012.004 ms | 12/3 |
| Median / P95 / P99 arm time | 6501.774 / 12582.878 / 12885.905 ms | 12/3 |
| Query Wilcoxon signed-rank p-value on log ratios | 0.000976562; zero log-ratios discarded (zero_method='wilcox') | 12/3 |
| Exact template sign-flip p-value | 0.25; minimum attainable=0.25 | 12/3 |

### random_k template-level results

| Template | Table set | Split | Queries | Geometric mean speedup |
|---|---|---|---:|---:|
| T01 | {t,ci} | train | 4 | 0.5095 |
| T02 | {t,mk} | train | 4 | 0.6799 |
| T03 | {t,mc} | train | 4 | 1.0308 |
| T04 | {t,ci,n} | train | 4 | 0.4759 |
| T05 | {t,mk,k} | train | 4 | 0.3887 |
| T06 | {t,ci,mk,k} | train | 4 | 0.3333 |
| T07 | {t,ci,n} | test | 4 | 0.3883 |
| T08 | {t,mk,k} | test | 4 | 0.5756 |
| T09 | {t,ci,mk,k} | test | 4 | 0.3718 |
| T10 | {ci,n} | test | 4 | 0.9813 |
| T11 | {mk,k} | test | 4 | 0.9404 |
| T12 | {mc,cn} | test | 4 | 1.1379 |
| T13 | {t,mc,cn} | test | 4 | 0.7484 |
| T14 | {t,mk,mc,cn} | test | 4 | 0.4591 |

## Noise and per-query default-plan measurements

Noisy queries (default-plan CV > 0.2): 12/56. Median CV: 0.1754 across 56 queries.
All default-plan CV values have at least four measured repeats.
Existing arm-vs-default tables above include all measured queries. This table repeats the geometric speedup after excluding noisy queries.

| Arm | n all | n after noisy excluded | Speedup all | Speedup excluding noisy | Clean query-bootstrap 95% CI |
|---|---:|---:|---:|---:|---:|
| agent_greedy | 56 | 44 | 0.7893 | 0.7572 | [0.6428, 0.8695] |
| agent_sampled | 56 | 44 | 0.7990 | 0.7593 | [0.6643, 0.8564] |
| agent_untrained_greedy | 56 | 44 | 0.5179 | 0.4369 | [0.3552, 0.5351] |
| heur_large | 56 | 44 | 0.7893 | 0.7572 | [0.6428, 0.8695] |
| heur_small | 56 | 44 | 0.5461 | 0.4708 | [0.3835, 0.5765] |
| random_k | 56 | 44 | 0.5927 | 0.5475 | [0.4755, 0.6320] |

| Query | Default median (ms) | R | Default CV | Shared-read share | Noisy? |
|---|---:|---:|---:|---:|---|
| T01-1 | 3151.331 | 5 | 0.2524 | 99.2% | yes |
| T01-2 | 3087.958 | 5 | 0.1810 | 98.9% | no |
| T01-3 | 3223.729 | 5 | 0.1890 | 99.7% | no |
| T01-4 | 3567.704 | 5 | 0.1442 | 98.5% | no |
| T02-1 | 410.973 | 5 | 0.2052 | 98.3% | yes |
| T02-2 | 487.716 | 5 | 0.1556 | 97.5% | no |
| T02-3 | 423.372 | 5 | 0.2269 | 96.5% | yes |
| T02-4 | 465.226 | 5 | 0.1945 | 98.0% | no |
| T03-1 | 374.971 | 5 | 0.1190 | 96.4% | no |
| T03-2 | 1729.932 | 5 | 0.5093 | 97.8% | yes |
| T03-3 | 332.095 | 5 | 0.1344 | 97.6% | no |
| T03-4 | 2055.495 | 5 | 0.1508 | 98.6% | no |
| T04-1 | 3674.459 | 5 | 0.1640 | 52.4% | no |
| T04-2 | 3648.430 | 5 | 0.1333 | 48.5% | no |
| T04-3 | 3829.074 | 5 | 0.1905 | 42.4% | no |
| T04-4 | 4146.159 | 5 | 0.1897 | 36.3% | no |
| T05-1 | 444.062 | 5 | 0.1801 | 96.7% | no |
| T05-2 | 526.804 | 5 | 0.1317 | 95.8% | no |
| T05-3 | 482.033 | 5 | 0.1443 | 97.1% | no |
| T05-4 | 501.409 | 5 | 0.1405 | 96.9% | no |
| T06-1 | 3922.955 | 5 | 0.1803 | 91.9% | no |
| T06-2 | 2850.455 | 5 | 0.1708 | 97.0% | no |
| T06-3 | 3601.726 | 5 | 0.1756 | 90.5% | no |
| T06-4 | 3474.388 | 5 | 0.1619 | 95.9% | no |
| T07-1 | 5211.563 | 5 | 0.1628 | 27.3% | no |
| T07-2 | 5818.563 | 5 | 0.1577 | 25.8% | no |
| T07-3 | 6682.789 | 5 | 0.1705 | 18.2% | no |
| T07-4 | 2482.987 | 5 | 0.1780 | 96.3% | no |
| T08-1 | 503.190 | 5 | 0.1785 | 97.2% | no |
| T08-2 | 584.160 | 5 | 0.1486 | 98.3% | no |
| T08-3 | 889.114 | 5 | 0.2060 | 97.0% | yes |
| T08-4 | 464.617 | 5 | 0.1575 | 93.1% | no |
| T09-1 | 3683.729 | 5 | 0.1959 | 98.9% | no |
| T09-2 | 3308.854 | 5 | 0.1434 | 95.8% | no |
| T09-3 | 3041.454 | 5 | 0.1766 | 95.2% | no |
| T09-4 | 435.175 | 5 | 0.1350 | 97.7% | no |
| T10-1 | 534.231 | 5 | 0.2774 | 2.0% | yes |
| T10-2 | 496.387 | 5 | 0.1753 | 2.1% | no |
| T10-3 | 518.364 | 5 | 0.1419 | 2.0% | no |
| T10-4 | 505.725 | 5 | 0.1844 | 2.1% | no |
| T11-1 | 121.287 | 5 | 0.1580 | 66.8% | no |
| T11-2 | 119.396 | 5 | 0.1613 | 66.9% | no |
| T11-3 | 104.399 | 5 | 0.1433 | 77.4% | no |
| T11-4 | 145.958 | 5 | 0.1973 | 84.9% | no |
| T12-1 | 132.313 | 5 | 0.1076 | 78.0% | no |
| T12-2 | 135.929 | 5 | 0.1361 | 70.3% | no |
| T12-3 | 180.787 | 5 | 0.2123 | 83.6% | yes |
| T12-4 | 170.051 | 5 | 0.2372 | 73.5% | yes |
| T13-1 | 423.942 | 5 | 0.1965 | 72.9% | no |
| T13-2 | 1796.722 | 5 | 0.2611 | 41.5% | yes |
| T13-3 | 114.396 | 5 | 0.2035 | 92.7% | yes |
| T13-4 | 109.965 | 5 | 0.1494 | 94.1% | no |
| T14-1 | 960.988 | 5 | 0.1863 | 83.3% | no |
| T14-2 | 3504.633 | 5 | 0.2168 | 66.7% | yes |
| T14-3 | 116.307 | 5 | 0.1523 | 95.3% | no |
| T14-4 | 112.355 | 5 | 0.3070 | 96.1% | yes |

Observed median CV is 0.1754; the ±5% tie band is smaller than this noise floor.

## agent_greedy vs heur_large

Identical-order share in measured quick queries: 56/56 (100.0%).
Speedup is heur_large median / agent_greedy median, so values above 1 favor agent_greedy. Fingerprint-identical pairs are tied by construction.

| Cohort | Queries | Geometric mean speedup | Query-bootstrap 95% CI | W/T/L ±5% | W/T/L noise-aware |
|---|---:|---:|---:|---:|---:|
| all | 56 | 1.0000 | [1.0000, 1.0000] | 0 / 56 / 0 | 0 / 56 / 0 |
| excluding noisy | 44 | 1.0000 | [1.0000, 1.0000] | 0 / 44 / 0 | 0 / 44 / 0 |
## Diagnostics

- Candidate hint plans with a different fingerprint from default: 512/784 (65.3%); n=784 hint-query variants across 14 templates.
- Distinct trained/untrained agent hints in dry-run: 28; the learned policy receives table features but no predicates, so a table set gets the same greedy hint across parameter values.
- Unused hinted plan variants: 0/784 (0.0%); excluded from arm comparisons.
- Measured raw rows with fingerprints: 3254.

| Arm | Plan variants | Different from default | Unused hints | Distinct hint orders |
|---|---:|---:|---:|---:|
| agent_greedy | 56 | 20/56 (35.7%) | 0/56 (0.0%) | 11 |
| agent_sampled | 168 | 68/168 (40.5%) | 0/168 (0.0%) | 20 |
| agent_untrained_greedy | 56 | 48/56 (85.7%) | 0/56 (0.0%) | 11 |
| heur_large | 56 | 20/56 (35.7%) | 0/56 (0.0%) | 11 |
| heur_small | 56 | 56/56 (100.0%) | 0/56 (0.0%) | 11 |
| oracle | 224 | 180/224 (80.4%) | 0/224 (0.0%) | 40 |
| random_k | 168 | 120/168 (71.4%) | 0/168 (0.0%) | 37 |

## Dry-run order agreement (all query instances)

Coverage: 56 query instances across 14 templates in dry_run.csv; order counts use hint-used rows only.
agent_greedy vs heur_large: 56/56 (100.0%) identical orders.
agent_greedy vs heur_small: 0/56 (0.0%) identical orders.
`heur_large` is largest-table-first using each table's single-table EXPLAIN row estimate.

| Template | Table set | Query instances | Equals largest-table-first? | Equal to heur_large | Equal to heur_small |
|---|---|---:|---|---:|---:|
| T01 | {t,ci} | 4 | yes | 4/4 | 0/4 |
| T02 | {t,mk} | 4 | yes | 4/4 | 0/4 |
| T03 | {t,mc} | 4 | yes | 4/4 | 0/4 |
| T04 | {t,ci,n} | 4 | yes | 4/4 | 0/4 |
| T05 | {t,mk,k} | 4 | yes | 4/4 | 0/4 |
| T06 | {t,ci,mk,k} | 4 | yes | 4/4 | 0/4 |
| T07 | {t,ci,n} | 4 | yes | 4/4 | 0/4 |
| T08 | {t,mk,k} | 4 | yes | 4/4 | 0/4 |
| T09 | {t,ci,mk,k} | 4 | yes | 4/4 | 0/4 |
| T10 | {ci,n} | 4 | yes | 4/4 | 0/4 |
| T11 | {mk,k} | 4 | yes | 4/4 | 0/4 |
| T12 | {mc,cn} | 4 | yes | 4/4 | 0/4 |
| T13 | {t,mc,cn} | 4 | yes | 4/4 | 0/4 |
| T14 | {t,mk,mc,cn} | 4 | yes | 4/4 | 0/4 |
- Default run-to-run CV median: 0.1754 across 56 queries/14 templates.
- Agent regret versus oracle: 1.0306 across 168 query-arm pairs/14 templates.

## Static-order ceiling for a policy that cannot see predicates

For each template, the best static order is the order with the lowest geometric-mean execution time across that template's parameter values. The overall speedup uses each template's best static order across all eligible parameter queries.

| Template | Parameter queries | Best static order | Static geometric-mean (ms) | Default geometric-mean (ms) | Speedup vs default |
|---|---:|---|---:|---:|---:|
| T01 | 4/4 | ci t | 3252.581 | 3252.581 | 1.0000 |
| T02 | 4/4 | mk t | 445.750 | 445.750 | 1.0000 |
| T03 | 4/4 | t mc | 475.581 | 815.739 | 1.7152 |
| T04 | 4/4 | ci t n | 3819.529 | 3819.529 | 1.0000 |
| T05 | 4/4 | mk t k | 487.630 | 487.630 | 1.0000 |
| T06 | 4/4 | ci t mk k | 3967.999 | 3439.372 | 0.8668 |
| T07 | 4/4 | ci t n | 4736.189 | 4736.189 | 1.0000 |
| T08 | 4/4 | mk t k | 590.309 | 590.309 | 1.0000 |
| T09 | 4/4 | ci t mk k | 4037.631 | 2004.138 | 0.4964 |
| T10 | 4/4 | ci n | 513.481 | 513.481 | 1.0000 |
| T11 | 4/4 | mk k | 121.880 | 121.880 | 1.0000 |
| T12 | 4/4 | cn mc | 127.917 | 153.343 | 1.1988 |
| T13 | 4/4 | mc t cn | 312.869 | 312.869 | 1.0000 |
| T14 | 4/4 | mc t cn mk | 479.456 | 458.026 | 0.9553 |

Overall ceiling speedup vs default: 0.9881 over 56 parameter queries in 14 complete templates.

### Per-query oracle speedup

Speedup is default median / fastest measured oracle order; this oracle can vary its order by parameter value.

| Query | Best oracle order | Default median (ms) | Oracle best (ms) | Speedup |
|---|---|---:|---:|---:|
| T01-1 | ci t | 3151.331 | 3151.331 | 1.0000 |
| T01-2 | ci t | 3087.958 | 3087.958 | 1.0000 |
| T01-3 | ci t | 3223.729 | 3223.729 | 1.0000 |
| T01-4 | ci t | 3567.704 | 3567.704 | 1.0000 |
| T02-1 | mk t | 410.973 | 410.973 | 1.0000 |
| T02-2 | mk t | 487.716 | 487.716 | 1.0000 |
| T02-3 | mk t | 423.372 | 423.372 | 1.0000 |
| T02-4 | mk t | 465.226 | 465.226 | 1.0000 |
| T03-1 | mc t | 374.971 | 374.971 | 1.0000 |
| T03-2 | t mc | 1729.932 | 463.834 | 3.7296 |
| T03-3 | mc t | 332.095 | 332.095 | 1.0000 |
| T03-4 | t mc | 2055.495 | 495.740 | 4.1463 |
| T04-1 | ci t n | 3674.459 | 3674.459 | 1.0000 |
| T04-2 | ci t n | 3648.430 | 3648.430 | 1.0000 |
| T04-3 | ci t n | 3829.074 | 3829.074 | 1.0000 |
| T04-4 | ci t n | 4146.159 | 4146.159 | 1.0000 |
| T05-1 | mk t k | 444.062 | 444.062 | 1.0000 |
| T05-2 | mk t k | 526.804 | 526.804 | 1.0000 |
| T05-3 | mk t k | 482.033 | 482.033 | 1.0000 |
| T05-4 | mk t k | 501.409 | 501.409 | 1.0000 |
| T06-1 | ci t mk k | 3922.955 | 4007.460 | 0.9789 |
| T06-2 | ci t mk k | 2850.455 | 3720.420 | 0.7662 |
| T06-3 | ci t mk k | 3601.726 | 4328.447 | 0.8321 |
| T06-4 | ci t mk k | 3474.388 | 3841.431 | 0.9045 |
| T07-1 | ci t n | 5211.563 | 5211.563 | 1.0000 |
| T07-2 | ci t n | 5818.563 | 5818.563 | 1.0000 |
| T07-3 | ci t n | 6682.789 | 6682.789 | 1.0000 |
| T07-4 | ci t n | 2482.987 | 2482.987 | 1.0000 |
| T08-1 | mk t k | 503.190 | 503.190 | 1.0000 |
| T08-2 | mk t k | 584.160 | 584.160 | 1.0000 |
| T08-3 | mk t k | 889.114 | 889.114 | 1.0000 |
| T08-4 | mk t k | 464.617 | 464.617 | 1.0000 |
| T09-1 | ci t mk k | 3683.729 | 5266.896 | 0.6994 |
| T09-2 | ci t mk k | 3308.854 | 4314.335 | 0.7669 |
| T09-3 | ci t mk k | 3041.454 | 3756.389 | 0.8097 |
| T09-4 | mk t k ci | 435.175 | 408.235 | 1.0660 |
| T10-1 | n ci | 534.231 | 482.037 | 1.1083 |
| T10-2 | ci n | 496.387 | 496.387 | 1.0000 |
| T10-3 | n ci | 518.364 | 508.503 | 1.0194 |
| T10-4 | ci n | 505.725 | 505.725 | 1.0000 |
| T11-1 | mk k | 121.287 | 121.287 | 1.0000 |
| T11-2 | mk k | 119.396 | 119.396 | 1.0000 |
| T11-3 | mk k | 104.399 | 104.399 | 1.0000 |
| T11-4 | k mk | 145.958 | 140.304 | 1.0403 |
| T12-1 | cn mc | 132.313 | 109.050 | 1.2133 |
| T12-2 | cn mc | 135.929 | 127.867 | 1.0630 |
| T12-3 | cn mc | 180.787 | 124.495 | 1.4522 |
| T12-4 | cn mc | 170.051 | 154.234 | 1.1026 |
| T13-1 | mc t cn | 423.942 | 423.942 | 1.0000 |
| T13-2 | t mc cn | 1796.722 | 616.685 | 2.9135 |
| T13-3 | t mc cn | 114.396 | 113.123 | 1.0113 |
| T13-4 | mc t cn | 109.965 | 109.965 | 1.0000 |
| T14-1 | mk t mc cn | 960.988 | 941.530 | 1.0207 |
| T14-2 | mk t mc cn | 3504.633 | 962.553 | 3.6410 |
| T14-3 | t mc mk cn | 116.307 | 112.727 | 1.0318 |
| T14-4 | mc t mk cn | 112.355 | 114.161 | 0.9842 |

Overall per-query oracle geometric-mean speedup: 1.0874 across 56 queries.

## Agent decision table

Hint order is from dry-run; plan difference compares its fingerprint with the no-hint default.

| Template | Table set | Split | agent_greedy hint / differs? | agent_untrained_greedy hint / differs? |
|---|---|---|---|---|
| T01 | {t,ci} | train | ci t / no | t ci / yes |
| T02 | {t,mk} | train | mk t / no | mk t / no |
| T03 | {t,mc} | train | mc t / no | mc t / no |
| T04 | {t,ci,n} | train | ci n t / yes | n ci t / yes |
| T05 | {t,mk,k} | train | mk t k / no | k mk t / yes |
| T06 | {t,ci,mk,k} | train | ci t mk k / yes | k mk t ci / yes |
| T07 | {t,ci,n} | test | ci n t / yes | n ci t / yes |
| T08 | {t,mk,k} | test | mk t k / no | k mk t / yes |
| T09 | {t,ci,mk,k} | test | ci t mk k / yes | k mk t ci / yes |
| T10 | {ci,n} | test | ci n / no | n ci / yes |
| T11 | {mk,k} | test | mk k / no | k mk / yes |
| T12 | {mc,cn} | test | mc cn / no | cn mc / yes |
| T13 | {t,mc,cn} | test | mc t cn / no | cn mc t / yes |
| T14 | {t,mk,mc,cn} | test | mk t mc cn / yes | cn mc t mk / yes |
