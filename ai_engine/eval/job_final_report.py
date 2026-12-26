"""Validate a complete JOB run and publish its dashboard data and Markdown tables."""
import argparse
import json
import math
import random
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

import job_final as job

MODES = ("postgres", "optimized")
METHODS = {("ppo", "leading"): "PPO", ("search", "leading"): "Search",
           ("search", "cardinality"): "Cardinality", ("postgres", "postgres"): "Default"}


def method(pair):
    run = pair["optimized"]
    return METHODS.get((run.get("source"), run.get("method")), "Unavailable")


def validate(raw, *, round_number=None):
    if raw.get("round") != round_number:
        raise ValueError("Unexpected benchmark round")
    pairs = raw["pairs"]
    schedule = list(job.workload(round_number))
    if len(pairs) != len(schedule) or raw["seed"] != job.SEED or not raw.get("finished_utc"):
        raise ValueError("Expected a complete scheduled run")
    if datetime.fromisoformat(raw["finished_utc"]) < datetime.fromisoformat(raw["started_utc"]):
        raise ValueError("Invalid capture period")
    profiles = job.PROFILES.read_text(encoding="utf8")
    if round_number is not None and (raw.get("checkpoint") != json.loads(profiles)["checkpoint"]
                                     or not re.fullmatch("[0-9a-f]{64}", raw.get("warmup_output", ""))):
        raise ValueError("Unexpected optimizer or warm-up evidence")
    accepted_hashes = {job.digest(profiles), job.digest(profiles.replace("\n", "\r\n"))}
    if raw["profiles_sha256"] not in accepted_hashes:
        raise ValueError("Measured profile bundle changed")
    for pair, (name, sql, first) in zip(pairs, schedule):
        if (pair["id"], pair["first"], pair["sql_sha256"]) != (name, first, job.digest(sql)):
            raise ValueError(f"Schedule or query changed for {name}")
        for mode in MODES:
            run = pair[mode]
            if run["status"] != "ok":
                continue
            if not re.fullmatch("[0-9a-f]{64}", run["output"]) or not 0 <= run["rows"] <= 100:
                raise ValueError(f"Invalid output metadata for {name}")
            stages = [*job.STAGES, "client_ms", "wait_ms"]
            if mode == "optimized":
                stages.extend(("selection_ms", "feedback_ms"))
                if method(pair) == "Unavailable" or run["applied"] != (run["source"] != "postgres"):
                    raise ValueError(f"Inconsistent plan for {name}")
            if (any(not math.isfinite(run[k]) or run[k] < 0 for k in stages)
                    or not 0 < run["jdbc_ms"] <= run["handler_ms"] <= run["client_ms"]
                    or abs(run["jdbc_ms"] - run["execute_ms"] - run["fetch_ms"]) > 0.002):
                raise ValueError(f"Invalid timings for {name}")
        if (pair["result"] != job.comparison(pair["postgres"], pair["optimized"])
                or pair["result"] == "matched" and pair["postgres"]["rows"] != pair["optimized"]["rows"]):
            raise ValueError(f"Inconsistent comparison for {name}")


def ratio(pair):
    return pair["postgres"]["client_ms"] / pair["optimized"]["client_ms"]


def bootstrap(pairs):
    # Resample whole query templates, retaining all variants of each selected template.
    clusters = defaultdict(list)
    for pair in pairs:
        clusters[pair["id"][:-1]].append(math.log(ratio(pair)))
    totals = [(sum(group), len(group)) for group in clusters.values()]
    rng = random.Random(job.SEED)
    samples = []
    for _ in range(10000):
        draw = rng.choices(totals, k=len(totals))
        samples.append(math.exp(sum(x for x, _ in draw) / sum(n for _, n in draw)))
    samples.sort()
    return [samples[249], samples[9749]]


def summary(pairs):
    valid = [p for p in pairs if p["result"] == "matched"]
    if not valid:
        return None
    n = len(valid)
    fast = sum(p["optimized"]["client_ms"] < .95 * p["postgres"]["client_ms"] for p in valid)
    slow = sum(p["optimized"]["client_ms"] > 1.05 * p["postgres"]["client_ms"] for p in valid)
    result = dict(n=n, gm=math.exp(sum(math.log(ratio(p)) for p in valid) / n),
                  outcomes=[fast, n-fast-slow, slow])
    for mode in MODES:
        times = sorted(p[mode]["client_ms"] for p in valid)
        result[mode] = dict(total_ms=round(sum(times), 3), median_ms=median(times),
                            p95_ms=times[math.ceil(.95 * n) - 1])
    return result


def analyze(raw):
    validate(raw)
    pairs = raw["pairs"]
    matched = [p for p in pairs if p["result"] == "matched"]
    if not matched:
        raise ValueError("No comparable results")
    groups = {"All": summary(pairs)}
    for label in METHODS.values():
        groups[label] = summary([p for p in pairs if method(p) == label])
    for mode in MODES:
        groups[mode + "_first"] = summary([p for p in pairs if p["first"] == mode])
    return dict(raw, groups=groups, template_interval=bootstrap(matched))


def render(data):
    groups = data["groups"]
    pairs = data["pairs"]
    overall = groups["All"]
    valid = [p for p in pairs if p["result"] == "matched"]
    count = overall["n"]
    applied = sum(p["optimized"]["applied"] for p in valid)
    alternatives = summary([p for p in valid if p["optimized"]["applied"]])
    suspended = sum(bool(p["optimized"].get("suspended")) for p in pairs)
    lo, hi = data["template_interval"]
    totals = [overall[k]["total_ms"] / 1000 for k in MODES]
    delta = (totals[1] / totals[0] - 1) * 100
    interval_note = ("The interval includes parity, so this run does not establish a consistent overall advantage."
                     if lo <= 1 <= hi else "The interval describes variation across the sampled JOB templates.")
    changed_note = ""
    if alternatives:
        faster, similar, slower = alternatives["outcomes"]
        changed_note = (f"Among matched alternatives, {faster} were faster, {similar} were within 5% "
                        f"and {slower} were slower. ")
    lines = [
        "# Final JOB evaluation",
        "",
        f"On {data['started_utc'][:10]} UTC the two paths returned identical complete output for "
        f"**{count} of {len(pairs)} queries**. The optimizer applied an alternative to {applied} "
        f"matched queries. The guard suspended {suspended} profiles after execution.",
        "",
        f"Across matched requests, total client time changed from **{totals[0]:.2f} s** to "
        f"**{totals[1]:.2f} s** ({delta:+.2f}%). The geometric mean of the paired time ratios was "
        f"**{overall['gm']:.3f}×** with a 95% template bootstrap interval of {lo:.3f}–{hi:.3f}×.",
        "",
        changed_note + interval_note,
        "",
        "## End-to-end measurements",
        "",
        "PG denotes the PostgreSQL baseline through the same middleware. Opt includes model selection, "
        "guard checks, the database read and feedback. Values above 1× favor the optimizer. "
        "Total time gives expensive queries greater weight. The geometric mean weights each log ratio equally.",
        "",
        "| Group | Pairs | PG total s | Opt total s | PG median ms | Opt median ms | PG p95 ms | Opt p95 ms | GM | Faster / similar / slower |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label, stats in groups.items():
        if not stats:
            continue
        pg, opt = (stats[k] for k in MODES)
        counts = " / ".join(map(str, stats["outcomes"]))
        label = {"postgres_first": "PostgreSQL first", "optimized_first": "Optimizer first"}.get(label, label)
        lines.append(f"| {label} | {stats['n']} | {pg['total_ms']/1000:.2f} | {opt['total_ms']/1000:.2f} | "
                     f"{pg['median_ms']:.1f} | {opt['median_ms']:.1f} | {pg['p95_ms']:.1f} | "
                     f"{opt['p95_ms']:.1f} | {stats['gm']:.3f}× | {counts} |")
    lines += [
        "",
        "The last two groups split the same pairs by request order. Default means that the guard kept "
        "PostgreSQL. Timing differences in that group include caching, system load and middleware overhead. "
        "They provide no evidence of a better join order. Only PPO represents direct policy choices.",
        "",
        "Request order matters. The two order groups contain different queries and can also differ "
        "in cache state. Repeat both orders for every query to isolate that effect.",
        "",
        "## Where time went",
        "",
        "| Median stage in ms | PG | Opt |", "|---|---:|---:|",
    ]
    for key, label in [("wait_ms", "Pool wait"), ("selection_ms", "Plan selection"),
                       ("execute_ms", "First JDBC batch"), ("fetch_ms", "Fetch and decode"),
                       ("jdbc_ms", "JDBC total"), ("feedback_ms", "Feedback"),
                       ("handler_ms", "Middleware total"), ("client_ms", "Client round trip")]:
        values = []
        for mode in MODES:
            times = [p[mode][key] for p in valid if key in p[mode]]
            values.append(f"{median(times):.3f}" if times else "—")
        lines.append(f"| {label} | {values[0]} | {values[1]} |")
    lines += [
        "",
        "JDBC includes both batch and fetch intervals. Handler time includes JDBC. The client timer "
        "ends after decoding JSON through the local proxy. Overlapping intervals cannot be added. "
        "Selection covers extraction, filtered row estimation, inference HTTP time and the guard.",
        "",
        "## Interpretation and limits",
        "",
        "- Each query ran once per mode after one separate warm-up pair. The seeded schedule alternates "
        "which path runs first. Cache state was shared across requests. Check the two order groups for sensitivity.",
        "- Faster and slower mean a change of more than 5% relative to PG. This descriptive band is "
        "not a significance test. The p95 uses the nearest rank. The interval resamples whole JOB templates "
        "10,000 times and cannot measure run-to-run noise.",
        "- The workload includes queries used in training or calibration. It measures the deployed policy on "
        "this workload. Generalization to unseen SQL and large result transfers remains untested. JOB uses small aggregate outputs.",
        "- Exact equality covers ordered labels, types, nulls and cell text. Unmatched, failed and preview "
        "pairs remain listed and are excluded from paired statistics. No retries replace original measurements.",
        "- The earlier 56-query study and offline plan-selection measurements used different timing boundaries.",
        "",
        "See the [run instructions](../README.md#final-job-benchmark) and [machine-readable results](job_final.json).",
        "",
        "## All queries",
        "",
        "Times are client milliseconds. A suspension changes the next eligible request. "
        "The current measurement stays in its original group.",
        "",
        "| JOB | First | Plan | PG ms | Opt ms | Output | Guard |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for p in sorted(pairs, key=lambda row: (int(row["id"][:-1]), row["id"][-1])):
        pg, opt = (p[k] for k in MODES)
        times = [f"{r['client_ms']:.1f}" if r["status"] == "ok" else r["status"] for r in (pg, opt)]
        reason = opt.get("reason", "unavailable") + (" (suspended)" if opt.get("suspended") else "")
        lines.append(f"| {p['id']} | {p['first']} | {method(p)} | {times[0]} | {times[1]} | {p['result']} | {reason} |")
    return "\n".join(lines) + "\n"


def publish(source, out):
    data = analyze(json.loads(source.read_text(encoding="utf8")))
    report = render(data)
    out.mkdir(parents=True, exist_ok=True)
    (out / "job_final.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")
    (out / "job_final_report.md").write_text(report, encoding="utf8")
    print("\n".join(report.splitlines()[:5]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    publish(args.source, args.output_directory)
