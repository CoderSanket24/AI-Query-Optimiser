# Evaluation

## Experiment 1 held-out JOB templates

Can the PPO policy propose useful join orders for SQL structures that were
absent from its JOB training? The [transfer report](results/job_unseen_report.md)
and [raw evidence](results/job_unseen.json) address this question separately
from the calibrated live workload below.

### Two different decisions

1. The deployed **measured guard** requires timing evidence for the exact
   statement and proposal. The Java test
   `MeasuredPlanGuardTest.everyHeldOutProposalKeepsPostgresWithoutAnExactProfile`
   feeds the recorded PPO orders through the real selector with an empty
   profile directory. This checks fallback behavior without timing a service.
2. The **offline diagnostic** evaluates what the PPO orders would do under
   the earlier [B2 cost cutoff](../retrain/seed_sweep_report.md). A changed
   PostgreSQL plan with estimated cost at most 1.24 times the default is
   eligible. An identical plan or a cost veto keeps the original SQL. The
   experiment never writes service profiles or replaces a released model.

### Reproduce the split and the evidence

Run from the project root with the project's Conda environment. These checks
rebuild the report and compare the five training runs to the saved weight
digests without starting PostgreSQL.

```powershell
conda activate venv
$out = Join-Path $env:TEMP ("job-unseen-" + [guid]::NewGuid().ToString("N"))
python ai_engine/eval/job_unseen_report.py ai_engine/eval/results/job_unseen.json $out --refit
python -m unittest discover -s ai_engine/eval -p test_job_unseen.py
```

For a fresh timing run use an idle, isolated IMDb database with
`pg_hint_plan` enabled. Supply the existing `DB_HOST`, `DB_PORT`, `DB_NAME`,
`DB_USERNAME` and `DB_PASSWORD` environment settings. The runner opens one
read-only connection and executes the bundled SQL. Use a new output folder.

```powershell
$run = Join-Path $env:TEMP ("job-unseen-" + [guid]::NewGuid().ToString("N"))
python ai_engine/eval/job_unseen.py $run
if ($LASTEXITCODE) { throw "Inspect the incomplete run before continuing." }
python ai_engine/eval/job_unseen.py $run --audit
if ($LASTEXITCODE) { throw "The audit could not verify the original decisions." }
python ai_engine/eval/job_unseen_report.py "$run/audited.json" "$run/report"
```

### Protocol

- GroupKFold assigns each of the 33 numeric prefixes to one of five folds.
  All variants of a template stay together. The script checks that no
  underlying table combination spans prefixes or overlaps the original
  56-query B2 workload. The same IMDb tables and column statistics can
  appear in several folds.
- Each fit resets the model, optimizer and reward baseline. It starts with
  the 12-input projection of the original B2 model. Only training IDs from
  `job_initial.csv` enter the reward calculation. The runner checks input
  hashes, SQL, sampled orders and their log probabilities. The standard
  three-pass PPO update uses one experience per usable variant. Baseline
  timeouts provide no training reward. Vetoed actions earn zero.
- Test features use catalog statistics and fresh PostgreSQL filter estimates.
  No test labels, measured plans, beam search, cardinality corrections or
  feedback checkpoints enter the decisions. The script freezes all proposals
  in `decisions.json` before collecting any test latency.
- After the run, `--audit` checks the original decisions and incremental log,
  refits all five policies and repeats planning on the same database. It
  requires identical weights, orders, cost ratios and decisions. For each
  query it also records what the pre-JOB model would propose with the same
  features. No additional execution times enter the report.
- A seeded shuffle (1331) sets query order. For each changed plan, the two
  rounds reverse the order of PostgreSQL and PPO. Which side starts the first
  round alternates across changed queries. Unchanged SQL runs once. The test
  saves one record per completed query in `trials.jsonl`. A partial run
  cannot produce a complete report.
- Local driver time includes planning, execution, transfer and decoding
  through `fetchall()`. Each result contains one aggregate row. Ordered column
  names, type IDs and values are compared by digest. The saved report
  contains no returned rows. Results with any timeout or output disagreement
  stay visible and are excluded from paired statistics.
- The recorded run used an isolated PostgreSQL 18.4 database copy,
  pg_hint_plan 1.8.0, JIT enabled, two parallel workers per gather, GEQO
  threshold 12 and a 50-second statement deadline. Training used CPU
  PyTorch 2.14.0 with one thread and scikit-learn 1.8.0. Library versions
  and hardware can affect fold tie-breaking or bitwise model reproduction.

## Experiment 2 repeated JOB benchmark

The [four-round report](results/job_repeat_report.md) checks whether the
[single-pass result](results/job_final_report.md) holds when every query
runs twice in each order. The [raw pairs](results/job_repeat.json)
preserve request order, timing, status, method and digests. The original
dashboard measurements remain separate.

To rebuild the report offline from the project root, run

```powershell
conda activate venv
python ai_engine/eval/job_repeat_report.py ai_engine/eval/results/job_repeat.json "$env:TEMP/job-repeat-recheck"
python -m unittest discover -s ai_engine/eval -p test_job_repeat.py
```

For a fresh measurement, follow the [Windows setup](../../README.md#windows-demo-with-the-measured-job-plans)
and start Docker Desktop with a dedicated, static JOB database. Stop other
demo services first. Use a new private location outside the repository.

```powershell
conda activate venv
$run = Join-Path $env:TEMP ("job-repeat-" + [guid]::NewGuid().ToString("N"))
.\tools\Measure-JobRepeat.ps1 -OutputDirectory $run -MiddlewarePort 18080
python ai_engine/eval/job_repeat_report.py $run "$run/report"
```

The default database is `ai_optimizer_db` on port 5432. The archived run used
a temporary copy of the stopped database on loopback port 55437 with
PostgreSQL 18.4 and pg_hint_plan 1.8.0. Use `-DatabaseContainer` and
`-DatabasePort` to select a different instance. The script leaves the
database running. Session folders contain private demo keys and tokens.
Share only the validated report and its JSON file.

1. Each round starts fresh services, checks the policy, anomaly model,
   profile bundle and middleware JAR, and installs 38 initial profiles.
   A suspension can affect later requests within a round. Online training
   stays off. The database cache persists throughout the experiment.
2. One excluded warm-up per path precedes the same seeded schedule of 113
   queries. PostgreSQL runs first in rounds 1 and 3, the optimizer in 2
   and 4. The 904 timed requests use the [same proxy and timing boundaries](#measurement-protocol)
   as the single pass. No retry replaces a timeout.
3. The primary metric is the percentage change in summed client time for
   IDs with eight complete, identical outputs. The report lists timeouts
   across all 452 requests per mode. It also compares the earlier pass
   on the common IDs whose output digests agree. The script reads the
   original `results/job_final.json` for this secondary comparison only.
4. Both 95% intervals use the 2.5th and 97.5th nearest-rank percentiles
   of 10,000 resamples of whole numeric JOB templates with replacement.
   Resampling keeps all variants and repeated observations together.
   Request order alternates by round, so its effect can include time
   trends. Default-plan cases help assess that sensitivity.

## Experiment 3 component ablation

The [five-way comparison](results/job_ablation_report.md) measures which
saved plans contribute to the reviewed release. It uses
[565 request records](results/job_ablation.json) from five fresh application
sessions on a single, static JOB database. The experiment changes which
plans are eligible in private directories. It leaves the serving bundle,
the live demo directory and the two older reports unchanged.

| Configuration | Eligible choices | Number |
|---|---|---:|
| PostgreSQL | Original SQL through the middleware baseline mode | 0 |
| PPO choices only | Confirmed PPO order with the same key as the policy proposal | 4 |
| Search choices only | Confirmed alternative join orders | 24 |
| PPO + search | Either confirmed join-order source | 28 |
| Full hybrid | Both sources plus reviewed row-estimate corrections | 35 |

All four optimizer paths run the same signed 12-feature PPO model, guard
and feedback path. An excluded choice uses the existing `postgres` marker.
The search-only arm still uses the proposal for lookup. It measures access
to saved search orders, without running an online search or removing
inference costs. The guard never forces an unmeasured hint. The three
retired choices from the [profile review](#serving-the-measured-job-plans)
stay inactive in every arm.

### Design and interpretation

1. Each pass uses the same seeded SQL order as the final benchmark.
   Assign configurations to each query using rotations of 0, 1, 4, 2, 3
   and their reverses, grouping the assignment by plan family. Each
   statement visits all five configurations once. Each pass contains
   22 or 23 requests per configuration. Warm one external query per mode
   before timing. Keep the database running between passes.
2. Each timed request executes real SQL through the local proxy. The
   capture checks the executed statement against the exact plan key, the
   returned method and the guard decision. A decision mismatch stops
   the run. A database timeout stays in the record without a retry.
3. Compare summed client time only on IDs with five identical complete
   outputs. Also report median, p95, geometric mean, per-query outcomes,
   JDBC and client time, plus timeouts across all attempts. Use the same
   template bootstrap and 5% descriptive band as Experiment 2.
4. To isolate direct PPO choices, compare search alone with PPO + search.
   To isolate search choices, compare PPO alone with PPO + search. For
   cardinality compare PPO + search with the full hybrid. In each contrast
   keep only common IDs whose executed plan key changed. Measure the
   unchanged SQL separately to expose timing noise and overhead.

### Reproduce the ablation

From the project root, rebuild the report without live services using

```powershell
conda activate venv
python ai_engine/eval/job_ablation_report.py ai_engine/eval/results/job_ablation.json "$env:TEMP/job-ablation-recheck"
python -m unittest discover -s ai_engine/eval -p test_job_ablation.py
```

For a live run use the same [Windows setup](../../README.md#windows-demo-with-the-measured-job-plans)
and [database settings](#measurement-protocol) as the previous benchmark.
Stop demo services before starting and use a fresh private folder.

```powershell
conda activate venv
$run = Join-Path $env:TEMP ("job-ablation-" + [guid]::NewGuid().ToString("N"))
.\tools\Measure-JobAblation.ps1 -OutputDirectory $run -MiddlewarePort 18080
python ai_engine/eval/job_ablation_report.py $run "$run/report"
```

The default database is `ai_optimizer_db` on 5432. The archived run used
a temporary PostgreSQL 18.4 copy with pg_hint_plan 1.8.0 on 55439.
Supply `-DatabaseContainer` and `-DatabasePort` together to select another
instance. The launcher stops the demo services after each pass and leaves
the database running. Session subdirectories contain local keys. Share
only the validated report and its JSON file.

## Final JOB benchmark

The [final report](results/job_final_report.md) covers all 113 SQL variants
from [33 JOB structures](../benchmarks/job/SOURCE.md). The
[saved measurements](results/job_final.json) power the Benchmarks tab. The
experiment tests the deployed optimizer, including the PostgreSQL fallback,
on a known workload. The earlier training and calibration steps used JOB.
Do not describe these measurements as a held-out test.

### Reproduce the run

Use a dedicated local IMDb database and a new demo profile directory. The
guard persists profile suspensions. Do not remove shared profile state to
reproduce the experiment. The example assumes a loaded container named
`ai_optimizer_db` on 5432, Docker Desktop, and the
[one-time Windows setup](../../README.md#windows-demo-with-the-measured-job-plans).
Run from the project root with no other demo services active.

```powershell
conda activate venv
$run = Join-Path $env:TEMP ("job-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $run | Out-Null
$original = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = $run
    .\Start-GuideDemo.ps1 -MiddlewarePort 18080 -OriginalJobProfiles
    try {
        python ai_engine/eval/job_final.py "$run/raw.json"
        $captureExit = $LASTEXITCODE
        python ai_engine/eval/job_final_report.py "$run/raw.json" "$run/report"
        if ($LASTEXITCODE) { throw "Incomplete or invalid capture. Check raw.json." }
        .\Start-GuideDemo.ps1 -Action Merkle
        if ($captureExit) { Write-Warning "Inspect incomplete or different rows in the report." }
    } finally {
        .\Start-GuideDemo.ps1 -Action Stop
    }
} finally {
    $env:LOCALAPPDATA = $original
}
Get-ChildItem "$run/report"
```

The launcher leaves the database running. With a different container, supply
`-DatabaseContainer` and `-DatabasePort` together. Keep the run directory
private because it contains temporary demo keys. Publish only the validated
JSON and Markdown files. To check the analysis without PostgreSQL, use

```powershell
python ai_engine/eval/job_final_report.py ai_engine/eval/results/job_final.json "$env:TEMP/job-recheck"
python -m unittest discover -s ai_engine/eval -p test_job_final.py
```

### Measurement protocol

1. The saved run used a temporary copy of the stopped IMDb database
   (7,047 MB) with PostgreSQL 18.4, pg_hint_plan 1.8.0 and a 64 MB Docker
   shared-memory allocation. Shared buffers were 128 MB, work memory 4 MB,
   effective cache size 4 GB, random page cost 4 and the GEQO threshold 12.
   JIT was on and the parallel worker limit per gather was two.
2. The demo loaded the signed greedy 12-feature checkpoint, disabled online
   training, installed the 38 measured profiles and used CUSUM observe mode.
   The benchmark calls the same local Vite proxy on 5173 as the browser.
   Spring Boot used 18080 for this run. FastAPI used 8000.
3. A small read outside JOB warms each path. A fixed shuffle (seed 1331)
   schedules the SQL files. Each pair runs sequentially, PostgreSQL first
   for 57 and the optimizer first for 56. Every completed pair is saved
   before the next starts. Reusing an existing output path is rejected.
4. Both paths issue read-only SQL with a 50-second PostgreSQL statement
   timeout and the same limits on returned rows. The HTTP timeout is 100
   seconds. The client timer includes request encoding, network and proxy,
   handler work, JDBC and JSON decoding. It excludes drawing the screen.
5. The script compares SHA-256 digests of ordered column metadata and
   values for two complete outputs. Preview, timeout and failed requests
   remain in the report. Only matched pairs enter the timing statistics.
   The CLI exits nonzero if any pair is unverified. The report generator
   rejects an unfinished schedule, different SQL, inconsistent timings
   or a different profile bundle.
6. Repeatability depends on cache state, disk and CPU load, the statistics
   snapshot and profile suspensions. Run additional independent, balanced
   repetitions before using these timings to claim a stable speedup.

### Follow-up on incomplete pairs

A fresh demo session repeated only the four incomplete pairs on the same
running database, reversing the order within each pair. The warm-up, SQL,
plan method and 50-second statement limit were unchanged. Each timeout
recurred on the same path. Each completed read reproduced its original
output digest. These checks do not establish equality between the two
paths and are excluded from the primary statistics.

| JOB | First request on retry | PostgreSQL client time | Optimizer client time |
|---|---|---:|---:|
| 19d | Optimizer | 17.40 s | Timeout |
| 26c | Optimizer | Timeout | 11.69 s |
| 28a | PostgreSQL | Timeout | 5.30 s |
| 29c | PostgreSQL | Timeout | 29.34 s |

## Earlier offline experiments

The earlier workload parameter values were chosen by calibrating the default plan only.

## Serving the measured JOB plans

The demo installs `results/job_live_profiles.json` with `job_profiles.py`.
The installer checks the feedback checkpoint digest and all 152 candidate/default
pairs against the archived CSVs. The bundle contains 28 join orders and ten
cardinality corrections. The other 75 JOB inputs have no measured alternative.
The live guard independently validates each eligible plan.
The bundle is for the measured IMDb database. Recreating a schema or reloading
data may change its fingerprint and invalidate the evidence.

The default installer also validates the [Experiment 2 records](results/job_repeat.json)
against this checkpoint, bundle, SQL and schedule. A plan loses a round if
PostgreSQL completes and the applied plan times out or takes over 5% longer
to return identical output. Four losses in four rounds, two in each order,
select PostgreSQL from the first request. A baseline timeout, a fallback
or a result inside the 5% band cannot count as a loss.

This rule retires the corrections for 14b and 17a (four slowdowns each)
and 19d (three timeouts and one slowdown). That leaves 28 join orders and
seven corrections eligible. The existing `postgres` choice marker skips
the candidate before database plan inspection. On restart the installer
only replaces matching original choices, leaving prior suspension records
and other choices in place. For manual deployments, stop the middleware,
rerun the same installation command and restart it.

The [single pass](results/job_final_report.md) and
[four-round benchmark](results/job_repeat_report.md) measured the original
38 candidates. Their numbers predate this change. Use `-OriginalJobProfiles`
only for reproduction in a fresh isolated directory. `Measure-JobRepeat.ps1`
does this automatically to avoid using its own measurements for selection.

### Post-review checks

A targeted check on a temporary copy of the same IMDb database ran the
optimizer path first for each pair. After a restart, PostgreSQL ran first.
All six optimized requests used the
original SQL, finished before the deadline and returned the same row as
their paired baseline. The controls 11a, 11c and 2c still used PPO,
join-order search and cardinality feedback respectively.

| JOB | First pass PG / fallback (s) | After restart PG / fallback (s) |
|---|---:|---:|
| 14b | 2.55 / 10.08 | 2.62 / 2.58 |
| 17a | 8.49 / 14.43 | 7.86 / 8.32 |
| 19d | 28.88 / 31.05 | 29.85 / 28.80 |

These client times illustrate the remaining variation even with identical
SQL. The check verifies routing and output. It provides no new speedup
estimate for the full benchmark.

The 14b decision is sensitive to the workload. In four additional isolated
pairs with alternating order, the original correction took 8.06 s in total
versus 10.05 s for PostgreSQL. It also won two short trials after 17c and
4c. It lost every full-workload round. The default prioritizes the full
JOB evidence. Recalibrate for a workload dominated by repeated 14b reads.
The installer respects a new local measurement even if it selects the
same hint again.

### Profile files and calibration

Each `.choice` file is named by the exact statement and the greedy 12-feature
policy's proposed hint. A `.beam` file stores positions in the parsed SQL.
A `.rows` file can also contain a `basis` permutation into the new proposal.
This recovers the alias sequence used when the original measurement was made.
Java recreates the hint from the admitted query and checks the original
measurement digest. The installer never rewrites timings or resumes a suspended
plan. Treat the installation directory as trusted local service state.

To reproduce the bundle from the original experiment directories, capture a
JSON object keyed by JOB ID. For each admitted query use the exact trimmed
`query`, Java's `aliases` in parsed order, and `chosen_order` from the signed
12-feature greedy model using the live filter estimates. Run from the repository root.

```powershell
python ai_engine/eval/job_profiles.py --pack <beam-run> <feedback-run> <live-inputs.json> > candidate.json
```

Keep freshly generated candidates separate until the measured plans have been
rechecked against their database. For a live check send each canonical SQL
file from `ai_engine/benchmarks/job/queries` to `POST /api/query/execute`
in the supervised demo. Check `optimizer_features`, `plan_method`,
`guard_reason`, `profile_pairs` and `profile_suspended`. Compare the digest
of the trimmed SQL, a NUL byte and the actual trimmed `executed_sql` with
the recorded profile key. A matching alternative requires four pairs.
For a fallback the executed statement must equal the admitted SQL.
These checks measure integration coverage. Reusing the original plans
under a new proposal provides no new evidence of PPO speedup.

## Rank candidates on held-out JOB structures

This optional experiment ranks changed plans offline. Live requests still use
the measured guard. The signed PPO model, its inputs and its weights stay fixed.
The split measures how the new ranker transfers across JOB structures. It does
not establish that PPO has never encountered a similar query.

Use a dedicated PostgreSQL benchmark instance with `pg_hint_plan` and a read-only
role. Only supply trusted JOB data. Every fresh run executes the queries. The
script uses the AI engine environment and its existing dependencies. It reads
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` and `DB_PASSWORD`. The default
address is 127.0.0.1 on port 5432. Keep captured SQL and timings outside Git.

### Prepare one JSON array

Each element describes a query, its original PPO proposal, an ordered candidate
list and two historical screening measurements. This example illustrates the
schema with synthetic numbers.

```json
[
  {
    "id": "1a",
    "query": "SELECT min(t.id) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id",
    "chosen_order": ["t", "mc", "cn"],
    "orders": [["cn", "mc", "t"], ["t", "mc", "cn"]],
    "postgres_ms": 380,
    "postgres_cap": 4000,
    "candidate_ms": null,
    "candidate_cap": 500
  }
]
```

Supply at least five distinct template numbers. Preserve SQL text and aliases.
For each proposal, copy the orders from the corresponding Java profiler
`--rank` array, cheapest changed plan first. Skip proposals without changed
plans before creating this dataset and report the count. Historical timings
must be for this exact default statement and the first order in that list.
Use null solely for a confirmed statement timeout and include its actual
deadline. Omit collection errors. Keep database settings and statistics stable.

### Run from the repository root

```powershell
conda activate venv
python ai_engine/eval/job_ranking.py ..\input.json ..\job-trial --cap-ms 2000
python ai_engine/eval/job_ranking.py ..\job-trial\input.json ..\job-trial --replay
```

A fresh run requires a new directory. It saves the input, PostgreSQL estimates,
predictions and raw trials. Replay uses those files without contacting the
database. It checks the input and recomputed candidate identities, then rebuilds
the summaries. Only a fresh run supplies independent timings.

### Protocol

* Five grouped folds keep variants such as 11a through 11d together. The scaler
  and model for each fold see only historical probes from other template numbers.
  Fresh timings never influence the predictions.
* The model uses 13 plan estimates, including scan costs, intermediate rows,
  nested-loop probes and estimated hash and sort sizes. It log-transforms the
  features, standardizes them on training data and fits log milliseconds with
  L2 regularization. A cancelled training statement penalizes predictions below
  its deadline only. This is approximate because the statement deadline also
  covers planning. The model has sparse feedback on expensive alternatives.
* The benchmark compares PostgreSQL, the lowest-cost changed order and the
  model's first choice. When choices coincide they share a timing. The runner
  shuffles queries with seed 42, rotates the first arm and reverses the order for
  the second round. Every arm gets the same deadline. Timings come from
  PostgreSQL's EXPLAIN ANALYZE execution field and exclude result fetching.
* The cost arm measures one candidate. The full Java search also considers PPO
  and other starting tables. Distinguish these baselines when comparing results.

### Interpret the files

`comparison.csv` retains both rounds and the cost rank of the model's choice.
In `summary.json`, each ratio is the reference median divided by the tested
median. Values above one favor the tested plan. Pairwise geometric means use
queries with four completed timings for the two arms. Common means restrict
all comparisons to the same fully completed three-arm subset. Neither measures
the entire workload when there are incomplete trials.

A repeat win requires a 10% saving in both rounds. A severe regression means
at least twice the reference median. Timeout counters count queries. A new
timeout means that only the tested arm had a cancellation. A recovery means
only the reference arm did. Shared-memory failures are reported separately.

`shortlist.json` contains proposals for independent confirmation. A model order
must save at least 10% on each completed baseline and finish within 80% of the
deadline when the baseline times out. The optional `preferred_order` field
lets Java add at most one extra order to its original shortlist. Java ignores
orders absent from the current graph-based ranking. Use this file as the
proposal array in the README profiler instructions with `--search`, then
`--check`, in a separate profile directory. Check which order actually won.
The existing four fresh paired trials and plan identity checks still apply.
No Python evaluation output can authorize an order on the live path.

See the [113-query results](results/job_ranking_report.md) for the measured
coverage, regressions, separate follow-up and confirmation outcomes.

## Compare fixed and adaptive search

The Phase 4 runner uses the same saved PPO order and optional nomination for both
profilers. The input file is an array of JOB IDs with `chosen_order` and optional
`preferred_order`. SQL always comes from the bundled JOB files. The five-query
pilot, three additional timeout cases and template 21 comparison use separate
manifests. Each run
needs a new destination and an isolated PostgreSQL instance with the JOB schema
and `pg_hint_plan`. Supply the `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD`
and `DB_NAME` settings described above. The runner constructs the profiler's
JDBC URL from the same host, port and database used by Python.

From the project root, run the following commands in PowerShell with Java 25
and the AI engine environment installed.

```powershell
conda activate venv
Push-Location middleware
.\mvnw.cmd package
Pop-Location
python ai_engine/eval/job_search.py ai_engine/eval/results/job_search_pilot.json ../pilot-out
python ai_engine/eval/job_search.py ai_engine/eval/results/job_search_followup.json ../followup-out
python ai_engine/eval/job_search.py ai_engine/eval/results/job_search_prefix.json ../prefix-out
```

* The order of the two modes alternates by query. Each mode uses its own scratch
  profiles. Search, JVM startup and confirmation contribute to `profile_seconds`.
  Independent rechecking and raw output verification are excluded.
* Every selected order must pass a fresh Java `--check`. The runner reconstructs
  the hint digest and verifies four alternating pairs. It executes both raw
  SELECTs in a single read-only repeatable-read snapshot per decision, requiring
  identical column names and one identical aggregate row. The 120-second limit
  on this separate check has no effect on screening, confirmation or serving.
* `comparison.csv` reports median server execution times and their ratio.
  PostgreSQL fallbacks have no confirmed timings. Any cancelled baseline leaves
  the aggregate speedup blank. Inspect each trial log and profile for details.
  If checks fail, the program stops. Treat all output directories as experimental
  evidence only. The runner never installs a profile in the live service.

The [Phase 4 report](results/job_search_report.md) separates the original
shortlist results from the later experiment on template 21. Running any
manifest on the current branch uses the revised shortlist.

## Compare Beam Search on all 113 JOB statements

The [Phase 4B report](results/job_beam_report.md) includes complete decisions,
independent timing rounds and selected plans' confirmation pairs.

Use the same isolated PostgreSQL instance and environment as the paired search
runner. [The manifest](results/job_beam_113.json) binds all 113 SQL files to the
saved B2 PPO orders from the Phase 3 experiment and the five original shortlist
nominations. SHA-256 is computed over trimmed SQL with LF newlines. No live
model inference or retraining occurs. Each query gets exactly the same inputs
in both modes. Keep the JAR, data, planner settings and statistics stable.

From the repository root with the packaged Java 25 middleware and the Anaconda
environment active, run both steps in sequence. Allow several hours and keep the
machine free of other heavy work.

```powershell
python ai_engine/eval/job_beam.py ../job-beam-run
python ai_engine/eval/job_beam_compare.py ../job-beam-run
```

* The first command alternates which mode profiles first by SQL variant.
  Every run gets its own directory. It records all candidate counts, screen
  deadlines and cancellations, profiling wall time and final decisions in
  `comparison.csv`. The `beam_winner` flag means a selected order came from
  outside the legacy pool. Every accepted plan requires four fresh timing
  pairs, a profile recheck and matching aggregate output in a read-only snapshot.
  If a PostgreSQL confirmation timed out, only the separate output check gets
  up to 30 minutes per statement to finish. The timing limit stays at 50 seconds
  and a cancelled observation supplies no execution time.
* The second command rechecks selected profiles and measures the default,
  Phase 4 and Phase 4B decisions using fresh server execution times. Identical
  SQL shares a measurement within each round. If all three statements match,
  one observation suffices. Otherwise four rounds alternate forward and reverse
  order. A timeout leaves its cell empty and the corresponding median unknown.
  Results go to `verification/timings.csv` and `verification/decisions.csv`.
* An interrupted command accepts `--resume` with the same directory, JAR
  and manifest. Completed trials remain on disk. If the database or environment
  changed, start a new directory. A failed comparison is never a measured win.
  Keep all trial directories outside the live profile store.

## Test cardinality feedback after beam search

The [Phase 5 report](results/job_cardinality_report.md) includes all 113
decisions and a separate reverse-order check on the changed queries.

Build the current middleware JAR and activate the project's Python environment.
Supply the completed Phase 4B directory and a **new** scratch directory.
The previous results must belong to this JOB corpus and database. Use the
same PostgreSQL data, statistics, pg_hint_plan and planner settings.

```powershell
python ai_engine/eval/job_cardinality.py ../job-beam-run ../job-cardinality-run
```

The runner checks all 113 proposals and their previous choices. For an existing
winner, it invokes the Java guard's `--check` against the previous profiles.
For each former fallback it runs the new profiler in an isolated directory.
Previous profiles are never overwritten. No data, indexes or server-wide
configuration changes are required. Keep the original input directory,
database environment and JAR unchanged to resume with `--resume`.

The profiler limits the feedback baseline to 15 seconds. With a completed
baseline, each screening limit is its execution time plus 250 ms, bounded
to 0.5–15 s. A candidate first needs a 10% improvement. Confirmation uses
the regular 50 s deadline and four fresh pairs. For each new selection,
the runner checks the digest, the four pairs and the raw aggregate result
in the same snapshot as the unhinted reference. This last comparison has
a separate 30-minute statement limit.

- `comparison.csv` records the choice, feedback diagnostics and fresh timings.
  Each final comparison uses only the same run's Phase 4B and Phase 5 SQL.
  A retained plan has no new screening diagnostics. A baseline timeout
  leaves the error unknown. The per-join error is the larger of estimated /
  actual and actual / estimated, clamping each count to at least one.
- `timings.csv` records four alternating independent rounds where decisions
  differ. Identical statements share a single execution. A timeout leaves
  the value and corresponding median blank.
- `pairs.csv`, when there are new winners, contains the separate qualifying
  runs. The profile and output files stay in the experiment directory.
