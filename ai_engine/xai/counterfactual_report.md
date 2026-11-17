# Greedy-order counterfactual search
Checkpoint train_count: 1176 | baseline: -5910.58039908
Fixed random seed: 20261026
State source: offline bundle (D:\College\TY SEM-I\EDI\ai query optimizer\ai_engine\xai\sample_state.pt)
No database access is performed.

## Three-table query
Query: SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=1990 LIMIT 10
Greedy baseline order: ci → n → t
Search bounds for each varying feature use its observed min/max across all seven saved table states.
Constant features are frozen. Reported state distance is L1 in normalized feature space.

### Smallest single-position bisection result
Validity: PASS (greedy order flipped)
Greedy order: ci → n → t
Counterfactual order: ci → t → n
Changed table-feature positions: 1
Normalized-state L1 change: 0.1132027209
| Table | Alias | Feature | State before | State after | |Δ state| | Real units before | Real units after | |Δ real units| |
|---|---|---|---:|---:|---:|---|---|---:|
| title | t | avg_row_width_norm | 0.62550336 | 0.51230061 | 0.11320275 | 115.1291 equivalent average row width (bytes/row) | 48.1169 equivalent average row width (bytes/row) | 67.0122 equivalent average row width (bytes/row) |
Single-position result: title (t) / avg_row_width_norm clipped range [0.50174183 bound, 0.62550336 input] search direction; real change 115.1291 equivalent average row width (bytes/row) → 48.1169 equivalent average row width (bytes/row).

### Adam projected gradient-search result
Validity: PASS (greedy order flipped)
Greedy order: ci → n → t
Counterfactual order: ci → t → n
Changed table-feature positions: 1
Normalized-state L1 change: 0.1132027507
Adam did not improve the validated single-position bisection seed.
| Table | Alias | Feature | State before | State after | |Δ state| | Real units before | Real units after | |Δ real units| |
|---|---|---|---:|---:|---:|---|---|---:|
| title | t | avg_row_width_norm | 0.62550336 | 0.51230061 | 0.11320275 | 115.1291 equivalent average row width (bytes/row) | 48.1169 equivalent average row width (bytes/row) | 67.0122 equivalent average row width (bytes/row) |

### Consistent primitive-stat counterfactual
Search changes one observed primitive statistic per table at a time; row width and density are recomputed from size/rows and rows/pages.
Continuous row/page/size statistics use scan plus bisection; column count is tested at observed integer values.
Index count and key flags stay fixed because they have no variation in the saved seven-table state; row_growth_rate is fixed at 0.
The selected result minimizes recomputed-state L1 among these single-primitive searches.
Validity: PASS (greedy order flipped)
Greedy order: ci → n → t
Counterfactual order: ci → t → n
Normalized-state L1 change: 0.1186326221
Changed primitive: name (n) / row_count: 4,170,976.460029 → 2,853,093.402188 rows (absolute change 1,317,883.057841 rows).
Recomputed derived values for name: avg_row_width 109.311059 → 159.803339 bytes/row; row_density 74.942074 → 51.262993 rows/page.
Changed normalized feature positions:
| Feature | Before | After |
|---|---:|---:|
| log_row_count | 0.87084788 | 0.84915352 |
| avg_row_width_norm | 0.61874163 | 0.66832173 |
| row_density | 0.14988415 | 0.10252599 |

## Four-table query (T06 parameter example)
Query: SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=1990 AND t.kind_id=1
Greedy baseline order: ci → t → mk → k
Search bounds for each varying feature use its observed min/max across all seven saved table states.
Constant features are frozen. Reported state distance is L1 in normalized feature space.

### Smallest single-position bisection result
Validity: PASS (greedy order flipped)
Greedy order: ci → t → mk → k
Counterfactual order: mk → t → ci → k
Changed table-feature positions: 1
Normalized-state L1 change: 0.1250574812
| Table | Alias | Feature | State before | State after | |Δ state| | Real units before | Real units after | |Δ real units| |
|---|---|---|---:|---:|---:|---|---|---:|
| cast_info | ci | row_density | 0.28651395 | 0.16145647 | 0.12505749 | 143.2570 equivalent rows per page | 80.7282 equivalent rows per page | 62.5287 equivalent rows per page |
Single-position result: cast_info (ci) / row_density clipped range [0.14230977 bound, 0.28651395 input] search direction; real change 143.2570 equivalent rows per page → 80.7282 equivalent rows per page.

### Adam projected gradient-search result
Validity: PASS (greedy order flipped)
Greedy order: ci → t → mk → k
Counterfactual order: mk → t → ci → k
Changed table-feature positions: 7
Normalized-state L1 change: 0.1207535565
Adam target choice: step=1, ci → mk; iterations=331 (best valid checkpoint)
| Table | Alias | Feature | State before | State after | |Δ state| | Real units before | Real units after | |Δ real units| |
|---|---|---|---:|---:|---:|---|---|---:|
| cast_info | ci | log_row_count | 0.99430358 | 0.98961699 | 0.00468659 | 36,203,911.51 equivalent row count | 33,352,448.70 equivalent row count | 2,851,462.8115 equivalent row count |
| cast_info | ci | log_col_count | 0.68301076 | 0.68302208 | 0.00001132 | 7.00 equivalent column count | 7.00 equivalent column count | 0.0003 equivalent column count |
| cast_info | ci | avg_row_width_norm | 0.53458685 | 0.60638338 | 0.07179654 | 57.1840 equivalent average row width (bytes/row) | 99.4203 equivalent average row width (bytes/row) | 42.2363 equivalent average row width (bytes/row) |
| cast_info | ci | row_density | 0.28651395 | 0.24757010 | 0.03894386 | 143.2570 equivalent rows per page | 123.7850 equivalent rows per page | 19.4719 equivalent rows per page |
| movie_keyword | mk | log_row_count | 0.87548846 | 0.87839139 | 0.00290293 | 4,523,928.25 equivalent row count | 4,759,747.60 equivalent row count | 235,819.3468 equivalent row count |
| movie_keyword | mk | log_page_count | 0.80130196 | 0.80244064 | 0.00113869 | 24,480.00 equivalent page count | 24,834.10 equivalent page count | 354.0983 equivalent page count |
| movie_keyword | mk | log_table_size_bytes | 0.88340652 | 0.88468015 | 0.00127363 | 200,540,214.52 equivalent table size (bytes) | 206,144,139.57 equivalent table size (bytes) | 5,603,925.0435 equivalent table size (bytes) |

### Consistent primitive-stat counterfactual
Search changes one observed primitive statistic per table at a time; row width and density are recomputed from size/rows and rows/pages.
Continuous row/page/size statistics use scan plus bisection; column count is tested at observed integer values.
Index count and key flags stay fixed because they have no variation in the saved seven-table state; row_growth_rate is fixed at 0.
The selected result minimizes recomputed-state L1 among these single-primitive searches.
Validity: PASS (greedy order flipped)
Greedy order: ci → t → mk → k
Counterfactual order: mk → t → ci → k
Normalized-state L1 change: 0.1230369359
Changed primitive: cast_info (ci) / row_count: 36,203,911.509565 → 27,308,947.690578 rows (absolute change 8,894,963.818987 rows).
Recomputed derived values for cast_info: avg_row_width 57.183913 → 75.809634 bytes/row; row_density 143.256991 → 108.060083 rows/page.
Changed normalized feature positions:
| Feature | Before | After |
|---|---:|---:|
| log_row_count | 0.99430358 | 0.97819602 |
| avg_row_width_norm | 0.53458673 | 0.57112229 |
| row_density | 0.28651398 | 0.21612017 |

Full output saved to `xai/counterfactual_report.md`.
