"""Paired Phase 4 and Phase 4B benchmark. Only the frozen JOB statements are run."""

import argparse
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import traceback

import psycopg2

import job_search as search

MANIFEST = Path(__file__).with_name("results") / "job_beam_113.json"
JAR = search.ROOT / "middleware/target/middleware-0.0.1-SNAPSHOT.jar"


def workload(rows=None):
    if rows is None:
        rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ids = {p.stem for p in search.QUERIES.glob("*.sql")}
    if len(rows) != 113 or len(ids) != 113 or {r["id"] for r in rows} != ids:
        raise ValueError("Expected every JOB variant exactly once")
    jobs = []
    for r in rows:
        proposal = search.proposal(r)
        if hashlib.sha256(proposal["query"].encode()).hexdigest() != r["sql_sha256"]:
            raise ValueError("SQL changed for JOB " + r["id"])
        jobs.append((r["id"], proposal))
    return jobs


def modes(index):
    return ("adaptive", "beam") if index % 2 == 0 else ("beam", "adaptive")


def details(log):
    pool = re.search(r"distinct plans=(\d+) generated=(\d+) legacy=(\d+)", log)
    if not pool:
        raise ValueError("Missing search summary")
    distinct, generated, legacy = map(int, pool.groups())
    picks = re.search(r"Screening candidates=(\d+) beam_only=(\d+)", log)
    elapsed = re.search(r"Adaptive screening_ms=(\d+)", log)
    trials = [s for s in log.splitlines() if s.startswith("Adaptive ") and " Timing[" in s]
    caps = re.findall(r"deadline_ms=(\d+)", log)
    if distinct and (not picks or not elapsed or not caps or not trials):
        raise ValueError("Incomplete timing trials")
    return dict(generated=generated, legacy=legacy, distinct=distinct,
                screened=int(picks[1]) if picks else 0, beam_only=int(picks[2]) if picks else 0,
                screen_trials=len(trials), screen_timeouts=sum("timedOut=true" in s for s in trials),
                deadlines_ms=" ".join(caps), screen_ms=int(elapsed[1]) if elapsed else 0)


def measure(jar, dest, row, query_id, mode):
    with closing(search.job.connect()) as conn:
        info = search.compare(conn, jar, dest, row, query_id, mode, slow_output_timeout_ms=1_800_000)
    info.update(details((dest / "trials.log").read_text(encoding="utf-8")))
    info["beam_winner"] = bool(list((dest / "profiles").glob("*.beam")))
    return info


def publish(path, records):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--jar", type=Path, default=JAR)
    parser.add_argument("--resume", action="store_true", help="Retry unfinished trials with identical inputs")
    args = parser.parse_args()
    jobs = workload()
    target = args.destination
    stamp = {"jar": hashlib.sha256(args.jar.read_bytes()).hexdigest(),
             "manifest": hashlib.sha256(MANIFEST.read_bytes()).hexdigest()}
    if args.resume:
        if json.loads((target / "inputs.json").read_text()) != stamp:
            parser.error("Input manifest or middleware JAR changed")
    else:
        target.mkdir(parents=True, exist_ok=False)
        (target / "inputs.json").write_text(json.dumps(stamp), encoding="utf-8")
    with closing(search.job.connect()) as conn, conn.cursor() as cur:
        cur.execute("SELECT current_database(), version(), current_setting('transaction_read_only')")
        print(cur.fetchone(), flush=True)
    records, failures = [], []
    for i, (query_id, row) in enumerate(jobs):
        for mode in modes(i):
            name = f"{query_id}-{mode}"
            done = target / (name + ".json")
            if done.exists():
                info = json.loads(done.read_text(encoding="utf-8"))
                if info["id"] != query_id or info["mode"] != mode:
                    raise ValueError("Unexpected stored result for " + name)
            else:
                dest = target / name
                if dest.exists():
                    dest = target / f"{name}-retry-{time.time_ns()}"
                print(f"[{i+1}/113] {dest.name} starting", flush=True)
                try:
                    info = measure(args.jar, dest, row, query_id, mode)
                except (OSError, ValueError, subprocess.SubprocessError, psycopg2.Error):
                    failures.append(name)
                    (target / (name + ".error.txt")).write_text(traceback.format_exc(), encoding="utf-8")
                    print("Trial failed", name, flush=True)
                    if len(failures) == 3:
                        raise RuntimeError(f"Paused after errors on {failures}")
                    continue
                tmp = done.with_suffix(".tmp")
                tmp.write_text(json.dumps(info), encoding="utf-8")
                tmp.replace(done)
                ratio = "" if info["speedup"] is None else f" {info['speedup']}x"
                print(f"{name} {info['plan']}{ratio} in {info['profile_seconds']}s", flush=True)
            records.append(info)
            publish(target / "comparison.csv", records)
    if failures or len(records) != 226:
        raise RuntimeError(f"Incomplete run. Retry {failures} using --resume")
    print("Verified 113 paired results", flush=True)


if __name__ == "__main__":
    main()
