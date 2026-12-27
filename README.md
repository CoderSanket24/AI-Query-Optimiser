# AI Query Optimizer

This research middleware proposes PostgreSQL join orders with a 12-feature
PPO policy. A guard can apply a previously measured proposal, substitute a
measured alternative or keep the PostgreSQL plan. The dashboard shows the
actual rows, plan decision, explanation, timings and estimated energy use.

- [Final evaluation of all 113 JOB queries](ai_engine/eval/results/job_final_report.md)
- [Experiment 1 · PPO on held-out JOB templates](ai_engine/eval/results/job_unseen_report.md)
- [Experiment 2 · Four rounds of the deployed optimizer in both request orders](ai_engine/eval/results/job_repeat_report.md)
- [Experiment 3 · Contribution of PPO, search and cardinality corrections](ai_engine/eval/results/job_ablation_report.md)
- [Reproduce the live benchmark](ai_engine/eval/README.md#final-job-benchmark)
- [Run a five-minute project demonstration](docs/final-demo.md)
- [Replay training and inspect workload provenance](ai_engine/benchmarks/job/README.md)

It ships as a three-tier system wired together on a single host:

```
React / Vite :5173  →  Spring Boot :8080  →  PostgreSQL :5432
                             ↕                         ↑
                       FastAPI :8000  ──── statistics ─┘
```

The browser talks **only** to Spring Boot. FastAPI is the AI engine and is never
exposed to the frontend; Spring Boot proxies the analytics endpoints to it.

---

## Three pillars

| Pillar | Component | What it does |
|---|---|---|
| **Join-order optimization** | `ai_engine/agent/ppo_agent.py`, `ai_engine/vectorizer/schema_vectorizer.py` | A 3-layer attention network samples a join permutation, which is emitted as a `pg_hint_plan` `Leading(...)` hint. Trained with clipped-PPO2 batches from verified execution feedback. |
| **Security and audit** | `ai_engine/anomaly/isolation_forest.py`, `middleware/.../security/` | SQL admission and CUSUM check requests. Isolation Forest flags abnormal load before learning. Signed execution receipts bind feedback to a decision. The Merkle log supports integrity checks. |
| **Carbon tracking** | `middleware/.../service/CarbonEstimator.java` | Converts exec time + disk-block reads into energy (kWh) and CO₂ (grams) per query, with session totals. |

---

## Repository layout

```
ai query optimizer/
├── middleware/                 # Spring Boot 4 (Java 25) — gateway, telemetry, carbon, firewall
│   ├── pom.xml                 # uses the Maven wrapper (mvnw.cmd)
│   └── src/main/java/com/aioptimizer/middleware/
│       ├── controller/         # QueryController, AnalyticsController, CarbonController
│       ├── service/            # QueryTelemetryService, QueryFeatureExtractor, CarbonEstimator
│       ├── security/           # AstFirewall
│       ├── config/             # CarbonProperties
│       └── model/              # CarbonResult
├── ai_engine/                  # FastAPI (Python 3.13) — RL agent, anomaly detector, analytics
│   ├── main.py                 # app entrypoint; mounts all routers
│   ├── routers/                # queryOptimizer, feedback, analytics_router, anomaly_router
│   ├── agent/                  # PPO model + trainer, experience buffer, singleton
│   ├── vectorizer/             # table stats and filter estimates → 12 demo features
│   ├── benchmarks/job/         # 113 queries, source, training and offline data
│   ├── eval/                   # experiments, final benchmark and reports
│   ├── anomaly/                # Isolation Forest wrapper + singleton
│   ├── analytics/              # in-memory query history store
│   ├── models/                 # Pydantic request/response models
│   ├── run_queries.py          # fires ~60 benchmark queries
│   └── requirements.txt
├── frontend/                   # React 18 + Vite + Recharts
│   ├── src/App.jsx             # Optimizer + XAI, Carbon, Security, Benchmarks
│   └── src/api/api.js          # all calls to /api (proxied to :8080)
├── Dockerfile                  # PostgreSQL 18 + pg_hint_plan
└── README.md

../imdb_data/                   # local dataset, 21 CSVs + schematext.sql (separate download)
```

---

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| JDK | **25** | `pom.xml` targets Java 25; required by Spring Boot 4.1 |
| Maven | 3.9+ | not required globally — the wrapper `mvnw.cmd` downloads it |
| Python | 3.13 | for the FastAPI engine |
| Node.js + npm | 20.19+ or 22.12+ | Vite 8 and the React plugin, tested with Node 24 |
| PostgreSQL | **18** | with the `pg_hint_plan` extension (see `Dockerfile`) |

---

## Setup

### Windows demo with the measured JOB plans

Use the existing IMDb container, Docker Desktop and the Anaconda environment
named `venv`. From the repository root, prepare a checkout once. The launcher
rebuilds a missing or outdated JAR from the local Maven cache.

```powershell
conda activate venv
python -m pip install -r ai_engine/requirements.txt
npm ci --prefix frontend
Push-Location middleware
.\mvnw.cmd package
Pop-Location
.\Start-GuideDemo.ps1
```

Open http://127.0.0.1:5173. The launcher uses Spring Boot on 8080, FastAPI on
8000 and `ai_optimizer_db` on 5432. Use `-DatabaseContainer` and `-DatabasePort`
together for a different local container. Stop the demo with
`.\Start-GuideDemo.ps1 -Action Stop`. PostgreSQL remains available.
This supervised demo uses the existing demo admission rules. Keep reviewed
templates enabled for normal deployments.

The launcher signs the 12-input JOB feedback checkpoint, disables online
training and installs the [38 measured profiles](ai_engine/eval/results/job_live_profiles.json)
under `%LOCALAPPDATA%\JoinSenseGuideDemo\job-profiles-v1`. The
[four-round review](ai_engine/eval/README.md#serving-the-measured-job-plans)
routes JOB 14b, 17a and 19d to PostgreSQL, leaving 35 eligible alternatives.
Starting the demo updates earlier installations and preserves local suspensions.
Audit and monitor state are still
per session. The health endpoint on port 8000 should report
`releases.optimizer.verified=true` and `releases.optimizer.input_dim=12`.

| Prepared query | Expected decision on the matching database |
|---|---|
| JOB 11a | PPO order accepted after four paired measurements |
| JOB 11c | Measured alternative join order |
| JOB 2c | Cardinality feedback, with the scan sequence reported by PostgreSQL |
| JOB 1a | Original PostgreSQL plan |

The guard rechecks the exact admitted SQL, proposal, environment, both plans
and stored timing evidence. A new database load, changed statistics, different
literals or even internal whitespace can cause a fallback. Recalibrate against
the target database before deploying elsewhere. A failed or unusually slow
execution suspends its profile for later requests. No candidate search runs on
the request path. The guard allows eight seconds for the candidate's plain
`EXPLAIN` on measured 12–17 table orders with GEQO disabled. Other plan checks
keep their two-second limit, and execution keeps its 50-second timeout.

### Live result rows and end-to-end comparison

In **Optimizer + XAI**, select **Movie titles & companies** and **Run optimization**
for a multi-row example. Select **JOB 11a** and **Compare with PostgreSQL** to
compare the default planner with the guarded optimizer on identical SQL.
Expand **View PostgreSQL results and SQL** to check the baseline output.

Each `POST /api/query/execute` accepts `query` and an optional `mode`.
`optimized` is the default. `postgres` takes the same admission, CUSUM,
audit and read-only JDBC path and skips model inference, plan selection and
feedback. Only the optimizer request appears in AI feedback history. Each
request executes one SELECT. Planning checks can still use plain `EXPLAIN`.
The supervised free-form demo supports simple SELECTs over the IMDb tables
and a limited set of functions. Use reviewed templates and a least-privilege
database role for normal operation.

The response includes `query_status` (`ok`, `timeout` or `failed`) and
`result_set`. Columns carry labels and PostgreSQL types. Each row is a
positional array of text values and JSON nulls to preserve duplicate column
names and large integers. Failed requests discard partial rows. Data stays
out of feedback and audit records. The response is marked `no-store`.

| Measurement | Scope |
|---|---|
| First batch (`execute_ms`) | JDBC call through the first batch of up to 32 rows, including planning and transport |
| Fetch & decode (`fetch_ms`) | Further cursor reads, conversion of all displayed values and result-set close |
| JDBC total (`jdbc_ms`) | Sum of the two intervals. The compatibility field `exec_time_ms` rounds this value or returns -1 on failure |
| Connection wait | Time to borrow the execution connection. Legacy `latency_ms` adds whole-millisecond wait and execution |
| Middleware total (`handler_ms`) | Request handler through response construction, including validation, database access, and optimizer work when enabled |
| Browser round trip (`browser_ms`) | Browser fetch through JSON decoding, including the proxy, server and network. Excludes painting the table |

These intervals overlap. The live measurements use raw SQL and differ from the
server execution statistics in the saved `EXPLAIN ANALYZE` benchmarks.
The runner reads up to 100 rows plus one lookahead and shows up to 64 columns,
4,096 characters per cell and 262,144 characters of cell text in total.
A capped response sets `truncated`. Preview timing cannot represent fetching
the full dataset. Preview runs receive no PPO training credit.

Compare sends two sequential requests, alternating the order on repeat.
Only matching complete columns, ordered rows and an applied alternative
qualify for a time difference. Use deterministic ordering for multi-row
results. Separate reads can observe different data and a warmer cache.
Repeat both orders before drawing conclusions from a single pair.

### 1. Database — PostgreSQL 18 + pg_hint_plan

Build/run the bundled image (installs `pg_hint_plan` and preloads it):

```bash
docker build -t imdb-pg18 .
docker run -d --name ai_optimizer_db -p 127.0.0.1:5432:5432 \
  -e POSTGRES_PASSWORD -e POSTGRES_DB=ai_optimizer imdb-pg18
```

Set `POSTGRES_PASSWORD` in the shell before creating a new container. Skip
creation and import when using an existing loaded container. From the
repository root, load the schema and data from the adjacent dataset folder.

```bash
psql -h localhost -U postgres -d ai_optimizer -f ../imdb_data/schematext.sql
# load each CSV into its matching table, e.g.:
#   \copy title FROM '../imdb_data/title.csv' (FORMAT csv)
```

> The column order in each CSV matches the `CREATE TABLE` order in
> `../imdb_data/schematext.sql`. Add `HEADER` only if
> your CSV files include a header row.

### 2. AI Engine — FastAPI (:8000)

```bash
cd ai_engine
conda activate venv
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

For manual startup, configure signed releases, feedback and database settings
before starting the processes. The [launcher](Start-GuideDemo.ps1) handles those
settings for a supervised demo. Check `GET http://localhost:8000/` for both
verified releases and the policy input dimension.

### 3. Middleware — Spring Boot (:8080)

```bash
cd middleware
.\mvnw.cmd spring-boot:run
```

For a supervised local demo that must run SQL outside the reviewed templates,
start the middleware with the demo profile:

```bash
.\mvnw.cmd spring-boot:run -Dspring-boot.run.profiles=demo
```

The demo profile disables reviewed-template matching while retaining the
SELECT-only AST validation. Use the standard profile for normal operation.

(If Maven is installed globally, `mvn spring-boot:run` also works.)

### 4. Frontend — Vite (:5173)

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` → `http://localhost:8080`.

---

## Configuration

### Database (used by both Spring Boot and FastAPI)

| Env var | Spring Boot key | Default |
|---|---|---|
| `DB_URL` | `spring.datasource.url` | `jdbc:postgresql://localhost:5432/ai_optimizer` |
| `DB_USERNAME` | `spring.datasource.username` | `postgres` |
| `DB_PASSWORD` | `spring.datasource.password` | `password` |
| `DB_HOST` | (FastAPI vectorizer) | `localhost` |
| `DB_PORT` | (FastAPI vectorizer) | `5432` |
| `DB_NAME` | (FastAPI vectorizer) | `ai_optimizer` |

`DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USERNAME` / `DB_PASSWORD` are read by
`ai_engine/vectorizer/schema_vectorizer.py`; the Spring side reads `DB_URL`,
`DB_USERNAME`, `DB_PASSWORD` from `application.properties` (which are themselves
`${ENV:default}` placeholders).

### Carbon model — `application.properties`

| Key | Default | Meaning |
|---|---|---|
| `carbon.tdp-watts` | `150` | server CPU thermal design power (W) |
| `carbon.intensity-g-per-kwh` | `708.0` | grid CO₂ intensity (g/kWh, India CEA 2023) |
| `carbon.ssd-watt-per-gb` | `2.0` | SSD read power (W/GB) |

---

## How a query flows

1. **Frontend** → `POST /api/query/execute` to Spring Boot.
2. **AstFirewall** applies the active SELECT policy. CUSUM checks supported
   ranges and the audit log records admission. The default deployment
   rebuilds SQL from reviewed templates. Demo mode admits restricted IMDb
   reads. A baseline request skips proposal, selection and feedback.
3. **QueryFeatureExtractor** (JSQLParser AST walk) collects `(alias, realName)`
   pairs and join edges.
4. **Spring Boot** → `POST /optimize` to FastAPI with tables, real names, join
   edges, per-alias filter estimates, and an `aliases_safe` security flag.
5. **FastAPI** combines catalog statistics and filter estimates. The signed
   JOB policy uses 12 columns, omitting the constant query membership and row
   growth fields. Existing signed 14-input releases retain their original schema.
6. **Spring Boot** validates the alias permutation and builds the hint locally.
   The measured plan guard keeps the admitted SQL unless the exact proposal has a current
   performance profile. The executor sets a statement timeout and
   measures `wait_time_ms` / `exec_time_ms` / `latency_ms` + active connections.
7. **CarbonEstimator** computes CPU + I/O energy and CO₂.
8. **Spring Boot** sends signed telemetry to `POST /feedback`. Training is off
   for the demo. Substituted plans never earn credit for PPO's proposed action.
9. Result rows, executed SQL, timings, carbon and plan details return to the UI.

---

## Calibrate recurring queries

The default `measured` mode runs PostgreSQL's original plan on a cold start.
The API still returns the PPO proposal and explanation. Check `executed_sql`,
`plan_source`, `executed_order`, `guard_reason`, `profile_pairs` and `profile_suspended`
for the outcome. The source is `ppo`, `search` or `postgres`. A PostgreSQL fallback
returns an empty `executed_order` because the middleware supplies no order.
For reproduction of the older cost guard, set `JOINSENSE_PLAN_MODE=cost` before startup.
Its 1.24 cost ratio applies only in that mode. Measured mode can accept an order with a
higher estimated cost if it consistently executes faster.

### Collect evidence offline

Save a JSON array of trusted read-only proposals in `proposals.json` outside source control.
Use the exact SQL admitted by the middleware, including all filter values, and the
`chosen_order` returned by the optimizer. On a first run with no profile,
`executed_sql` contains the admitted query. For example, the following proposal
comes from the three-table demo. Its eligibility depends on the local database.

```json
[
  {
    "query": "SELECT MIN(cn.name) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2005 AND mc.company_type_id=2",
    "chosen_order": ["t", "mc", "cn"]
  }
]
```

Run the following in PowerShell from `middleware`, using the same `DB_URL`,
`DB_USERNAME` and `DB_PASSWORD` as the service. The profiler runs the proposed
SELECTs under read-only settings. Use an isolated benchmark database for expensive
queries. Confirmation uses the same 50-second deadline as live execution.

```powershell
.\mvnw.cmd -DskipTests package
$env:JOINSENSE_PLAN_PROFILES = Join-Path (Get-Location) 'plan-profiles'
$profiler = @(
  '-Dloader.main=com.aioptimizer.middleware.service.PlanProfiler'
  '-cp'
  'target/middleware-0.0.1-SNAPSHOT.jar'
  'org.springframework.boot.loader.launch.PropertiesLauncher'
  '.\proposals.json'
  $env:JOINSENSE_PLAN_PROFILES
)
java @profiler
java @profiler --check
```

Append `--docker` to either Java command to use the local `ai_optimizer_db`
container's PostgreSQL socket. The application still uses JDBC. If the container
is published on a different port, supply that host port to `Start-GuideDemo.ps1`
with `-DatabasePort`. The default is 5432. The `--check` option reads existing
profiles and uses plain EXPLAIN when needed. It never executes the supplied queries.

The profiler alternates which arm runs first. Each of three calibration pairs and
one confirmation pair must reduce server execution time by at least 10%. If
PostgreSQL times out, the candidate must complete within 40 seconds. A timeout
is recorded separately and has no measured duration. An unchanged plan, a
candidate timeout, an incomplete run or a failed comparison leaves PostgreSQL in
control. Recalibration replaces the previous evidence for that exact proposal.

### Search for a faster order

Use the same PowerShell setup and input file as above. Include the original
`chosen_order` from the API even when the guard rejected the proposal.

```powershell
java @profiler --rank
java @profiler --search
java @profiler --check
```

The three commands operate independently. The first prints one JSON array per
input using plain EXPLAIN. It creates no timing profiles. The second searches
and saves results. The third verifies the selected plan without timing trials.
For a direct calibration of the PPO proposal alone, run `java @profiler` without
a mode flag. That clears any prior search choice for the same proposal.

1. The search explores up to 32 distinct left-deep orders per statement.
   It varies the starting table and grows each order along join equalities,
   using PPO priority, reverse priority, low-degree tables and SQL table order.
   It skips disconnected graphs and orders that leave the graph.
2. PostgreSQL estimates each candidate. Identical plans and the default plan
   are dropped. For 12–17 relations the measured hint includes a statement-local
   `Set(geqo off)` so the genetic optimizer can give way to the supplied order.
   The default SQL and server configuration stay unchanged.
3. The profiler times PostgreSQL and up to three distinct plans, including
   the PPO plan when it differs from the default. It favors low estimated cost
   and different starting tables. Each screening statement has a three-second
   deadline. A candidate must save at least 10% or finish within 2.4 seconds
   if the default times out. This budget can miss improvements on long queries.
4. If PPO passes, an alternative gets priority only when the fastest challenger
   beats PPO by at least 10% both in the screen and with the run order reversed.
   Otherwise PPO is checked first. Remaining alternatives are tried in order of
   screening time. The first candidate that passes all four fresh pairs
   wins. The screen contributes no times to those pairs. A new search withdraws
   the previous choice before starting. A failed or interrupted search leaves
   PostgreSQL in control.

The local `.choice` file contains the winning profile digest or a PostgreSQL
fallback marker. The lookup depends on the exact admitted statement and original
PPO proposal. Java rebuilds the hint from the query graph and checks the profile
again. Live requests never run the search trials. A substituted order is recorded
as `search` in the audit and API. The signed feedback receipt retains PPO's proposal
and marks it vetoed so its training buffer excludes this execution. The UI shows
the selected order separately from the PPO explanation.

### Adaptive offline screening (Phase 4)

Use `--adaptive` instead of `--search` to spend extra profiling time on uncertain
orders. Keep each experimental directory separate from the live profile directory.
The [paired JOB runner](ai_engine/eval/README.md#compare-fixed-and-adaptive-search)
also checks actual aggregate results. The Java profiler alone checks timing and plan
identity. It does not check returned rows.

1. Keep the same 32-order generator and the fixed shortlist, including a valid
   Phase 3 nomination if available. Include the three cheapest changed plans
   even when they share a starting table. Fill up to eight places with different
   starting relations, then the cheapest remaining distinct plans.
2. Time the default and the candidates with a three-second statement limit.
   A completed baseline requires a 10% reduction. A timed-out baseline requires
   the candidate to finish within 80% of that round's limit.
3. If every statement times out, keep every order. If PostgreSQL times out
   and only borderline candidates finish, retry those completed candidates.
   Increase the limit to 10, 30 and finally 50 seconds as needed. A timeout
   has no measured duration. Stop when the default finishes and no candidate
   qualifies, or when the final deadline yields no qualifying candidate.
4. When more than two candidates qualify, keep at most the faster half of
   the current field, rounding up. Repeat at the same deadline and reverse
   the run order each round. Favor PPO in close comparisons. Test at most two
   finalists using the existing four fresh pairs. The 50-second live limit,
   fallback rules, plan checks and signed model are unchanged.

The deadlines apply per statement. In the worst case a single screen can
attempt nine statements at every deadline. Use the optional mode on an isolated
benchmark database. A fresh search withdraws the prior choice for that proposal
in the specified directory.

### Beam search for JOB join orders (Phase 4B)

The profiler also accepts `--beam` as a separate offline mode. Use a fresh
profile directory for each experiment. The [full JOB comparison](ai_engine/eval/README.md#compare-beam-search-on-all-113-job-statements)
runs both `--adaptive` and `--beam` against the same frozen PPO proposals.
In the [recorded 113-query benchmark](ai_engine/eval/results/job_beam_report.md),
the sum of execution times fell 4.38% versus adaptive search. The report
separates offline search cost, changes in selected orders and timeouts.

The beam retains the existing orders and adds connected left-deep alternatives,
up to 64 orders total. At each depth, the algorithm expands only aliases linked
to the current prefix. It keeps a path from each surviving starting alias and
fills the remaining slots by cumulative score. For alias *a* at zero-based
depth *d* among *n* tables, the added penalty is

```text
size(a) = log(1 + estimated scan rows for a) / max log(1 + estimated scan rows)
penalty = (size(a) + zero-based PPO rank(a) / n) * (n - d) / max(1, links to prefix)
```

Estimates come from PostgreSQL's unhinted JSON plan. A missing base estimate
gets 0.5. This score is a heuristic to prioritize smaller early scans and
connected joins. It does not estimate milliseconds. The beam is bounded to
17 relations, the largest JOB join. Larger queries retain the old generator.

PostgreSQL then estimates full plans. The profiler removes plans whose JSON
digest matches the default or a prior plan. Up to six original choices stay
first and two new low-cost alternatives enter the eight-plan screen if
available. Remaining places go to
whichever pool has candidates. The adaptive deadlines, four independent
confirmation pairs and live guard are unchanged.

A confirmed order outside the original generator needs the `.beam` file next to
its measurement JSON and `.choice` file. It contains indices into the query's
parsed aliases. The live guard checks the permutation, join edges and hint
digest before it checks the profile and current plans. A missing or invalid
order falls back to PostgreSQL. No live request performs a beam search.

### Cardinality feedback for PostgreSQL fallbacks (Phase 5)

The optional `--cardinality` profiler mode gives the planner another chance
when the original beam search stores a `postgres` choice. Run it offline on
trusted proposals in a scratch profile directory. It preserves an existing
selection. In a fresh directory it evaluates the unhinted query first.

1. A read-only PostgreSQL baseline yields estimated and observed row counts
   for intermediate joins. The profiler compares them per loop, skips
   parameterized inner subtrees and excludes the final join. For a parallel
   join, estimated total output is observed rows per loop times actual loops.
2. A fourfold discrepancy nominates a statement-local `Rows` correction.
   PostgreSQL can then reconsider the entire join tree. If there were at
   least 50,000 inner executions of a nested loop, the profiler also tests
   discouraging nested loops for this statement. No database setting persists.
3. At most four alternatives enter screening. The best two eligible
   candidates can proceed to the same four fresh confirmation pairs as
   Phase 4B. Only a qualifying, unchanged profile gets a new choice.

For a selected plan, keep its `.rows` and measurement JSON files together
with the seed's `.choice` file. The correction file stores numeric counts
and bit masks into the validated proposal, plus one Boolean. The middleware
rebuilds the hint, checks its digest and revalidates the measured plan. A bad
or stale selection falls back to PostgreSQL. The reported order is the scan
sequence in PostgreSQL's plan. It cannot describe the full branching tree.
These alternate plans do not earn PPO rewards. Requests perform no additional
calibration or training.

See the [Phase 5 evaluation protocol](ai_engine/eval/README.md#test-cardinality-feedback-after-beam-search).

### Serving the 12-feature JOB checkpoint

The [JOB experiment](ai_engine/benchmarks/job/README.md) includes the 113 SQL
variants, measurements and commands to replay the PPO training offline.
For a manual deployment, publish `ppo_checkpoint_JOB_12f_feedback_candidate.pt`
using the signed release process below. Set `JOINSENSE_TRAINING=off`,
`JOINSENSE_POLICY_MODE=greedy` and `JOINSENSE_PLAN_MODE=measured`. Install
the profiles on the middleware host from the project root before startup.

```powershell
$env:JOINSENSE_PLAN_PROFILES = Join-Path (Get-Location) 'plan-profiles/job-v1'
python ai_engine/eval/job_profiles.py --install $env:JOINSENSE_PLAN_PROFILES
```

The 12-input release carries inference weights. Loading it with training
enabled or with an unexpected column order triggers PostgreSQL fallback.
`chosen_order`, `proposed_sql` and XAI describe PPO. `optimized_query` and
`executed_sql` show the SQL actually sent to PostgreSQL. `plan_method` is
`leading`, `cardinality` or `postgres`. For the calibration history see the
[serving profile notes](ai_engine/eval/README.md#serving-the-measured-job-plans).

### Optional offline ranking experiment

The [JOB ranking protocol](ai_engine/eval/README.md#rank-candidates-on-held-out-job-structures)
compares two ways of choosing a first candidate on held-out query structures.
Its shortlist can nominate a fourth order through `preferred_order` on a proposal.
Both `--search` and `--adaptive` accept a nomination only if the current search
generated that order. Both require the same confirmation checks before saving a choice.

### Reuse and invalidation

The middleware reads the local directory on demand. Set `JOINSENSE_PLAN_PROFILES`
to the same absolute path in both processes, or use the default `plan-profiles`
relative to the working directory. Keep it writable by the service and trusted
operators only. Files contain hashes, costs and paired timings. Raw queries stay
in the operator's input file. No query is run twice in a live request.

The lookup binds the SQL and proposed hint, including literals. For a qualifying
profile the guard checks both current JSON plans, the database, role, planner
settings and the database's user-table statistics. Changes including a fresh
ANALYZE can make a profile stale. The original query runs until recalibration.
If a hinted execution fails or its JDBC duration exceeds 125% of the slowest
observed default time plus 5 ms, subsequent requests fall back to PostgreSQL.
For this suspension threshold a timed-out default contributes the 50-second cap.
Run calibration again to replace a stale or suspended profile.

## API reference

### Spring Boot (:8080)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/query/execute` | execute one read with mode `optimized` or `postgres` |
| GET | `/api/analytics/summary` | aggregate stats |
| GET | `/api/analytics/history` | paginated query log |
| GET | `/api/analytics/improvement?n=` | reward trend |
| GET | `/api/analytics/rewards` | raw reward list |
| GET | `/api/analytics/ppo/stats` | PPO training state |
| GET | `/api/analytics/anomaly` | Isolation Forest status |
| GET | `/api/carbon/summary` | session carbon totals |

### FastAPI (:8000) — not browser-facing

| Method | Path | Purpose |
|---|---|---|
| POST | `/optimize` | sample join order + build hint |
| POST | `/feedback` | reward + anomaly + PPO batch |
| GET | `/feedback/stats` | training/buffer/checkpoint state |
| GET | `/feedback/buffer` | raw replay buffer (debug) |
| GET | `/analytics/summary` | aggregate stats |
| GET | `/analytics/history` | paginated query log |
| GET | `/analytics/improvement` | reward trend |
| GET | `/analytics/rewards` | raw reward list |
| GET | `/anomaly/status` | Isolation Forest config/state |

---

## Running the benchmark

For final results use the [113-query evaluation](ai_engine/eval/README.md#final-job-benchmark).
The dashboard keeps the earlier 56-query experiments in their own view.
The following legacy workload is a separate feedback exercise.

```bash
cd ai_engine
python run_queries.py
```

It sends ~60 IMDb multi-table join queries through the full pipeline, then points
you at `GET http://localhost:8000/feedback/stats` to inspect learning progress.

---

## Security notes

The Java query runner starts in reviewed-template mode. The deployed policy in
`middleware/src/main/resources/reviewed-queries.sql` contains 23 standard
templates. The supervised JOB demonstration uses the separate restricted
IMDb policy. Each reviewed template fixes the SQL structure and
any LIMIT. A question mark accepts a nonnegative 32-bit integer filter value.
The runner rebuilds accepted SQL from that file before any estimate or database
access. Review new shapes before adding them. For trusted interactive research
with ad hoc SELECTs, set `OPTIMIZER_SECURITY_REVIEWEDTEMPLATESONLY=false` and
restart the middleware. This disables template admission for that instance.

In both modes the Java executor ignores SQL text in optimizer replies. It builds
the nested Leading hint locally from a checked permutation of request aliases.
An invalid proposed hint is rejected before the plan guard or execution. These
controls apply to the Java query route. Database roles and access to the Python
service and feedback API must be managed separately.

- `log_prob_old` is stored **server-side** in the experience buffer and is never
  returned to (or accepted from) the client — it cannot be tampered with.
- Table aliases are whitelisted (`^[A-Za-z_][A-Za-z0-9_]*$`) in both Java and
  Python; an unsafe alias suppresses the hint entirely rather than risking
  comment-injection SQL injection.
- Anomalous samples are **quarantined** — never fed back into the Isolation
  Forest — so the detector cannot learn attacks as "normal".

## Verified execution feedback

Java signs the exact UTF-8 feedback body with Ed25519. Python verifies it before processing telemetry and atomically consumes the matching execution ID. Repeated, expired, unmatched, and altered receipts cannot update the learner. The receipt also binds the proposed join order and veto outcome. Database load filtering runs after verification.

Create a key pair outside the repository with `python -m security.create_keys <private-directory>` from `ai_engine`. Give Java the `private.pem` path through `JOINSENSE_FEEDBACK_PRIVATE_KEY` and Python the `public.pem` path through `JOINSENSE_FEEDBACK_PUBLIC_KEY`. Restrict the private directory to the Java service account. Restart both services after setting their variables. The engine requires the `cryptography` package from requirements.txt.

Without configured keys, queries can still execute and feedback is rejected. A Python restart invalidates pending executions. Expired feedback requires a fresh execution. The pending store is process-local, so run one Uvicorn worker for this single-host deployment. The signature authenticates the configured Java service. Execution IDs expire after five minutes.

## Signed model releases

The serving process loads optimizer and forest artifacts only after Ed25519 signature and SHA-256 verification. It reads and verifies the same bytes that are deserialized. SQLite records the highest accepted version and digest for each artifact. An older version or a different artifact with a reused version is rejected. Protect the public key and SQLite file with operating-system permissions and retain the SQLite file across restarts and release changes.

Create a separate release-signing key pair with `python -m security.create_keys <release-key-directory>`. From an operator environment, publish both artifacts into a fresh directory using `python -m security.sign_release optimizer <checkpoint.pt> <release-directory> --version 1 --key <private.pem>` and the equivalent command with `forest <isolation_forest.pkl>`. Only approve artifacts from a trusted training process. Copy the release directory into the serving environment after both commands finish.

Set `JOINSENSE_RELEASE_DIR`, `JOINSENSE_RELEASE_PUBLIC_KEY`, and `JOINSENSE_RELEASE_STATE` (an absolute SQLite file path outside the release directory) for Python. Keep the release private key outside the serving process. The health endpoint reports verification status. A missing or invalid optimizer release produces a PostgreSQL fallback response. Online learning requires both verified releases. Candidate checkpoints written during learning require a new operator-approved release before they can be loaded after restart. Existing unsigned files remain available as candidates for this publication process.

## Stateful query monitoring

The Java admission path tracks production-year predicates and cast, keyword, or company ID ranges in the reviewed workload. Other predicate types report untracked and continue normally. Each query family preserves its non-range predicates. The first 30 requests establish a baseline envelope and typical request width. Use a representative trusted workload for this observation period.

For later requests the monitor computes newly covered values outside the baseline and the preceding five-minute coverage window. Its score is `max(0, previous + min(4, novelCoverage / meanWidth) - 0.5)`. The default alert threshold is 3. Alerts indicate changed access patterns and require administrator review. Observation mode records alerts and allows all requests. Enforcement admits at most one unusual request per ten seconds while the alert is active and returns HTTP 429 with Retry-After for earlier retries. Queries inside the baseline proceed normally. Ten quiet minutes clear the restriction. This implementation measures requested coverage, independently of how many records PostgreSQL returns.

Configure `JOINSENSE_MONITOR_MODE=observe` (default) or `enforce`, `JOINSENSE_MONITOR_WARMUP` (minimum 2), `JOINSENSE_MONITOR_THRESHOLD`, and `JOINSENSE_MONITOR_STATE` (default `security-state/query-monitor.json`). Profiles, alerts, and approvals survive restart. Use one middleware instance per state file and protect its directory with service-account permissions. Storage failures are surfaced to the caller. State is bounded to 512 families, 512 recent intervals per family, and 64 active approvals per family. A family that cannot be enrolled is allowed with a profile_capacity decision.

Set `JOINSENSE_ADMIN_TOKEN` to a randomly generated secret of at least 32 characters. The Query Monitoring tab provides the administrator alert inbox and approval forms. Its token stays in component memory. Use localhost or an HTTPS gateway for administrator access. GET `/api/security/query-monitor` and POST `/api/security/query-monitor/{id}/approvals` require that token as a Bearer header.

An approval specifies an inclusive numeric range and expiry. A one-time reporting window permits matching queries until that expiry. A monthly approval additionally specifies a day of month, start hour in UTC, and duration within the same UTC day. Approvals immediately lift throttling for matching requests and preserve the baseline. The dashboard uses polling through its Refresh button and serves as the approval notification channel. Scheduled jobs on days absent from a month receive no matching approval that month. Approvals are scoped to one query family and never authorize a query rejected by the SQL firewall.
