"""Compare fixed and adaptive offline search on trusted, single-row JOB aggregates."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import time
from contextlib import closing

import job_ranking as job

ROOT = Path(__file__).resolve().parents[2]
QUERIES = ROOT / "ai_engine/benchmarks/job/queries"
PROFILER = "com.aioptimizer.middleware.service.PlanProfiler"


def proposal(row):
    query_id = row["id"]
    if not re.fullmatch(r"[1-9][0-9]?[a-z]", query_id):
        raise ValueError("Expected a JOB variant ID")
    sql = (QUERIES / f"{query_id}.sql").read_text(encoding="utf-8").strip()
    result = dict(query=sql, chosen_order=row["chosen_order"], preferred_order=row.get("preferred_order"))
    for order in (result["chosen_order"], result["preferred_order"]):
        if order is not None:
            job.statement(result, order)
    return result


def key(row, order):
    text = row["query"].strip() + "\0" + job.statement(row, order)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def selected(row, profiles, check):
    seed = key(row, row["chosen_order"])
    winner = (profiles / (seed + ".choice")).read_text().strip()
    if winner == "postgres" and check.strip() == seed + " unproven (no confirmed alternative)":
        return None
    match = re.fullmatch(r"([a-f0-9]{64}) measured_faster \(4 pairs\) order=\[([^\]]+)\]", check.strip())
    if not match or winner != match[1]:
        raise ValueError("Missing or stale profile confirmation")
    order = match[2].split(", ")
    if key(row, order) != winner:
        raise ValueError("Confirmed order does not match profile digest")
    return order


def verify(cur, row, order, *, output_timeout_ms=120000):
    return verify_outputs(cur, job.statement(row, None), job.statement(row, order),
                          output_timeout_ms=output_timeout_ms)


def verify_outputs(cur, original, selected_sql, *, output_timeout_ms=120000):
    """Compare raw results separately from timing within one read-only snapshot."""
    def output(statement):
        cur.execute(statement)
        columns = [column.name for column in cur.description]
        records = cur.fetchmany(2)
        if len(records) != 1:
            raise ValueError("Expected one aggregate row")
        return dict(columns=columns, values=records[0])

    cur.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
    try:
        cur.execute("SET LOCAL statement_timeout = %s", (output_timeout_ms,))
        default, hinted = output(original), output(selected_sql)
        if default != hinted:
            raise ValueError("Selected and default outputs differ")
        return dict(default=default, selected=hinted, matched=True)
    finally:
        cur.execute("ROLLBACK")


def summarize(pairs):
    if [p["candidateFirst"] for p in pairs] != [False, True, False, True]:
        raise ValueError("Expected four fresh, alternating confirmation pairs")
    defaults, candidates = [], []
    for pair in pairs:
        pg, plan = pair["postgres"], pair["candidate"]
        a, b = pg["executionMs"], plan["executionMs"]
        if pg["timedOut"] != (a is None) or (a is not None and not 0 < a < 50000):
            raise ValueError("Invalid PostgreSQL observation")
        if plan["timedOut"] or b is None or not 0 < b <= (40000 if a is None else 0.9 * a):
            raise ValueError("Unconfirmed plan")
        if a is not None:
            defaults.append(a)
        candidates.append(b)
    before = statistics.median(defaults) if len(defaults) == 4 else None
    after = statistics.median(candidates)
    return dict(default_ms=before, candidate_ms=after, speedup=round(before / after, 3) if before else None,
                default_timeouts=4 - len(defaults))


def compare(conn, jar, dest, row, query_id, mode, *, slow_output_timeout_ms=120000):
    dest.mkdir()
    profiles = dest / "profiles"
    src = dest / "proposal.json"
    src.write_text(json.dumps([row], indent=2), encoding="utf-8")
    cmd = ["java", "-Dloader.main=" + PROFILER, "-cp", str(jar),
           "org.springframework.boot.loader.launch.PropertiesLauncher", str(src), str(profiles)]
    # Pin JDBC and the independent result checker to the same database.
    env = os.environ.copy()
    env["DB_URL"] = (f"jdbc:postgresql://{env.get('DB_HOST', '127.0.0.1')}:{int(env.get('DB_PORT', 5432))}"
                     f"/{env.get('DB_NAME', 'ai_optimizer')}")
    started = time.monotonic()
    with (dest / "trials.log").open("w", encoding="utf-8") as log:
        subprocess.run(cmd + ["--" + mode], env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    elapsed = round(time.monotonic() - started, 2)
    check = subprocess.check_output(cmd + ["--check"], env=env, text=True)
    (dest / "check.log").write_text(check, encoding="utf-8")
    order = selected(row, profiles, check)
    info = dict(id=query_id, mode=mode, profile_seconds=elapsed, plan="postgres", order=None,
                default_ms=None, candidate_ms=None, speedup=None, identical=None, default_timeouts=None)
    if order is not None:
        profile = json.loads((profiles / (key(row, order) + ".json")).read_text())
        info.update(summarize(profile["pairs"]))
        with conn.cursor() as cur:
            # The raw baseline may need longer than the timing budget. This
            # deadline is local to the output check and never supplies a time.
            limit = slow_output_timeout_ms if info["default_timeouts"] else 120000
            data = verify(cur, row, order, output_timeout_ms=limit)
        (dest / "outputs.json").write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        info.update(plan="ppo" if order == row["chosen_order"] else "search",
                    order=" ".join(order), identical=True)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("destination", type=Path, help="New scratch directory outside the live profiles")
    parser.add_argument("--jar", type=Path, default=ROOT / "middleware/target/middleware-0.0.1-SNAPSHOT.jar")
    args = parser.parse_args()
    if not args.jar.is_file():
        parser.error("Package the middleware first")
    rows = json.loads(args.manifest.read_text(encoding="utf-8"))
    jobs = [(r["id"], proposal(r)) for r in rows]
    if not jobs or len({q for q, _ in jobs}) != len(jobs):
        parser.error("Provide distinct JOB IDs")
    args.destination.mkdir(parents=True, exist_ok=False)
    with closing(job.connect()) as conn, (args.destination / "comparison.csv").open(
            "x", newline="", encoding="utf-8") as output:
        writer = None
        for i, (query_id, row) in enumerate(jobs):
            modes = ("search", "adaptive") if i % 2 == 0 else ("adaptive", "search")
            for mode in modes:
                dest = args.destination / f"{query_id}-{mode}"
                info = compare(conn, args.jar, dest, row, query_id, mode)
                if writer is None:
                    writer = csv.DictWriter(output, fieldnames=info)
                    writer.writeheader()
                writer.writerow(info)
                output.flush()
                print(info, flush=True)


if __name__ == "__main__":
    main()
