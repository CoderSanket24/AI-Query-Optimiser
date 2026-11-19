"""Measure configuration sensitivity for the T03/T13/T14 workload subset."""

from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import psycopg2

EVAL_DIR = Path(__file__).resolve().parent
ENGINE_DIR = EVAL_DIR.parent
sys.path.insert(0, str(ENGINE_DIR))

import run_eval
from workload import build_queries

RESULTS_DIR = EVAL_DIR / "results"
RAW_PATH = RESULTS_DIR / "raw.csv"
OUTPUT_CSV = RESULTS_DIR / "config_sensitivity.csv"
OUTPUT_REPORT = RESULTS_DIR / "config_sensitivity_report.md"
QUERY_IDS = tuple(
    f"T{template:02d}-{index}"
    for template in (3, 13, 14)
    for index in range(1, 5)
)
BIG_GAIN_IDS = {"T03-2", "T03-4", "T13-2", "T14-2"}
CONFIGS = (
    ("A_current_defaults", {}),
    ("B_cost_cache", {"random_page_cost": "1.1", "effective_cache_size": "5GB"}),
    ("C_cost_cache_workmem", {
        "random_page_cost": "1.1",
        "effective_cache_size": "5GB",
        "work_mem": "64MB",
    }),
)
MEASURED_REPEATS = 5


def other_active_sessions(conn) -> int:
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM pg_stat_activity "
            "WHERE pid <> pg_backend_pid() AND state = 'active'"
        )
        return int(cursor.fetchone()[0])


def fastest_hinted_orders_from_raw():
    direct_plan_samples = defaultdict(dict)
    order_plans = defaultdict(set)
    with RAW_PATH.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            if row["query_id"] not in QUERY_IDS or row["phase"] != "measured":
                continue
            qid = row["query_id"]
            if row["order"] and row["hint_used"].strip().lower() == "true" and not row["error"].strip():
                order_plans[(qid, row["order"])].add((row["plan_id"], row["plan_fingerprint"]))
            if (row["hint_reused"].strip().lower() == "false"
                    and row["timeout"].strip().lower() != "true"
                    and not row["error"].strip()
                    and row["exec_ms"]):
                direct_plan_samples[(qid, row["plan_id"])][row["repeat"]] = float(row["exec_ms"])

    selected = {}
    for qid in QUERY_IDS:
        candidates = []
        for (row_qid, order), plan_keys in order_plans.items():
            if row_qid != qid:
                continue
            if len(plan_keys) != 1:
                raise RuntimeError(f"{qid}/{order} maps to {len(plan_keys)} raw plan IDs/fingerprints")
            plan_id, fingerprint = next(iter(plan_keys))
            by_repeat = direct_plan_samples.get((qid, plan_id), {})
            if not by_repeat:
                continue
            median_ms = statistics.median(by_repeat.values())
            candidates.append((median_ms, order, fingerprint, len(by_repeat)))
        if not candidates:
            raise RuntimeError(f"No non-reused measured hinted order found in raw.csv for {qid}")
        median_ms, order, fingerprint, repeats = min(candidates, key=lambda item: (item[0], item[1]))
        selected[qid] = {
            "order": tuple(order.split()),
            "order_text": order,
            "fingerprint": fingerprint,
            "raw_median_ms": median_ms,
            "raw_repeats": repeats,
        }
    return selected


def apply_configuration(conn, settings):
    # Reset the common harness session settings, then apply this configuration
    # at session scope. Configurations run A -> B -> C on this connection.
    run_eval.set_session(conn, max_parallel=0)
    if settings:
        with conn.cursor() as cursor:
            for setting, value in settings.items():
                cursor.execute("SELECT set_config(%s, %s, false)", (setting, value))
        conn.commit()


def run_case(conn, query, config_name, arm, order, reference, unhinted_median=None):
    statement = run_eval.sql_for(conn, query, order)
    fingerprint, plan_hint_used, _, fingerprint_error = run_eval.explain_fingerprint(conn, statement)
    warmup = run_eval.execution(conn, statement)
    measured = [run_eval.execution(conn, statement) for _ in range(MEASURED_REPEATS)]
    successful = [row[0] for row in measured if not row[4] and not row[2]]
    median_ms = statistics.median(successful) if successful else None
    cv = (statistics.stdev(successful) / statistics.mean(successful)
          if len(successful) > 1 and statistics.mean(successful) != 0 else None)
    errors = [row[4] for row in [warmup, *measured] if row[4]]
    if fingerprint_error:
        errors.insert(0, fingerprint_error)
    hint_used = all(row[3] for row in measured) if order else plan_hint_used
    speedup = (unhinted_median / median_ms
               if order and unhinted_median is not None and median_ms not in (None, 0)
               else None)
    row = {
        "query_id": query["query_id"],
        "template_id": query["template_id"],
        "params": repr(query["params"]),
        "config": config_name,
        "arm": arm,
        "order": " ".join(order) if order else "",
        "plan_fingerprint": fingerprint,
        "prior_fastest_hint_order": reference["order_text"],
        "prior_fastest_hint_fingerprint": reference["fingerprint"],
        "fingerprint_matches_prior_fastest_hint": bool(fingerprint and fingerprint == reference["fingerprint"]),
        "hint_used": hint_used,
        "warmup_exec_ms": warmup[0],
        "run1_exec_ms": measured[0][0],
        "run2_exec_ms": measured[1][0],
        "run3_exec_ms": measured[2][0],
        "run4_exec_ms": measured[3][0],
        "run5_exec_ms": measured[4][0],
        "median_exec_ms": median_ms,
        "cv": cv,
        "successful_runs": len(successful),
        "timeout_count": sum(bool(row[2]) for row in measured),
        "unhinted_median_exec_ms": unhinted_median,
        "speedup_over_unhinted": speedup,
        "error": " | ".join(dict.fromkeys(errors)),
    }
    return row


def fmt(value, places=3):
    return "—" if value is None else f"{float(value):,.{places}f}"


def is_true(value):
    return value is True or str(value).strip().lower() == "true"


def write_outputs(rows, active_sessions, fastest_orders):
    fieldnames = [
        "query_id", "template_id", "params", "config", "arm", "order",
        "plan_fingerprint", "prior_fastest_hint_order", "prior_fastest_hint_fingerprint",
        "fingerprint_matches_prior_fastest_hint", "hint_used", "warmup_exec_ms",
        "run1_exec_ms", "run2_exec_ms", "run3_exec_ms", "run4_exec_ms", "run5_exec_ms",
        "median_exec_ms", "cv", "successful_runs", "timeout_count",
        "unhinted_median_exec_ms", "speedup_over_unhinted", "error",
    ]
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    indexed = {(row["query_id"], row["config"], row["arm"]): row for row in rows}
    lines = [
        "# Configuration sensitivity: T03, T13, T14",
        "",
        f"Other active PostgreSQL sessions before measurements: **{active_sessions}**.",
        "",
        "Settings shared with `run_eval.py`: JIT off, synchronized scans off, "
        "`max_parallel_workers_per_gather=0`, and its remaining session settings. "
        "Configuration A leaves the requested planner settings at server defaults; "
        "B applies `random_page_cost=1.1` and `effective_cache_size=5GB`; "
        "C adds `work_mem=64MB`.",
        "",
        "Each case has one discarded warm-up followed by five measured `EXPLAIN ANALYZE` runs. "
        "Medians and CV use `Execution Time` (`exec_ms`) from successful measured runs; CV is "
        "sample standard deviation divided by the mean. Fingerprints are SHA-256 of the "
        "normalized `EXPLAIN (COSTS OFF)` plan. Equality compares the full fingerprint with "
        "the previously fastest hinted order inferred from non-reused measured `raw.csv` rows.",
        "",
        "## Unhinted query results",
        "",
        "| Query | Params | Config | Plan fp | Same as prior fastest hint? | Warm-up ms | Runs 1–5 ms | Median ms | CV |",
        "|---|---|---|---|---:|---:|---|---:|---:|",
    ]
    for row in rows:
        if row["arm"] != "unhinted":
            continue
        runs = ", ".join(fmt(row[f"run{i}_exec_ms"]) for i in range(1, 6))
        lines.append(
            f"| {row['query_id']} | `{row['params']}` | {row['config']} | "
            f"`{row['plan_fingerprint'][:12] or 'ERROR'}` | "
            f"{'yes' if is_true(row['fingerprint_matches_prior_fastest_hint']) else 'no'} | "
            f"{fmt(row['warmup_exec_ms'])} | {runs} | {fmt(row['median_exec_ms'])} | {fmt(row['cv'], 4)} |"
        )

    lines.extend([
        "",
        "## Previously fastest hinted order under B and C",
        "",
        "Speedup is unhinted median divided by hinted median; values above 1 mean the hint was faster.",
        "",
        "| Query | Config | Prior fastest order | Plan fp | Hint used? | Median ms | CV | Unhinted ms | Speedup |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ])
    for qid in sorted(BIG_GAIN_IDS):
        for config in ("B_cost_cache", "C_cost_cache_workmem"):
            row = indexed[(qid, config, "fastest_hint")]
            lines.append(
                f"| {qid} | {config} | `{row['order']}` | `{row['plan_fingerprint'][:12] or 'ERROR'}` | "
                f"{'yes' if is_true(row['hint_used']) else 'no'} | {fmt(row['median_exec_ms'])} | "
                f"{fmt(row['cv'], 4)} | {fmt(row['unhinted_median_exec_ms'])} | {fmt(row['speedup_over_unhinted'], 3)}x |"
            )

    lines.extend(["", "## Prior fastest orders from raw.csv", "", "| Query | Order | Raw median ms | Fingerprint |", "|---|---|---:|---|"])
    for qid in sorted(fastest_orders):
        item = fastest_orders[qid]
        lines.append(f"| {qid} | `{item['order_text']}` | {item['raw_median_ms']:.3f} | `{item['fingerprint']}` |")
    OUTPUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    conn = None
    try:
        params = run_eval.dsn()
        params["connect_timeout"] = 5
        conn = psycopg2.connect(**params)
        active = other_active_sessions(conn)
        print(f"Other active PostgreSQL sessions: {active}", flush=True)
        if active:
            print("Refusing to measure while other sessions are active; no outputs were written.")
            return 2

        fastest_orders = fastest_hinted_orders_from_raw()
        queries = build_queries(conn, extra_unseen=True)
        by_id = {query["query_id"]: query for query in queries}
        missing = set(QUERY_IDS) - set(by_id)
        if missing:
            raise RuntimeError(f"Missing requested workload queries: {sorted(missing)}")

        output_rows = []
        for config_name, settings in CONFIGS:
            apply_configuration(conn, settings)
            print(f"Measuring configuration {config_name} ({len(QUERY_IDS)} unhinted queries)", flush=True)
            for qid in QUERY_IDS:
                query = by_id[qid]
                reference = fastest_orders[qid]
                unhinted = run_case(conn, query, config_name, "unhinted", (), reference)
                output_rows.append(unhinted)
                print(
                    f"  {qid}: fp={unhinted['plan_fingerprint'][:12]} "
                    f"matches_prior_hint={unhinted['fingerprint_matches_prior_fastest_hint']} "
                    f"median_ms={fmt(unhinted['median_exec_ms'])} cv={fmt(unhinted['cv'], 4)}",
                    flush=True,
                )
                if config_name in ("B_cost_cache", "C_cost_cache_workmem") and qid in BIG_GAIN_IDS:
                    hinted = run_case(
                        conn, query, config_name, "fastest_hint", reference["order"],
                        reference, unhinted["median_exec_ms"],
                    )
                    output_rows.append(hinted)
                    print(
                        f"    hint={' '.join(reference['order'])} hint_used={hinted['hint_used']} "
                        f"median_ms={fmt(hinted['median_exec_ms'])} "
                        f"speedup={fmt(hinted['speedup_over_unhinted'], 3)}x",
                        flush=True,
                    )

        write_outputs(output_rows, active, fastest_orders)
        print(f"Wrote {OUTPUT_CSV}")
        print(f"Wrote {OUTPUT_REPORT}")
        return 0
    except Exception as exc:
        print(f"Measurement failed: {type(exc).__name__}: {exc}")
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
