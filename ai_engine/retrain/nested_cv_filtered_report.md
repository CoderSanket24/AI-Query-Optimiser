# Filtered nested leave-one-table-set-out retraining

Filter-abstain mode trains config B only (fresh, 300 epochs, wd=0, ent=0.01, lr=1e-2). A training query is kept only when at least one measured valid order has speedup ≥1.0 or equals the default plan. This filter is applied separately to each inner training fold and each outer training fold; inner validation and outer held-out queries remain unfiltered and are scored as available.
Filtered outer held-out GM: 0.9635× versus the existing 1.0811× (change -0.1176×; -10.87%).
Each outer table set was excluded from inner config/guard selection and from final fold training. Outer order measurements and costs are loaded only after that fold's inner selection and model retraining are complete.
Inner selection maximizes pooled guarded geometric-mean speedup. Only config B is considered; its guard is selected from the same c grid: 1.0, 1.05, 1.1, 1.2, 1.3, 1.5, or none.
Guard rule: veto the chosen hint when hinted/unhinted estimated cost exceeds c; use default with speedup 1.0. `heur_large` guard c is selected independently by the same inner pooled objective for each outer fold.

## Pooled outer held-out results

Query and template bootstrap intervals use 10,000 draws with `analyze_eval.ci_geom`. Noise-aware win/tie/loss uses `max(5%, 2 × default-plan CV)`.

| Method | Queries | Geometric mean speedup | Query bootstrap 95% CI | Template bootstrap 95% CI | Noise-aware W/T/L | Worst slowdown |
|---|---:|---:|---|---|---:|---:|
| Nested policy + nested cost guard | 56 | 0.9635x | [0.8785, 1.0404] | [0.8656, 1.0480] | 1/52/3 | 7.1549x |
| Default | 56 | 1.0000x | [1.0000, 1.0000] | [1.0000, 1.0000] | 0/56/0 | 1.0000x |
| heur_large | 56 | 0.7893x | [0.6749, 0.9113] | [0.6271, 0.9627] | 1/43/12 | 10.0282x |
| heur_large + nested cost guard | 56 | 0.9543x | [0.8830, 0.9978] | [0.8750, 1.0000] | 0/54/2 | 7.1549x |

## Choices and outer-fold outcomes

The inner GM columns are selection scores from the ten outer-training table sets only. Outer GM columns are reported after selection and retraining.

| Outer table set | Queries | Fit train queries | Excluded train queries | Chosen config | Chosen c | Inner policy GM | heur_large c | Inner heur GM | Outer policy GM | Outer heur+guard GM |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| {ci,n} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0189x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {mc,cn} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0189x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {mk,k} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0189x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,ci,mk,k} | 8 | 47 | 1 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0953x | 1.1 | 1.0277x | 0.6859x | 0.7206x |
| {t,ci,n} | 8 | 40 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1 | 0.9598x | 1.1 | 0.9731x | 1.0000x | 1.0000x |
| {t,ci} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0263x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,mc,cn} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.1 | 1.0256x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,mc} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1 | 0.9629x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
| {t,mk,k} | 8 | 40 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 0.9833x | 1.1 | 0.9731x | 0.9541x | 1.0000x |
| {t,mk,mc,cn} | 4 | 45 | 7 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 0.9935x | 1 | 0.9629x | 1.3884x | 1.0000x |
| {t,mk} | 4 | 44 | 8 | B (e=300, wd=0, fresh, ent=0.01) | 1.2 | 1.0189x | 1.1 | 0.9751x | 1.0000x | 1.0000x |
