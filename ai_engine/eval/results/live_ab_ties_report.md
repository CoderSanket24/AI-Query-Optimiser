# Live A/B speedups with plan-equivalent ties

For each query, speedup is forced to 1.0 when the executed SQL is unhinted, the chosen order is marked `plan_equals_default` in orders.csv, or the hint was vetoed. Other queries use the measured live A/B speedup.
Pooled geometric mean: **0.9968×**; query-bootstrap 95% CI **0.8847–1.1191**; template-bootstrap 95% CI **0.8706–1.1273** (10,000 draws each).
Noise-aware win/tie/loss among plan-different chosen orders: **4/3/11** (n=18). The per-query tie band is read from live_ab_report.md (`max(5%, 2 × default CV)`); CV uses R=3 and is unreliable (R<4).

## Plan-different chosen orders

| Query | Chosen order | Adjusted speedup | Default CV | Tie band | Why speedup was assigned |
|---|---|---:|---:|---:|---|
| T03-1 | t mc | 0.7091× | 0.6884 | 1.3768 | measured live speedup |
| T03-2 | t mc | 3.6955× | 0.7121 | 1.4241 | measured live speedup |
| T03-3 | t mc | 0.6798× | 0.0141 | 0.0500 | measured live speedup |
| T03-4 | t mc | 3.5399× | 0.1783 | 0.3567 | measured live speedup |
| T06-1 | ci t mk k | 0.8119× | 0.0131 | 0.0500 | measured live speedup |
| T06-2 | ci t mk k | 0.7809× | 0.0153 | 0.0500 | measured live speedup |
| T06-3 | ci t mk k | 0.8124× | 0.0106 | 0.0500 | measured live speedup |
| T06-4 | ci t mk k | 0.8121× | 0.0163 | 0.0500 | measured live speedup |
| T09-1 | ci t mk k | 0.7001× | 0.0381 | 0.0763 | measured live speedup |
| T09-2 | ci t mk k | 0.7888× | 0.0213 | 0.0500 | measured live speedup |
| T09-3 | ci t mk k | 0.7868× | 0.0183 | 0.0500 | measured live speedup |
| T09-4 | ci t mk k | 0.1316× | 0.0300 | 0.0599 | measured live speedup |
| T13-1 | t mc cn | 0.6906× | 0.0222 | 0.0500 | measured live speedup |
| T13-2 | t mc cn | 2.9983× | 0.1760 | 0.3520 | measured live speedup |
| T14-1 | mk t mc cn | 0.8022× | 0.0613 | 0.1226 | measured live speedup |
| T14-2 | mk t mc cn | 3.3384× | 0.0121 | 0.0500 | measured live speedup |
| T14-3 | mc t mk cn | 1.0000× | 0.0030 | 0.0500 | vetoed |
| T14-4 | mc t mk cn | 1.0000× | 0.0278 | 0.0556 | vetoed |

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
| T03-1 | True | 0.7091× | measured live speedup |
| T03-2 | True | 3.6955× | measured live speedup |
| T03-3 | True | 0.6798× | measured live speedup |
| T03-4 | True | 3.5399× | measured live speedup |
| T04-1 | False | 1.0000× | plan equals default |
| T04-2 | False | 1.0000× | plan equals default |
| T04-3 | False | 1.0000× | plan equals default |
| T04-4 | False | 1.0000× | plan equals default |
| T05-1 | False | 1.0000× | plan equals default |
| T05-2 | False | 1.0000× | plan equals default |
| T05-3 | False | 1.0000× | plan equals default |
| T05-4 | False | 1.0000× | plan equals default |
| T06-1 | True | 0.8119× | measured live speedup |
| T06-2 | True | 0.7809× | measured live speedup |
| T06-3 | True | 0.8124× | measured live speedup |
| T06-4 | True | 0.8121× | measured live speedup |
| T07-1 | False | 1.0000× | plan equals default |
| T07-2 | False | 1.0000× | plan equals default |
| T07-3 | False | 1.0000× | plan equals default |
| T07-4 | False | 1.0000× | plan equals default |
| T08-1 | False | 1.0000× | plan equals default |
| T08-2 | False | 1.0000× | plan equals default |
| T08-3 | False | 1.0000× | plan equals default |
| T08-4 | False | 1.0000× | plan equals default |
| T09-1 | True | 0.7001× | measured live speedup |
| T09-2 | True | 0.7888× | measured live speedup |
| T09-3 | True | 0.7868× | measured live speedup |
| T09-4 | True | 0.1316× | measured live speedup |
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
| T13-1 | True | 0.6906× | measured live speedup |
| T13-2 | True | 2.9983× | measured live speedup |
| T13-3 | False | 1.0000× | plan equals default |
| T13-4 | False | 1.0000× | plan equals default |
| T14-1 | True | 0.8022× | measured live speedup |
| T14-2 | True | 3.3384× | measured live speedup |
| T14-3 | True | 1.0000× | vetoed |
| T14-4 | True | 1.0000× | vetoed |
