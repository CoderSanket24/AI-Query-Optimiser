# Phase 5 — Cardinality feedback on JOB

On 19 December 2026, the second pass found **10 additional confirmed plans**
among the 85 Phase 4B fallbacks. All 28 earlier selections passed the current
plan guard. The resulting policy selected 38 alternatives out of 113 queries
(33.6%, up from 24.8%) and used the original PostgreSQL plan for 75.

## Execution time

| Same-run comparison | Queries | Phase 4B | Phase 5 | Time saved |
|---|---:|---:|---:|---:|
| All decisions | 113 | 223.520 s | 217.870 s | 2.53% |
| Former PostgreSQL fallbacks | 85 | 152.250 s | 146.600 s | 3.71% |
| Changed decisions only | 10 | 24.995 s | 19.345 s | 22.60% |

Each total sums one time per query. On the 103 unchanged decisions both
policies ran identical SQL and shared a measurement. For each change, four
new rounds alternated which statement ran first. The table uses the median
for each statement. All ten changes were at least 10% faster during this
independent pass. No statement timed out in that pass. Across 113 queries
the geometric mean speedup was 1.023× and nearest-rank p95 fell from
4,539 ms to 4,433 ms.

Phase 4B was measured again during this run. Cache state and machine load
can shift absolute timings between dates. The prior run's 29.02% comparison
against unhinted PostgreSQL used a different denominator of 111 queries.
Adding those percentages would overstate this experiment's evidence.

## Changed decisions

The reference for each of these ten queries was unhinted PostgreSQL.
The first two timing columns give the independent medians in milliseconds.
The final column uses a separate repeat in reverse query order.
A correction replaces the estimated count for one intermediate join.
The loop option discourages nested loops for a single statement.

| JOB | Corrections | Loop option | Phase 4B ms | Phase 5 ms | Saved | Repeat saved |
|---|---:|:---:|---:|---:|---:|---:|
| 2a | 3 | No | 481.5 | 401.2 | 16.67% | 26.19% |
| 2b | 3 | No | 456.0 | 348.6 | 23.55% | 22.85% |
| 2c | 1 | No | 426.2 | 289.9 | 31.98% | 35.37% |
| 7c | 5 | No | 5229.2 | 4185.6 | 19.96% | 16.67% |
| 14b | 5 | No | 1149.6 | 935.4 | 18.63% | 16.99% |
| 15c | 7 | No | 814.8 | 728.1 | 10.64% | 3.97% |
| 17a | 0 | Yes | 4384.9 | 3094.0 | 29.44% | 25.91% |
| 19d | 7 | Yes | 7182.9 | 5507.8 | 23.32% | 16.44% |
| 20b | 0 | Yes | 2904.2 | 2504.3 | 13.77% | 11.69% |
| 22d | 8 | No | 1965.6 | 1349.9 | 31.32% | 27.38% |

The repeat kept the same profiles, visited these ten queries in reverse
order and ran the Phase 5 plan first in rounds 1 and 3. Each plan passed
a new guard check before execution. All ten were faster again. Their combined
median times fell from 22.427 s to 18.158 s (19.03%). Nine kept at least
a 10% gain. On 15c the saving dropped to 3.97%, so the qualification margin
should not be treated as a guaranteed reduction.

## What the extra search cost

The profiler ran only on the 85 previous fallbacks. It found intermediate
joins with at least fourfold estimation error on 83 queries and at least
50,000 inner executions of a nested loop on 40. There were 243 candidate
screenings, including 49 cancellations. A timeout supplied no elapsed value
for ranking. Seven selections used row corrections alone, two used the
loop option alone, and one used both.

The second pass took 1,132.48 s of offline profiling in total (18.9 min).
The median was 8.25 s per fallback. This includes Java startup, feedback
collection, screening and confirmation. It excludes separate guard, output
and independent timing checks. Recovering that offline cost at the measured
5.65 s saving per full workload would take about 201 repetitions, assuming
equal frequency and stable timings. Actual benefit depends on query reuse.

## Protocol and scope

- This experiment reused the [Phase 4B proposals](job_beam_113.json) for
  113 variants of 33 templates. The engine, PPO weights and database indexes
  were unchanged. No retraining took place. Exploratory measurements on
  17e, 19d, 16b, 7c, 6f and 22d informed the design. This is a same-workload
  experiment with prior observations, so it cannot establish transfer to
  new query templates or another database.
- The run used read-only sessions on an isolated PostgreSQL 18.4 copy with
  pg_hint_plan and 512 MiB of shared memory. Each accepted plan passed four
  fresh alternating confirmation pairs and a current profile check. All ten
  new choices matched the original column names and aggregate row in a
  repeatable-read snapshot. Prior winners kept their Phase 4B output checks.
  A separate invocation of the middleware's selection guard reproduced all
  113 decisions against that copy.
- Execution time comes from PostgreSQL's `EXPLAIN (ANALYZE, FORMAT JSON)`.
  The timing comparison excludes planning, middleware overhead and result
  fetching. A selected plan can change join methods, join order or both.
  The scan order column lists plan leaves and cannot reconstruct a bushy tree.
- The live service defaults are unchanged. The experiment kept generated
  profiles in scratch directories. The exact SQL, validated proposal,
  database state and confirmed profile must match before a live choice
  can be applied.

[Run instructions](../README.md#test-cardinality-feedback-after-beam-search)
· [113 decisions](job_cardinality_comparison.csv)
· [40 qualifying pairs](job_cardinality_pairs.csv)
· [143 independent rounds](job_cardinality_timings.csv)
· [40 repeat rounds](job_cardinality_repeat.csv)
