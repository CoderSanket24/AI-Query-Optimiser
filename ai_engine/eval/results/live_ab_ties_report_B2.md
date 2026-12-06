# Live A/B speedups with plan-equivalent ties

Offline greedy-order checkpoint: `D:\College\TY SEM-I\EDI\ai query optimizer\ai_engine\checkpoints\ppo_checkpoint_retrained_B2_median.pt`.
For each query, speedup is forced to 1.0 when the executed SQL is unhinted, the chosen order is marked `plan_equals_default` in orders.csv, or the hint was vetoed. Other queries use the measured live A/B speedup.
Pooled geometric mean: **1.0656×**; query-bootstrap 95% CI **0.9844–1.1716**; template-bootstrap 95% CI **1.0000–1.1554** (10,000 draws each).
Noise-aware win/tie/loss among plan-different chosen orders: **4/11/3** (n=18). The per-query tie band is read from live_ab_report.md (`max(5%, 2 × default CV)`); CV uses R=3 and is unreliable (R<4).

## Plan-different chosen orders

| Query | Chosen order | Adjusted speedup | Default CV | Tie band | Why speedup was assigned |
|---|---|---:|---:|---:|---|
| T03-1 | t mc | 0.6911× | 0.0691 | 0.1382 | measured live speedup |
| T03-2 | t mc | 3.7223× | 0.0372 | 0.0743 | measured live speedup |
| T03-3 | t mc | 0.6794× | 0.0643 | 0.1287 | measured live speedup |
| T03-4 | t mc | 3.4587× | 0.1142 | 0.2284 | measured live speedup |
| T06-1 | mk t ci k | 1.0000× | 0.0759 | 0.1519 | vetoed |
| T06-2 | mk t ci k | 1.0000× | 0.0944 | 0.1888 | vetoed |
| T06-3 | mk t ci k | 1.0000× | 0.0560 | 0.1120 | vetoed |
| T06-4 | mk t ci k | 1.0000× | 0.1433 | 0.2866 | vetoed |
| T09-1 | mk t ci k | 1.0000× | 0.0481 | 0.0962 | vetoed |
| T09-2 | mk t ci k | 1.0000× | 0.0281 | 0.0561 | vetoed |
| T09-3 | mk t ci k | 1.0000× | 0.0517 | 0.1034 | vetoed |
| T09-4 | mk t ci k | 1.0000× | 0.0612 | 0.1224 | vetoed |
| T13-1 | t mc cn | 0.7186× | 0.0821 | 0.1642 | measured live speedup |
| T13-2 | t mc cn | 3.0671× | 0.1401 | 0.2802 | measured live speedup |
| T14-1 | mk t mc cn | 0.7857× | 0.2748 | 0.5496 | measured live speedup |
| T14-2 | mk t mc cn | 3.3554× | 0.0606 | 0.1213 | measured live speedup |
| T14-3 | mk t mc cn | 1.0000× | 0.0522 | 0.1044 | vetoed |
| T14-4 | mk t mc cn | 1.0000× | 0.0412 | 0.0825 | vetoed |

## Per-query adjusted speedups

| Query | Plan differs | Speedup | Reason |
|---|---:|---:|---|
| T01-1 | False | 1.0000× | plan equals default |
| T01-2 | False | 1.0000× | plan equals default |
| T01-3 | False | 1.0000× | plan equals default |
| T01-4 | False | 1.0000× | plan equals default |
| T02-1 | False | 1.0000× | plan equals default |
| T02-2 | False | 1.0000× | plan equals default |
| T02-3 | False | 1.0000× | plan equals default |
| T02-4 | False | 1.0000× | plan equals default |
| T03-1 | True | 0.6911× | measured live speedup |
| T03-2 | True | 3.7223× | measured live speedup |
| T03-3 | True | 0.6794× | measured live speedup |
| T03-4 | True | 3.4587× | measured live speedup |
| T04-1 | False | 1.0000× | plan equals default |
| T04-2 | False | 1.0000× | plan equals default |
| T04-3 | False | 1.0000× | plan equals default |
| T04-4 | False | 1.0000× | plan equals default |
| T05-1 | False | 1.0000× | plan equals default |
| T05-2 | False | 1.0000× | plan equals default |
| T05-3 | False | 1.0000× | plan equals default |
| T05-4 | False | 1.0000× | plan equals default |
| T06-1 | True | 1.0000× | vetoed |
| T06-2 | True | 1.0000× | vetoed |
| T06-3 | True | 1.0000× | vetoed |
| T06-4 | True | 1.0000× | vetoed |
| T07-1 | False | 1.0000× | plan equals default |
| T07-2 | False | 1.0000× | plan equals default |
| T07-3 | False | 1.0000× | plan equals default |
| T07-4 | False | 1.0000× | plan equals default |
| T08-1 | False | 1.0000× | plan equals default |
| T08-2 | False | 1.0000× | plan equals default |
| T08-3 | False | 1.0000× | plan equals default |
| T08-4 | False | 1.0000× | plan equals default |
| T09-1 | True | 1.0000× | vetoed |
| T09-2 | True | 1.0000× | vetoed |
| T09-3 | True | 1.0000× | vetoed |
| T09-4 | True | 1.0000× | vetoed |
| T10-1 | False | 1.0000× | plan equals default |
| T10-2 | False | 1.0000× | plan equals default |
| T10-3 | False | 1.0000× | plan equals default |
| T10-4 | False | 1.0000× | plan equals default |
| T11-1 | False | 1.0000× | plan equals default |
| T11-2 | False | 1.0000× | plan equals default |
| T11-3 | False | 1.0000× | plan equals default |
| T11-4 | False | 1.0000× | plan equals default |
| T12-1 | False | 1.0000× | plan equals default |
| T12-2 | False | 1.0000× | plan equals default |
| T12-3 | False | 1.0000× | plan equals default |
| T12-4 | False | 1.0000× | plan equals default |
| T13-1 | True | 0.7186× | measured live speedup |
| T13-2 | True | 3.0671× | measured live speedup |
| T13-3 | False | 1.0000× | plan equals default |
| T13-4 | False | 1.0000× | plan equals default |
| T14-1 | True | 0.7857× | measured live speedup |
| T14-2 | True | 3.3554× | measured live speedup |
| T14-3 | True | 1.0000× | vetoed |
| T14-4 | True | 1.0000× | vetoed |
