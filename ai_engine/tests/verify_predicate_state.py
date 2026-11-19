# README: From ai_engine with the venv active, run: python tests\verify_predicate_state.py
"""Read-only predicate-state verification; never POSTs to JoinSense services."""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path


ENGINE_DIR = Path(__file__).resolve().parents[1]
EVAL_DIR = ENGINE_DIR / "eval"
CHECKPOINT_V1 = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_v1.pt"
CHECKPOINT_V2 = ENGINE_DIR / "checkpoints" / "ppo_checkpoint.pt"
PORTS = (("Postgres", 5432), ("FastAPI", 8000), ("Spring Boot", 8080))
FEATURE_COLUMNS = ("log_filtered_rows", "filtered_fraction", "has_filter")
FEATURE_QUERIES = ("T03-1", "T03-2", "T13-1", "T13-2")
ACCURACY_QUERIES = ("T03-1", "T03-2", "T13-1", "T13-2", "T13-3", "T14-4")


def real_name_for(harness, alias: str) -> str:
    return next(real_name for real_name, known_alias in harness.ALIASES.items()
                if known_alias == alias)


def section(number: int, title: str) -> None:
    print(f"\n{'=' * 12} CHECK {number}: {title} {'=' * 12}")


def preflight_ports() -> bool:
    print("\n============ PREFLIGHT: localhost ports ============")
    results = []
    for service, port in PORTS:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                results.append((service, port, True, "accepting TCP"))
        except OSError as exc:
            results.append((service, port, False, str(exc)))
    for service, port, ready, detail in results:
        print(f"{service} 127.0.0.1:{port}: {'UP' if ready else 'DOWN'} ({detail})")
    down = [(service, port) for service, port, ready, _ in results if not ready]
    if down:
        names = ", ".join(f"{service} ({port})" for service, port in down)
        print(f"STOP: required service port(s) unavailable: {names}. No checks were run.")
        return False
    print("All three required ports are reachable.")
    return True


def get_read_only(url: str):
    request = urllib.request.Request(url, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=5) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def load_harness():
    sys.path.insert(0, str(EVAL_DIR))
    sys.path.insert(0, str(ENGINE_DIR))
    import run_eval as harness
    from workload import build_queries
    import torch
    from vectorizer import schema_vectorizer

    # Keep the harness and vectorizer's separate PostgreSQL connections on
    # IPv4 loopback and in read-only mode, using the harness DB_* variables.
    schema_vectorizer._DB_CONFIG["host"] = "127.0.0.1"
    schema_vectorizer._DB_CONFIG["options"] = "-c default_transaction_read_only=on"
    return harness, build_queries, torch, schema_vectorizer


def database_config():
    return {
        "host": "127.0.0.1",
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ.get("DB_NAME", "ai_optimizer"),
        "user": os.environ.get("DB_USERNAME", "postgres"),
        "password": os.environ.get("DB_PASSWORD", "password"),
        "connect_timeout": 5,
        "options": "-c default_transaction_read_only=on",
    }


def query_map(queries):
    return {query["query_id"]: query for query in queries}


def print_feature_rows(harness, queries_by_id, errors):
    print(f"Columns: {', '.join(FEATURE_COLUMNS)} (state columns 11–13)")
    for query_id in FEATURE_QUERIES:
        query = queries_by_id[query_id]
        state = harness._state(query)
        params = query["params"]
        print(f"{query_id} params={params!r}")
        for index, alias in enumerate(query["tables"]):
            real_name = real_name_for(harness, alias)
            values = [float(value) for value in state[index, 11:14].tolist()]
            print(f"  table={real_name} alias={alias}: " + ", ".join(
                f"{name}={value:.8g}" for name, value in zip(FEATURE_COLUMNS, values)))
            if alias in query.get("filter_aliases", ()) and values[2] != 1.0:
                errors.append(f"{query_id}/{alias}: expected filter feature, got has_filter={values[2]}")


def qualify_predicate(where_sql: str, query: dict, alias: str, real_name: str) -> str:
    qualified = where_sql
    columns = []
    for table_column in query.get("filters", ()):
        table, column = table_column.split(".", 1)
        if table == real_name:
            columns.append(column)
    for column in sorted(set(columns), key=len, reverse=True):
        qualified = re.sub(
            rf"(?<![A-Za-z0-9_.]){re.escape(column)}(?![A-Za-z0-9_])",
            f"{alias}.{column}",
            qualified,
        )
    return qualified


def plan_rows(conn, sql: str, params=()) -> float:
    with conn.cursor() as cursor:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, params)
        plan = cursor.fetchone()[0][0]["Plan"]
        return float(plan["Plan Rows"])


def count_rows(conn, sql: str, params=()) -> int:
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
        return int(cursor.fetchone()[0])


def more_than_five_x(estimate: float, actual: int) -> bool:
    if actual == 0:
        return estimate != 0
    return estimate > actual * 5 or estimate * 5 < actual


def print_estimator_accuracy(harness, conn, queries_by_id, errors):
    print("Java-shaped debug EXPLAIN is read-only SQL matching FilterEstimator's generated SELECT.")
    flagged = []
    for query_id in ACCURACY_QUERIES:
        query = queries_by_id[query_id]
        for alias in query.get("filter_aliases", ()):
            real_name = real_name_for(harness, alias)
            where = query["filter_sql"][alias]
            params = query["filter_params"][alias]
            qualified_where = qualify_predicate(where, query, alias, real_name)
            try:
                java_sql = f"SELECT * FROM {real_name} {alias}{qualified_where}"
                java_estimate = plan_rows(conn, java_sql, params)
                harness_estimate = harness.explain_single_table_rows(conn, real_name, where, params)
                actual = count_rows(conn, f"SELECT COUNT(*) FROM {real_name}{where}", params)
                java_differs = java_estimate != harness_estimate
                java_off = more_than_five_x(java_estimate, actual)
                harness_off = more_than_five_x(harness_estimate, actual)
                flags = []
                if java_differs:
                    flags.append("JAVA/HARNESS DIFFER")
                if java_off:
                    flags.append("JAVA >5x from COUNT")
                if harness_off:
                    flags.append("HARNESS >5x from COUNT")
                status = "; ".join(flags) if flags else "OK"
                print(
                    f"{query_id} params={query['params']!r} table={real_name} alias={alias}: "
                    f"java_debug={java_estimate:g}, harness={harness_estimate:g}, "
                    f"count={actual}, java/harness_delta={java_estimate - harness_estimate:g} [{status}]"
                )
                if flags:
                    flagged.append(f"{query_id}/{alias}: {status}")
                    errors.append(f"{query_id}/{alias}: {status}")
            except Exception as exc:
                message = f"{query_id}/{alias}: {type(exc).__name__}: {exc}"
                errors.append(message)
                flagged.append(message)
                print(f"{query_id} params={query['params']!r} table={real_name} alias={alias}: ERROR {message}")
    print("Flagged cases: " + ("; ".join(flagged) if flagged else "none"))


def print_service_health():
    print("Read-only GET health checks (no POST requests):")
    for service, url in (("FastAPI", "http://127.0.0.1:8000/"),
                         ("Spring route", "http://127.0.0.1:8080/api/query/execute")):
        try:
            status, _ = get_read_only(url)
            print(f"  {service} GET {url}: HTTP {status}")
        except Exception as exc:
            print(f"  {service} GET {url}: ERROR {type(exc).__name__}: {exc}")


def compare_greedy_orders(harness, build_queries, torch, conn, errors):
    queries = build_queries(conn, extra_unseen=True)
    agents, _ = harness.make_agents({
        "v1": str(CHECKPOINT_V1),
        "v2": str(CHECKPOINT_V2),
    })
    v1_trainer = agents["v1"][1]
    v2_trainer = agents["v2"][1]
    v1_trainer.model.eval()
    v2_trainer.model.eval()
    mismatches = []
    t03_2 = None
    v1_width = int(v1_trainer.model.feature_layer.in_features)
    v2_width = int(v2_trainer.model.feature_layer.in_features)
    v2_checkpoint = torch.load(CHECKPOINT_V2, map_location="cpu", weights_only=True)
    added_weights = v2_checkpoint["model_state_dict"]["feature_layer.weight"][:, 11:14]
    print(f"Checkpoint input widths: v1={v1_width}, v2={v2_width}; added v2 weights all zero={not bool(torch.count_nonzero(added_weights))}")
    if v1_width != 11 or v2_width != 14 or torch.count_nonzero(added_weights).item() != 0:
        errors.append("Checkpoint widths or zero-padded input columns do not match the expected migration")
    with torch.no_grad():
        for query in queries:
            state = harness._state(query)
            aliases = list(query["tables"])
            edges = [tuple(edge) for edge in harness.EDGES if set(edge).issubset(aliases)]
            v1_order = harness.order_for_agent(v1_trainer, state[:, :11], aliases, edges, True)
            v2_order = harness.order_for_agent(v2_trainer, state[:, :14], aliases, edges, True)
            if v1_order != v2_order:
                mismatches.append((query["query_id"], v1_order, v2_order))
            if query["query_id"] == "T03-2":
                t03_2 = (v1_order, v2_order)
    if len(queries) != 56:
        errors.append(f"Expected 56 workload queries, got {len(queries)}")
    print(f"Queries compared: {len(queries)}")
    print(f"Greedy orders equal: {len(queries) - len(mismatches)}/{len(queries)}")
    if mismatches:
        for query_id, v1_order, v2_order in mismatches:
            print(f"  MISMATCH {query_id}: v1={' '.join(v1_order)} v2={' '.join(v2_order)}")
            errors.append(f"{query_id}: v1/v2 greedy orders differ")
    else:
        print("Mismatches: none")
    if t03_2 is None:
        errors.append("T03-2 was not present in the workload")
        print("T03-2: unavailable")
    else:
        v1_order, v2_order = t03_2
        expected = ("mc", "t")
        print(f"T03-2 v1={' '.join(v1_order)}; v2={' '.join(v2_order)}; expected v1={' '.join(expected)}")
        if v1_order != expected:
            errors.append(f"T03-2 v1 order was {v1_order}, expected {expected}")
        if v1_order != v2_order:
            errors.append(f"T03-2 v1/v2 orders differ: {v1_order} vs {v2_order}")


def main() -> int:
    if not preflight_ports():
        return 2

    failures = []
    try:
        import psycopg2

        harness, build_queries, torch, vectorizer = load_harness()
        db = psycopg2.connect(**database_config())
        db.set_session(readonly=True, autocommit=False)
    except Exception as exc:
        print(f"STOP: could not initialize read-only verification: {type(exc).__name__}: {exc}")
        return 2

    try:
        harness._ACTIVE_CONN[0] = db
        try:
            queries = build_queries(db, extra_unseen=True)
        except Exception as exc:
            print(f"STOP: could not build the read-only workload: {type(exc).__name__}: {exc}")
            return 2
        by_id = query_map(queries)

        section(1, "Harness predicate features")
        try:
            print_feature_rows(harness, by_id, failures)
        except Exception as exc:
            failures.append(f"check 1: {type(exc).__name__}: {exc}")
            print(f"ERROR: {type(exc).__name__}: {exc}")

        section(2, "Estimator accuracy vs true COUNT(*)")
        try:
            print_estimator_accuracy(harness, db, by_id, failures)
        except Exception as exc:
            failures.append(f"check 2: {type(exc).__name__}: {exc}")
            print(f"ERROR: {type(exc).__name__}: {exc}")

        section(3, "Live API request (read-only mode)")
        print_service_health()
        print("POST /api/query/execute was not sent. It calls /feedback, which mutates runtime state and can enqueue PPO training.")
        print("Therefore no response timings/orders or request-correlated Java/FastAPI log lines are available in this read-only run.")

        section(4, "v1/v2 greedy-order preservation")
        try:
            compare_greedy_orders(harness, build_queries, torch, db, failures)
        except Exception as exc:
            failures.append(f"check 4: {type(exc).__name__}: {exc}")
            print(f"ERROR: {type(exc).__name__}: {exc}")

        section(5, "20-request latency benchmark (read-only mode)")
        print("SKIPPED: bench_latency.py 20 sends 20 POSTs, writes latency_breakdown.csv, and /feedback can train PPO/save the checkpoint.")

        section(6, "Stack traces, parser failures, and skipped aliases")
        print("No service POSTs were issued, so this run generated no controller splitter logs or FastAPI request logs to inspect.")
        print("Harness/debug-query errors observed during read-only checks:")
        if failures:
            for failure in failures:
                print(f"  {failure}")
        else:
            print("  none")
        print("Java splitter skipped-alias status: not exercised in read-only mode (no /api/query/execute POST).")
    finally:
        harness._ACTIVE_CONN[0] = None
        db.rollback()
        db.close()

    print("\nRead-only verification finished.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
