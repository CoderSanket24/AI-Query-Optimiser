# JoinSense explanation sanity and stability checks
Checkpoint train_count: 1176 | baseline: -5910.58039908
Fixed base seed: 20261026
State source: offline bundle (D:\College\TY SEM-I\EDI\ai query optimizer\ai_engine\xai\sample_state.pt)
No database access is performed.

## Three-table query
Query: SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=1990 LIMIT 10
Trained greedy order: ci → n → t
This trained order is held fixed for randomization, stability, and deletion log π scores.
Trained log π(order | x): -0.484682202339
Trained exact feature-group Shapley ranking:
| Rank | Feature | Shapley value | |Shapley| |
|---:|---|---:|---:|
| 1 | log_row_count | 0.2917705099 | 0.2917705099 |
| 2 | row_density | 0.2631810675 | 0.2631810675 |
| 3 | log_page_count | 0.2626063267 | 0.2626063267 |
| 4 | avg_row_width_norm | 0.1833608498 | 0.1833608498 |
| 5 | log_col_count | 0.1742089192 | 0.1742089192 |
| 6 | log_table_size_bytes | 0.1319496155 | 0.1319496155 |

### Model-randomization sanity test
30 deterministic random seeds per layer and reset mode; statistics use sample SD (ddof=1).
Cascading resets cumulative layers in order policy_head → attention_layer → feature_layer.
Independent resets start from the trained model and reinitialize only the named layer.
Spearman uses absolute feature-group Shapley ranks over the six varying features.
| Reset mode | Layer | Spearman mean ± SD | |Spearman| mean ± SD | Δ log π(order) mean ± SD |
|---|---|---:|---:|---:|
| Cascading | policy_head | 1.000000 ± 0.000000 | 1.000000 ± 0.000000 | +0.00000000 ± 0.00000000 |
| Cascading | attention_layer | 0.464762 ± 0.340380 | 0.504762 ± 0.275209 | -1.30065012 ± 0.09703737 |
| Cascading | feature_layer | 0.091429 ± 0.412977 | 0.354286 ± 0.222151 | -1.30805006 ± 0.01604351 |
| Independent | policy_head | 1.000000 ± 0.000000 | 1.000000 ± 0.000000 | +0.00000000 ± 0.00000000 |
| Independent | attention_layer | 0.480000 ± 0.387954 | 0.537143 ± 0.300635 | -1.26603285 ± 0.08085384 |
| Independent | feature_layer | 0.118095 ± 0.477781 | 0.394286 ± 0.286147 | -1.30153261 ± 0.07674433 |

Null baseline: Shapley rank correlation between two independently randomized models.
Each model independently reinitializes all three layers; 30 independent model pairs.
Signed Spearman mean ± SD: 0.158095 ± 0.471912
Absolute Spearman mean ± SD: 0.398095 ± 0.290883

### GradientShap seed stability
Captum GradientShap: 200 samples/run, stdevs=0; feature score is |signed sum over table positions|.
Seeds: 20; pairwise comparisons: 190
Mean pairwise Spearman: 1.00000000
Top-ranked feature counts: log_row_count=20
Distinct top-ranked features: 1 of 6

### State-perturbation stability
Twenty independent Gaussian state perturbations; σ=1% of each feature's seven-table range; values clipped to observed ranges; constants frozen.
Perturbations: 20; pairwise comparisons: 190
Mean pairwise Spearman: 0.96120301
Top-ranked feature counts: log_page_count=1, log_row_count=19
Distinct top-ranked features: 2 of 6

### Shapley deletion test
Deletion replaces each selected feature jointly across all tables with its mean-baseline value.
Random reference averages 20 seeded feature permutations; values shown are log π(order | masked x).
Shapley removal order: log_row_count → row_density → log_page_count → avg_row_width_norm → log_col_count → log_table_size_bytes
| k | Shapley-ranked log π | Random mean | Random SD (20 sets) |
|---:|---:|---:|---:|
| 1 | -0.611943185329 | -0.568579390645 | 0.026732475022 |
| 2 | -0.781280517578 | -0.693098133802 | 0.054867850476 |
| 3 | -1.047285676003 | -0.877067115903 | 0.072861375849 |
| 4 | -1.306524872780 | -1.110626807809 | 0.112202014995 |
| 5 | -1.555229544640 | -1.400860667229 | 0.108815405871 |
| 6 | -1.791759490967 | -1.791759490967 | 0.000000000000 |

## Four-table query (T06 parameter example)
Query: SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=1990 AND t.kind_id=1
Trained greedy order: ci → t → mk → k
This trained order is held fixed for randomization, stability, and deletion log π scores.
Trained log π(order | x): -0.427824616432
Trained exact feature-group Shapley ranking:
| Rank | Feature | Shapley value | |Shapley| |
|---:|---|---:|---:|
| 1 | log_page_count | 0.5233741229 | 0.5233741229 |
| 2 | log_row_count | 0.4409139320 | 0.4409139320 |
| 3 | log_table_size_bytes | 0.2665704976 | 0.2665704976 |
| 4 | log_col_count | -0.1998034110 | 0.1998034110 |
| 5 | row_density | -0.0668905819 | 0.0668905819 |
| 6 | avg_row_width_norm | -0.0056948110 | 0.0056948110 |

### Model-randomization sanity test
30 deterministic random seeds per layer and reset mode; statistics use sample SD (ddof=1).
Cascading resets cumulative layers in order policy_head → attention_layer → feature_layer.
Independent resets start from the trained model and reinitialize only the named layer.
Spearman uses absolute feature-group Shapley ranks over the six varying features.
| Reset mode | Layer | Spearman mean ± SD | |Spearman| mean ± SD | Δ log π(order) mean ± SD |
|---|---|---:|---:|---:|
| Cascading | policy_head | 1.000000 ± 0.000000 | 1.000000 ± 0.000000 | +0.00000000 ± 0.00000000 |
| Cascading | attention_layer | 0.859048 ± 0.151359 | 0.859048 ± 0.151359 | -0.96098664 ± 0.08557136 |
| Cascading | feature_layer | 0.649524 ± 0.265802 | 0.649524 ± 0.265802 | -0.95786072 ± 0.02095988 |
| Independent | policy_head | 1.000000 ± 0.000000 | 1.000000 ± 0.000000 | +0.00000000 ± 0.00000000 |
| Independent | attention_layer | 0.708571 ± 0.361824 | 0.777143 ± 0.159768 | -0.92499823 ± 0.06682466 |
| Independent | feature_layer | 0.752381 ± 0.205940 | 0.752381 ± 0.205940 | -0.92193025 ± 0.09689847 |

Null baseline: Shapley rank correlation between two independently randomized models.
Each model independently reinitializes all three layers; 30 independent model pairs.
Signed Spearman mean ± SD: 0.432381 ± 0.292504
Absolute Spearman mean ± SD: 0.447619 ± 0.267744

### GradientShap seed stability
Captum GradientShap: 200 samples/run, stdevs=0; feature score is |signed sum over table positions|.
Seeds: 20; pairwise comparisons: 190
Mean pairwise Spearman: 1.00000000
Top-ranked feature counts: log_page_count=20
Distinct top-ranked features: 1 of 6

### State-perturbation stability
Twenty independent Gaussian state perturbations; σ=1% of each feature's seven-table range; values clipped to observed ranges; constants frozen.
Perturbations: 20; pairwise comparisons: 190
Mean pairwise Spearman: 1.00000000
Top-ranked feature counts: log_page_count=20
Distinct top-ranked features: 1 of 6

### Shapley deletion test
Deletion replaces each selected feature jointly across all tables with its mean-baseline value.
Random reference averages 20 seeded feature permutations; values shown are log π(order | masked x).
Shapley removal order: log_page_count → log_row_count → log_table_size_bytes → log_col_count → row_density → avg_row_width_norm
| k | Shapley-ranked log π | Random mean | Random SD (20 sets) |
|---:|---:|---:|---:|
| 1 | -0.839320063591 | -0.496186827123 | 0.204449278392 |
| 2 | -1.354718804359 | -0.655989383161 | 0.330415125911 |
| 3 | -1.796010255814 | -0.800086176395 | 0.411401565669 |
| 4 | -1.397326946259 | -0.918981085718 | 0.364095840529 |
| 5 | -1.319426655769 | -1.098505115509 | 0.318007936862 |
| 6 | -1.386294364929 | -1.386294364929 | 0.000000000000 |

Full output saved to `xai/explain_checks_report.md`.
