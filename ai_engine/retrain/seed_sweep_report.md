# Config B seed sweep

Offline run using cached `states.pt`, `orders.csv`, `raw.csv`, and `dry_run.csv`; no database or services were accessed.
Both variants use fresh initialization, config B (300 epochs, lr=0.01, wd=0, ent=0.01), and `torch.manual_seed(seed)` for seeds 0–19.
The filtered variant trained on 48/56 queries; excluded: T06-1, T06-2, T06-3, T06-4, T09-1, T09-2, T09-3, T14-4.
Guard threshold: c=1.24; vetoed or default-fingerprint-equal decisions score 1.0×. Otherwise speedup is default median / selected-plan median.
The saved filtered checkpoint is seed 0, selected by minimum distance from the median of the 20 filtered all-query geometric means.

## Pooled geometric mean by variant

| Variant | Mean | SD | Min | Median | Max |
|---|---:|---:|---:|---:|---:|
| filtered 48 | 1.0811× | 0.0000 | 1.0811× | 1.0811× | 1.0811× |
| all 56 | 1.0244× | 0.0000 | 1.0244× | 1.0244× | 1.0244× |

## Per-seed geometric means

| Seed | Filtered all 56 | All-query fit 56 | Filtered T06/T09 | All-query-fit T06/T09 | Filtered other 48 | All-query-fit other 48 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 1 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 2 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 3 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 4 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 5 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 6 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 7 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 8 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 9 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 10 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 11 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 12 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 13 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0952× |
| 14 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 15 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 16 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 17 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 18 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |
| 19 | 1.0811× | 1.0244× | 1.0000× | 0.6859× | 1.0953× | 1.0953× |

## Subgroup geometric-mean distributions

Each cell summarizes the 20 per-seed geometric means; SD is sample SD.

| Variant / query group | Mean | SD | Min | Median | Max |
|---|---:|---:|---:|---:|---:|
| filtered 48: T06/T09 (8) | 1.0000× | 0.0000 | 1.0000× | 1.0000× | 1.0000× |
| filtered 48: Other queries (48) | 1.0953× | 0.0000 | 1.0953× | 1.0953× | 1.0953× |
| all 56: T06/T09 (8) | 0.6859× | 0.0000 | 0.6859× | 0.6859× | 0.6859× |
| all 56: Other queries (48) | 1.0953× | 0.0000 | 1.0952× | 1.0953× | 1.0953× |

## T06/T09 decision frequencies

`Veto or default-equal` means the guard vetoes the hint or the selected order's fingerprint matches the unhinted plan. `ci t mk k` is an exact alias-order match.
The seed fraction is the number of seeds where all eight T06/T09 queries satisfy the condition, divided by 20. Decision share is the fraction over all 160 seed-query decisions.

| Variant | Condition | Seeds with all 8 | Seed fraction | Decision share (of 160) |
|---|---|---:|---:|---:|
| filtered 48 | Veto or default-equal | 20/20 | 100.0% | 100.0% |
| filtered 48 | Uses ci t mk k | 0/20 | 0.0% | 0.0% |
| all 56 | Veto or default-equal | 0/20 | 0.0% | 12.5% |
| all 56 | Uses ci t mk k | 20/20 | 100.0% | 100.0% |

### Per-query seed fractions

| Variant | Query | Veto/default-equal seeds | `ci t mk k` seeds |
|---|---|---:|---:|
| filtered 48 | T06-1 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T06-2 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T06-3 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T06-4 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T09-1 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T09-2 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T09-3 | 20/20 (100.0%) | 0/20 (0.0%) |
| filtered 48 | T09-4 | 20/20 (100.0%) | 0/20 (0.0%) |
| all 56 | T06-1 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T06-2 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T06-3 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T06-4 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T09-1 | 20/20 (100.0%) | 20/20 (100.0%) |
| all 56 | T09-2 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T09-3 | 0/20 (0.0%) | 20/20 (100.0%) |
| all 56 | T09-4 | 0/20 (0.0%) | 20/20 (100.0%) |

## Median-estimate filtered seed

Selected seed: **0**. Its pooled filtered geometric mean was 1.0811×.
Its checkpoint was saved to `checkpoints/ppo_checkpoint_retrained_B2_median.pt`.

The estimates are in-sample-like policy scores on cached measurements: the filtered model trains on the eligible 48 queries, then every model is evaluated on all 56 queries. No new SQL executions were performed.
