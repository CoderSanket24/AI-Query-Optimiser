# Phase 4 — Offline JOB search

## Design

These local PostgreSQL 18.4 trials compare the existing fixed search with
adaptive screening. Each comparison uses identical SQL, PPO order and optional
nomination in separate scratch directories. The first mode alternates by query.
The profiler measures server execution time with EXPLAIN ANALYZE. It excludes
screening samples from the four fresh confirmation pairs and alternates which
plan executes first. Each pair must save at least 10% against a completed
default. A default timeout at 50 seconds requires a candidate within 40 seconds.

A separate read-only repeatable-read transaction checked the raw column names
and the single aggregate row for each accepted plan against PostgreSQL. These
checks are independent of the timings. Each reported speedup divides the
default median by the selected median for that mode and query. A fallback
means the service keeps the default. It contributes no measured speedup.
The elapsed profiling time includes Java startup, estimates, screening and
confirmation. It excludes the separate profile recheck and output queries.

## Initial eight queries

At commit `0da0a29`, the adaptive shortlist favored different starting tables
after the original shortlist. The [pilot](job_search_pilot.json) included the
Phase 3 nomination for 21b. The [follow-up](job_search_followup.json) selected
three cases where all strategies missed the earlier two-second deadline.

| Sample | Queries | Confirmed by both | Fixed profiling | Adaptive profiling |
|---|---|---|---:|---:|
| Pilot | 14c, 25a, 19b, 21b, 1a | 14c, 21b | 73.84 s | 127.54 s |
| Follow-up | 6a, 13a, 9d | None | 42.43 s | 245.48 s |

The two methods chose the same orders for 14c and 21b. Timing variation for
an identical order cannot establish a gain from the search algorithm. None of
the six other queries qualified in either mode.

* On 25a, a candidate completed near the three-second deadline. The next
  screen measured 2805 ms against 3033 ms, short of the required margin.
* On 13a, all nine statements timed out at three seconds. At ten seconds the
  two fastest plans took 4701 and 5285 ms against 6593 ms. Neither passed its
  first fresh confirmation pair. For 9d the longer screen favored PostgreSQL.

The [per-mode results](job_search_comparison.csv) and [confirmation pairs](job_search_pairs.csv)
include the initial eight comparisons. Use the initial commit for that exact
shortlist. The current code also reserves places for the three lowest-cost
changed plans to cover different continuations from the same starting table.

## Revised shortlist

The first pass occasionally skipped a low-cost order because another order
started with the same table. The revision keeps the three cheapest distinct
changed plans within the eight slots. The [second manifest](job_search_prefix.json)
includes **all three variants of template 21**. This was a targeted follow-up
informed by prior successes on that template. Neither mode received a learned
nomination in this experiment. The earlier pilot supplied one for 21b.

| JOB | Fixed decision | Adaptive decision | PostgreSQL median in adaptive confirmation | Adaptive median | Speedup vs default |
|---|---|---|---:|---:|---:|
| 21a | Alternative | Different alternative | 3035.09 ms | 1175.26 ms | 2.58× |
| 21b | Default | Alternative | 1205.33 ms | 863.24 ms | 1.40× |
| 21c | Default | Default | — | — | — |

On 21a the adaptive search narrowed eight orders to four and then two.
It selected `mk k mi t ml lt mc cn ct` on 21a and 21b. Both had already
appeared in previous experiments with nominations. Both returned the exact
default result. All adaptive rounds for these variants used three seconds.
The observed benefit here came from the wider choice of plans. The longer
deadlines in the earlier sample produced no additional confirmed win.

See the [decisions and profiling times](job_search_prefix_comparison.csv)
and [four confirmation pairs per accepted order](job_search_prefix_pairs.csv).

### Direct execution comparison

After a fresh profile check and raw output comparison, four additional pairs
ran each distinct decision in one PostgreSQL session using
`EXPLAIN (ANALYZE, FORMAT JSON)`. Fixed ran first on odd pairs, adaptive
first on even pairs. The default SQL represented the fixed decision on 21b.
Both modes chose PostgreSQL on 21c so no separate comparison was needed.

| JOB | Fixed median | Adaptive median | Reduction |
|---|---:|---:|---:|
| 21a | 1571.55 ms | 1175.84 ms | 25.18% |
| 21b | 1142.59 ms | 833.82 ms | 27.02% |

The [direct measurements](job_search_direct.csv) are separate from confirmation.
Total offline profiling time for the three cases rose from 47.21 s to 100.13 s.
Ignoring other overhead, the extra 22.04 s on 21a would take about 56 executions
to recover at the measured median saving. The corresponding estimate for 21b
is 68 executions. These estimates assume stable plans and repeat demand.
There was no observed saving to recover the added cost for 21c.

This is a small, selected workload on one local machine with uncontrolled cache
state and background activity. The findings support optional offline testing of
frequent queries. They do not establish an improvement across all 113 JOB
variants, unseen templates or client fetch time. Live defaults stay unchanged.
