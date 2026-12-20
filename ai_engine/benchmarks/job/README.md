# Offline 12-feature JOB experiment

The [JOB corpus](SOURCE.md) has 113 SQL variants from 33 join structures.
This pipeline removes the two static inputs from the table vectors used for
this experiment. It folds the constant membership flag into the first-layer
bias and drops zero growth. The [Windows demo](../../../README.md#windows-demo-with-the-measured-job-plans)
uses the signed 12-input feedback checkpoint in inference mode. Training a
new candidate here never replaces an active release or its measured profiles.

## Replay from the archived measurements

Run from the repository root using a fresh output directory. These commands
do not require PostgreSQL. Each checkpoint writer refuses to overwrite a file.

```powershell
conda activate venv
Set-Location ai_engine
python -m benchmarks.job.job_pipeline validate
python -m agent.project_checkpoint_14_to_12 --output ../job-replay/bootstrap.pt
python -m benchmarks.job.job_pipeline train --bootstrap ../job-replay/bootstrap.pt --measurements benchmarks/job/results/job_initial.csv --output ../job-replay/candidate.pt
python -m benchmarks.job.refine_from_feedback --output ../job-replay/feedback.pt
```

The first training step reads all 113 recorded samples. PostgreSQL reached the
50-second limit on 30 baselines, leaving 83 paired experiences. The reward is
the log of default execution time divided by candidate execution time, clipped
to the interval [-3, 3]. A vetoed or unused hint earns zero. A sampled timeout
against a completed default receives the minimum reward. The trainer takes
three passes over the usable samples.

The last command separately replays six measured orders against the **bundled**
candidate used to collect that feedback. It checks that the orders match
before updating weights and records hashes of the five input files. The
bundled feedback checkpoint was rebuilt from these files after an outdated
digest was found. The rebuilt parameters matched the original on the
eight-thread CPU setup. Floating-point updates can differ across thread counts.
Keep the recorded line endings specified by `.gitattributes` for file hashes.

## Run a fresh comparison

Use an isolated PostgreSQL instance with the IMDb schema and `pg_hint_plan`.
Configure `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME` and `DB_PASSWORD` in
the environment. The defaults are 127.0.0.1, 5432, ai_optimizer and postgres.
Supply the password through the environment or the PostgreSQL client configuration.
The session is read-only. Each statement has a 50000 ms limit by default,
configurable with `JOB_STATEMENT_TIMEOUT_MS`. A full run can take hours.

```powershell
python -m benchmarks.job.job_pipeline collect --output ../job-replay/new.csv
python -m benchmarks.job.job_pipeline train --measurements ../job-replay/new.csv --output ../job-replay/new.pt
python -m benchmarks.job.job_pipeline evaluate --checkpoint ../job-replay/new.pt --output ../job-replay/evaluation.csv --repeats 3
```

Collection times the default first and samples a connected join order. To
resume an interrupted collection, use `--resume` with the same inputs and
settings. Evaluation shuffles the execution order of eligible pairs. An
unchanged plan or a cost ratio above 1.24 falls back to one default execution.
The policy row then reuses that timing and sets `guard_vetoed`. Only actual
database errors appear in the evaluation error field on new runs.

## What the historical results show

The [archived comparison](results/job_candidate_eval_83x3.summary.json)
covered 83 variants with completed baselines. At the query level it recorded
8 wins, 14 losses and 61 ties within 1%. The geometric mean speedup was
0.978×. It includes fallback timings. Two candidate executions timed out.
Historical runs measured the baseline first and marked fallbacks in the
error column. The original timing files are preserved.

These are in-sample PostgreSQL server execution times from `EXPLAIN ANALYZE`.
They exclude client fetching. Timeout bounds are estimates. For conclusions
about new queries, use the [held-out structure protocol](../../eval/README.md#rank-candidates-on-held-out-job-structures).
