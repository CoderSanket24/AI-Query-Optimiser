# Nested leave-one-table-set-out retraining

Each outer table set was excluded from inner config/guard selection and from final fold training. Outer order measurements and costs are loaded only after that fold's inner selection and model retraining are complete.
Inner selection maximizes pooled guarded geometric-mean speedup. Candidate A: 100 epochs, wd=1e-3, v2, ent=0; B: 300 epochs, wd=0, fresh, ent=0.01; lr=1e-2. Candidate guards: c=1.0, 1.05, 1.1, 1.2, 1.3, 1.5, or none.
Guard rule: veto the chosen hint when hinted/unhinted estimated cost exceeds c; use default with speedup 1.0. `heur_large` guard c is selected independently by the same inner pooled objective for each outer fold.

## Pooled outer held-out results

Query and template bootstrap intervals use 10,000 draws with `analyze_eval.ci_geom`. Noise-aware win/tie/loss uses `max(5%, 2 × default-plan CV)`.

| Method | Queries | Geometric mean speedup | Query bootstrap 95% CI | Template bootstrap 95% CI | Noise-aware W/T/L | Worst slowdown |
|---|---:|---:|---|---|---:|---:|
| Nested policy + nested cost guard | 56 | 1.0811x | [0.9994, 1.1926] | [1.0000, 1.1866] | 4/50/2 | 1.4206x |
| Default | 56 | 1.0000x | [1.0000, 1.0000] | [1.0000, 1.0000] | 0/56/0 | 1.0000x |
| heur_large | 56 | 0.7893x | [0.6749, 0.9113] | [0.6271, 0.9627] | 1/43/12 | 10.0282x |
| heur_large + nested cost guard | 56 | 0.9543x | [0.8830, 0.9978] | [0.8750, 1.0000] | 0/54/2 | 7.1549x |

## Choices and outer-fold outcomes

The inner GM columns are selection scores from the ten outer-training table sets only. Outer GM columns are reported after selection and retraining.

| Outer table set | Queries | Chosen config | Chosen c | Inner policy GM | heur_large c | Inner heur GM | Outer policy GM | Outer heur+guard GM |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| {ci,n} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0876x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {mc,cn} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0876x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {mk,k} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0876x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,ci,mk,k} | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0953x | 1.1 | 1.0277x | 1.0000x | 0.7206x |
| {t,ci,n} | 8 | A (e=100, wd=0.001, v2, ent=0) | 1.2 | 1.0286x | 1.1 | 0.9731x | 1.0000x | 1.0000x |
| {t,ci} | 4 | A (e=100, wd=0.001, v2, ent=0) | 1.2 | 1.0263x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,mc,cn} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0690x | 1.1 | 0.9751x | 1.2513x | 1.0000x |
| {t,mc} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 0.9846x | 1.1 | 0.9751x | 1.7152x | 1.0000x |
| {t,mk,k} | 8 | A (e=100, wd=0.001, v2, ent=0) | 1.2 | 1.0286x | 1.1 | 0.9731x | 1.0000x | 1.0000x |
| {t,mk,mc,cn} | 4 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0605x | 1 | 0.9629x | 1.3884x | 1.0000x |
| {t,mk} | 4 | A (e=100, wd=0.001, v2, ent=0) | 1.2 | 1.0263x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
