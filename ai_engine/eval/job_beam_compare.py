"""Re-measure independent decisions for every JOB variant, outside profiler trials."""

import argparse
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess

import psycopg2

import job_beam as benchmark
import job_search as search


ARMS = ("postgres", "adaptive", "beam")


def execute_one(cur, sql):
    try:
        cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql)
        ms = float(cur.fetchone()[0][0]["Execution Time"])
    except psycopg2.errors.QueryCanceled as exc:
        if "statement timeout" in str(exc):
            return None
        raise
    if not math.isfinite(ms) or ms <= 0:
        raise ValueError("Invalid execution time")
    return ms


def execute_choices(choices, execute):
    # Reuse exactly identical SQL. Two default fallbacks should not acquire
    # artificial wins or losses from timing noise.
    unique = list(dict.fromkeys(choices.values()))
    records = []
    for i in range(1 if len(unique) == 1 else 4):
        sequence = unique if i % 2 == 0 else unique[::-1]
        times = {sql: execute(sql) for sql in sequence}
        records.append(dict(repeat=i + 1, reversed=bool(i % 2),
                            **{arm + "_ms": times[choices[arm]] for arm in ARMS}))
    return records


def medians(rows):
    result = {}
    for arm in ARMS:
        values = [row[arm + "_ms"] for row in rows]
        result[arm] = statistics.median(values) if None not in values else None
    return result


def choices_for(folder, jar, query_id, row):
    selected = {"postgres": None}
    for mode in ARMS[1:]:
        name = f"{query_id}-{mode}"
        record = json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))
        if (record["id"], record["mode"]) != (query_id, mode):
            raise ValueError("Unexpected trial record")
        if record["plan"] == "postgres":
            if record["order"] is not None:
                raise ValueError("Fallback with an order")
            selected[mode] = None
            continue
        if record["identical"] is not True or not record["order"]:
            raise ValueError("No verified raw output for " + name)
        # Successful retries appear in their own directories.
        attempts = [folder / name, *sorted(folder.glob(name + "-retry-*"))]
        dest = attempts[-1]
        if json.loads((dest / "proposal.json").read_text(encoding="utf-8")) != [row]:
            raise ValueError("Proposal changed for " + name)
        env = os.environ.copy()
        env["DB_URL"] = (f"jdbc:postgresql://{env.get('DB_HOST', '127.0.0.1')}:{int(env.get('DB_PORT', 5432))}"
                         f"/{env.get('DB_NAME','ai_optimizer')}")
        check = subprocess.check_output(["java", "-Dloader.main=" + search.PROFILER, "-cp", str(jar),
                                         "org.springframework.boot.loader.launch.PropertiesLauncher",
                                         str(dest / "proposal.json"), str(dest / "profiles"), "--check"],
                                        text=True, env=env)
        order = search.selected(row, dest / "profiles", check)
        if not order or order != record["order"].split():
            raise ValueError("Selection changed for " + name)
        selected[mode] = order
    return {arm: search.job.statement(row, order) for arm, order in selected.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Completed job_beam.py output")
    parser.add_argument("--jar", type=Path, default=benchmark.JAR)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    jobs = benchmark.workload()
    source = args.directory
    stamp = json.loads((source / "inputs.json").read_text())
    if stamp["jar"] != hashlib.sha256(args.jar.read_bytes()).hexdigest() or (
            stamp["manifest"] != hashlib.sha256(benchmark.MANIFEST.read_bytes()).hexdigest()):
        parser.error("Inputs changed since calibration")
    if any(not (source / f"{q}-{mode}.json").exists() for q, _ in jobs for mode in ARMS[1:]):
        parser.error("Both modes must have completed for every statement")
    target = source / "verification"
    target.mkdir(exist_ok=args.resume)
    raw, summary = [], []
    with closing(search.job.connect()) as conn, conn.cursor() as cur:
        for index, (q, row) in enumerate(jobs):
            path = target / (q + ".json")
            if path.exists():
                data = json.loads(path.read_text())
            else:
                choices = choices_for(source, args.jar, q, row)
                data = dict(same=choices["adaptive"] == choices["beam"],
                            rows=execute_choices(choices, lambda sql: execute_one(cur, sql)))
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data), encoding="utf-8")
                tmp.replace(path)
            raw.extend(dict(id=q, **r) for r in data["rows"])
            values = medians(data["rows"])
            summary.append(dict(id=q, same=data["same"], repeats=len(data["rows"]),
                                **{arm + "_ms": values[arm] for arm in ARMS}))
            benchmark.publish(target / "timings.csv", raw)
            benchmark.publish(target / "decisions.csv", summary)
            print(f"[{index+1}/113] {q} {values}", flush=True)


if __name__ == "__main__":
    main()
