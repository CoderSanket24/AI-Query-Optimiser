Checkpoint train_count: 1176 | baseline: -5910.58039908
# Exact Shapley and GradientShap for the PPO join-order policy
Fixed random seed: 20261026
State bundle: sample_state.pt
State source: offline bundle (D:\College\TY SEM-I\EDI\ai query optimizer\ai_engine\xai\sample_state.pt)

## Seven-table mean feature vector
| Feature | Mean |
|---|---:|
| log_row_count | 0.82981884 |
| log_page_count | 0.77869469 |
| log_col_count | 0.63771516 |
| log_index_count | 0.28906485 |
| has_primary_key | 1.00000000 |
| has_foreign_key | 0.00000000 |
| log_table_size_bytes | 0.87022316 |
| avg_row_width_norm | 0.56831795 |
| row_density | 0.23519094 |
| is_in_query | 1.00000000 |
| row_growth_rate | 0.00000000 |

Constant features expected from the saved seven-table statistics: log_index_count, has_primary_key, has_foreign_key, is_in_query, row_growth_rate

## Three-table query
Query: SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=1990 LIMIT 10
Tables: ['title', 'cast_info', 'name']; aliases: ['t', 'ci', 'n']
Join conditions: t,ci, ci,n
Constant-feature normalization: aligned roundoff to mean baseline; maximum adjustment=2.98023223877e-08.

Connected-prefix order probabilities:
Skipped t → n → ci: ValueError: 'n' is not in list
Skipped n → t → ci: ValueError: 't' is not in list
- [t → ci → n]: 0.024471670389
- [ci → t → n]: 0.311204463243
- [ci → n → t]: 0.615892887115
- [n → ci → t]: 0.048430934548
Probability sum over accepted orders: 0.999999955297
Explained order (most probable): ci → n → t (π=0.615892887115)
f(x): -0.484682202339
f(mean baseline): -1.791759490967
f(x) - f(mean baseline): 1.307077288628
Constant feature check log_index_count: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check has_primary_key: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check has_foreign_key: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check is_in_query: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check row_growth_rate: input==baseline=PASS, masking delta=0, attribution=0.000000000000

### Exact Shapley at feature-group level
Players: the six varying features, each changed jointly across all tables.
Coalitions evaluated: 64
| Feature | Shapley value | |Shapley value| |
|---|---:|---:|
| log_row_count | 0.291770509879 | 0.291770509879 |
| log_page_count | 0.262606326739 | 0.262606326739 |
| log_col_count | 0.174208919207 | 0.174208919207 |
| log_index_count (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| has_primary_key (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| has_foreign_key (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| log_table_size_bytes | 0.131949615479 | 0.131949615479 |
| avg_row_width_norm | 0.183360849818 | 0.183360849818 |
| row_density | 0.263181067506 | 0.263181067506 |
| is_in_query (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| row_growth_rate (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
Feature-group efficiency check:
- sum(Shapley values): 1.307077288628
- f(x) - f(mean baseline): 1.307077288628
- difference: 0
- within 1e-6: PASS

### Exact Shapley at table level
Players: 3 tables; coalitions evaluated: 8
| Table | Alias | Shapley value | |Shapley value| |
|---|---|---:|---:|
| title | t | 0.520451734463 | 0.520451734463 |
| cast_info | ci | 0.841685036818 | 0.841685036818 |
| name | n | -0.055059482654 | 0.055059482654 |
Table-level efficiency check:
- sum(Shapley values): 1.307077288628
- f(x) - f(mean baseline): 1.307077288628
- difference: 0
- within 1e-6: PASS

### Captum GradientShap cross-check (Monte Carlo variant of Integrated Gradients)
Baseline: seven-table mean vector; stdevs=0; n_samples=200.

### GradientShap position attributions
| Table | log_row_count | log_page_count | log_col_count | log_index_count | has_primary_key | has_foreign_key | log_table_size_bytes | avg_row_width_norm | row_density | is_in_query | row_growth_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| title (t) | -0.04019858 | -0.13875069 | 0.28101230 | 0.00000000 | 0.00000000 | 0.00000000 | -0.06869595 | 0.19433786 | 0.29437777 | 0.00000000 | 0.00000000 |
| cast_info (ci) | 0.28893229 | 0.31221005 | -0.03582874 | 0.00000000 | 0.00000000 | 0.00000000 | 0.15454663 | 0.06607061 | 0.09375511 | 0.00000000 | 0.00000000 |
| name (n) | 0.05297089 | 0.09692259 | -0.06894385 | 0.00000000 | 0.00000000 | 0.00000000 | 0.04798205 | -0.07259183 | -0.11453592 | 0.00000000 | 0.00000000 |

Per-table totals of |attribution|:
- title (t): 1.0173732042
- cast_info (ci): 0.9513434172
- name (n): 0.4539471269

Per-feature totals of |attribution|:
- log_row_count: 0.3821017742
- log_page_count: 0.5478833318
- log_col_count: 0.3857848942
- log_index_count: 0.0000000000
- has_primary_key: 0.0000000000
- has_foreign_key: 0.0000000000
- log_table_size_bytes: 0.2712246180
- avg_row_width_norm: 0.3330003023
- row_density: 0.5026687980
- is_in_query: 0.0000000000
- row_growth_rate: 0.0000000000
Five constant features exactly zero in GradientShap positions: PASS (max |attribution|=0)

### Integrated Gradients comparison
Captum IntegratedGradients: mean baseline, n_steps=100.

### Integrated Gradients position attributions
| Table | log_row_count | log_page_count | log_col_count | log_index_count | has_primary_key | has_foreign_key | log_table_size_bytes | avg_row_width_norm | row_density | is_in_query | row_growth_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| title (t) | -0.03963216 | -0.13679560 | 0.27705264 | -0.00000000 | 0.00000000 | 0.00000000 | -0.06772797 | 0.19159950 | 0.29022974 | 0.00000000 | -0.00000000 |
| cast_info (ci) | 0.27956873 | 0.30209208 | -0.03466761 | 0.00000000 | -0.00000000 | -0.00000000 | 0.14953816 | 0.06392942 | 0.09071673 | -0.00000000 | 0.00000000 |
| name (n) | 0.05354461 | 0.09797233 | -0.06969056 | 0.00000000 | -0.00000000 | -0.00000000 | 0.04850173 | -0.07337806 | -0.11577644 | -0.00000000 | 0.00000000 |

Per-table totals of |attribution|:
- title (t): 1.0030376911
- cast_info (ci): 0.9205127358
- name (n): 0.4588637352

Per-feature totals of |attribution|:
- log_row_count: 0.3727454841
- log_page_count: 0.5368599892
- log_col_count: 0.3814108074
- log_index_count: 0.0000000000
- has_primary_key: 0.0000000000
- has_foreign_key: 0.0000000000
- log_table_size_bytes: 0.2657678723
- avg_row_width_norm: 0.3289069831
- row_density: 0.4967229068
- is_in_query: 0.0000000000
- row_growth_rate: 0.0000000000

### Exact SHAP and net IG comparison
Feature comparison sums signed IG position attributions over tables and compares them with exact feature-group Shapley.
| Feature | Exact group SHAP | Signed IG sum | Absolute difference | Relative difference |
|---|---:|---:|---:|---:|
| log_row_count | 0.2917705099 | 0.2934811711 | 0.0017106613 | 0.586304% |
| log_page_count | 0.2626063267 | 0.2632687986 | 0.0006624719 | 0.252268% |
| log_col_count | 0.1742089192 | 0.1726944745 | 0.0015144447 | 0.869327% |
| log_table_size_bytes | 0.1319496155 | 0.1303119212 | 0.0016376942 | 1.241151% |
| avg_row_width_norm | 0.1833608498 | 0.1821508706 | 0.0012099793 | 0.659890% |
| row_density | 0.2631810675 | 0.2651700079 | 0.0019889404 | 0.755731% |
Spearman correlation (six varying features): 1.00000000
Maximum absolute difference: 0.0019889404
Maximum relative difference: 1.241151% (denominator=max(|SHAP|, 1e-12))

### Exact table SHAP and net IG comparison
Table comparison sums signed IG attributions across all features for each table and compares them with exact table Shapley.
| Table | Alias | Exact table SHAP | Signed IG row sum | Absolute difference | Relative difference |
|---|---|---:|---:|---:|---:|
| title | t | 0.5204517345 | 0.5147261620 | 0.0057255725 | 1.100116% |
| cast_info | ci | 0.8416850368 | 0.8511775136 | 0.0094924768 | 1.127794% |
| name | n | -0.0550594827 | -0.0588263981 | 0.0037669155 | 6.841538% |
Table-level Spearman correlation: 1.00000000
Maximum absolute table difference: 0.0094924768
Maximum relative table difference: 6.841538% (denominator=max(|SHAP|, 1e-12))

## Four-table query (T06 parameter example)
Query: SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=1990 AND t.kind_id=1
Tables: ['title', 'cast_info', 'movie_keyword', 'keyword']; aliases: ['t', 'ci', 'mk', 'k']
Join conditions: t,ci, t,mk, mk,k
Constant-feature normalization: aligned roundoff to mean baseline; maximum adjustment=2.98023223877e-08.

Connected-prefix order probabilities:
Skipped t → ci → k → mk: ValueError: 'k' is not in list
Skipped t → k → ci → mk: ValueError: 'k' is not in list
Skipped t → k → mk → ci: ValueError: 'k' is not in list
Skipped ci → t → k → mk: ValueError: 'k' is not in list
Skipped ci → mk → t → k: ValueError: 'mk' is not in list
Skipped ci → mk → k → t: ValueError: 'mk' is not in list
Skipped ci → k → t → mk: ValueError: 'k' is not in list
Skipped ci → k → mk → t: ValueError: 'k' is not in list
Skipped mk → ci → t → k: ValueError: 'ci' is not in list
Skipped mk → ci → k → t: ValueError: 'ci' is not in list
Skipped mk → k → ci → t: ValueError: 'ci' is not in list
Skipped k → t → ci → mk: ValueError: 't' is not in list
Skipped k → t → mk → ci: ValueError: 't' is not in list
Skipped k → ci → t → mk: ValueError: 'ci' is not in list
Skipped k → ci → mk → t: ValueError: 'ci' is not in list
Skipped k → mk → ci → t: ValueError: 'ci' is not in list
- [t → ci → mk → k]: 0.011510889046
- [t → mk → ci → k]: 0.005626598839
- [t → mk → k → ci]: 0.000070727583
- [ci → t → mk → k]: 0.651925742626
- [mk → t → ci → k]: 0.215866193175
- [mk → t → k → ci]: 0.002713487251
- [mk → k → t → ci]: 0.104091495275
- [k → mk → t → ci]: 0.008194858208
Probability sum over accepted orders: 0.999999992004
Explained order (most probable): ci → t → mk → k (π=0.651925742626)
f(x): -0.427824616432
f(mean baseline): -1.386294364929
f(x) - f(mean baseline): 0.958469748497
Constant feature check log_index_count: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check has_primary_key: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check has_foreign_key: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check is_in_query: input==baseline=PASS, masking delta=0, attribution=0.000000000000
Constant feature check row_growth_rate: input==baseline=PASS, masking delta=0, attribution=0.000000000000

### Exact Shapley at feature-group level
Players: the six varying features, each changed jointly across all tables.
Coalitions evaluated: 64
| Feature | Shapley value | |Shapley value| |
|---|---:|---:|
| log_row_count | 0.440913932025 | 0.440913932025 |
| log_page_count | 0.523374122878 | 0.523374122878 |
| log_col_count | -0.199803410967 | 0.199803410967 |
| log_index_count (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| has_primary_key (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| has_foreign_key (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| log_table_size_bytes | 0.266570497553 | 0.266570497553 |
| avg_row_width_norm | -0.005694811046 | 0.005694811046 |
| row_density | -0.066890581946 | 0.066890581946 |
| is_in_query (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
| row_growth_rate (constant; zero by construction) | 0.000000000000 | 0.000000000000 |
Feature-group efficiency check:
- sum(Shapley values): 0.958469748497
- f(x) - f(mean baseline): 0.958469748497
- difference: -1.11022302463e-16
- within 1e-6: PASS

### Exact Shapley at table level
Players: 4 tables; coalitions evaluated: 16
| Table | Alias | Shapley value | |Shapley value| |
|---|---|---:|---:|
| title | t | 0.083197113127 | 0.083197113127 |
| cast_info | ci | 1.446544516832 | 1.446544516832 |
| movie_keyword | mk | -0.683946717530 | 0.683946717530 |
| keyword | k | 0.112674836069 | 0.112674836069 |
Table-level efficiency check:
- sum(Shapley values): 0.958469748497
- f(x) - f(mean baseline): 0.958469748497
- difference: 1.11022302463e-16
- within 1e-6: PASS

### Captum GradientShap cross-check (Monte Carlo variant of Integrated Gradients)
Baseline: seven-table mean vector; stdevs=0; n_samples=200.

### GradientShap position attributions
| Table | log_row_count | log_page_count | log_col_count | log_index_count | has_primary_key | has_foreign_key | log_table_size_bytes | avg_row_width_norm | row_density | is_in_query | row_growth_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| title (t) | -0.00667886 | -0.02305296 | 0.04668925 | 0.00000000 | 0.00000000 | 0.00000000 | -0.01141360 | 0.03228859 | 0.04890988 | 0.00000000 | 0.00000000 |
| cast_info (ci) | 0.44513717 | 0.48099956 | -0.05519875 | 0.00000000 | 0.00000000 | 0.00000000 | 0.23809887 | 0.10179023 | 0.14444175 | 0.00000000 | 0.00000000 |
| movie_keyword (mk) | -0.08188040 | -0.03468379 | -0.14723873 | 0.00000000 | 0.00000000 | 0.00000000 | -0.01717763 | -0.13310009 | -0.25061107 | 0.00000000 | 0.00000000 |
| keyword (k) | 0.06321261 | 0.08019243 | -0.03342524 | 0.00000000 | 0.00000000 | 0.00000000 | 0.03970351 | -0.01099319 | -0.01312957 | 0.00000000 | 0.00000000 |

Per-table totals of |attribution|:
- title (t): 0.1690331548
- cast_info (ci): 1.4656662941
- movie_keyword (mk): 0.6646916866
- keyword (k): 0.2406565547

Per-feature totals of |attribution|:
- log_row_count: 0.5969090462
- log_page_count: 0.6189287305
- log_col_count: 0.2825519741
- log_index_count: 0.0000000000
- has_primary_key: 0.0000000000
- has_foreign_key: 0.0000000000
- log_table_size_bytes: 0.3063936234
- avg_row_width_norm: 0.2781720757
- row_density: 0.4570922554
- is_in_query: 0.0000000000
- row_growth_rate: 0.0000000000
Five constant features exactly zero in GradientShap positions: PASS (max |attribution|=0)

### Integrated Gradients comparison
Captum IntegratedGradients: mean baseline, n_steps=100.

### Integrated Gradients position attributions
| Table | log_row_count | log_page_count | log_col_count | log_index_count | has_primary_key | has_foreign_key | log_table_size_bytes | avg_row_width_norm | row_density | is_in_query | row_growth_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| title (t) | -0.00721077 | -0.02488891 | 0.05040760 | -0.00000000 | 0.00000000 | 0.00000000 | -0.01232259 | 0.03486007 | 0.05280508 | 0.00000000 | -0.00000000 |
| cast_info (ci) | 0.45759422 | 0.49446017 | -0.05674346 | 0.00000000 | -0.00000000 | -0.00000000 | 0.24476197 | 0.10463878 | 0.14848390 | -0.00000000 | 0.00000000 |
| movie_keyword (mk) | -0.08189172 | -0.03468858 | -0.14725906 | -0.00000000 | 0.00000000 | 0.00000000 | -0.01718000 | -0.13311848 | -0.25064573 | 0.00000000 | -0.00000000 |
| keyword (k) | 0.06867316 | 0.08711976 | -0.03631264 | -0.00000000 | 0.00000000 | 0.00000000 | 0.04313324 | -0.01194282 | -0.01426375 | 0.00000000 | -0.00000000 |

Per-table totals of |attribution|:
- title (t): 0.1824950129
- cast_info (ci): 1.5066825151
- movie_keyword (mk): 0.6647835970
- keyword (k): 0.2614453733

Per-feature totals of |attribution|:
- log_row_count: 0.6153697968
- log_page_count: 0.6411574483
- log_col_count: 0.2907227576
- log_index_count: 0.0000000000
- has_primary_key: 0.0000000000
- has_foreign_key: 0.0000000000
- log_table_size_bytes: 0.3173977733
- avg_row_width_norm: 0.2845601737
- row_density: 0.4661984444
- is_in_query: 0.0000000000
- row_growth_rate: 0.0000000000

### Exact SHAP and net IG comparison
Feature comparison sums signed IG position attributions over tables and compares them with exact feature-group Shapley.
| Feature | Exact group SHAP | Signed IG sum | Absolute difference | Relative difference |
|---|---:|---:|---:|---:|
| log_row_count | 0.4409139320 | 0.4371649027 | 0.0037490293 | 0.850286% |
| log_page_count | 0.5233741229 | 0.5220024586 | 0.0013716643 | 0.262081% |
| log_col_count | -0.1998034110 | -0.1899075508 | 0.0098958602 | 4.952798% |
| log_table_size_bytes | 0.2665704976 | 0.2583926320 | 0.0081778655 | 3.067806% |
| avg_row_width_norm | -0.0056948110 | -0.0055624600 | 0.0001323510 | 2.324063% |
| row_density | -0.0668905819 | -0.0636204928 | 0.0032700891 | 4.888714% |
Spearman correlation (six varying features): 1.00000000
Maximum absolute difference: 0.0098958602
Maximum relative difference: 4.952798% (denominator=max(|SHAP|, 1e-12))

### Exact table SHAP and net IG comparison
Table comparison sums signed IG attributions across all features for each table and compares them with exact table Shapley.
| Table | Alias | Exact table SHAP | Signed IG row sum | Absolute difference | Relative difference |
|---|---|---:|---:|---:|---:|
| title | t | 0.0831971131 | 0.0936504826 | 0.0104533695 | 12.564582% |
| cast_info | ci | 1.4465445168 | 1.3931955099 | 0.0533490069 | 3.688031% |
| movie_keyword | mk | -0.6839467175 | -0.6647835970 | 0.0191631205 | 2.801844% |
| keyword | k | 0.1126748361 | 0.1364069581 | 0.0237321220 | 21.062486% |
Table-level Spearman correlation: 1.00000000
Maximum absolute table difference: 0.0533490069
Maximum relative table difference: 21.062486% (denominator=max(|SHAP|, 1e-12))

Full output saved to `xai/shap_report.md`.
