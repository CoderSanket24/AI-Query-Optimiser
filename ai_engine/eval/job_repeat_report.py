"""Validate four rounds of the served JOB workload and report order sensitivity."""
import argparse
import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

import job_final as job
import job_final_report as base


def delta(stats):
    """Signed percentage change in summed client time. Negative means faster."""
    return 100 * (stats["optimized"]["total_ms"] / stats["postgres"]["total_ms"] - 1)


def time_interval(pairs):
    # Each draw retains all variants and repeats of the same JOB template.
    clusters = defaultdict(list)
    for pair in pairs:
        clusters[pair["id"][:-1]].append(pair)
    totals = [(sum(p["postgres"]["client_ms"] for p in group),
               sum(p["optimized"]["client_ms"] for p in group)) for group in clusters.values()]
    rng = random.Random(job.SEED)
    changes = []
    for _ in range(10000):
        sample = rng.choices(totals, k=len(totals))
        changes.append(100 * (sum(b for _, b in sample) / sum(a for a, _ in sample) - 1))
    changes.sort()
    return changes[249], changes[9749]


def validate(rounds):
    if len(rounds) != 4:
        raise ValueError("Expected four rounds")
    previous = None
    for i, run in enumerate(rounds, 1):
        base.validate(run, round_number=i)
        start = datetime.fromisoformat(run["started_utc"])
        if previous and start < previous:
            raise ValueError("Overlapping rounds")
        previous = datetime.fromisoformat(run["finished_utc"])
        if run["warmup_output"] != rounds[0]["warmup_output"]:
            raise ValueError("Warm-up output changed")
        for pair in run["pairs"]:
            if any(pair[k]["status"] not in ("ok", "timeout") for k in base.MODES):
                raise ValueError(f"Unexpected status in round {i} for {pair['id']}")


def query_summary(pairs):
    plans = {base.method(p) for p in pairs}
    times = {mode: dict(client_ms=median(p[mode]["client_ms"] for p in pairs)) for mode in base.MODES}
    return dict(times, id=pairs[0]["id"], result="matched", plan=next(iter(plans)) if len(plans) == 1 else "Mixed",
                alternative=all(p["optimized"]["applied"] for p in pairs),
                outcomes=base.summary(pairs)["outcomes"])


def analyze(rounds):
    validate(rounds)
    common, different, excluded = {}, [], {}
    for column in zip(*(r["pairs"] for r in rounds)):
        name = column[0]["id"]
        outputs = {(p[k]["output"], p[k]["rows"]) for p in column for k in base.MODES
                   if p[k]["status"] == "ok"}
        if len(outputs) > 1:
            different.append(name)
        if len(outputs) == 1 and all(p["result"] == "matched" for p in column):
            common[name] = query_summary(column)
        else:
            excluded[name] = column
    if not common:
        raise ValueError("No query with eight matching reads")
    balanced = [[p for p in run["pairs"] if p["id"] in common] for run in rounds]
    pairs = [p for group in balanced for p in group]
    alternatives = [q for q in common.values() if q["alternative"]]
    return dict(common=common, different=different, excluded=excluded, balanced=balanced, pairs=pairs,
                pooled=base.summary(pairs), outcomes=base.summary(list(common.values()))["outcomes"],
                alternative_outcomes=base.summary(alternatives)["outcomes"] if alternatives else [0, 0, 0])


def stats_row(label, pairs):
    stats = base.summary(pairs)
    a, b = (stats[k] for k in base.MODES)
    return (f"| {label} | {len(pairs)} | {a['total_ms']/1000:.2f} | {b['total_ms']/1000:.2f} | "
            f"{delta(stats):+.2f}% | {a['median_ms']:.1f} | {b['median_ms']:.1f} | "
            f"{a['p95_ms']:.1f} | {b['p95_ms']:.1f} | {stats['gm']:.3f}× |")


def stages(pairs):
    for label, stage in [
        ("Pool wait", "wait_ms"), ("Selection and guard", "selection_ms"),
        ("Execute through first JDBC batch", "execute_ms"), ("Remaining fetch and decode", "fetch_ms"),
        ("JDBC total", "jdbc_ms"), ("Feedback", "feedback_ms"), ("Handler outside JDBC", None),
        ("Middleware handler", "handler_ms"), ("Client round trip", "client_ms")
    ]:
        times = []
        for mode in base.MODES:
            if mode == "postgres" and stage in ("selection_ms", "feedback_ms"):
                times.append("—")
                continue
            value = median(p[mode][stage] if stage else p[mode]["handler_ms"] - p[mode]["jdbc_ms"]
                           for p in pairs)
            times.append(f"{value:.3f}")
        yield f"| {label} | {times[0]} | {times[1]} |"


def exclusions(rounds, data):
    all_pairs = [p for r in rounds for p in r["pairs"]]
    n = len(all_pairs)
    note = ("Output disagreements occurred on " + ", ".join(data["different"]) + "." if data["different"]
            else "All successful outputs agreed within and across rounds for each query.")
    yield f"{sum(p['result'] == 'matched' for p in all_pairs)} of {n} pairs returned matching complete outputs. {note}"
    yield ""
    for label, mode in zip(("PG", "Opt"), base.MODES):
        count = sum(p[mode]["status"] == "timeout" for p in all_pairs)
        yield f"- {label} timed out on {count}/{n} requests ({count/n:.2%})."
    if data["excluded"]:
        yield ""
        yield "Each cell shows PG and Opt in that order, in client seconds. A timeout has no successful result time."
        yield ""
        yield "| Excluded JOB | Round 1 | Round 2 | Round 3 | Round 4 |"
        yield "|---|---|---|---|---|"
        for name, column in sorted(data["excluded"].items()):
            cells = []
            for p in column:
                times = [f"{p[k]['client_ms']/1000:.2f}" if p[k]["status"] == "ok" else f"{label} timeout"
                         for k, label in zip(base.MODES, ("PG", "Opt"))]
                cells.append(" / ".join(times))
            yield f"| {name} | " + " | ".join(cells) + " |"


def counts(values):
    return " / ".join(map(str, values))


def method_rows(common):
    for method in [*base.METHODS.values(), "Mixed"]:
        group = [q for q in common.values() if q["plan"] == method]
        if group:
            yield (f"| {method} | {len(group)} | {counts(base.summary(group)['outcomes'])} | "
                   f"{sum(q['outcomes'][0] == 4 for q in group)} |")


def review_profiles(data):
    slow = sorted(q["id"] for q in data["common"].values() if q["alternative"] and q["outcomes"][2] == 4)
    timeouts = []
    for name, column in sorted(data["excluded"].items()):
        n = sum(p["optimized"]["status"] == "timeout" and p["optimized"].get("applied", False) for p in column)
        if n:
            timeouts.append(f"{name} ({n}/4)")
    if slow or timeouts:
        yield "## Profiles to recheck"
        yield ""
        if slow:
            yield f"- Alternatives more than 5% slower in every round include {', '.join(slow)}."
        if timeouts:
            yield f"- Alternatives that timed out include {', '.join(timeouts)}. Counts cover all four attempts."
        yield ""
        yield "Recheck these profiles before reusing them. The experiment leaves the deployed bundle unchanged."
        yield ""


def compare_original(original, pairs):
    outputs = {p["id"]: p["postgres"]["output"] for p in pairs}
    old = [p for p in original if p["result"] == "matched" and p["postgres"]["output"] == outputs.get(p["id"])]
    if not old:
        return "No common output could be verified against the earlier pass."
    ids = {p["id"] for p in old}
    new = [p for p in pairs if p["id"] in ids]
    return (f"Restricting both experiments to {len(ids)} shared query IDs with identical outputs, the time "
            f"change was {delta(base.summary(old)):+.2f}% in the earlier single pass and "
            f"{delta(base.summary(new)):+.2f}% across these four rounds.")


def render(rounds, data, original):
    pairs = data["pairs"]
    common = data["common"]
    pooled = data["pooled"]
    pg, opt = (pooled[k]["total_ms"] / 4000 for k in base.MODES)
    lo, hi = time_interval(pairs)
    gm_lo, gm_hi = base.bootstrap(pairs)
    by_order = [[p for p in pairs if p["first"] == mode] for mode in base.MODES]
    changes = [delta(base.summary(group)) for group in by_order]
    alts = [q for q in common.values() if q["alternative"]]
    note = ("The interval for total time includes zero. The data remain compatible with a slowdown or a gain."
            if lo <= 0 <= hi else "The interval for total time excludes zero on this template sample.")
    lines = [
        "# Experiment 2 · Repeated JOB benchmark", "",
        f"All eight requests returned the same complete output for **{len(common)} of 113** "
        f"queries. On these queries the average total per round was **{pg:.2f} s for PostgreSQL** "
        f"and **{opt:.2f} s for the optimizer** ({delta(pooled):+.2f}%). "
        f"The 95% template bootstrap interval for the time change was {lo:+.2f}% to {hi:+.2f}%. {note}", "",
        f"The time change was {changes[0]:+.2f}% with PostgreSQL first and {changes[1]:+.2f}% "
        "with the optimizer first. Both groups contain the same queries. "
        "Shared caches, run order and changes in system load can affect this comparison.", "",
        compare_original(original, pairs), "",
        "## Complete pairs on the common set", "",
        "PG and Opt both go through the local application. Change measures total Opt time relative to PG. "
        "Negative changes and geometric mean speedups (GM) above 1× favor Opt. "
        "Totals sum all client requests within a row. The last groups are overlapping breakdowns.", "",
        "| Group | Pairs | PG s | Opt s | Change | PG median ms | Opt median ms | PG p95 ms | Opt p95 ms | GM |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        stats_row("All rounds", pairs),
        *(stats_row(f"Round {i}", group) for i, group in enumerate(data["balanced"], 1)),
        stats_row("PG first (1 and 3)", by_order[0]), stats_row("Opt first (2 and 4)", by_order[1]),
    ]
    alternatives = [p for p in pairs if p["optimized"]["applied"]]
    if alternatives:
        lines.append(stats_row("All alternatives", alternatives))
    for label in base.METHODS.values():
        group = [p for p in pairs if base.method(p) == label]
        if group:
            lines.append(stats_row(label, group))
    for label, ordered in zip(("PG first", "Opt first"), by_order):
        defaults = [p for p in ordered if base.method(p) == "Default"]
        if defaults:
            lines.append(stats_row(f"Default · {label}", defaults))
    jdbc_change = sum(p["optimized"]["jdbc_ms"] - p["postgres"]["jdbc_ms"] for p in pairs) / 4000
    lines += [
        "", f"The 95% interval for GM is {gm_lo:.3f}× to {gm_hi:.3f}×. Total time gives longer queries "
        "more weight. GM weights each paired log ratio equally. Both intervals resample whole JOB templates "
        "10,000 times with seed 1331. All variants and rounds stay together. Four rounds on one machine "
        "cannot establish how much timings would vary across machines or days.", "",
        "## Per-query results", "",
        "Compare the median of four Opt times with the median of four PG times. A difference of at most "
        "5% counts as similar. The threshold is descriptive.", "",
        "| Selection | Queries | Faster / similar / slower | Faster in all four rounds |",
        "|---|---:|---|---:|",
        f"| All | {len(common)} | {counts(data['outcomes'])} | "
        f"{sum(q['outcomes'][0] == 4 for q in common.values())} |",
        f"| Alternative applied in all rounds | {len(alts)} | {counts(data['alternative_outcomes'])} | "
        f"{sum(q['outcomes'][0] == 4 for q in alts)} |",
        *method_rows(common), "",
        "Default means the guard kept the PostgreSQL plan. Any timing difference here can reflect caching, "
        "system load or middleware costs. Only PPO denotes a direct policy choice. Search uses a measured "
        "join order and Cardinality uses a row-estimate correction. Mixed indicates a change of method.", "",
        "## All attempts and exclusions", "",
        *exclusions(rounds, data), "",
        *review_profiles(data),
        "## Median time by stage", "",
        f"On average per round, the change inside JDBC was {jdbc_change:+.2f} s. "
        f"All remaining client time changed by {opt - pg - jdbc_change:+.2f} s. "
        "Together these account for the total change.", "",
        "| Stage | PG ms | Opt ms |", "|---|---:|---:|", *stages(pairs), "",
        "The client timer ends after decoding the JSON response. JDBC includes the first batch and subsequent "
        "fetch. Handler time includes JDBC. The other handler work includes pool wait and, for Opt, "
        "selection and feedback. These overlapping medians cannot be added.", "",
        "## Scope", "",
        f"- The four rounds ran from {rounds[0]['started_utc'][:19].replace('T', ' ')} "
        f"to {rounds[-1]['finished_utc'][:19].replace('T', ' ')} UTC. "
        "Each started a fresh application with the same 12-feature policy and 38 profiles, then warmed each "
        "path once outside JOB. The database kept running. Online training was disabled.",
        "- Each round used the same seed 1331 shuffle and the same 50-second statement limit. "
        "Timeout and mismatch cases stay outside every timing table. No retries replace measurements.",
        "- The [earlier single pass](job_final_report.md) measured a 6.14% reduction on 109 matching queries. "
        "It used one order per query and is excluded from these four rounds. The common sets can differ.",
        "- These known JOB queries return small aggregates. The results do not establish performance on "
        "unseen SQL, large result transfers or UI rendering. See [Experiment 1](job_unseen_report.md) "
        "for the separate held-out evaluation.", "",
        "See the [protocol](../README.md#experiment-2-repeated-job-benchmark) and [raw pairs](job_repeat.json).", "",
        "## Common queries", "",
        "Each row shows the two four-round medians and the number of individual rounds in each category.", "",
        "| JOB | Method | PG ms | Opt ms | Change | Faster / similar / slower rounds |",
        "|---|---|---:|---:|---:|---|"
    ]
    for name in sorted(common, key=lambda s: (int(s[:-1]), s[-1])):
        q = common[name]
        a, b = (q[k]["client_ms"] for k in base.MODES)
        lines.append(f"| {name} | {q['plan']} | {a:.1f} | {b:.1f} | {100*(b/a-1):+.2f}% | "
                     f"{counts(q['outcomes'])} |")
    return "\n".join(lines) + "\n"


def encode(rounds):
    """One line per measured pair so diffs preserve the round and request order."""
    blocks = []
    for run in rounds:
        header = {k: v for k, v in run.items() if k != "pairs"}
        pairs = ",\n".join("    " + json.dumps(p, allow_nan=False) for p in run["pairs"])
        blocks.append("  " + json.dumps(header, allow_nan=False)[:-1] + ', "pairs": [\n' + pairs + "\n  ]}")
    return "[\n" + ",\n".join(blocks) + "\n]\n"


def publish(source, out):
    if source.is_dir():
        rounds = [json.loads((source / f"round-{i}.json").read_text(encoding="utf8")) for i in range(1, 5)]
    else:
        rounds = json.loads(source.read_text(encoding="utf8"))
    original = json.loads((job.HERE / "results/job_final.json").read_text(encoding="utf8"))
    report = render(rounds, analyze(rounds), original["pairs"])
    evidence = encode(rounds)
    out.mkdir(parents=True, exist_ok=True)
    (out / "job_repeat.json").write_text(evidence, encoding="utf8")
    (out / "job_repeat_report.md").write_text(report, encoding="utf8")
    print("\n".join(report.splitlines()[:5]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Capture directory or archived job_repeat.json")
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    publish(args.source, args.output_directory)
