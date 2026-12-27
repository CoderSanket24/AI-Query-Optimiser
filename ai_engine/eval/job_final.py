"""Measure the served JOB workload through the same loopback proxy as the UI."""
import argparse
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE.parent / "benchmarks/job/queries"
PROFILES = HERE / "results/job_live_profiles.json"
SEED = 1331
STAGES = ("jdbc_ms", "execute_ms", "fetch_ms", "handler_ms")
WARMUP = ("SELECT MIN(t.title) FROM title t JOIN kind_type kt ON t.kind_id=kt.id "
          "WHERE t.id < 10")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def workload(round_number=None):
    if round_number is not None and round_number not in (1, 2, 3, 4):
        raise ValueError("Expected round 1 through 4")
    queries = {p.stem: p.read_text(encoding="utf8").strip() for p in QUERIES.glob("*.sql")}
    if len(queries) != 113:
        raise ValueError("Expected all 113 JOB statements")
    ids = sorted(queries)
    random.Random(SEED).shuffle(ids)
    for index, name in enumerate(ids):
        optimizer_first = index % 2 if round_number is None else round_number in (2, 4)
        yield name, queries[name], "optimized" if optimizer_first else "postgres"


def request(url, sql, mode, *, trace_plan=False):
    start = time.perf_counter()
    req = urllib.request.Request(url, json.dumps({"query": sql, "mode": mode}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=100) as response:
            obj = json.load(response)
    except urllib.error.HTTPError as err:
        return {"status": f"http_{err.code}"}
    except (OSError, ValueError) as err:
        return {"status": type(err).__name__}
    elapsed = (time.perf_counter() - start) * 1000
    record = {"status": obj["query_status"], "client_ms": round(elapsed, 3)}
    if trace_plan:
        # Same identity as PlanProfile.key, without persisting SQL or returned rows.
        record["plan_key"] = digest(sql.strip() + "\0" + obj["executed_sql"].strip())
    if obj["request_mode"] != mode:
        raise ValueError("Unexpected response mode")
    if mode == "postgres":
        if obj["executed_sql"] != sql or obj["hint_applied"]:
            raise ValueError("Unexpected baseline SQL")
    else:
        if obj["optimizer_features"] != 12 or (not obj["hint_applied"] and obj["executed_sql"] != sql):
            raise ValueError("Unexpected policy or fallback SQL")
        record.update(source=obj["plan_source"], method=obj["plan_method"], reason=obj["guard_reason"],
                      suspended=obj["profile_suspended"], applied=obj["hint_applied"])
        breakdown = obj["latency_breakdown_ms"]
        record["selection_ms"] = round(sum(breakdown[k] for k in
            ("extract_ms", "filter_estimate_ms", "optimize_http_ms", "guard_ms")), 3)
        record["feedback_ms"] = round(breakdown["feedback_http_ms"], 3)
    record.update({k: round(obj[k], 3) for k in STAGES})
    record["wait_ms"] = round(obj["latency_breakdown_ms"]["pool_wait_ms"], 3)
    if record["status"] == "ok":
        result = obj["result_set"]
        if result["truncated"]:
            record["status"] = "preview"
        record["rows"] = len(result["rows"])
        # Retain only a digest of ordered metadata and values. Never persist query results.
        record["output"] = digest(json.dumps([result["columns"], result["rows"]], sort_keys=True))
    return record


def comparison(a, b):
    if a["status"] != "ok" or b["status"] != "ok":
        return "incomplete"
    return "matched" if a["output"] == b["output"] else "different"


def run(path, port, *, round_number=None):
    url = f"http://127.0.0.1:{port}/api/query/execute"
    if path.exists():
        raise FileExistsError(f"Use a new output path to preserve prior measurements: {path}")
    workload_list = list(workload(round_number))
    warmup = [request(url, WARMUP, mode) for mode in ("postgres", "optimized")]
    if comparison(*warmup) != "matched":
        raise RuntimeError(f"Warm-up failed: {[r['status'] for r in warmup]}")
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
              "profiles_sha256": hashlib.sha256(PROFILES.read_bytes()).hexdigest(), "pairs": []}
    if round_number is not None:
        report.update(round=round_number, checkpoint=json.loads(PROFILES.read_text(encoding="utf8"))["checkpoint"],
                      warmup_output=warmup[0]["output"])
    for i, (name, sql, first) in enumerate(workload_list, 1):
        pair = {"id": name, "first": first, "sql_sha256": digest(sql)}
        second = "postgres" if first == "optimized" else "optimized"
        for mode in (first, second):
            pair[mode] = request(url, sql, mode)
        pair["result"] = comparison(pair["postgres"], pair["optimized"])
        report["pairs"].append(pair)
        if i == len(workload_list):
            report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        partial = path.with_suffix(path.suffix + ".tmp")
        partial.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        partial.replace(path)
        print(i, name, pair["result"], pair["optimized"].get("source"),
              *(pair[k].get("client_ms") for k in ("postgres", "optimized")), flush=True)
    return all(pair["result"] == "matched" for pair in report["pairs"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New JSON file outside the source tree")
    parser.add_argument("--port", type=int, default=5173)
    parser.add_argument("--round", type=int, choices=range(1, 5), help="Experiment 2 round number")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.output, args.port, round_number=args.round) else 1)
