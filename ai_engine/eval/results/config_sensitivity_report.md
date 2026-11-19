# Configuration sensitivity: T03, T13, T14

Other active PostgreSQL sessions before measurements: **0**.

Settings shared with `run_eval.py`: JIT off, synchronized scans off, `max_parallel_workers_per_gather=0`, and its remaining session settings. Configuration A leaves the requested planner settings at server defaults; B applies `random_page_cost=1.1` and `effective_cache_size=5GB`; C adds `work_mem=64MB`.

Each case has one discarded warm-up followed by five measured `EXPLAIN ANALYZE` runs. Medians and CV use `Execution Time` (`exec_ms`) from successful measured runs; CV is sample standard deviation divided by the mean. Fingerprints are SHA-256 of the normalized `EXPLAIN (COSTS OFF)` plan. Equality compares the full fingerprint with the previously fastest hinted order inferred from non-reused measured `raw.csv` rows.

## Unhinted query results

| Query | Params | Config | Plan fp | Same as prior fastest hint? | Warm-up ms | Runs 1–5 ms | Median ms | CV |
|---|---|---|---|---:|---:|---|---:|---:|
| T03-1 | `(1980, 1)` | A_current_defaults | `7a27e4b2ccd5` | yes | 328.613 | 303.067, 303.323, 303.096, 309.215, 307.570 | 303.323 | 0.0096 |
| T03-2 | `(1985, 2)` | A_current_defaults | `9b9e72b23f60` | no | 1,432.518 | 1,489.849, 1,430.568, 1,431.796, 1,423.588, 1,447.087 | 1,431.796 | 0.0185 |
| T03-3 | `(1990, 1)` | A_current_defaults | `d72cbb599911` | yes | 324.204 | 368.283, 324.511, 336.114, 315.488, 309.970 | 324.511 | 0.0699 |
| T03-4 | `(1995, 2)` | A_current_defaults | `da7386ceb151` | no | 1,407.398 | 1,467.566, 1,418.989, 1,401.259, 1,410.422, 1,413.449 | 1,413.449 | 0.0183 |
| T13-1 | `(2000, 1)` | A_current_defaults | `01a93be142ac` | yes | 633.052 | 352.122, 344.386, 354.407, 402.013, 355.560 | 354.407 | 0.0635 |
| T13-2 | `(2005, 2)` | A_current_defaults | `0a093d89d99e` | no | 2,210.503 | 1,598.560, 1,645.615, 1,612.538, 1,576.858, 1,569.316 | 1,598.560 | 0.0190 |
| T13-3 | `(2010, 3)` | A_current_defaults | `e99e71b5aa5f` | no | 116.771 | 111.006, 116.518, 131.880, 130.273, 178.805 | 130.273 | 0.2000 |
| T13-4 | `(2015, 4)` | A_current_defaults | `4c78e0c9e63a` | yes | 126.451 | 118.278, 121.180, 120.258, 117.998, 115.369 | 118.278 | 0.0190 |
| T14-1 | `(2000, 1)` | A_current_defaults | `65ab83c3766d` | no | 809.374 | 786.675, 777.140, 787.317, 765.193, 769.352 | 777.140 | 0.0128 |
| T14-2 | `(2005, 2)` | A_current_defaults | `7b63ab18f573` | no | 3,039.816 | 3,153.169, 3,066.118, 3,109.690, 3,196.552, 3,084.984 | 3,109.690 | 0.0169 |
| T14-3 | `(2010, 3)` | A_current_defaults | `826f8cf889f2` | no | 123.293 | 113.156, 112.831, 113.117, 112.416, 111.436 | 112.831 | 0.0063 |
| T14-4 | `(2015, 4)` | A_current_defaults | `dabbff42b914` | no | 114.494 | 113.227, 112.478, 110.697, 110.677, 108.737 | 110.697 | 0.0158 |
| T03-1 | `(1980, 1)` | B_cost_cache | `7a27e4b2ccd5` | yes | 331.081 | 324.297, 319.636, 318.980, 319.374, 319.303 | 319.374 | 0.0070 |
| T03-2 | `(1985, 2)` | B_cost_cache | `9b9e72b23f60` | no | 1,508.063 | 1,571.890, 1,510.909, 1,525.298, 1,507.191, 1,496.861 | 1,510.909 | 0.0194 |
| T03-3 | `(1990, 1)` | B_cost_cache | `d72cbb599911` | yes | 316.998 | 403.214, 317.296, 319.957, 328.804, 315.246 | 319.957 | 0.1111 |
| T03-4 | `(1995, 2)` | B_cost_cache | `da7386ceb151` | no | 1,450.278 | 1,438.146, 1,430.824, 1,465.198, 1,464.587, 1,517.856 | 1,464.587 | 0.0233 |
| T13-1 | `(2000, 1)` | B_cost_cache | `01a93be142ac` | yes | 419.079 | 357.322, 357.902, 364.774, 356.494, 360.339 | 357.902 | 0.0093 |
| T13-2 | `(2005, 2)` | B_cost_cache | `0a093d89d99e` | no | 1,618.301 | 1,553.377, 1,640.473, 1,544.483, 1,534.346, 1,574.152 | 1,553.377 | 0.0270 |
| T13-3 | `(2010, 3)` | B_cost_cache | `e99e71b5aa5f` | no | 115.944 | 115.525, 116.044, 114.724, 114.762, 112.790 | 114.762 | 0.0108 |
| T13-4 | `(2015, 4)` | B_cost_cache | `4c78e0c9e63a` | yes | 116.116 | 116.787, 114.405, 114.787, 112.954, 111.981 | 114.405 | 0.0161 |
| T14-1 | `(2000, 1)` | B_cost_cache | `65ab83c3766d` | no | 882.208 | 787.588, 778.949, 782.309, 770.688, 781.304 | 781.304 | 0.0079 |
| T14-2 | `(2005, 2)` | B_cost_cache | `7b63ab18f573` | no | 2,994.187 | 3,178.971, 3,170.497, 3,048.883, 3,031.191, 3,175.233 | 3,170.497 | 0.0238 |
| T14-3 | `(2010, 3)` | B_cost_cache | `63908f4cab1a` | no | 115.663 | 117.196, 116.498, 115.628, 114.029, 116.111 | 116.111 | 0.0103 |
| T14-4 | `(2015, 4)` | B_cost_cache | `f4635404c625` | no | 119.934 | 121.125, 168.639, 113.449, 117.096, 113.037 | 117.096 | 0.1870 |
| T03-1 | `(1980, 1)` | C_cost_cache_workmem | `7a27e4b2ccd5` | yes | 331.385 | 339.816, 329.017, 324.639, 336.812, 319.475 | 329.017 | 0.0255 |
| T03-2 | `(1985, 2)` | C_cost_cache_workmem | `9b9e72b23f60` | no | 1,594.563 | 1,515.453, 1,485.228, 1,502.987, 1,577.542, 1,460.259 | 1,502.987 | 0.0291 |
| T03-3 | `(1990, 1)` | C_cost_cache_workmem | `d72cbb599911` | yes | 318.174 | 320.585, 318.144, 316.012, 316.410, 325.178 | 318.144 | 0.0118 |
| T03-4 | `(1995, 2)` | C_cost_cache_workmem | `da7386ceb151` | no | 1,455.922 | 1,455.489, 1,526.773, 1,453.458, 1,448.501, 1,434.377 | 1,453.458 | 0.0247 |
| T13-1 | `(2000, 1)` | C_cost_cache_workmem | `01a93be142ac` | yes | 365.412 | 361.803, 355.468, 362.626, 433.136, 348.864 | 361.803 | 0.0924 |
| T13-2 | `(2005, 2)` | C_cost_cache_workmem | `37b784ac28a6` | no | 1,578.673 | 1,524.403, 1,527.660, 1,524.236, 1,542.382, 1,554.179 | 1,527.660 | 0.0086 |
| T13-3 | `(2010, 3)` | C_cost_cache_workmem | `e99e71b5aa5f` | no | 119.478 | 121.377, 112.476, 111.981, 114.296, 113.722 | 113.722 | 0.0332 |
| T13-4 | `(2015, 4)` | C_cost_cache_workmem | `4c78e0c9e63a` | yes | 112.782 | 112.235, 110.964, 112.847, 112.910, 113.111 | 112.847 | 0.0078 |
| T14-1 | `(2000, 1)` | C_cost_cache_workmem | `65ab83c3766d` | no | 773.953 | 753.307, 760.299, 763.809, 771.169, 763.007 | 763.007 | 0.0085 |
| T14-2 | `(2005, 2)` | C_cost_cache_workmem | `ead9acd7b71d` | no | 3,066.318 | 2,940.838, 2,934.080, 3,010.029, 3,025.474, 2,882.360 | 2,940.838 | 0.0199 |
| T14-3 | `(2010, 3)` | C_cost_cache_workmem | `63908f4cab1a` | no | 113.924 | 111.149, 111.248, 112.323, 112.099, 113.240 | 112.099 | 0.0077 |
| T14-4 | `(2015, 4)` | C_cost_cache_workmem | `f4635404c625` | no | 113.656 | 110.904, 109.027, 108.487, 107.830, 107.102 | 108.487 | 0.0133 |

## Previously fastest hinted order under B and C

Speedup is unhinted median divided by hinted median; values above 1 mean the hint was faster.

| Query | Config | Prior fastest order | Plan fp | Hint used? | Median ms | CV | Unhinted ms | Speedup |
|---|---|---|---|---:|---:|---:|---:|---:|
| T03-2 | B_cost_cache | `t mc` | `4661fc068936` | yes | 460.133 | 0.0125 | 1,510.909 | 3.284x |
| T03-2 | C_cost_cache_workmem | `t mc` | `4661fc068936` | yes | 495.933 | 0.0152 | 1,502.987 | 3.031x |
| T03-4 | B_cost_cache | `t mc` | `0c58765f08a2` | yes | 471.665 | 0.0265 | 1,464.587 | 3.105x |
| T03-4 | C_cost_cache_workmem | `t mc` | `0c58765f08a2` | yes | 491.944 | 0.0358 | 1,453.458 | 2.955x |
| T13-2 | B_cost_cache | `t mc cn` | `5a4125d72bd7` | yes | 581.229 | 0.0218 | 1,553.377 | 2.673x |
| T13-2 | C_cost_cache_workmem | `t mc cn` | `96522f26d124` | yes | 614.577 | 0.0227 | 1,527.660 | 2.486x |
| T14-2 | B_cost_cache | `mk t mc cn` | `eee78b5c4ed0` | yes | 980.753 | 0.0144 | 3,170.497 | 3.233x |
| T14-2 | C_cost_cache_workmem | `mk t mc cn` | `bc5290c12552` | yes | 984.346 | 0.0317 | 2,940.838 | 2.988x |

## Prior fastest orders from raw.csv

| Query | Order | Raw median ms | Fingerprint |
|---|---|---:|---|
| T03-1 | `mc t` | 374.971 | `7a27e4b2ccd55043dfb1bc914281a3040ce9dd85fc534293374805d3d292831b` |
| T03-2 | `t mc` | 463.834 | `4661fc068936cf4877e46a2a4f66d172496c15e150ebc00571e92f268f861ad5` |
| T03-3 | `mc t` | 332.095 | `d72cbb599911f0e763351c9b3ef992f13c08d88453b236987a040e81b1b78f72` |
| T03-4 | `t mc` | 495.740 | `0c58765f08a26126a163572d5fa1616eafc2db1374919301af50c229dce27d87` |
| T13-1 | `mc t cn` | 423.942 | `01a93be142ac93b80a39babf881d192957c357c68c21eb1f90b75c521eb14224` |
| T13-2 | `t mc cn` | 616.685 | `5a4125d72bd784e7f3fb9f6c5cf2df0cbda394c9758e16549c952e4434b37a9a` |
| T13-3 | `t mc cn` | 113.123 | `212f746aabc227c096d000907cc08de20193524b9bc7a50beb6b3ad29c3837d2` |
| T13-4 | `mc t cn` | 109.965 | `4c78e0c9e63a3f1f85d3b9d363f86a2cc3fe5ba6a078d9c847d704d0b018fbd8` |
| T14-1 | `mk t mc cn` | 941.530 | `1519e68707b7ac4d64158ca563c562d9abb18617ee92a2546a3693097711811c` |
| T14-2 | `mk t mc cn` | 962.553 | `eee78b5c4ed02ff2a8a03bee9aa923156c28f194fe6c9be8e3c0c7e80b1301a8` |
| T14-3 | `t mc mk cn` | 112.727 | `c9f93d3f23c22fddf6c3cc931d85c4e71612701e12e7819be8aa0800445a4c2a` |
| T14-4 | `mc t mk cn` | 114.161 | `d8d518377cd876df1d8f8b5632c1d00e8a74cfb1669966a8c84395ef62a6e23a` |
