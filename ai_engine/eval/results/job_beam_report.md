# Phase 4B JOB benchmark

On 18 December 2026 the two offline policies selected plans for all 113 JOB
statements. **Phase 4B reduced the sum of per-query server execution times by
4.38% versus Phase 4**, from 217.209 s to 207.689 s. Of the 16 statements with
different decisions, 14 ran faster and two ran slower. The other 97 used the
same SQL. Nine improvements and one regression reached 10%.

The largest saving came from 26c, which contributed 4.679 s of the 9.520 s
difference. This single database run supports offering the wider search as
an **opt-in offline mode**. The live default and admission rules stay unchanged.

## Independent execution times

PostgreSQL exceeded the 50 s deadline in all four independent rounds on both
28a and 29c. Both policies completed these two statements. The following table
uses the 111 queries with complete times for all three choices. It excludes the
eight cancelled observations and gives each query one weight in the total.

| Metric on the same 111 queries | PostgreSQL | Phase 4 adaptive | Phase 4B beam |
|---|---:|---:|---:|
| Sum of per-query times | 285.581 s | 210.810 s | 202.720 s |
| Reduction versus PostgreSQL | — | 26.18% | 29.02% |
| Geometric mean of PostgreSQL time / policy time | 1.000× | 1.192× | 1.218× |
| Median across queries | 1,948.4 ms | 1,651.9 ms | 1,442.8 ms |
| 95th percentile across queries, nearest rank | 7,850.9 ms | 4,498.7 ms | 4,385.5 ms |
| At least 10% faster than PostgreSQL | — | 21 | 25 |
| At least 10% slower than PostgreSQL | — | 0 | 0 |

On this 111-query subset, Phase 4B saved 3.84% versus Phase 4. The full
113-query comparison above can include 28a and 29c because both policies
finished all their rounds. No exact speedup against PostgreSQL is available
for either timed-out query.

### All 16 differences between policies

Times are medians in milliseconds. A positive percentage means that Phase 4B
saved execution time relative to Phase 4. The last column identifies an order
that only the expanded generator proposed. A timeout has no assigned duration.

| JOB | PostgreSQL | Phase 4 | Phase 4B | Time saved vs Phase 4 | Beam-only order |
|---|---:|---:|---:|---:|:---:|
| 11c | 10119.7 | 574.5 | 568.1 | 1.1% | Yes |
| 13b | 1966.6 | 1966.6 | 1460.6 | 25.7% | Yes |
| 13c | 1932.8 | 1932.8 | 1340.4 | 30.7% | Yes |
| 14a | 1344.0 | 1146.6 | 1109.1 | 3.3% | No |
| 14c | 1589.0 | 1143.7 | 1154.9 | -1.0% | Yes |
| 20a | 3147.1 | 3147.1 | 2433.5 | 22.7% | Yes |
| 22a | 1462.1 | 1462.1 | 1353.0 | 7.5% | No |
| 22d | 1948.4 | 1651.9 | 1948.4 | -17.9% | No |
| 25c | 3132.2 | 3132.2 | 2620.1 | 16.4% | No |
| 26a | 9008.5 | 7052.9 | 6302.7 | 10.6% | Yes |
| 26c | 22353.1 | 8225.4 | 3546.8 | 56.9% | Yes |
| 27a | 7850.9 | 1437.9 | 1392.2 | 3.2% | No |
| 27b | 13936.6 | 1455.7 | 1356.7 | 6.8% | No |
| 28a | Timeout | 2269.1 | 1577.7 | 30.5% | Yes |
| 28c | 1789.6 | 1789.6 | 1442.8 | 19.4% | Yes |
| 29c | Timeout | 4130.0 | 3391.6 | 17.9% | Yes |

- Phase 4B selected alternatives for six queries where Phase 4 used PostgreSQL
  (13b, 13c, 20a, 22a, 25c and 28c). On 22a the fresh gain was 7.5%, below the
  10% gain seen during confirmation. Eligibility cannot guarantee future speed.
- On 22d the Phase 4 winner was still a finalist in Phase 4B. Its first
  confirmation saved only 6.9% (1,688.6 ms versus 1,813.8 ms). The other
  finalist missed the threshold on its fourth pair. The guard chose PostgreSQL.
  The 17.9% regression versus Phase 4 reflects this fallback. On 14c both
  policies beat PostgreSQL and Phase 4B was 1.0% slower than Phase 4.
- Independent timing across all 113 queries gave a geometric mean Phase 4
  time / Phase 4B time of 1.026×. Identical decisions share their observation.
  Variation between calibration runs can change which existing orders qualify.

## Search cost and coverage

| Metric across all 113 SQL variants | Phase 4 | Phase 4B |
|---|---:|---:|
| Candidate limit per query | 32 | 64 |
| Orders generated | 3,082 | 6,514 |
| Candidates in the initial timing screens | 904 | 904 |
| Screening executions including baselines and retries | 1,302 | 1,343 |
| Screening timeouts | 626 | 526 |
| Selected alternatives | 23 | 28 |
| Selected original PPO proposal | 4 | 4 |
| Selected order outside the Phase 4 pool | 0 | 10 |
| PostgreSQL fallbacks | 90 | 85 |
| Selected plans with identical raw output | 23/23 | 28/28 |
| Total successful profiling time | 6,254.70 s | 6,013.75 s |
| Median profiling time per query | 27.71 s | 28.28 s |

Phase 4B generated more orders for all statements and reached 64 on 88.
It used two of the eight initial timing slots for new orders per statement.
Screening progressed through 3, 10, 30 and 50 s limits as needed. Each accepted
order then had to save at least 10% in **each** of four fresh alternating pairs,
or finish within 40 s when the baseline timed out at 50 s. A profile and plan
recheck preceded the raw output check. Across 51 selected plans, all 204
confirmation pairs passed and every selected query matched the original column
names and one aggregate row in a read-only repeatable-read snapshot.

Profiling includes JVM startup, estimates, screening and confirmation. It excludes
failed attempts, independent checks and raw result retrieval. The observed 100.2
minutes of Phase 4B calibration belong offline. A cached choice can be reused
only while its profile remains valid. No successful profile was installed into
the live service during this experiment.

## Method and limits

- Both modes used PostgreSQL 18.4 with pg_hint_plan, the same JOB database,
  and the same [frozen B2 proposals](job_beam_113.json) and five Phase 3
  nominations. The 113 variants cover 33 templates. This is a workload
  comparison using saved orders, without new PPO training or a held-out test.
- Each query used separate profile directories with alternating mode order.
  In total 52 complete pairs ran in the original Docker container. Shared
  memory errors on 12c and 15c required retries on isolated copies of the
  same stopped data volume and image with 512 MiB of shared memory. Restarted
  runs reused completed records. Timed comparisons retained the same settings.
  The final timing pass ran on one such copy. Cache warmth and machine load
  can affect these results.
- The separate raw checks for slow baselines were allowed up to 30 minutes.
  The timed trials retained their 50 s ceiling. Raw checks used the unmodified
  PostgreSQL planner and contributed no execution times.
- Fresh PostgreSQL `EXPLAIN (ANALYZE, FORMAT JSON)` execution times exclude
  planning, middleware, fetching and display overhead. Where all three SQL
  texts matched, a single execution supplied all three values. Otherwise four
  rounds alternated forward and reverse order, executing identical SQL once
  per round. The comparison uses medians of those four rounds. A timeout
  leaves its observation and that arm's median blank. Percent saved equals
  100 × (1 − proposed time / baseline time).

## Evidence

[Run instructions](../README.md#compare-beam-search-on-all-113-job-statements)
· [226 profiling records](job_beam_comparison.csv)
· [204 confirmation pairs](job_beam_pairs.csv)
· [200 independent timing rounds](job_beam_timings.csv)
· [113 final decisions](job_beam_decisions.csv)
