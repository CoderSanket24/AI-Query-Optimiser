# T03 cliff isolation and policy sensitivity

Other active PostgreSQL sessions before diagnostics: **0**.
Run settings match `run_eval.py` config A: JIT off, synchronized scans off, `max_parallel_workers_per_gather=0`, and the existing harness session settings. The diagnostic writes only this report; `raw.csv`, `dry_run.csv`, and checkpoints were unchanged by SHA-256.

## A. T03 cliff isolation

Cases were shuffled with a fixed seed. Each case has one discarded warm-up and five measured runs; medians and CV use successful `Execution Time` values from `run_eval.execution`.

Median execution time (ms); columns are `(company_type_id, plan)`.

| Year | (1, unhinted) | (1, mc t) | (1, t mc) | (2, unhinted) | (2, mc t) | (2, t mc) |
|---:|---:|---:|---:|---:|---:|---:|
| 1980 | 428.574 | 566.251 | 589.861 | 2,228.404 | 3,068.754 | 554.723 |
| 1985 | 416.729 | 558.818 | 619.423 | 1,880.482 | 1,897.744 | 607.509 |
| 1990 | 558.669 | 427.579 | 604.584 | 1,873.510 | 2,305.060 | 631.742 |
| 1995 | 437.154 | 592.891 | 619.076 | 2,027.580 | 2,189.818 | 674.625 |
| 2000 | 436.954 | 441.218 | 619.868 | 1,986.478 | 1,863.784 | 639.019 |
| 2005 | 492.987 | 504.685 | 642.359 | 1,881.664 | 1,957.695 | 668.380 |
| 2010 | 702.127 | 627.300 | 795.356 | 2,020.514 | 2,722.390 | 637.820 |

Filtered row counts and per-case measurement detail:

| Year | Company type | Plan | Median ms | CV | Successful runs | Fingerprint | Title rows | Company rows | Hint accepted | Timeouts / errors |
|---:|---:|---|---:|---:|---:|---|---:|---:|---:|---|
| 1980 | 1 | unhinted | 428.574 | 0.0831 | 5/5 | `7a27e4b2ccd55043dfb1bc914281a3040ce9dd85fc534293374805d3d292831b` | 14,779 | 1,274,246 | — | — |
| 1980 | 1 | mc t | 566.251 | 0.1506 | 5/5 | `7a27e4b2ccd55043dfb1bc914281a3040ce9dd85fc534293374805d3d292831b` | 14,779 | 1,274,246 | yes | — |
| 1980 | 1 | t mc | 589.861 | 0.0246 | 5/5 | `c15fd557247b5551737f308782ecbad9c1724b762a77d154ab2aeca77218d4a9` | 14,779 | 1,274,246 | yes | — |
| 1980 | 2 | unhinted | 2,228.404 | 0.1551 | 5/5 | `abfbdbc0930ed96c6a376aa54966271638c16f09273bd5082c222c2d404534cc` | 14,779 | 1,334,883 | — | — |
| 1980 | 2 | mc t | 3,068.754 | 0.0409 | 5/5 | `abfbdbc0930ed96c6a376aa54966271638c16f09273bd5082c222c2d404534cc` | 14,779 | 1,334,883 | yes | — |
| 1980 | 2 | t mc | 554.723 | 0.0282 | 5/5 | `24705a02e28216ba6fb910dd2742a9f75248560e5bc1db4fe232daeb5cc23fac` | 14,779 | 1,334,883 | yes | — |
| 1985 | 1 | unhinted | 416.729 | 0.0249 | 5/5 | `a39def70f29873e3dfa6b7f137f7f82923091cb539052ab95b947ea476d2bbaa` | 18,391 | 1,274,246 | — | — |
| 1985 | 1 | mc t | 558.818 | 0.1025 | 5/5 | `a39def70f29873e3dfa6b7f137f7f82923091cb539052ab95b947ea476d2bbaa` | 18,391 | 1,274,246 | yes | — |
| 1985 | 1 | t mc | 619.423 | 0.0264 | 5/5 | `0c43781a0fefdd599dbaaa6bae7cb61a7412db01c119269505faaa4a956897f1` | 18,391 | 1,274,246 | yes | — |
| 1985 | 2 | unhinted | 1,880.482 | 0.1885 | 5/5 | `9b9e72b23f60cdc52346762bcc45c4acf39a430a4816344dbb398effc87cd437` | 18,391 | 1,334,883 | — | — |
| 1985 | 2 | mc t | 1,897.744 | 0.1328 | 5/5 | `9b9e72b23f60cdc52346762bcc45c4acf39a430a4816344dbb398effc87cd437` | 18,391 | 1,334,883 | yes | — |
| 1985 | 2 | t mc | 607.509 | 0.0533 | 5/5 | `4661fc068936cf4877e46a2a4f66d172496c15e150ebc00571e92f268f861ad5` | 18,391 | 1,334,883 | yes | — |
| 1990 | 1 | unhinted | 558.669 | 0.1248 | 5/5 | `d72cbb599911f0e763351c9b3ef992f13c08d88453b236987a040e81b1b78f72` | 23,040 | 1,274,246 | — | — |
| 1990 | 1 | mc t | 427.579 | 0.0168 | 5/5 | `d72cbb599911f0e763351c9b3ef992f13c08d88453b236987a040e81b1b78f72` | 23,040 | 1,274,246 | yes | — |
| 1990 | 1 | t mc | 604.584 | 0.0407 | 5/5 | `86cb27d465e66cc45b6d0e9588371b44e046b23caed318205f7ecf8908abfee7` | 23,040 | 1,274,246 | yes | — |
| 1990 | 2 | unhinted | 1,873.510 | 0.1454 | 5/5 | `4ae9045b02a69eb2b26e21d25943e41ec79e4fa5b1f3c5e6f35d2cd73c49bc2d` | 23,040 | 1,334,883 | — | — |
| 1990 | 2 | mc t | 2,305.060 | 0.1040 | 5/5 | `4ae9045b02a69eb2b26e21d25943e41ec79e4fa5b1f3c5e6f35d2cd73c49bc2d` | 23,040 | 1,334,883 | yes | — |
| 1990 | 2 | t mc | 631.742 | 0.1118 | 5/5 | `da48494c581e51bf67b7c79caee21b2e009f5438a08ce52bd80124867b00b731` | 23,040 | 1,334,883 | yes | — |
| 1995 | 1 | unhinted | 437.154 | 0.0698 | 5/5 | `af426d6b103103414c804ae017019d3f44a4f3bada98fb86fae9135271df502b` | 36,437 | 1,274,246 | — | — |
| 1995 | 1 | mc t | 592.891 | 0.1275 | 5/5 | `af426d6b103103414c804ae017019d3f44a4f3bada98fb86fae9135271df502b` | 36,437 | 1,274,246 | yes | — |
| 1995 | 1 | t mc | 619.076 | 0.0463 | 5/5 | `24c3a85115d9dbdc8d864891f9d59c5363b6fc683e68648a137d79dcf68f5951` | 36,437 | 1,274,246 | yes | — |
| 1995 | 2 | unhinted | 2,027.580 | 0.1499 | 5/5 | `da7386ceb15199cbd42710056ddb7e4b77ade353887438595c6530ab1695ac12` | 36,437 | 1,334,883 | — | — |
| 1995 | 2 | mc t | 2,189.818 | 0.1559 | 5/5 | `da7386ceb15199cbd42710056ddb7e4b77ade353887438595c6530ab1695ac12` | 36,437 | 1,334,883 | yes | — |
| 1995 | 2 | t mc | 674.625 | 0.1801 | 5/5 | `0c58765f08a26126a163572d5fa1616eafc2db1374919301af50c229dce27d87` | 36,437 | 1,334,883 | yes | — |
| 2000 | 1 | unhinted | 436.954 | 0.0218 | 5/5 | `1a8025e0310204f1acb0f3167ad7ac4d816b36c8a4a5d3c97d697e337fea474a` | 53,013 | 1,274,246 | — | — |
| 2000 | 1 | mc t | 441.218 | 0.0254 | 5/5 | `1a8025e0310204f1acb0f3167ad7ac4d816b36c8a4a5d3c97d697e337fea474a` | 53,013 | 1,274,246 | yes | — |
| 2000 | 1 | t mc | 619.868 | 0.0536 | 5/5 | `da5cab7ae8709b5cb39bf57fffed99efc3838d1f3184fc61a0f3b9b229adbf7f` | 53,013 | 1,274,246 | yes | — |
| 2000 | 2 | unhinted | 1,986.478 | 0.1449 | 5/5 | `06f9a3b52399fc59cb41e80240aff9e75984aa147b16755bb4bbbf1db254620c` | 53,013 | 1,334,883 | — | — |
| 2000 | 2 | mc t | 1,863.784 | 0.1400 | 5/5 | `06f9a3b52399fc59cb41e80240aff9e75984aa147b16755bb4bbbf1db254620c` | 53,013 | 1,334,883 | yes | — |
| 2000 | 2 | t mc | 639.019 | 0.0257 | 5/5 | `5824668173f78b867c5ad93f6ae5247e545b73fcad798d60e0e6b9772c9e1be0` | 53,013 | 1,334,883 | yes | — |
| 2005 | 1 | unhinted | 492.987 | 0.1040 | 5/5 | `f6041897a159c53cfa8934cf3464462e7aadb20d6b7a0cdceb89aabc9d1179af` | 95,005 | 1,274,246 | — | — |
| 2005 | 1 | mc t | 504.685 | 0.0474 | 5/5 | `f6041897a159c53cfa8934cf3464462e7aadb20d6b7a0cdceb89aabc9d1179af` | 95,005 | 1,274,246 | yes | — |
| 2005 | 1 | t mc | 642.359 | 0.0838 | 5/5 | `6ed57812dfd1be565e0b8377cc533af1db2e59f6e2439ccbf6e19770b9be262a` | 95,005 | 1,274,246 | yes | — |
| 2005 | 2 | unhinted | 1,881.664 | 0.0318 | 5/5 | `c92f9d274f0e6bddc529182a0a164b8e35893e80723e2d6ab27e2c24829e320e` | 95,005 | 1,334,883 | — | — |
| 2005 | 2 | mc t | 1,957.695 | 0.0558 | 5/5 | `c92f9d274f0e6bddc529182a0a164b8e35893e80723e2d6ab27e2c24829e320e` | 95,005 | 1,334,883 | yes | — |
| 2005 | 2 | t mc | 668.380 | 0.0883 | 5/5 | `692d72a999384c806a9f593f8783e27c0ebe59e50a695cc64f69695333f24d49` | 95,005 | 1,334,883 | yes | — |
| 2010 | 1 | unhinted | 702.127 | 0.1805 | 5/5 | `18b32f15e85adf271d645db3a3b42700eff65e3f8ff4cb466e3e5eef4f129de7` | 141,703 | 1,274,246 | — | — |
| 2010 | 1 | mc t | 627.300 | 0.0339 | 5/5 | `18b32f15e85adf271d645db3a3b42700eff65e3f8ff4cb466e3e5eef4f129de7` | 141,703 | 1,274,246 | yes | — |
| 2010 | 1 | t mc | 795.356 | 0.1118 | 5/5 | `7612be21af71ce125e94437f3a24649c2141258fe458e0e6c40b44a5a870ded7` | 141,703 | 1,274,246 | yes | — |
| 2010 | 2 | unhinted | 2,020.514 | 0.0375 | 5/5 | `7dbfdeb998bc9048a3d8fd3b1577375c58b0854ee69415db8be57ccfec19390d` | 141,703 | 1,334,883 | — | — |
| 2010 | 2 | mc t | 2,722.390 | 0.0245 | 5/5 | `7dbfdeb998bc9048a3d8fd3b1577375c58b0854ee69415db8be57ccfec19390d` | 141,703 | 1,334,883 | yes | — |
| 2010 | 2 | t mc | 637.820 | 0.0566 | 5/5 | `2714a1e7376c72eebbffd2ad9f37fe8f80bb3708b1715ec55d8b402b43a757e2` | 141,703 | 1,334,883 | yes | — |

## B. Paired re-measurement

For each query, unhinted and hinted warm-ups were discarded. Seven paired blocks were run with unhinted/hinted order alternating ABAB; the starting arm and the order of query blocks were randomized. Speedup samples are paired block ratios (unhinted / hinted); the 95% interval bootstraps the median over 10,000 paired resamples. Identical fingerprints are ties by construction (speedup 1.0).

| Query | Raw fastest order | Default median ms | Hint median ms | Same fingerprint | Median paired speedup | Bootstrap 95% CI | Valid pairs |
|---|---|---:|---:|---:|---:|---:|---:|
| T03-1 | `mc t` | 443.904 | 431.112 | yes | 1.0000× | [1.0000, 1.0000] | 7/7 |
| T03-2 | `t mc` | 2,002.197 | 608.945 | no | 3.2875× | [3.0202, 3.3504] | 7/7 |
| T03-3 | `mc t` | 437.380 | 432.770 | yes | 1.0000× | [1.0000, 1.0000] | 7/7 |
| T03-4 | `t mc` | 1,886.954 | 619.655 | no | 3.0456× | [2.5997, 3.1235] | 7/7 |
| T13-1 | `mc t cn` | 490.699 | 471.402 | yes | 1.0000× | [1.0000, 1.0000] | 7/7 |
| T13-2 | `t mc cn` | 2,114.898 | 775.562 | no | 2.7269× | [2.6789, 2.7746] | 7/7 |
| T14-1 | `mk t mc cn` | 1,016.878 | 1,303.443 | no | 0.7924× | [0.7753, 0.8137] | 7/7 |
| T14-2 | `mk t mc cn` | 4,017.829 | 1,327.196 | no | 2.9859× | [2.9447, 3.0712] | 7/7 |

## C. Empty-result census

Ran one unhinted `EXPLAIN (ANALYZE, FORMAT JSON)` per workload query: 56 queries; 0 errors.
Actual rows entering the top Aggregate are the first child node's `Actual Rows × Actual Loops`.

| Query | Template | Params | Rows entering Aggregate | Never-executed nodes |
|---|---|---|---:|---|
| T09-4 | T09 | `(2015, 4)` | 0 | Index Only Scan keyword k using keyword_pkey |
| T13-3 | T13 | `(2010, 3)` | 0 | Index Scan title t using title_pkey, Index Scan company_name cn using company_name_pkey |
| T13-4 | T13 | `(2015, 4)` | 0 | Index Scan title t using title_pkey, Index Scan company_name cn using company_name_pkey |
| T14-3 | T14 | `(2010, 3)` | 0 | Index Scan title t using title_pkey, Index Scan company_name cn using company_name_pkey |
| T14-4 | T14 | `(2015, 4)` | 0 | Index Scan title t using title_pkey, Index Scan company_name cn using company_name_pkey |

## D. Sensitivity from raw.csv

Statistics follow `analyze_eval.py`: same-fingerprint query pairs are tied at 1.0; query bootstrap is the main 10,000-draw CI; template bootstrap resamples templates and is omitted below eight templates; noise-aware bands are `max(5%, 2 × default CV)`.

| Cohort | Queries | Templates | Geometric mean speedup | Query-bootstrap 95% CI | Template-bootstrap 95% CI | Noise-aware win / tie / loss |
|---|---:|---:|---:|---:|---:|---:|
| All queries | 56 | 14 | 0.7893× | [0.6749, 0.9113] | [0.6271, 0.9627] | 1 / 43 / 12 |
| Exclude census rows ≤100 | 51 | 14 | 0.8384× | [0.7349, 0.9483] | [0.6520, 1.0252] | 1 / 40 / 10 |
| Exclude four large-fraction queries | 52 | 14 | 0.7560× | [0.6428, 0.8678] | [0.5909, 0.9386] | 0 / 40 / 12 |
| Exclude both sets | 47 | 14 | 0.8036× | [0.7037, 0.8989] | [0.6198, 0.9839] | 0 / 37 / 10 |
