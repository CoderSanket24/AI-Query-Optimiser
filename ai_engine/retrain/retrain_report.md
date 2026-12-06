# Offline join-order retraining experiment

All policy scores below are grouped leave-one-table-set-out held-out results. The hyperparameter grid was selected on these same held-out results, so the marked best row is optimistic and is not an independent estimate.
Reward is `clip(ln(default_ms / median_ms), -3, 3)`; orders fingerprint-equal to the unhinted plan receive exactly 0 reward and 1.0 speedup. Inputs are read from `eval/results/raw.csv` and `dry_run.csv`; neither was modified.

Table-set folds: 11; queries: 56. Best configuration (optimistic): epochs=100, wd=0.001, init=v2, ent=0, lr=0.01.
Best unguarded pooled held-out geometric mean speedup: 0.8670x.
Saved full-data retraining weights to `ppo_retrained.pt` only.

## Pooled held-out grid and baselines

Query bootstrap and template-cluster bootstrap use 10,000 draws (the same procedure as `analyze_eval.py`). Noise-aware ties use `max(5%, 2 × default-plan CV)`. Worst slowdown is the maximum of 1 and inverse per-query speedup.

| Method | Epochs | WD | Init | Ent | Guard | Hint count | GM speedup | Query bootstrap 95% CI | Template bootstrap 95% CI | W/T/L | Worst slowdown |
|---|---:|---:|---|---:|---|---:|---:|---|---|---:|---:|
| grid e=100 wd=0 init=v2 ent=0 | 100 | 0.0 | v2 | 0.0 | none | 56 | 0.8342 | [0.7248, 0.9577] | [0.6515, 1.0280] | 2/43/11 | 7.1549x |
| grid e=100 wd=0 init=v2 ent=0 | 100 | 0.0 | v2 | 0.0 | c=1.1 | 41 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0 init=v2 ent=0 | 100 | 0.0 | v2 | 0.0 | c=1.3 | 47 | 0.9841 | [0.8909, 1.0740] | [0.8785, 1.0785] | 2/52/2 | 7.1549x |
| grid e=100 wd=0 init=v2 ent=0.01 | 100 | 0.0 | v2 | 0.01 | none | 56 | 0.8342 | [0.7248, 0.9577] | [0.6515, 1.0280] | 2/43/11 | 7.1549x |
| grid e=100 wd=0 init=v2 ent=0.01 | 100 | 0.0 | v2 | 0.01 | c=1.1 | 41 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0 init=v2 ent=0.01 | 100 | 0.0 | v2 | 0.01 | c=1.3 | 47 | 0.9841 | [0.8909, 1.0740] | [0.8785, 1.0785] | 2/52/2 | 7.1549x |
| grid e=100 wd=0 init=fresh ent=0 | 100 | 0.0 | fresh | 0.0 | none | 56 | 0.8321 | [0.7228, 0.9549] | [0.6498, 1.0253] | 2/43/11 | 7.1549x |
| grid e=100 wd=0 init=fresh ent=0 | 100 | 0.0 | fresh | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0 init=fresh ent=0 | 100 | 0.0 | fresh | 0.0 | c=1.3 | 43 | 0.9841 | [0.8909, 1.0740] | [0.8785, 1.0785] | 2/52/2 | 7.1549x |
| grid e=100 wd=0 init=fresh ent=0.01 | 100 | 0.0 | fresh | 0.01 | none | 56 | 0.8020 | [0.6827, 0.9339] | [0.6340, 0.9822] | 2/42/12 | 10.0282x |
| grid e=100 wd=0 init=fresh ent=0.01 | 100 | 0.0 | fresh | 0.01 | c=1.1 | 41 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0 init=fresh ent=0.01 | 100 | 0.0 | fresh | 0.01 | c=1.3 | 45 | 0.9857 | [0.8921, 1.0761] | [0.8799, 1.0821] | 2/52/2 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0 **BEST (optimistic)** | 100 | 0.001 | v2 | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0 | 100 | 0.001 | v2 | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0 | 100 | 0.001 | v2 | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0.01 | 100 | 0.001 | v2 | 0.01 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0.01 | 100 | 0.001 | v2 | 0.01 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0.001 init=v2 ent=0.01 | 100 | 0.001 | v2 | 0.01 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0 | 100 | 0.001 | fresh | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0 | 100 | 0.001 | fresh | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0 | 100 | 0.001 | fresh | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0.01 | 100 | 0.001 | fresh | 0.01 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0.01 | 100 | 0.001 | fresh | 0.01 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=100 wd=0.001 init=fresh ent=0.01 | 100 | 0.001 | fresh | 0.01 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0 | 300 | 0.0 | v2 | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0 | 300 | 0.0 | v2 | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0 | 300 | 0.0 | v2 | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0.01 | 300 | 0.0 | v2 | 0.01 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0.01 | 300 | 0.0 | v2 | 0.01 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0 init=v2 ent=0.01 | 300 | 0.0 | v2 | 0.01 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0 init=fresh ent=0 | 300 | 0.0 | fresh | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0 init=fresh ent=0 | 300 | 0.0 | fresh | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0 init=fresh ent=0 | 300 | 0.0 | fresh | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0 init=fresh ent=0.01 | 300 | 0.0 | fresh | 0.01 | none | 56 | 0.7712 | [0.6433, 0.9244] | [0.5829, 1.0051] | 4/34/18 | 10.0282x |
| grid e=300 wd=0 init=fresh ent=0.01 | 300 | 0.0 | fresh | 0.01 | c=1.1 | 32 | 1.0237 | [1.0000, 1.0725] | [1.0000, 1.0729] | 1/55/0 | 1.0000x |
| grid e=300 wd=0 init=fresh ent=0.01 | 300 | 0.0 | fresh | 0.01 | c=1.3 | 38 | 1.0811 | [0.9994, 1.1926] | [1.0000, 1.1866] | 4/50/2 | 1.4206x |
| grid e=300 wd=0.001 init=v2 ent=0 | 300 | 0.001 | v2 | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0.001 init=v2 ent=0 | 300 | 0.001 | v2 | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0.001 init=v2 ent=0 | 300 | 0.001 | v2 | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0.001 init=v2 ent=0.01 | 300 | 0.001 | v2 | 0.01 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0.001 init=v2 ent=0.01 | 300 | 0.001 | v2 | 0.01 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0.001 init=v2 ent=0.01 | 300 | 0.001 | v2 | 0.01 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0 | 300 | 0.001 | fresh | 0.0 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0 | 300 | 0.001 | fresh | 0.0 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0 | 300 | 0.001 | fresh | 0.0 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0.01 | 300 | 0.001 | fresh | 0.01 | none | 56 | 0.8670 | [0.7418, 1.0166] | [0.6693, 1.0970] | 4/39/13 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0.01 | 300 | 0.001 | fresh | 0.01 | c=1.1 | 37 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| grid e=300 wd=0.001 init=fresh ent=0.01 | 300 | 0.001 | fresh | 0.01 | c=1.3 | 47 | 1.0227 | [0.9109, 1.1493] | [0.8979, 1.1583] | 4/48/4 | 7.1549x |
| default |  |  |  |  | baseline | 0 | 1.0000 | [1.0000, 1.0000] | [1.0000, 1.0000] | 0/56/0 | 1.0000x |
| heur_large |  |  |  |  | baseline | 56 | 0.7893 | [0.6749, 0.9113] | [0.6271, 0.9627] | 1/43/12 | 10.0282x |
| heur_large + guard c=1.1 |  |  |  |  | baseline | 43 | 0.9769 | [0.8902, 1.0542] | [0.8811, 1.0654] | 1/53/2 | 7.1549x |
| heur_large + guard c=1.3 |  |  |  |  | baseline | 45 | 0.9700 | [0.8841, 1.0472] | [0.8684, 1.0548] | 1/53/2 | 7.1549x |

## Best configuration and baselines by table set

The `best` rows refer to the single grid-selected configuration above; all results are held out by table set.

| Table set | Method | Queries | GM speedup | Noise-aware W/T/L | Worst slowdown |
|---|---|---:|---:|---:|---:|
| {ci,n} | best/un-guarded | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | best/guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {ci,n} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | best/un-guarded | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | best/guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mc,cn} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | best/un-guarded | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | best/guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {mk,k} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci,mk,k} | best/un-guarded | 8 | 0.6559 | 0/5/3 | 7.1549x |
| {t,ci,mk,k} | best/guard-c=1.1 | 8 | 0.7206 | 0/6/2 | 7.1549x |
| {t,ci,mk,k} | best/guard-c=1.3 | 8 | 0.6859 | 0/6/2 | 7.1549x |
| {t,ci,mk,k} | default | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci,mk,k} | heur_large | 8 | 0.6559 | 0/5/3 | 7.1549x |
| {t,ci,mk,k} | heur_large+guard-c=1.1 | 8 | 0.7206 | 0/6/2 | 7.1549x |
| {t,ci,mk,k} | heur_large+guard-c=1.3 | 8 | 0.6859 | 0/6/2 | 7.1549x |
| {t,ci,n} | best/un-guarded | 8 | 0.3290 | 0/0/8 | 4.7791x |
| {t,ci,n} | best/guard-c=1.1 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci,n} | best/guard-c=1.3 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci,n} | default | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci,n} | heur_large | 8 | 0.3290 | 0/0/8 | 4.7791x |
| {t,ci,n} | heur_large+guard-c=1.1 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci,n} | heur_large+guard-c=1.3 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,ci} | best/un-guarded | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | best/guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,ci} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc,cn} | best/un-guarded | 4 | 1.2513 | 1/3/0 | 1.1883x |
| {t,mc,cn} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc,cn} | best/guard-c=1.3 | 4 | 1.2513 | 1/3/0 | 1.1883x |
| {t,mc,cn} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc,cn} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc,cn} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc,cn} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc} | best/un-guarded | 4 | 1.7152 | 2/0/2 | 1.4206x |
| {t,mc} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc} | best/guard-c=1.3 | 4 | 1.7152 | 2/0/2 | 1.4206x |
| {t,mc} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mc} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk,k} | best/un-guarded | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | best/guard-c=1.1 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | best/guard-c=1.3 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | default | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | heur_large | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | heur_large+guard-c=1.1 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,k} | heur_large+guard-c=1.3 | 8 | 1.0000 | 0/8/0 | 1.0000x |
| {t,mk,mc,cn} | best/un-guarded | 4 | 1.3567 | 1/3/0 | 1.0794x |
| {t,mk,mc,cn} | best/guard-c=1.1 | 4 | 1.3884 | 1/3/0 | 1.0000x |
| {t,mk,mc,cn} | best/guard-c=1.3 | 4 | 1.3567 | 1/3/0 | 1.0794x |
| {t,mk,mc,cn} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk,mc,cn} | heur_large | 4 | 0.7816 | 1/2/1 | 10.0282x |
| {t,mk,mc,cn} | heur_large+guard-c=1.1 | 4 | 1.3884 | 1/3/0 | 1.0000x |
| {t,mk,mc,cn} | heur_large+guard-c=1.3 | 4 | 1.3884 | 1/3/0 | 1.0000x |
| {t,mk} | best/un-guarded | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | best/guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | best/guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | default | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | heur_large | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | heur_large+guard-c=1.1 | 4 | 1.0000 | 0/4/0 | 1.0000x |
| {t,mk} | heur_large+guard-c=1.3 | 4 | 1.0000 | 0/4/0 | 1.0000x |

## In-sample greedy orders after full-data training

These orders are training-set outputs, not generalization results.

| Query | Table set | Greedy order | Measured speedup vs default |
|---|---|---|---:|
| T01-1 | {t,ci} | ci t | 1.0000x |
| T01-2 | {t,ci} | ci t | 1.0000x |
| T01-3 | {t,ci} | ci t | 1.0000x |
| T01-4 | {t,ci} | ci t | 1.0000x |
| T02-1 | {t,mk} | mk t | 1.0000x |
| T02-2 | {t,mk} | mk t | 1.0000x |
| T02-3 | {t,mk} | mk t | 1.0000x |
| T02-4 | {t,mk} | mk t | 1.0000x |
| T03-1 | {t,mc} | t mc | 0.7952x |
| T03-2 | {t,mc} | t mc | 3.7296x |
| T03-3 | {t,mc} | t mc | 0.7039x |
| T03-4 | {t,mc} | t mc | 4.1463x |
| T04-1 | {t,ci,n} | ci t n | 1.0000x |
| T04-2 | {t,ci,n} | ci t n | 1.0000x |
| T04-3 | {t,ci,n} | ci t n | 1.0000x |
| T04-4 | {t,ci,n} | ci t n | 1.0000x |
| T05-1 | {t,mk,k} | mk t k | 1.0000x |
| T05-2 | {t,mk,k} | mk t k | 1.0000x |
| T05-3 | {t,mk,k} | mk t k | 1.0000x |
| T05-4 | {t,mk,k} | mk t k | 1.0000x |
| T06-1 | {t,ci,mk,k} | ci t mk k | 0.9789x |
| T06-2 | {t,ci,mk,k} | ci t mk k | 0.7662x |
| T06-3 | {t,ci,mk,k} | ci t mk k | 0.8321x |
| T06-4 | {t,ci,mk,k} | ci t mk k | 0.9045x |
| T07-1 | {t,ci,n} | ci t n | 1.0000x |
| T07-2 | {t,ci,n} | ci t n | 1.0000x |
| T07-3 | {t,ci,n} | ci t n | 1.0000x |
| T07-4 | {t,ci,n} | ci t n | 1.0000x |
| T08-1 | {t,mk,k} | mk t k | 1.0000x |
| T08-2 | {t,mk,k} | mk t k | 1.0000x |
| T08-3 | {t,mk,k} | mk t k | 1.0000x |
| T08-4 | {t,mk,k} | mk t k | 1.0000x |
| T09-1 | {t,ci,mk,k} | ci t mk k | 0.6994x |
| T09-2 | {t,ci,mk,k} | ci t mk k | 0.7669x |
| T09-3 | {t,ci,mk,k} | ci t mk k | 0.8097x |
| T09-4 | {t,ci,mk,k} | ci t mk k | 0.1398x |
| T10-1 | {ci,n} | ci n | 1.0000x |
| T10-2 | {ci,n} | ci n | 1.0000x |
| T10-3 | {ci,n} | ci n | 1.0000x |
| T10-4 | {ci,n} | ci n | 1.0000x |
| T11-1 | {mk,k} | mk k | 1.0000x |
| T11-2 | {mk,k} | mk k | 1.0000x |
| T11-3 | {mk,k} | mk k | 1.0000x |
| T11-4 | {mk,k} | mk k | 1.0000x |
| T12-1 | {mc,cn} | mc cn | 1.0000x |
| T12-2 | {mc,cn} | mc cn | 1.0000x |
| T12-3 | {mc,cn} | mc cn | 1.0000x |
| T12-4 | {mc,cn} | mc cn | 1.0000x |
| T13-1 | {t,mc,cn} | t mc cn | 0.8415x |
| T13-2 | {t,mc,cn} | t mc cn | 2.9135x |
| T13-3 | {t,mc,cn} | mc t cn | 1.0000x |
| T13-4 | {t,mc,cn} | mc t cn | 1.0000x |
| T14-1 | {t,mk,mc,cn} | mk t mc cn | 1.0207x |
| T14-2 | {t,mk,mc,cn} | mk t mc cn | 3.6410x |
| T14-3 | {t,mk,mc,cn} | mc t mk cn | 0.9264x |
| T14-4 | {t,mk,mc,cn} | mc t mk cn | 0.9842x |
