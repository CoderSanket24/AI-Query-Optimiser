# JoinSense statistics drift sensitivity
Checkpoint train_count: 1176 | baseline: -5910.58039908
Fixed base seed: 20261026
State source: offline bundle (D:\College\TY SEM-I\EDI\ai query optimizer\ai_engine\xai\sample_state.pt)
No database access is performed.
Raw inversion uses explain_counterfactual.inverse_normalized_feature; derived values and all features are rebuilt with schema_vectorizer._build_feature_vector.

## Recovered raw statistics for all seven saved tables
Round-trip max feature error after rebuilding all 11 features: 1.19209289551e-07
| Table | Rows | Pages | Columns | Size bytes | Avg width bytes/row | Rows/page |
|---|---:|---:|---:|---:|---:|---:|
| title | 2562146.08 | 36008.01 | 12.0000 | 294977388.38 | 115.129028 | 71.154890 |
| cast_info | 36203911.51 | 252720.03 | 7.0000 | 2070281323.38 | 57.183913 | 143.256991 |
| movie_keyword | 4523928.25 | 24480.00 | 3.0000 | 200540214.52 | 44.328779 | 184.800998 |
| movie_companies | 2609128.06 | 18824.00 | 5.0000 | 154206168.15 | 59.102568 | 138.606481 |
| name | 4170976.46 | 55656.01 | 9.0000 | 455933852.54 | 109.311059 | 74.942074 |
| keyword | 134170.02 | 1008.00 | 3.0000 | 8257530.71 | 61.545276 | 133.105221 |
| company_name | 234997.04 | 3040.00 | 7.0000 | 24903670.31 | 105.974402 | 77.301665 |

## Three-table query
Query: SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=1990 LIMIT 10
Tables: ['title', 'cast_info', 'name']; aliases: ['t', 'ci', 'n']
Base order: ci → n → t
Raw-stat round-trip max feature error: 1.19209289551e-07
Greedy order preserved after raw-stat reconstruction: True
Reconstructed statistics (derived width/density shown for confirmation):
| Table | Rows | Pages | Columns | Size bytes | Avg width bytes/row | Rows/page |
|---|---:|---:|---:|---:|---:|---:|
| title | 2562146.08 | 36008.01 | 12.0000 | 294977388.38 | 115.129028 | 71.154890 |
| cast_info | 36203911.51 | 252720.03 | 7.0000 | 2070281323.38 | 57.183913 | 143.256991 |
| name | 4170976.46 | 55656.01 | 9.0000 | 455933852.54 | 109.311059 | 74.942074 |

All trials rebuild the 11 features through schema_vectorizer._build_feature_vector; row_growth_rate is fixed at 0.
Signs are independently sampled per table, and each configuration has 200 trials.
Cause attribution: a table is counted when rolling its primitive stats back alone restores the baseline order; otherwise the flip is marked interaction.
| Mode | δ | Flip fraction | 95% Wilson interval | Most common new order | Most frequent table cause | Cause counts |
|---|---:|---:|---:|---|---|---|

Mode A — real growth: rows, pages, and size share each table's 1 ± δ factor
| real_growth | 2% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 5% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 10% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 20% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |

Mode B — stale estimate: only row_count changes; pages and size stay fixed
| stale_reltuples | 2% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 5% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 10% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 20% | 38/200 (0.190) | [0.142, 0.250] | ci → t → n (38/38 flips) | tie: t, n (38 necessity hits each) | t=38, n=38 |

## Four-table query (T06 parameter example)
Query: SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=1990 AND t.kind_id=1
Tables: ['title', 'cast_info', 'movie_keyword', 'keyword']; aliases: ['t', 'ci', 'mk', 'k']
Base order: ci → t → mk → k
Raw-stat round-trip max feature error: 1.19209289551e-07
Greedy order preserved after raw-stat reconstruction: True
Reconstructed statistics (derived width/density shown for confirmation):
| Table | Rows | Pages | Columns | Size bytes | Avg width bytes/row | Rows/page |
|---|---:|---:|---:|---:|---:|---:|
| title | 2562146.08 | 36008.01 | 12.0000 | 294977388.38 | 115.129028 | 71.154890 |
| cast_info | 36203911.51 | 252720.03 | 7.0000 | 2070281323.38 | 57.183913 | 143.256991 |
| movie_keyword | 4523928.25 | 24480.00 | 3.0000 | 200540214.52 | 44.328779 | 184.800998 |
| keyword | 134170.02 | 1008.00 | 3.0000 | 8257530.71 | 61.545276 | 133.105221 |

All trials rebuild the 11 features through schema_vectorizer._build_feature_vector; row_growth_rate is fixed at 0.
Signs are independently sampled per table, and each configuration has 200 trials.
Cause attribution: a table is counted when rolling its primitive stats back alone restores the baseline order; otherwise the flip is marked interaction.
| Mode | δ | Flip fraction | 95% Wilson interval | Most common new order | Most frequent table cause | Cause counts |
|---|---:|---:|---:|---|---|---|

Mode A — real growth: rows, pages, and size share each table's 1 ± δ factor
| real_growth | 2% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 5% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 10% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| real_growth | 20% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |

Mode B — stale estimate: only row_count changes; pages and size stay fixed
| stale_reltuples | 2% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 5% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 10% | 0/200 (0.000) | [0.000, 0.019] | none | none (no order flips) | none |
| stale_reltuples | 20% | 46/200 (0.230) | [0.177, 0.293] | mk → t → ci → k (37/46 flips) | tie: ci, mk (46 necessity hits each) | ci=46, mk=46 |

Full output saved to `xai/drift_report.md`.
