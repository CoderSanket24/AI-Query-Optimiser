"""Offline ranking experiment for trusted JOB proposals. Never writes service profiles."""
import argparse
import csv
from contextlib import closing
import json
import math
import os
import random
import statistics
from pathlib import Path
import re
from collections import Counter

import numpy as np
import psycopg2
from scipy.optimize import least_squares
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler


def statement(proposal, order):
    """Match JoinHintPolicy.measured for the benchmark's unquoted aliases."""
    sql = proposal["query"].strip()
    if not re.match(r"(?i)^select\b", sql) or ";" in sql.removesuffix(";") or "/*" in sql or "--" in sql:
        raise ValueError("Expected a single, unhinted JOB SELECT")
    if order is None:
        return sql
    if (len(order) < 2 or len(set(order)) != len(order)
            or sorted(order) != sorted(proposal["chosen_order"])
            or any(not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", a) for a in order)):
        raise ValueError("Invalid permutation")
    tree = order[0].lower()
    for alias in order[1:]:
        tree = f"({tree} {alias.lower()})"
    wide = "Set(geqo off) " if 12 <= len(order) <= 17 else ""
    return f"/*+ {wide}Leading({tree}) */ {sql}"


def features(plan):
    """Only estimates available before execution. No SQL, template IDs or actuals."""
    x = Counter(cost=plan["Total Cost"], startup=plan.get("Startup Cost", 0),
                loop_probes=0, join_rows=0, hash_bytes=0, scan_rows=0, scan_cost=0,
                sort_bytes=0, largest_join=0, loops=0, hashes=0, workers=0, scans=0)
    stack = [plan]
    while stack:
        node = stack.pop()
        children = node.get("Plans", [])
        stack.extend(children)
        kind, rows = node["Node Type"], node["Plan Rows"]
        size = rows * node.get("Plan Width", 0)
        if kind in ("Nested Loop", "Hash Join", "Merge Join"):
            x["join_rows"] += rows
            x["largest_join"] = max(x["largest_join"], rows)
        if kind == "Nested Loop":
            x["loop_probes"] += children[0]["Plan Rows"]
            x["loops"] += 1
        if kind == "Hash":
            x["hash_bytes"] += size
            x["hashes"] += 1
        if kind.endswith("Sort"):
            x["sort_bytes"] += size
        if kind.endswith("Scan"):
            x["scans"] += 1
            x["scan_rows"] += rows
            x["scan_cost"] += node.get("Total Cost", 0)
        x["workers"] += node.get("Workers Planned", 0)
    return dict(x)


def connect():
    conn = psycopg2.connect(host=os.getenv("DB_HOST", "127.0.0.1"), port=os.getenv("DB_PORT", "5432"),
                            dbname=os.getenv("DB_NAME", "ai_optimizer"), user=os.getenv("DB_USERNAME", "postgres"),
                            password=os.getenv("DB_PASSWORD"), connect_timeout=5,
                            options="-c default_transaction_read_only=on -c statement_timeout=50000")
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT current_setting('pg_hint_plan.enable_hint', true), current_setting('transaction_read_only')")
        if cur.fetchone() != ("on", "on"):
            raise RuntimeError("Expected read-only PostgreSQL with pg_hint_plan enabled")
    return conn


def collect(cur, rows, destination):
    with destination.open("x", encoding="utf-8") as stream:
        for row in rows:
            plans = []
            for order in [None, *row["orders"]]:
                cur.execute("EXPLAIN (FORMAT JSON, VERBOSE) " + statement(row, order))
                plan = cur.fetchone()[0][0]["Plan"]
                plans.append({"order": order, "x": features(plan)})
            print(json.dumps({"id": row["id"], "plans": plans}), file=stream, flush=True)


def structure(qid):
    match = re.fullmatch(r"([1-9]\d*)[a-z]+", qid)
    if not match:
        raise ValueError(f"Invalid JOB ID {qid}")
    return int(match[1])


def target(ms, cap):
    if not 0 < cap <= 50000 or (ms is not None and not 0 < ms <= cap):
        raise ValueError(f"Invalid measurement {ms} at {cap} ms")
    return (cap, True) if ms is None else (ms, False)


def residual(predicted, observed, cancelled):
    # A cancellation is one-sided evidence. Overpredicting a deadline is unpenalized.
    diff = predicted - observed
    return np.where(cancelled, np.minimum(diff, 0), diff)


def crossfit(plans, labels):
    ids = sorted(plans)
    keys = sorted(plans[ids[0]][0]["x"])

    def vector(plan):
        return [math.log1p(plan["x"][key]) for key in keys]

    scores = {}
    groups = [structure(q) for q in ids]
    for fold, (train, test) in enumerate(GroupKFold(5).split(ids, groups=groups)):
        x, y, censored = [], [], []
        for i in train:
            q = ids[i]
            # Historical probes cover the default and the first cost-ranked alternative.
            for plan, measurement in zip(plans[q][:2], labels[q], strict=True):
                value, timeout = target(*measurement)
                x.append(vector(plan))
                y.append(math.log(value))
                censored.append(timeout)
        if all(censored):
            raise ValueError("No completed training samples")
        scaler = StandardScaler()
        train_x = scaler.fit_transform(x)

        def loss(beta):
            errors = residual(train_x @ beta[1:] + beta[0], y, censored)
            return np.r_[errors, 3 * beta[1:]]  # L2 shrinkage, intercept excluded

        result = least_squares(loss, np.r_[np.median(y), np.zeros(len(keys))])
        if not result.success:
            raise RuntimeError(result.message)
        for index in test:
            q = ids[index]
            alternatives = scaler.transform([vector(p) for p in plans[q][1:]])
            log_ms = alternatives @ result.x[1:] + result.x[0]
            best = int(np.argmin(log_ms))
            scores[q] = dict(fold=fold, selected=best+1, order=plans[q][best+1]["order"],
                             predicted_ms=math.exp(log_ms[best]), cost_pick_ms=math.exp(log_ms[0]))
    return scores


def schedule(selected, offset):
    # Coalesce the cost and model arms when both choose the same order.
    indices = list(dict.fromkeys([0, 1, selected]))
    start = offset % len(indices)
    first = indices[start:] + indices[:start]
    return [first, first[::-1]]


def rank(rows, path):
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    plans = {r["id"]: r["plans"] for r in records}
    if len(plans) != len(records) or len(plans) != len(rows):
        raise ValueError("Missing or duplicate query IDs")
    labels = {}
    for r in rows:
        q = r["id"]
        if [p["order"] for p in plans[q]] != [None, *r["orders"]] or q in labels:
            raise ValueError(f"Mismatched orders or duplicate ID for {q}")
        labels[q] = [(r["postgres_ms"], r["postgres_cap"]), (r["candidate_ms"], r["candidate_cap"])]
    return crossfit(plans, labels)


def measure(cur, sql, cap):
    try:
        cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql)
    except psycopg2.errors.DiskFull as exc:
        # The small Docker /dev/shm mount can reject a parallel hash allocation.
        # A genuine full database disk should stop the experiment.
        if "shared memory segment" not in str(exc):
            raise
        return "shared_memory"
    except psycopg2.errors.QueryCanceled as exc:
        if "statement timeout" not in str(exc):
            raise
        return None
    value = cur.fetchone()[0][0]["Execution Time"]
    return target(value, cap)[0]


def evaluate(cur, rows, scores, cap, destination):
    """Reverse the order of each complete comparison, including timeouts."""
    if not 0 < cap <= 50000:
        raise ValueError("Expected a positive statement timeout up to 50000 ms")
    shuffled = list(rows)
    random.Random(42).shuffle(shuffled)
    for row in shuffled:
        score = scores[row["id"]]
        idx = score["selected"]
        if not 1 <= idx <= len(row["orders"]) or row["orders"][idx-1] != score["order"]:
            raise ValueError("Prediction does not match the candidate list")
    cur.execute("SET statement_timeout = %s", (cap,))
    with destination.open("x", encoding="utf-8") as stream:
        for offset, row in enumerate(shuffled):
            q = row["id"]
            idx = scores[q]["selected"]
            orders = [None, *row["orders"]]
            runs = []
            for seq in schedule(idx, offset):
                runs.append({str(i): measure(cur, statement(row, orders[i]), cap) for i in seq})
            print(json.dumps(dict(id=q, selected=idx, fold=scores[q]["fold"], cap=cap, runs=runs)),
                  file=stream, flush=True)


def observations(row, arm):
    if len(row["runs"]) != 2:
        raise ValueError("Two full rounds required")
    index = {"postgres": 0, "cost": 1, "model": row["selected"]}[arm]
    return [run[str(index)] for run in row["runs"]]


def compare(records, arm, reference):
    ratios = []
    wins = recoveries = new_timeouts = severe = both = errors = 0
    for row in records:
        base, trial = observations(row, reference), observations(row, arm)
        if "shared_memory" in base or "shared_memory" in trial:
            errors += 1
            continue
        if None in base or None in trial:
            new_timeouts += int(None in trial and None not in base)
            recoveries += int(None in base and None not in trial)
            both += int(None in base and None in trial)
            continue
        ratio = statistics.median(base) / statistics.median(trial)
        ratios.append(ratio)
        wins += int(all(t <= 0.9*b for b, t in zip(base, trial)))
        severe += int(ratio <= 0.5)
    return dict(complete=len(ratios), geomean=statistics.geometric_mean(ratios) if ratios else None,
                repeat_wins=wins, new_timeouts=new_timeouts, timeout_recoveries=recoveries,
                both_incomplete=both, errors=errors, severe_regressions=severe)


def validate_inputs(rows):
    seen = set()
    for row in rows:
        q = row["id"]
        structure(q)
        orders = row["orders"]
        if q in seen or not 1 <= len(orders) <= 32 or len({tuple(o) for o in orders}) != len(orders):
            raise ValueError(f"Missing or duplicate orders or duplicate ID for {q}")
        seen.add(q)
        for order in orders:
            statement(row, order)
        for arm in ("postgres", "candidate"):
            target(row[arm + "_ms"], row[arm + "_cap"])


def promising(trial):
    """Route to independent calibration only. No screen result authorizes a plan."""
    for pg, model in zip(observations(trial, "postgres"), observations(trial, "model")):
        if pg == "shared_memory" or model in (None, "shared_memory"):
            return False
        limit = 0.8 * trial["cap"] if pg is None else 0.9 * pg
        if model > limit:
            return False
    return True


def report(rows, scores, trials, out):
    by_id = {r["id"]: r for r in rows}
    ids = {r["id"] for r in trials}
    if (ids != set(by_id) or ids != set(scores) or len(trials) != len(ids)
            or len({r["cap"] for r in trials}) != 1):
        raise ValueError("Expected exactly one same-deadline trial per query")
    proposals, details = [], []
    for r in sorted(trials, key=lambda t: (structure(t["id"]), t["id"])):
        q = r["id"]
        row, score = by_id[q], scores[q]
        if r["fold"] != score["fold"] or r["selected"] != score["selected"]:
            raise ValueError(f"Trial and prediction disagree for {q}")
        entry = dict(job=q, fold=r["fold"], cap_ms=r["cap"], model_cost_rank=r["selected"])
        for arm in ("postgres", "cost", "model"):
            for i, ms in enumerate(observations(r, arm), 1):
                if ms != "shared_memory":
                    target(ms, r["cap"])
                entry[f"{arm}_{i}_ms"] = "timeout" if ms is None else ms
        entry["shortlisted"] = promising(r)
        entry["order"] = " ".join(score["order"])
        details.append(entry)
        if entry["shortlisted"]:
            proposals.append(dict(query=row["query"], chosen_order=row["chosen_order"],
                                  preferred_order=score["order"]))
    common = [r for r in trials if all(ms not in (None, "shared_memory")
                                        for run in r["runs"] for ms in run.values())]
    summary = dict(queries=len(ids), structures=len({structure(q) for q in ids}),
                   cap_ms=trials[0]["cap"], changed=sum(t["selected"] != 1 for t in trials),
                   shortlisted=len(proposals), all_complete=len(common))
    for arm, reference in [("model", "postgres"), ("cost", "postgres"), ("model", "cost")]:
        comparison = compare(trials, arm, reference)
        comparison["common_geomean"] = compare(common, arm, reference)["geomean"]
        summary[f"{arm}_vs_{reference}"] = comparison
    with (out / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=details[0].keys())
        writer.writeheader()
        writer.writerows(details)
    for name, data in [("summary", summary), ("shortlist", proposals)]:
        (out / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Trusted JOB queries, ranked orders and historical timings")
    parser.add_argument("out", type=Path, help="New output directory, or existing trial data with --replay")
    parser.add_argument("--cap-ms", type=int, default=2000)
    parser.add_argument("--replay", action="store_true", help="Recompute predictions and summaries offline")
    args = parser.parse_args()
    rows = json.loads(args.input.read_text(encoding="utf-8"))
    validate_inputs(rows)
    if len({structure(r["id"]) for r in rows}) < 5 or not 0 < args.cap_ms <= 50000:
        parser.error("Need at least five structures and a deadline of 1 to 50000 ms")
    out = args.out
    estimates, trials = out / "features.jsonl", out / "trials.jsonl"
    manifest = out / "input.json"
    predictions = out / "predictions.json"
    if args.replay:
        if rows != json.loads(manifest.read_text(encoding="utf-8")):
            raise ValueError("Input differs from the original trial manifest")
        scores = rank(rows, estimates)
        frozen = json.loads(predictions.read_text(encoding="utf-8"))
        if scores.keys() != frozen.keys() or any(
                score[key] != frozen[q][key] for q, score in scores.items()
                for key in ("fold", "selected", "order")):
            raise ValueError("Replayed ranker differs from the measured choices")
    else:
        out.mkdir(parents=True, exist_ok=False)
        manifest.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        with closing(connect()) as conn, conn.cursor() as cur:
            collect(cur, rows, estimates)
            scores = rank(rows, estimates)
            predictions.write_text(json.dumps(scores, indent=2), encoding="utf-8")
            evaluate(cur, rows, scores, args.cap_ms, trials)
    measurements = [json.loads(line) for line in trials.read_text(encoding="utf-8").splitlines()]
    print(json.dumps(report(rows, scores, measurements, out), indent=2))


if __name__ == "__main__":
    main()
