"""Validate five interleaved JOB passes and report end-to-end component comparisons."""
import argparse
import json
import math
import re
from datetime import datetime
from pathlib import Path
from statistics import median

import job_ablation as study
import job_final as job
import job_final_report as base
import job_repeat_report as repeat


LABELS = {"pg": "PostgreSQL", "ppo": "PPO choices only", "search": "Search choices only",
          "orders": "PPO + search", "full": "Full hybrid"}
# Each comparison changes one family of measured plans. Keep inference and the guard in both paths.
CONTRASTS = {"ppo": ("search", "orders"), "search": ("ppo", "orders"), "cardinality": ("orders", "full")}


def validate_record(case, r):
    if (r["id"], r["arm"], r["sql_sha256"]) != (case.id, case.arm, job.digest(case.sql)):
        raise ValueError(f"Unexpected schedule for {case.id}")
    study.check_plan(case, r)
    stages = [*job.STAGES, "client_ms", "wait_ms"]
    if case.arm != "pg":
        stages += ["selection_ms", "feedback_ms"]
    if (any(not math.isfinite(r[k]) or r[k] < 0 for k in stages)
            or not 0 < r["jdbc_ms"] <= r["handler_ms"] <= r["client_ms"]
            or abs(r["jdbc_ms"] - r["execute_ms"] - r["fetch_ms"]) > .002):
        raise ValueError(f"Invalid timing for {case.id}")
    if r["status"] == "ok":
        if not re.fullmatch("[a-f0-9]{64}", r["output"]) or r["rows"] != 1:
            raise ValueError(f"Expected complete JOB aggregate for {case.id}")
    elif "output" in r or "rows" in r:
        raise ValueError(f"Timeout has output for {case.id}")


def validate(passes):
    schedules = study.design()
    if len(passes) != len(schedules):
        raise ValueError("Expected five passes")
    release = study.release()
    end = None
    for number, (run, cases) in enumerate(zip(passes, schedules), 1):
        if (run["number"] != number or run["seed"] != job.SEED or run["release"] != release
                or len(run["records"]) != len(cases) or not run.get("finished_utc")
                or not re.fullmatch("[a-f0-9]{64}", run["warmup"]) or run["warmup"] != passes[0]["warmup"]):
            raise ValueError(f"Incomplete or inconsistent pass {number}")
        start = datetime.fromisoformat(run["started_utc"])
        finish = datetime.fromisoformat(run["finished_utc"])
        if finish < start or (end and start < end):
            raise ValueError(f"Inconsistent capture times for pass {number}")
        end = finish
        for case, record in zip(cases, run["records"]):
            validate_record(case, record)


def pairs_for(rows, before, after):
    return [dict(id=name, postgres=r[before], optimized=r[after], result="matched")
            for name, r in rows.items()]


def analyze(passes):
    validate(passes)
    common, excluded, different = {}, {}, []
    timeouts = dict.fromkeys(study.ARMS, 0)
    applied = dict.fromkeys(study.ARMS, 0)
    for readings in zip(*(run["records"] for run in passes)):
        name = readings[0]["id"]
        row = {r["arm"]: r for r in readings}
        for arm, r in row.items():
            timeouts[arm] += int(r["status"] == "timeout")
            applied[arm] += int(r.get("applied", False))
        outputs = {r["output"] for r in readings if r["status"] == "ok"}
        if len(outputs) > 1:
            different.append(name)
        if len(outputs) == 1 and all(r["status"] == "ok" for r in readings):
            common[name] = row
        else:
            excluded[name] = row
    if not common:
        raise ValueError("No complete identical five-way results")
    defaults = {q: row for q, row in common.items() if not row["full"]["applied"]}
    groups = {arm: base.summary(pairs_for(common, "pg", arm)) for arm in study.ARMS}
    changes = {}
    for kind, (a, b) in CONTRASTS.items():
        changes[kind] = [p for p in pairs_for(common, a, b)
                         if p["postgres"]["plan_key"] != p["optimized"]["plan_key"]]
    return dict(common=common, excluded=excluded, different=different, timeouts=timeouts,
                applied=applied, defaults=defaults, groups=groups, changes=changes)


def query_order(name):
    return int(name[:-1]), name[-1]


def times(row):
    def cell(r):
        if r["status"] == "ok":
            return f"{r['client_ms']:.1f}"
        return "timeout (hint)" if r.get("applied") else "timeout (original SQL)"

    return " | ".join(cell(row[arm]) for arm in study.ARMS)


def outcomes(stats):
    return " / ".join(map(str, stats["outcomes"]))


def seconds_saved(pairs):
    return sum(p["postgres"]["client_ms"] - p["optimized"]["client_ms"] for p in pairs) / 1000


def interpretation(data):
    common, changes = data["common"], data["changes"]
    changed = {q: row for q, row in common.items() if row["full"]["applied"]}
    active = pairs_for(changed, "pg", "full")
    original = pairs_for(data["defaults"], "pg", "full")
    yield (f"Of the overall time saved relative to PostgreSQL, {seconds_saved(active):+.2f} s came from "
           f"the {len(active)} changed plans and {seconds_saved(original):+.2f} s from the "
           f"{len(original)} queries that kept the original SQL. The latter difference measures "
           "timing variation and overhead.")
    yield ""
    rows = changes["cardinality"]
    unmodified = [p for p in pairs_for(common, "orders", "full")
                  if p["postgres"]["plan_key"] == p["optimized"]["plan_key"]]
    yield (f"Adding cardinality corrections saved {seconds_saved(rows):+.2f} s on the affected queries. "
           f"The {len(unmodified)} unchanged plans contributed {seconds_saved(unmodified):+.2f} s "
           f"to the comparison, leaving a net saving of "
           f"{seconds_saved(rows) + seconds_saved(unmodified):+.2f} s across all common queries.")
    yield ""
    for kind, pairs in changes.items():
        losses = sorted((p["id"] for p in pairs if p["optimized"]["client_ms"] >
                         1.05 * p["postgres"]["client_ms"]), key=query_order)
        if losses:
            yield f"- {kind.capitalize()} took over 5% longer than its control on {', '.join(losses)}."


def render(passes, data):
    common, groups = data["common"], data["groups"]
    full = groups["full"]
    before, after = (full[k]["total_ms"] / 1000 for k in base.MODES)
    comparison = pairs_for(common, "pg", "full")
    low, high = repeat.time_interval(comparison)
    gm_low, gm_high = base.bootstrap(comparison)
    note = ("The interval includes zero, so the direction of the total change is uncertain across templates."
            if low <= 0 <= high else "The interval excludes zero for this set of templates.")
    lines = [
        "# Experiment 3 · Which measured plans contribute to performance?", "",
        f"All five configurations returned identical complete rows for **{len(common)} of 113 queries**. "
        f"Total client time on that set was **{before:.2f} s for PostgreSQL** and **{after:.2f} s for the "
        f"full hybrid** ({repeat.delta(full):+.2f}%). The 95% template bootstrap interval for that change "
        f"was {low:+.2f}% to {high:+.2f}%. {note}", "",
        "This comparison tests the reviewed release. A configuration can use only the indicated kinds of "
        "previously measured plan. The four optimizer configurations all compute the same PPO proposal "
        "and run the guard. Search means a saved alternative join order. Cardinality means a row-estimate "
        "hint that lets PostgreSQL choose the join order. PostgreSQL mode skips the model.", "",
        "## Client time on the same queries", "",
        "Negative changes and geometric mean speedups (GM) above 1× favor the tested configuration. "
        "Faster and slower mean a change of more than 5% versus PostgreSQL. The p95 uses nearest rank.", "",
        "| Configuration | Total s | Change | Median ms | p95 ms | GM | Faster / similar / slower |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for arm, label in LABELS.items():
        s = groups[arm]
        opt = s["optimized"]
        values = (f"{repeat.delta(s):+.2f}%", f"{s['gm']:.3f}×", outcomes(s)) if arm != "pg" else ("—", "—", "—")
        lines.append(f"| {label} | {opt['total_ms']/1000:.2f} | {values[0]} | {opt['median_ms']:.1f} | "
                     f"{opt['p95_ms']:.1f} | {values[1]} | {values[2]} |")
    lines += [
        "", f"The full hybrid GM has a 95% template interval of {gm_low:.3f}× to {gm_high:.3f}×. "
        "Each query has equal weight in the mean log ratio. Long queries contribute more to total time.", "",
        "## Contribution on queries whose plan changed", "",
        "Each row compares two actual optimizer requests. The control retains the other components. "
        "Only common queries whose executed SQL changed between the two configurations contribute. "
        "Variations on unchanged SQL therefore cannot count toward a component's savings.", "",
        "| Added choice | Control → tested | Queries | Control s | Tested s | Time saved s | Change | Faster / similar / slower |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for kind, (a, b) in CONTRASTS.items():
        label = {"ppo": "PPO", "search": "Search", "cardinality": "Cardinality"}[kind]
        s = base.summary(data["changes"][kind])
        if s:
            t1, t2 = (s[k]["total_ms"] / 1000 for k in base.MODES)
            lines.append(f"| {label} | {LABELS[a]} → {LABELS[b]} | {s['n']} | {t1:.2f} | {t2:.2f} | "
                         f"{t1-t2:+.2f} | {repeat.delta(s):+.2f}% | {outcomes(s)} |")
    lines += [
        "", "These contrasts use different requests and controls. Their savings cannot be added to obtain "
        "the overall difference. Each choice family operates on a different query set.", "",
        *interpretation(data), "",
        "## Coverage and deadlines", "",
        "Applied counts include timed-out hints. Every configuration attempted all 113 queries. "
        "The last column counts timeouts on queries where PostgreSQL mode succeeded.", "",
        "| Configuration | Applied | Original SQL | Completed | Timeouts | Timeout rate | New timeouts |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, label in LABELS.items():
        n, t = data["applied"][arm], data["timeouts"][arm]
        new = sum(row["pg"]["status"] == "ok" and row[arm]["status"] == "timeout"
                  for row in data["excluded"].values())
        lines.append(f"| {label} | {n} | {113-n} | {113-t} | {t} | {t/113:.2%} | {new} |")
    lines += [
        "", f"Output disagreements among successful requests occurred on {len(data['different'])} queries. "
        "A timeout has no successful latency. One timeout or disagreement excludes that query from all "
        "common timing comparisons. Times below are client milliseconds.", "",
    ]
    header = "| JOB | PG | PPO only | Search only | PPO + search | Full |"
    if data["excluded"]:
        lines += [header, "|---|---:|---:|---:|---:|---:|"]
        for name in sorted(data["excluded"], key=query_order):
            flag = " (output mismatch)" if name in data["different"] else ""
            lines.append(f"| {name}{flag} | {times(data['excluded'][name])} |")
        lines.append("")
    lines += [
        "## Timing controls", "",
        f"All five paths ran the original SQL on {len(data['defaults'])} common queries. "
        "Differences there include cache effects, middleware work and system load. "
        "The JDBC timer covers execution through fetching and decoding. The client timer also includes "
        "the local proxy, middleware, model work where applicable and JSON decoding.", "",
        "| Configuration | JDBC total s | Other client time s | Median selection ms | Median fetch ms | Original SQL subset total s |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm, label in LABELS.items():
        readings = [row[arm] for row in common.values()]
        jdbc = sum(r["jdbc_ms"] for r in readings) / 1000
        other = groups[arm]["optimized"]["total_ms"] / 1000 - jdbc
        selection = "—" if arm == "pg" else f"{median(r['selection_ms'] for r in readings):.2f}"
        fetch = median(r["fetch_ms"] for r in readings)
        same = sum(row[arm]["client_ms"] for row in data["defaults"].values()) / 1000
        lines.append(f"| {label} | {jdbc:.2f} | {other:.2f} | {selection} | {fetch:.3f} | {same:.2f} |")
    lines += [
        "", "## Measurement limits", "",
        f"- Capture ran from {passes[0]['started_utc'][:19].replace('T', ' ')} to "
        f"{passes[-1]['finished_utc'][:19].replace('T', ' ')} UTC. Five interleaved passes issued 565 "
        "timed requests. Each statement ran once in each configuration. Application state restarted "
        "between passes. PostgreSQL kept its caches.",
        "- The reviewed release retains 4 direct PPO choices, 24 alternative orders and 7 row corrections. "
        "The earlier four-round evidence informed that review. This experiment measures the updated "
        "policy on a known workload. It cannot establish generalization or the value of retraining PPO.",
        "- The intervals use 10,000 bootstrap draws of whole numeric JOB templates with seed 1331. "
        "They describe variation across these templates. There is only one timing per configuration "
        "per query, and the results do not quantify run-to-run variance.",
        "- Outputs are small aggregates. Timing ends before UI rendering. The original SQL path still "
        "passes through the middleware. A 50-second statement limit applied to every configuration.", "",
        "See the [protocol](../README.md#experiment-3-component-ablation) and [request records](job_ablation.json).", "",
        "## Common queries", "",
        "Client milliseconds per configuration. The last column identifies the plan used by the full hybrid.", "",
        header + " Full method |", "|---|---:|---:|---:|---:|---:|---|"
    ]
    for name in sorted(common, key=query_order):
        row = common[name]
        method = base.method({"optimized": row["full"]})
        lines.append(f"| {name} | {times(row)} | {method} |")
    return "\n".join(lines) + "\n"


def encode(passes):
    """Keep each request on a single line for inspection and reproducible diffs."""
    chunks = []
    for run in passes:
        meta = {k: v for k, v in run.items() if k != "records"}
        records = ",\n".join("    " + json.dumps(r, allow_nan=False) for r in run["records"])
        chunks.append("  " + json.dumps(meta, allow_nan=False)[:-1] + ', "records": [\n' + records + "\n  ]}")
    return "[\n" + ",\n".join(chunks) + "\n]\n"


def publish(source, out):
    if source.is_dir():
        passes = [json.loads((source / f"pass-{n}.json").read_text(encoding="utf8")) for n in range(1, 6)]
    else:
        passes = json.loads(source.read_text(encoding="utf8"))
    report = render(passes, analyze(passes))
    raw = encode(passes)
    out.mkdir(parents=True, exist_ok=True)
    (out / "job_ablation.json").write_text(raw, encoding="utf8")
    (out / "job_ablation_report.md").write_text(report, encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Private capture folder or archived job_ablation.json")
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    print(publish(args.source, args.output_directory).splitlines()[2])
