# Five-minute project demonstration

The goal is to return the same query results faster when a measured join plan
is available, and to show the cost of the middleware when PostgreSQL already
has a suitable plan.

## Before presenting

Start Docker Desktop. In PowerShell, enter the project folder and run the
following commands after [one-time setup](../README.md#windows-demo-with-the-measured-job-plans).

```powershell
.\Start-GuideDemo.ps1
.\Start-GuideDemo.ps1 -Action Status
```

Open http://127.0.0.1:5173. The default ports are 5173 for the local UI,
8080 for Spring Boot, 8000 for FastAPI and 5432 for the database. If another
program owns 8080, use `-MiddlewarePort 18080` on the start command. The
launcher sets the UI proxy. A session that is already running keeps its
original configuration.

## 0:00–1:30 · Show the actual output

1. In **Optimizer + XAI**, choose **Movie titles & companies** and **Run optimization**.
   Show the title, year and company columns. This query illustrates a multi-row
   read. Its default plan is a valid outcome.
2. Select **JOB 11a · PPO** and **Compare with PostgreSQL**. The two requests
   execute sequentially. Read the output and expand **View PostgreSQL results
   and SQL**. Check the match verdict before discussing time.
3. Show **Browser round trip**, **Plan selection**, **First batch** and **Fetch &
   decode**. The first figure includes the others. It is the time until JSON
   decoding completes, before drawing the table. Repeat once to reverse the
   order if time permits.
4. If the guard falls back, explain the reason shown on screen. Use **JOB 11c**
   to illustrate a measured search alternative. Keep the fallback visible in
   the discussion. A changed time with the same plan does not demonstrate a
   join-order improvement.

## 1:30–2:25 · Explain the choice and cost

- Show the proposed order, executed plan source and guard decision. The
  explanation describes the PPO proposal even if a different plan executed.
  Feature contributions and policy weights explain model behavior. They do
  not predict an exact runtime.
- Open **Carbon & Analytics**. Show the estimates, recent JDBC time, connection
  wait and reward. Carbon uses configured power, grid and database-read
  assumptions. It is an estimate. Comparisons add two database reads but
  only one optimizer feedback entry.

## 2:25–3:20 · Review the complete workload

Open **Benchmarks → JOB · 113 queries**. Distinguish total time from the
geometric mean. Show output coverage, excluded cases and p95. The recorded
client is a local HTTP script. Live browser measurements may differ.

Filter by **PPO**, **Search**, **Cardinality** or **Default**. Show **Slower**
and **Unverified** as well as faster examples. **Open SQL** transfers the
original query to the runner for inspection. It never executes automatically.
The earlier 56-query study has a separate tab and different timing boundaries.

## 3:20–5:00 · Demonstrate security and audit

1. Open **Security & Audit**. Use **Run policy check** and confirm HTTP 403
   for the always-true condition. Show the signed model and anomaly status.
2. Run `.\Start-GuideDemo.ps1 -Action Token` locally. Paste the copied token
   into **Administrator token** and select **Load protected status**. Keep
   the token private. Clear it from the clipboard after pasting.
3. Choose **Run CUSUM demo sequence** once on a clean session. Two requests
   establish the cast ID baseline. Two later requests shift the range. Point
   out the displayed scores, raised alert and approval range. Observe mode
   records the event and lets the read proceed. Approval is optional.
4. Select **Load signed snapshot**, pin the current snapshot as trusted,
   then **Verify current snapshot**. Select **Test tamper on copy** to locate
   the edited record without changing the original log. The PowerShell check
   `.\Start-GuideDemo.ps1 -Action Merkle` also verifies the original and
   checks a modified copy after three or more audit events.

## Closing the session

```powershell
.\Start-GuideDemo.ps1 -Action Stop
```

The script stops the demo processes and leaves PostgreSQL available. A new
session starts fresh monitoring and analytics. Suspended plan profiles are
retained. A suspended profile needs new evidence before reuse.

## Limits to state explicitly

- The runner shows up to 100 rows. A preview measures a partial read. It
  cannot establish the cost of transferring every row of an unlimited query.
- The [final benchmark](../ai_engine/eval/results/job_final_report.md) covers
  small aggregate results. It includes queries used for training or calibration.
  One pair per query cannot prove repeatability or generalization.
- PostgreSQL can be faster. Report the result of the current comparison,
  including selection and feedback time, regardless of which path wins.
