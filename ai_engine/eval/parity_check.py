"""Live parity check for the frozen greedy deployment and c=1.2 planner guard."""

from __future__ import annotations

import base64
import argparse
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

import psycopg2
import torch

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE))

import run_eval as harness
from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
from workload import build_queries

STATE_BUNDLE = ENGINE / "retrain" / "states.pt"
DRY_RUN = HERE / "results" / "dry_run.csv"
OUTPUT = HERE / "results" / "parity_report.md"
STATS_URL = "http://127.0.0.1:8000/feedback/stats"
EXECUTE_URL = "http://127.0.0.1:8080/api/query/execute"


def normalize_order(value):
    """Normalize an API/list or harness/tuple order to lowercase alias tuple."""
    if value is None:
        return None
    if isinstance(value, str):
        aliases = value.split()
    elif isinstance(value, (list, tuple)):
        aliases = value
    else:
        return None
    return tuple(str(alias).strip().lower() for alias in aliases)


def display_order(value):
    if value is None:
        return "<missing>"
    if isinstance(value, (list, tuple)):
        return " ".join(str(alias) for alias in value)
    return str(value)


def request_json(url: str, payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def load_dry_costs():
    with DRY_RUN.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    defaults = {}
    hinted = {}
    for row in rows:
        query_id = row.get("query_id", "")
        arm = row.get("arm", "")
        if arm == "query_validation":
            try:
                defaults[query_id] = float(row["estimated_total_cost"])
            except (KeyError, ValueError):
                pass
        if row.get("order") and row.get("estimated_total_cost"):
            try:
                order = tuple(row["order"].split())
                hinted[(query_id, order)] = float(row["estimated_total_cost"])
            except ValueError:
                pass
    return defaults, hinted


def resolve_engine_path(path: Path) -> Path:
    return (path if path.is_absolute() else ENGINE / path).resolve()


def tagged_report(path: Path, tag: str | None) -> Path:
    if tag is None:
        return path
    return path.with_name(f"{path.stem}_{tag}{path.suffix}")


def load_policy(checkpoint: Path):
    payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
    width = int(payload["model_state_dict"]["feature_layer.weight"].shape[1])
    model = ExplainableJoinOptimizer(width, 32)
    model.load_state_dict(payload["model_state_dict"])
    model.eval()
    return PPOTrainer(model)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="process only the first N workload queries")
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/ppo_checkpoint_retrained_B.pt"),
                        help="checkpoint used to compute offline greedy orders (relative to ai_engine or absolute)")
    parser.add_argument("--tag", help="write parity_report_<tag>.md instead of parity_report.md")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.tag is not None and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.tag) is None:
        parser.error("--tag must contain only letters, digits, dot, underscore, or hyphen, and start with a letter or digit")
    checkpoint = resolve_engine_path(args.checkpoint)
    output_path = tagged_report(OUTPUT, args.tag)

    stats = request_json(STATS_URL)
    if stats.get("training_enabled") is not False or stats.get("policy_mode") != "greedy":
        raise SystemExit("Refusing parity run: /feedback/stats must report training_enabled=false and policy_mode=greedy")

    bundle_payload = torch.load(STATE_BUNDLE, map_location="cpu", weights_only=True)
    states = bundle_payload["queries"]
    if len(states) != 56:
        raise SystemExit(f"Expected 56 saved states, found {len(states)}")
    trainer = load_policy(checkpoint)
    default_cost, hinted_cost = load_dry_costs()

    conn = psycopg2.connect(**harness.dsn())
    try:
        harness.set_session(conn, max_parallel=0)
        queries = build_queries(conn, extra_unseen=True)
        if len(queries) != 56:
            raise RuntimeError(f"Expected 56 workload queries, found {len(queries)}")
        if args.limit is not None:
            queries = queries[:args.limit]
        results = []
        first_order_mismatch_printed = False
        for query_index, query in enumerate(queries, 1):
            info = states[query["query_id"]]
            aliases = list(info["aliases"])
            offline_order = harness.order_for_agent(
                trainer, info["state"], aliases,
                [tuple(edge) for edge in info["edges"]], True)
            sql = harness.sql_for(conn, query)
            response = request_json(EXECUTE_URL, {"query": sql})
            raw_live_order = response.get("chosen_order")
            normalized_live_order = normalize_order(raw_live_order)
            normalized_offline_order = normalize_order(offline_order)
            order_match = (normalized_live_order is not None
                           and normalized_live_order == normalized_offline_order)
            live_veto_raw = response.get("hint_vetoed")
            live_veto = bool(live_veto_raw)

            if query_index <= 5:
                api_type = type(raw_live_order).__name__ if "chosen_order" in response else "missing"
                print(f"{query['query_id']} order diagnostic | "
                      f"API raw: type={api_type}, value={raw_live_order!r} | "
                      f"offline raw: type={type(offline_order).__name__}, value={offline_order!r} | "
                      f"normalized: API={normalized_live_order!r} (lowercase alias tuple), "
                      f"offline={normalized_offline_order!r} (lowercase alias tuple)")

            original = default_cost.get(query["query_id"])
            hinted = hinted_cost.get((query["query_id"], tuple(offline_order)))
            ratio = hinted / original if original and hinted is not None else None
            expected_veto = ratio > 1.2 if ratio is not None else None
            results.append({
                "query_id": query["query_id"],
                "table_set": query["table_set"],
                "parameters": list(query["params"]),
                "offline_order": offline_order,
                "chosen_order": raw_live_order,
                "chosen_order_present": "chosen_order" in response,
                "normalized_chosen_order": normalized_live_order,
                "normalized_offline_order": normalized_offline_order,
                "order_match": order_match,
                "hint_applied": bool(response.get("hint_applied", False)),
                "hint_vetoed": live_veto_raw,
                "cost_ratio": response.get("cost_ratio"),
                "filter_estimate_ms": response.get("filter_estimate_ms"),
                "offline_cost_ratio": ratio,
                "offline_veto": expected_veto,
                "veto_match": (live_veto == expected_veto) if expected_veto is not None else None,
                "executed_sql": response.get("executed_sql", sql),
                "offline_checkpoint": str(checkpoint),
            })
            print(f"{query['query_id']}: order={'OK' if order_match else 'MISMATCH'}; "
                  f"chosen_order_present={'chosen_order' in response}; "
                  f"hint_vetoed={live_veto_raw}; cost_ratio={response.get('cost_ratio')}; "
                  f"filter_estimate_ms={response.get('filter_estimate_ms')}; "
                  f"offline_veto={expected_veto}")
            if normalized_live_order is None:
                print(f"{query['query_id']}: chosen_order is missing or unusable; normalized value is None, so it is reported as a mismatch and processing continues.")
            if not order_match and not first_order_mismatch_printed:
                first_order_mismatch_printed = True
                print(f"FIRST ORDER MISMATCH: {query['query_id']}")
                print("API response excerpt:")
                print(json.dumps(response, indent=2, ensure_ascii=False, default=str))
                print(f"Offline order: type={type(offline_order).__name__}, value={offline_order!r}")
                if raw_live_order is None:
                    print("API response has no usable chosen_order; normalization returned None and the order comparison is a mismatch.")
    finally:
        conn.close()

    order_mismatches = [r for r in results if not r["order_match"]]
    veto_mismatches = [r for r in results if r["veto_match"] is False]
    unknown_veto = [r for r in results if r["veto_match"] is None]
    lines = [
        "# Live deployment parity report", "",
        f"Offline greedy-order checkpoint: `{checkpoint}`.",
        "Runtime gate: training disabled and greedy policy mode verified before requests.",
        f"Queries: {len(results)}; order mismatches: {len(order_mismatches)}; ",
        f"guard mismatches: {len(veto_mismatches)}; guard comparisons unavailable: {len(unknown_veto)}.", "",
        "| Query | Offline greedy | Live chosen | Order match | Hint applied | Vetoed | Live cost ratio | Offline cost ratio | Filter estimate ms | Guard match |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in results:
        lines.append("| {query_id} | {offline} | {chosen} | {order_match} | {hint_applied} | {hint_vetoed} | {live_ratio} | {offline_ratio} | {filter_ms} | {veto_match} |".format(
            **row, offline=display_order(row["offline_order"]), chosen=display_order(row["chosen_order"]),
            live_ratio=row["cost_ratio"], offline_ratio=row["offline_cost_ratio"],
            filter_ms=row["filter_estimate_ms"]))
    lines += ["", "## Mismatches", ""]
    for row in order_mismatches:
        lines.append(f"- {row['query_id']}: offline order {row['normalized_offline_order']}, live order {row['normalized_chosen_order']}")
    for row in veto_mismatches:
        lines.append(f"- {row['query_id']}: offline veto {row['offline_veto']}, live veto {row['hint_vetoed']}")
    if not order_mismatches and not veto_mismatches:
        lines.append("None among comparisons with available offline costs.")
    lines += ["", "<!-- live-ab-payload-base64", base64.b64encode(json.dumps(results).encode("utf-8")).decode("ascii"), "-->", ""]
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
