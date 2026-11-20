from __future__ import annotations

import csv
import os
import statistics
import sys
from pathlib import Path

import psycopg2
import torch

sys.dont_write_bytecode = True
ENGINE_DIR = Path(__file__).resolve().parents[1]
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(EVAL_DIR))

import run_eval as harness
from workload import build_queries

OUT_DIR = Path(__file__).resolve().parent
RAW_PATH = EVAL_DIR / "results" / "raw.csv"
DRY_PATH = EVAL_DIR / "results" / "dry_run.csv"
ORDER_FIELDS = ["query_id", "table_set", "order", "median_ms", "default_ms",
                "plan_equals_default", "cost_ratio"]


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def measured_medians(rows):
    # Match analyze_eval: only measured, directly executed rows; physical plans
    # are deduplicated per query/fingerprint/repeat before computing medians.
    runs = {}
    for row in rows:
        if row.get("phase") != "measured" or row.get("hint_reused", "").lower() == "true":
            continue
        if row.get("timeout", "").lower() == "true" or row.get("error") or not row.get("plan_fingerprint"):
            continue
        try:
            elapsed = float(row["exec_ms"])
        except (KeyError, TypeError, ValueError):
            continue
        key = (row["query_id"], row["plan_fingerprint"], row.get("repeat", ""))
        runs.setdefault(key, elapsed)
    by_plan = {}
    for (query_id, fingerprint, _), elapsed in runs.items():
        by_plan.setdefault((query_id, fingerprint), []).append(elapsed)
    return {key: statistics.median(values) for key, values in by_plan.items()}


def dry_maps(rows):
    default_cost, default_fp, orders = {}, {}, {}
    priority = {"oracle": 0, "agent_greedy": 1, "heur_large": 2, "heur_small": 3}
    candidates = {}
    for row in rows:
        query_id = row.get("query_id", "")
        arm = row.get("arm", "")
        if arm in {"query_validation", "default"}:
            if row.get("estimated_total_cost"):
                default_cost.setdefault(query_id, float(row["estimated_total_cost"]))
            if row.get("plan_fingerprint"):
                default_fp.setdefault(query_id, row["plan_fingerprint"])
        if not row.get("order") or row.get("hint_used", "").lower() != "true" or row.get("error"):
            continue
        key = (query_id, row["order"])
        old = candidates.get(key)
        if old is None or priority.get(arm, 99) < priority.get(old.get("arm", ""), 99):
            candidates[key] = row
    for (query_id, order), row in candidates.items():
        cost = float(row["estimated_total_cost"]) if row.get("estimated_total_cost") else None
        orders[(query_id, order)] = {
            "cost": cost,
            "fingerprint": row.get("plan_fingerprint", ""),
        }
    return default_cost, default_fp, orders


def build():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw_rows = read_csv(RAW_PATH)
    dry_rows = read_csv(DRY_PATH)
    medians = measured_medians(raw_rows)
    default_costs, default_fingerprints, dry_orders = dry_maps(dry_rows)

    dsn = harness.dsn()
    dsn["host"] = "127.0.0.1" if dsn.get("host") == "localhost" else dsn.get("host")
    os.environ["DB_HOST"] = dsn["host"]
    dsn["connect_timeout"] = 5
    try:
        conn = psycopg2.connect(**dsn)
    except Exception as exc:
        raise SystemExit(f"PostgreSQL unavailable; no dataset was built: {exc}") from exc

    queries = []
    state_bundle = {}
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND state = 'active'")
            active = int(cursor.fetchone()[0])
        print(f"Other active PostgreSQL sessions: {active}")
        if active:
            raise SystemExit(f"Refusing dataset build: found {active} other active PostgreSQL session(s).")

        harness.set_session(conn, max_parallel=0)
        harness._ACTIVE_CONN[0] = conn
        queries = build_queries(conn, extra_unseen=True)
        if len(queries) != 56:
            raise RuntimeError(f"Expected 56 workload queries; harness returned {len(queries)}")

        for query in queries:
            aliases = list(query["tables"])
            edges = sorted(
                [tuple(sorted(edge, key=aliases.index)) for edge in harness.EDGES if set(edge).issubset(aliases)],
                key=lambda edge: (aliases.index(edge[0]), aliases.index(edge[1])),
            )
            state = harness._state(query).detach().cpu()
            state_bundle[query["query_id"]] = {
                "state": state,
                "aliases": aliases,
                "edges": [list(edge) for edge in edges],
                "query_id": query["query_id"],
                "template_id": query["template_id"],
                "table_set": query["table_set"],
                "split": query["split"],
                "params": list(query["params"]),
            }
    finally:
        harness._ACTIVE_CONN[0] = None
        conn.close()

    all_order_rows = []
    missing = []
    valid_count = measured_count = estimate_count = 0
    for query in queries:
        query_id = query["query_id"]
        aliases = list(query["tables"])
        edges = [tuple(edge) for edge in state_bundle[query_id]["edges"]]
        valid_orders = harness.valid_orders(aliases, edges)
        valid_count += len(valid_orders)
        default_fp = default_fingerprints.get(query_id, "")
        default_ms = medians.get((query_id, default_fp)) if default_fp else None
        for order_tuple in valid_orders:
            order = " ".join(order_tuple)
            dry = dry_orders.get((query_id, order), {})
            fingerprint = dry.get("fingerprint", "")
            median_ms = medians.get((query_id, fingerprint)) if fingerprint else None
            is_default = bool(fingerprint and default_fp and fingerprint == default_fp)
            hinted_cost = dry.get("cost")
            default_cost = default_costs.get(query_id)
            cost_ratio = hinted_cost / default_cost if hinted_cost is not None and default_cost else None
            if median_ms is not None:
                measured_count += 1
            if hinted_cost is not None and default_cost is not None:
                estimate_count += 1
            if median_ms is None or not fingerprint:
                missing.append((query_id, order, "plan fingerprint or measured median missing"))
            if cost_ratio is None:
                missing.append((query_id, order, "hinted/unhinted estimated cost missing"))
            all_order_rows.append({
                "query_id": query_id,
                "table_set": query["table_set"],
                "order": order,
                "median_ms": "" if median_ms is None else f"{median_ms:.6f}",
                "default_ms": "" if default_ms is None else f"{default_ms:.6f}",
                "plan_equals_default": str(is_default).lower(),
                "cost_ratio": "" if cost_ratio is None else f"{cost_ratio:.9f}",
            })

    with (OUT_DIR / "orders.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=ORDER_FIELDS)
        writer.writeheader()
        writer.writerows(all_order_rows)
    torch.save({"queries": state_bundle}, OUT_DIR / "states.pt")

    print(f"Query/state coverage: {len(state_bundle)}/56")
    print(f"Valid connected orders: {valid_count}; rows written: {len(all_order_rows)}")
    print(f"Orders with measured median: {measured_count}/{valid_count}")
    print(f"Orders with hinted and default costs: {estimate_count}/{valid_count}")
    if missing:
        print(f"Missing orders or fields ({len(missing)}):")
        for query_id, order, reason in missing:
            print(f"  {query_id} [{order}]: {reason}")
    else:
        print("Missing orders: none")
    print(f"Saved {OUT_DIR / 'states.pt'} and {OUT_DIR / 'orders.csv'}")


if __name__ == "__main__":
    build()
