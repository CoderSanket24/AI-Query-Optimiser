# JOB candidate ranking experiment

The learned ranker is useful as a source of hypotheses for offline testing.
The raw first choice performed poorly enough to rule out automatic execution.
The existing measured guard remains responsible for every live decision.

## Repeated screening

The [protocol](../README.md#rank-candidates-on-held-out-job-structures) was run
on the local PostgreSQL 18.4 JOB database with pg_hint_plan, using the signed B2
proposals from the preceding search experiment. All 113 statements had changed
order candidates. The 3,082 alternatives came from the same connected search.
The five folds contained 22, 22, 23, 23 and 23 queries, grouped by 33 template
numbers. This tests transfer of the secondary ranker. It does not test the PPO
training split or transfer to another database.

Training used historical probes of each default and lowest-estimated-cost
alternative outside the held-out fold. Across the source pool, 78 defaults and
27 alternatives completed. The remaining 121 probes hit their deadlines. The
old default limit was four seconds and candidate limits varied up to three
seconds. These observations are sparse and biased toward lower estimated costs.
Extrapolating to other orders carries substantial risk.

All test timings were fresh. The same two-second statement deadline applied
to every arm. Reversing each comparison gave 622 executions, including
cancellations. For 28 queries the two ranking methods picked the same plan and
shared measurements. A separate interrupted attempt stopped at 12c after a
Docker shared-memory allocation failure. The complete run restarted from scratch
and had zero such errors. Other machine activity was uncontrolled.

| First plan | Completed both rounds | Both rounds timed out | Timeouts across 226 observations |
|---|---:|---:|---:|
| PostgreSQL default | 45 | 67 | 135 |
| Lowest estimated cost among changed plans | 45 | 67 | 135 |
| Learned choice among changed plans | 34 | 78 | 157 |

| Tested vs reference | Complete comparisons | Geometric mean | Same 28 complete queries | New timeouts | Recovered | Both incomplete | At least 2× slower |
|---|---:|---:|---:|---:|---:|---:|---:|
| Learned vs PostgreSQL | 29 | 0.807× | 0.791× | 16 | 5 | 63 | 3 |
| Lowest cost vs PostgreSQL | 41 | 0.739× | 0.735× | 4 | 4 | 64 | 4 |
| Learned vs lowest cost | 31 | 1.071× | 1.076× | 14 | 3 | 65 | 0 |

Speedup divides the reference median by the tested median for each eligible
statement. The last four columns count statements. A new timeout means only
the tested arm had a cancellation in either round. Recovered means only the
reference arm had a cancellation. The tested and reference arms both missed
at least one deadline for each query marked both incomplete.

The learned plan was at least twice as slow as PostgreSQL on 1b, 1d and 33b.
In one fold no learned plan completed both rounds. These findings preclude
a claim of workload-wide speedup. The lowest-cost baseline tests one order
and cannot represent the full three-order search.

The [per-query data](job_ranking_comparison.csv) shows all attempts. In the
CSV, model_cost_rank is one-based. A rank of one means the two alternative
strategies used the same order. Shortlisted means eligible for fresh calibration.
A timeout has no measured duration.

## Independent confirmation

The profiler repeated its ordinary three-second screen and had access to its
original choices plus the optional nomination. The following medians use only
four fresh, alternating pairs with a 50-second statement deadline. All four
selected plans returned the same columns and aggregate row as the original
SELECT in a read-only repeatable-read snapshot for each query.

| JOB | Accepted order source | PostgreSQL ms | Selected ms | Speedup |
|---|---|---:|---:|---:|
| 11a | Existing PPO | 5,289.16 | 603.52 | 8.76× |
| 11b | Existing PPO | 7,271.16 | 576.68 | 12.61× |
| 11c | Extra nomination | 13,840.50 | 785.19 | 17.63× |
| 21b | Extra nomination | 1,599.60 | 1,222.86 | 1.31× |
| 22a | Default retained | — | — | — |

On 22a, the second comparison took 1,754.489 ms versus 1,930.359 ms.
The reduction fell short of 10%, so the profiler stopped confirmation.
The additional orders on 11c and 21b were outside the existing three choices.
They passed all checks. No measurements from screening counted toward admission.

A separate four-pair comparison on 11c replayed the earlier confirmed
`cn mc ct t ml lt mk k` order against the new `mk k t ml lt mc cn ct`
order in one session. Both returned the original aggregate output. The old
and new medians were 2,351.81 and 852.31 ms, respectively, giving a 2.76×
improvement over the earlier selection. The medians differ from the table
because they come from separate runs.

| First order tested | Earlier ms | New ms |
|---|---:|---:|
| Earlier | 2,985.375 | 980.329 |
| New | 2,541.151 | 944.020 |
| Earlier | 2,125.041 | 760.595 |
| New | 2,162.470 | 697.332 |

These are selected-query results. They cover server execution only and exclude
network, fetch, middleware and offline search costs. No aggregate speedup across
113 queries can be inferred from the finalists.

## Exploratory follow-up

On 21a and 22c, PostgreSQL hit the deadline twice while the learned choice
completed twice, missing the 1.6-second headroom requirement. A separate
follow-up covered both such cases. The standard Java three-second screen
and four fresh pairs applied unchanged. The two plans returned matching output.
Neither counts toward the five primary finalists.

| JOB | Accepted order source | PostgreSQL ms | Selected ms | Speedup |
|---|---|---:|---:|---:|
| 21a | Extra nomination | 4,102.02 | 1,621.81 | 2.53× |
| 22c | Existing lowest-cost candidate | 3,607.08 | 1,686.33 | 2.14× |
