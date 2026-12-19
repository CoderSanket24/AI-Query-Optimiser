"""Recheck Phase 4B winners and probe only its PostgreSQL fallbacks. JOB only."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import time

import job_beam as beam
from job_beam_compare import execute_one
import job_search as search


def sql_for(row, spec):
    """Mirror the fixed Java grammar. No text from a profile becomes SQL."""
    policy = row["chosen_order"]
    search.job.statement(row, policy)
    fixes, avoid = spec["fixes"], spec["avoidLoops"]
    if (type(avoid) is not bool or not isinstance(fixes, list) or len(fixes) > 8
            or len(policy) > 17 or (not fixes and not avoid)):
        raise ValueError("Invalid feedback")
    hints = ["Set(enable_nestloop off)"] if avoid else []
    seen = set()
    for fix in fixes:
        mask, count = fix["mask"], fix["rows"]
        if (type(mask) is not int or not 0 < mask < (1 << len(policy)) - 1
                or mask.bit_count() < 2 or mask in seen
                or type(count) is not int or not 1 <= count <= 1_000_000_000):
            raise ValueError("Invalid correction")
        seen.add(mask)
        names = " ".join(alias.lower() for i, alias in enumerate(policy) if mask & (1 << i))
        hints.append(f"Rows({names} #{count})")
    return "/*+ " + " ".join(hints) + " */ " + search.job.statement(row, None)


def timed(before, after, execute):
    rounds = []
    for i in range(1 if before == after else 4):
        order = [before, after] if i % 2 == 0 else [after, before]
        times = {sql: execute(sql) for sql in dict.fromkeys(order)}
        rounds.append(dict(repeat=i+1, after_first=bool(i % 2), before_ms=times[before], after_ms=times[after]))
    return rounds


def medians(rows):
    def value(field):
        values = [row[field] for row in rows]
        return statistics.median(values) if None not in values else None
    return value("before_ms"), value("after_ms")


def diagnostics(log):
    match = re.search(r"Feedback baseline_ms=([.0-9]+) qerror=([.0-9]+) fixes=(\d+) probes=(\d+) cap_ms=(\d+)", log)
    if match is None and "Feedback baseline timeout" not in log:
        raise ValueError("Missing feedback diagnostics")
    trials = [s for s in log.splitlines() if s.startswith("Feedback trial ")]
    return dict(baseline_timeout=match is None, qerror=float(match[2]) if match else None,
                fixes=int(match[3]) if match else 0, probes=int(match[4]) if match else 0,
                screened=len(trials), screen_timeouts=sum("timedOut=true" in t for t in trials))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prior(folder, q, row):
    name = q + "-beam"
    record = read(folder / (name + ".json"))
    saved = [folder / name, *sorted(folder.glob(name + "-retry-*"))][-1]
    if (record["id"] != q or record["mode"] != "beam" or read(saved / "proposal.json") != [row]):
        raise ValueError("Mismatched Phase 4B proposal for " + q)
    profiles = saved / "profiles"
    seed = search.key(row, row["chosen_order"])
    choice = (profiles / (seed + ".choice")).read_text().strip()
    if record["plan"] == "postgres":
        if choice != "postgres" or record["order"] is not None:
            raise ValueError("Invalid prior fallback")
    elif (record["identical"] is not True or not record["order"]
          or search.key(row, record["order"].split()) != choice):
        raise ValueError("Missing prior confirmation")
    return profiles, record["order"]


def profiler(jar, src, profiles, mode):
    env = os.environ.copy()
    env["DB_URL"] = (f"jdbc:postgresql://{env.get('DB_HOST', '127.0.0.1')}:{int(env.get('DB_PORT', 5432))}"
                     f"/{env.get('DB_NAME', 'ai_optimizer')}")
    return subprocess.check_output(["java", "-Dloader.main=" + search.PROFILER, "-cp", str(jar),
                                    "org.springframework.boot.loader.launch.PropertiesLauncher",
                                    str(src), str(profiles), mode], text=True, env=env)


def selected(row, profiles, check):
    seed = search.key(row, row["chosen_order"])
    choice = (profiles / (seed + ".choice")).read_text().strip()
    if choice == "postgres":
        search.selected(row, profiles, check)
        return None
    match = re.fullmatch(r"([a-f0-9]{64}) measured_faster \(4 pairs\) order=\[([^\]]+)\]", check.strip())
    if not match or choice != "rows:" + match[1]:
        raise ValueError("Unverified or stale feedback")
    key = match[1]
    leaves = match[2].split(", ")
    if sorted(leaves) != sorted(row["chosen_order"]):
        raise ValueError("Incomplete scan order")
    spec = read(profiles / (key + ".rows"))
    query = sql_for(row, spec)
    if hashlib.sha256((row["query"].strip() + "\0" + query).encode()).hexdigest() != key:
        raise ValueError("Feedback digest mismatch")
    pairs = read(profiles / (key + ".json"))["pairs"]
    search.summarize(pairs)
    return query, spec, pairs, leaves


def evaluate(cur, jar, target, q, row, previous):
    old_profiles, old_order = previous
    dest = target / q
    dest.mkdir(exist_ok=True)
    src = dest / "proposal.json"
    src.write_text(json.dumps([row]), encoding="utf-8")
    profiles = dest / "profiles"
    original = search.job.statement(row, None)
    outcome = dict(id=q, decision="retained" if old_order else "postgres", profile_seconds=0,
                   baseline_timeout=None, qerror=None, fixes=None, probes=None, screened=0, screen_timeouts=0,
                   corrections=None, avoid_loops=None, identical=None, scan_order=None)
    pairs = []
    if old_order:
        check = profiler(jar, src, old_profiles, "--check")
        if search.selected(row, old_profiles, check) != old_order.split():
            raise ValueError("Prior choice changed for " + q)
        before = after = search.job.statement(row, old_order.split())
    else:
        before = after = original
        log = dest / "trials.log"
        if not log.exists():
            started = time.monotonic()
            output = profiler(jar, src, profiles, "--cardinality")
            elapsed = round(time.monotonic() - started, 3)
            (dest / "seconds.json").write_text(json.dumps(elapsed))
            log.write_text(output, encoding="utf-8")
        outcome.update(diagnostics(log.read_text(encoding="utf-8")))
        outcome["profile_seconds"] = read(dest / "seconds.json")
        check = profiler(jar, src, profiles, "--check")
        result = selected(row, profiles, check)
        if result:
            after, spec, pairs, leaves = result
            raw = search.verify_outputs(cur, original, after, output_timeout_ms=1_800_000)
            (dest / "outputs.json").write_text(json.dumps(raw, default=str), encoding="utf-8")
            outcome.update(decision="feedback", identical=True, scan_order=" ".join(leaves),
                           corrections=len(spec["fixes"]), avoid_loops=spec["avoidLoops"])
    (dest / "check.log").write_text(check, encoding="utf-8")
    rounds = timed(before, after, lambda sql: execute_one(cur, sql))
    outcome["before_ms"], outcome["after_ms"] = medians(rounds)
    return dict(summary=outcome, rounds=rounds, pairs=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, help="Completed job_beam.py directory")
    parser.add_argument("target", type=Path, help="Separate output away from service profiles")
    parser.add_argument("--jar", type=Path, default=beam.JAR)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    jobs = beam.workload()
    inputs = {q: prior(args.previous, q, row) for q, row in jobs}
    stamp = dict(jar=hashlib.sha256(args.jar.read_bytes()).hexdigest(),
                 manifest=hashlib.sha256(beam.MANIFEST.read_bytes()).hexdigest(),
                 previous=str(args.previous.resolve()), orders={q: pair[1] for q, pair in inputs.items()})
    source = args.target / "inputs.json"
    if args.resume:
        if read(source) != stamp:
            parser.error("Inputs changed since profiling")
    else:
        args.target.mkdir(parents=True, exist_ok=False)
        source.write_text(json.dumps(stamp), encoding="utf-8")
    records, timings, confirmations = [], [], []
    with closing(search.job.connect()) as db, db.cursor() as cur:
        for i, (q, row) in enumerate(jobs):
            done = args.target / (q + ".json")
            if done.exists():
                result = read(done)
            else:
                print(f"[{i+1}/113] {q} starting", flush=True)
                result = evaluate(cur, args.jar, args.target, q, row, inputs[q])
                tmp = done.with_suffix(".tmp")
                tmp.write_text(json.dumps(result), encoding="utf-8")
                tmp.replace(done)
            info = result["summary"]
            if info["id"] != q:
                raise ValueError("Mismatched result")
            records.append(info)
            timings.extend(dict(id=q, **r) for r in result["rounds"])
            for n, pair in enumerate(result["pairs"], 1):
                confirmations.append(dict(id=q, pair=n, candidate_first=pair["candidateFirst"],
                                          postgres_ms=pair["postgres"]["executionMs"],
                                          candidate_ms=pair["candidate"]["executionMs"]))
            beam.publish(args.target / "comparison.csv", records)
            beam.publish(args.target / "timings.csv", timings)
            if confirmations:
                beam.publish(args.target / "pairs.csv", confirmations)
            print(f"{q} {info['decision']} {info['before_ms']} -> {info['after_ms']}", flush=True)


if __name__ == "__main__":
    main()
