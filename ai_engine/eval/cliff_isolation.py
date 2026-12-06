"""Isolate the T03 selectivity cliff and compare current policy sensitivity."""

from __future__ import annotations

import csv
import hashlib
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import psycopg2

EVAL_DIR = Path(__file__).resolve().parent
ENGINE_DIR = EVAL_DIR.parent
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

import analyze_eval
import run_eval
from config_sensitivity import fastest_hinted_orders_from_raw
from workload import build_queries

RESULTS_DIR = EVAL_DIR / "results"
RAW_PATH = RESULTS_DIR / "raw.csv"
DRY_RUN_PATH = RESULTS_DIR / "dry_run.csv"
CHECKPOINT_DIR = ENGINE_DIR / "checkpoints"
REPORT_PATH = RESULTS_DIR / "cliff_isolation_report.md"

YEARS = (1980, 1985, 1990, 1995, 2000, 2005, 2010)
COMPANY_TYPES = (1, 2)
A_PLANS = (
    ("unhinted", None),
    ("mc t", ("mc", "t")),
    ("t mc", ("t", "mc")),
)
B_QUERY_IDS = ("T03-2", "T03-4", "T13-2", "T14-2",
               "T03-1", "T03-3", "T13-1", "T14-1")
LARGE_FRACTION_QUERY_IDS = {"T03-2", "T03-4", "T13-2", "T14-2"}
SEED = 20261119
BOOTSTRAP_DRAWS = 10_000


def other_active_sessions(conn) -> int:
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM pg_stat_activity "
            "WHERE pid <> pg_backend_pid() AND state = 'active'"
        )
        return int(cursor.fetchone()[0])


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def protected_hashes() -> dict[Path, str]:
    protected = [RAW_PATH, DRY_RUN_PATH]
    protected.extend(sorted(CHECKPOINT_DIR.glob("*.pt")))
    return {path: sha256(path) for path in protected if path.exists()}


def successful_exec_ms(result) -> float | None:
    if result[2] or result[4]:
        return None
    try:
        value = float(result[0])
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def sample_cv(values: list[float]) -> float | None:
    if len(values) < 2 or not statistics.mean(values):
        return None
    return statistics.stdev(values) / statistics.mean(values)


def display(value, digits=3) -> str:
    if value is None:
        return "—"
    return f"{float(value):,.{digits}f}"


def make_t03_case(template: dict, year: int, company_type_id: int) -> dict:
    query = dict(template)
    query["query_id"] = f"T03-y{year}-c{company_type_id}"
    query["params"] = (year, company_type_id)
    return query


def run_cliff_cases(conn, t03_template: dict, rng: random.Random) -> list[dict]:
    cases = []
    for year in YEARS:
        for company_type_id in COMPANY_TYPES:
            query = make_t03_case(t03_template, year, company_type_id)
            for plan_name, order in A_PLANS:
                cases.append({"year": year, "company_type_id": company_type_id,
                              "plan_name": plan_name, "order": order, "query": query})
    rng.shuffle(cases)

    results = []
    for index, case in enumerate(cases, 1):
        statement = run_eval.sql_for(conn, case["query"], case["order"])
        fingerprint, fingerprint_hint_used, _, fingerprint_error = run_eval.explain_fingerprint(
            conn, statement
        )
        warmup = run_eval.execution(conn, statement)
        measured = [run_eval.execution(conn, statement) for _ in range(5)]
        values = [value for result in measured
                  if (value := successful_exec_ms(result)) is not None]
        errors = [result[4] for result in [warmup, *measured] if result[4]]
        if fingerprint_error:
            errors.insert(0, fingerprint_error)
        case_result = {
            "year": case["year"],
            "company_type_id": case["company_type_id"],
            "plan_name": case["plan_name"],
            "order": " ".join(case["order"] or ()),
            "fingerprint": fingerprint,
            "hint_used": (all(result[3] for result in measured)
                          if case["order"] else None),
            "warmup_ms": successful_exec_ms(warmup),
            "run_ms": [successful_exec_ms(result) for result in measured],
            "median_ms": statistics.median(values) if values else None,
            "cv": sample_cv(values),
            "successful_runs": len(values),
            "timeout_count": sum(bool(result[2]) for result in measured),
            "error": " | ".join(dict.fromkeys(errors)),
        }
        results.append(case_result)
        print(
            f"[A {index:02d}/{len(cases)}] year={case_result['year']} "
            f"type={case_result['company_type_id']} plan={case_result['plan_name']} "
            f"median_ms={display(case_result['median_ms'])} "
            f"cv={display(case_result['cv'], 4)}",
            flush=True,
        )
    return results


def get_filter_row_counts(conn) -> tuple[dict[int, int], dict[int, int]]:
    title_counts = {}
    company_counts = {}
    with conn.cursor() as cursor:
        for year in YEARS:
            cursor.execute("SELECT COUNT(*) FROM title WHERE production_year = %s", (year,))
            title_counts[year] = int(cursor.fetchone()[0])
        for company_type_id in COMPANY_TYPES:
            cursor.execute(
                "SELECT COUNT(*) FROM movie_companies WHERE company_type_id = %s",
                (company_type_id,),
            )
            company_counts[company_type_id] = int(cursor.fetchone()[0])
    return title_counts, company_counts


def run_paired_measurements(conn, queries: dict, rng: random.Random) -> list[dict]:
    fastest_orders = fastest_hinted_orders_from_raw()
    query_ids = list(B_QUERY_IDS)
    rng.shuffle(query_ids)
    pairs = []
    for query_index, query_id in enumerate(query_ids):
        query = queries[query_id]
        hinted_order = fastest_orders[query_id]["order"]
        unhinted_sql = run_eval.sql_for(conn, query)
        hinted_sql = run_eval.sql_for(conn, query, hinted_order)
        default_fp, _, _, default_fp_error = run_eval.explain_fingerprint(conn, unhinted_sql)
        hinted_fp, _, _, hinted_fp_error = run_eval.explain_fingerprint(conn, hinted_sql)

        warmup_order = ["unhinted", "hinted"]
        rng.shuffle(warmup_order)
        warmups = {}
        for arm in warmup_order:
            statement = unhinted_sql if arm == "unhinted" else hinted_sql
            warmups[arm] = run_eval.execution(conn, statement)

        start_unhinted_first = bool(rng.getrandbits(1))
        unhinted_runs = []
        hinted_runs = []
        block_ratios = []
        measured_results = []
        for block in range(7):
            unhinted_first = start_unhinted_first if block % 2 == 0 else not start_unhinted_first
            order = ("unhinted", "hinted") if unhinted_first else ("hinted", "unhinted")
            block_results = {}
            for arm in order:
                statement = unhinted_sql if arm == "unhinted" else hinted_sql
                block_results[arm] = run_eval.execution(conn, statement)
                measured_results.append(block_results[arm])
            default_ms = successful_exec_ms(block_results["unhinted"])
            hinted_ms = successful_exec_ms(block_results["hinted"])
            unhinted_runs.append(default_ms)
            hinted_runs.append(hinted_ms)
            if default_ms is not None and hinted_ms not in (None, 0):
                block_ratios.append(
                    1.0 if default_fp and default_fp == hinted_fp else default_ms / hinted_ms
                )

        pair_seed = SEED + query_index + 100
        speedup_median = statistics.median(block_ratios) if block_ratios else None
        speedup_ci = bootstrap_median_ci(block_ratios, pair_seed)
        pair = {
            "query_id": query_id,
            "order": " ".join(hinted_order),
            "raw_median_ms": fastest_orders[query_id]["raw_median_ms"],
            "default_fp": default_fp,
            "hinted_fp": hinted_fp,
            "same_fingerprint": bool(default_fp and default_fp == hinted_fp),
            "default_median_ms": statistics.median(x for x in unhinted_runs if x is not None)
            if any(x is not None for x in unhinted_runs) else None,
            "hinted_median_ms": statistics.median(x for x in hinted_runs if x is not None)
            if any(x is not None for x in hinted_runs) else None,
            "speedup_median": speedup_median,
            "speedup_ci": speedup_ci,
            "valid_pairs": len(block_ratios),
            "warmup_errors": [warmups[arm][4] for arm in warmup_order if warmups[arm][4]],
            "measurement_errors": [result[4] for result in measured_results if result[4]],
            "timeouts": sum(bool(result[2]) for result in measured_results),
            "fingerprint_errors": [error for error in (default_fp_error, hinted_fp_error) if error],
        }
        pairs.append(pair)
        print(
            f"[B {query_index + 1}/{len(query_ids)}] {query_id} hint={pair['order']} "
            f"paired_median_speedup={display(speedup_median, 4)} "
            f"CI={display(speedup_ci[0], 4)}..{display(speedup_ci[1], 4)} "
            f"pairs={len(block_ratios)}/7",
            flush=True,
        )
    return pairs


def bootstrap_median_ci(values: list[float], seed: int,
                        draws: int = BOOTSTRAP_DRAWS) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    rng = random.Random(seed)
    estimates = [statistics.median(rng.choices(values, k=len(values))) for _ in range(draws)]
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def node_name(node: dict) -> str:
    parts = [str(node.get("Node Type", "unknown node"))]
    if node.get("Relation Name"):
        parts.append(str(node["Relation Name"]))
    if node.get("Alias"):
        parts.append(str(node["Alias"]))
    if node.get("Index Name"):
        parts.append(f"using {node['Index Name']}")
    return " ".join(parts)


def walk_plan(node: dict):
    yield node
    for child in node.get("Plans", []) or []:
        yield from walk_plan(child)


def aggregate_input_rows(plan: dict) -> tuple[int | None, bool, list[str]]:
    root = plan["Plan"]
    top_aggregate = root if "Aggregate" in str(root.get("Node Type", "")) else None
    if top_aggregate is None:
        top_aggregate = next((node for node in walk_plan(root)
                              if "Aggregate" in str(node.get("Node Type", ""))), None)
    child = (top_aggregate.get("Plans") or [None])[0] if top_aggregate else None
    input_rows = None
    if child is not None and child.get("Actual Rows") is not None:
        loops = child.get("Actual Loops", 1) or 0
        input_rows = int(round(float(child["Actual Rows"]) * float(loops)))
    never_nodes = [node_name(node) for node in walk_plan(root)
                   if node.get("Actual Loops") is not None
                   and float(node.get("Actual Loops")) == 0.0]
    return input_rows, bool(never_nodes), never_nodes


def run_empty_result_census(conn, queries: list[dict]) -> list[dict]:
    results = []
    for index, query in enumerate(queries, 1):
        statement = run_eval.sql_for(conn, query)
        result = {"query_id": query["query_id"], "template_id": query["template_id"],
                  "params": tuple(query["params"]), "actual_rows": None,
                  "never_executed": False, "never_nodes": [], "execution_ms": None,
                  "error": ""}
        try:
            conn.notices.clear()
            with conn.cursor() as cursor:
                cursor.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + statement)
                explain_json = cursor.fetchone()[0]
            if isinstance(explain_json, str):
                import json
                explain_json = json.loads(explain_json)
            top = explain_json[0]
            result["actual_rows"], result["never_executed"], result["never_nodes"] = aggregate_input_rows(top)
            result["execution_ms"] = top.get("Execution Time")
        except psycopg2.Error as error:
            conn.rollback()
            result["error"] = str(error)
        results.append(result)
        print(
            f"[C {index:02d}/{len(queries)}] {query['query_id']} "
            f"rows_into_aggregate={result['actual_rows']} "
            f"never_executed={result['never_executed']}",
            flush=True,
        )
    return results


def read_raw_sensitivity() -> tuple[dict, dict, dict]:
    measured = []
    with RAW_PATH.open(newline="", encoding="utf-8-sig") as source:
        measured = [row for row in csv.DictReader(source)
                    if row.get("phase") == "measured" and row.get("plan_fingerprint")]
    by_query_arm = defaultdict(dict)
    default_runs = defaultdict(dict)
    query_meta = {}
    for row in measured:
        query_id = row["query_id"]
        query_meta[query_id] = {"template_id": row["template_id"], "split": row["split"],
                                "n_tables": int(row["n_tables"]), "table_set": row.get("table_set", "")}
        if row.get("arm") == "default":
            key = (row.get("plan_fingerprint"), row.get("repeat"))
            default_runs[query_id].setdefault(key, row)
        if row.get("hint_used", "").lower() != "true":
            continue
        key = (query_id, row["arm"], row["plan_fingerprint"], row["repeat"])
        by_query_arm[(query_id, row["arm"])].setdefault(key, float(row["exec_ms"]))

    medians = {key: statistics.median(values.values()) for key, values in by_query_arm.items()}
    default_cv = {}
    for query_id, rows_by_repeat in default_runs.items():
        values = [float(row["exec_ms"]) for row in rows_by_repeat.values() if row.get("exec_ms")]
        default_cv[query_id] = sample_cv(values)

    default_fps = defaultdict(set)
    greedy_fps = defaultdict(set)
    with DRY_RUN_PATH.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            fingerprint = row.get("plan_fingerprint", "")
            if not fingerprint:
                continue
            if row.get("arm") == "default":
                default_fps[row["query_id"]].add(fingerprint)
            elif row.get("arm") == "agent_greedy" and row.get("hint_used", "").lower() == "true":
                greedy_fps[row["query_id"]].add(fingerprint)

    pairs = []
    for query_id in sorted(query_meta):
        default_key = (query_id, "default")
        greedy_key = (query_id, "agent_greedy")
        if default_key not in medians or greedy_key not in medians:
            continue
        ratio = medians[default_key] / max(medians[greedy_key], 1e-12)
        if (greedy_fps.get(query_id) and default_fps.get(query_id)
                and greedy_fps[query_id].issubset(default_fps[query_id])):
            ratio = 1.0
        pairs.append((query_id, ratio))
    return pairs, query_meta, default_cv


def sensitivity_rows(census: list[dict]) -> list[dict]:
    pairs, query_meta, default_cv = read_raw_sensitivity()
    low_rows = {row["query_id"] for row in census
                if row.get("actual_rows") is not None and row["actual_rows"] <= 100}
    exclusions = [
        ("All queries", set()),
        ("Exclude census rows ≤100", low_rows),
        ("Exclude four large-fraction queries", LARGE_FRACTION_QUERY_IDS),
        ("Exclude both sets", low_rows | LARGE_FRACTION_QUERY_IDS),
    ]
    output = []
    for label, excluded in exclusions:
        selected = [(query_id, speedup) for query_id, speedup in pairs if query_id not in excluded]
        if not selected:
            output.append({"cohort": label, "n_queries": 0, "n_templates": 0,
                           "geomean": None, "query_ci": None, "template_ci": None,
                           "wins": 0, "ties": 0, "losses": 0})
            continue
        n_templates = len({query_meta[q]["template_id"] for q, _ in selected})
        geomean = math.exp(sum(math.log(max(speedup, 1e-12)) for _, speedup in selected)
                           / len(selected))
        query_cluster = {q: q for q, _ in selected}
        template_cluster = {q: query_meta[q]["template_id"] for q, _ in selected}
        query_ci = analyze_eval.ci_geom(selected, query_cluster)
        template_ci = (analyze_eval.ci_geom(selected, template_cluster)
                       if n_templates >= 8 else None)
        wins = ties = losses = 0
        for query_id, speedup in selected:
            cv = default_cv.get(query_id)
            band = max(0.05, 2 * cv) if cv is not None else 0.05
            if speedup > 1 + band:
                wins += 1
            elif speedup < 1 / (1 + band):
                losses += 1
            else:
                ties += 1
        output.append({"cohort": label, "n_queries": len(selected), "n_templates": n_templates,
                       "geomean": geomean, "query_ci": query_ci,
                       "template_ci": template_ci, "wins": wins, "ties": ties,
                       "losses": losses})
    return output


def format_ci(ci) -> str:
    if ci is None:
        return "n/a (fewer than 8 templates)"
    if ci[0] is None or ci[1] is None:
        return "n/a"
    return f"[{ci[0]:.4f}, {ci[1]:.4f}]"


def write_report(cliff: list[dict], title_counts: dict[int, int],
                 company_counts: dict[int, int], paired: list[dict],
                 census: list[dict], sensitivity: list[dict],
                 active_sessions: int, hashes_unchanged: bool) -> None:
    lines = [
        "# T03 cliff isolation and policy sensitivity",
        "",
        f"Other active PostgreSQL sessions before diagnostics: **{active_sessions}**.",
        "Run settings match `run_eval.py` config A: JIT off, synchronized scans off, "
        "`max_parallel_workers_per_gather=0`, and the existing harness session settings. "
        "The diagnostic writes only this report; `raw.csv`, `dry_run.csv`, and checkpoints "
        f"were {'unchanged' if hashes_unchanged else 'CHANGED'} by SHA-256.",
        "",
        "## A. T03 cliff isolation",
        "",
        "Cases were shuffled with a fixed seed. Each case has one discarded warm-up and five "
        "measured runs; medians and CV use successful `Execution Time` values from "
        "`run_eval.execution`.",
        "",
        "Median execution time (ms); columns are `(company_type_id, plan)`.",
        "",
        "| Year | (1, unhinted) | (1, mc t) | (1, t mc) | (2, unhinted) | (2, mc t) | (2, t mc) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    indexed = {(row["year"], row["company_type_id"], row["plan_name"]): row for row in cliff}
    for year in YEARS:
        values = [display(indexed[(year, company_type, plan)]["median_ms"])
                  for company_type in COMPANY_TYPES for plan, _ in A_PLANS]
        lines.append(f"| {year} | " + " | ".join(values) + " |")

    lines += [
        "",
        "Filtered row counts and per-case measurement detail:",
        "",
        "| Year | Company type | Plan | Median ms | CV | Successful runs | Fingerprint | Title rows | Company rows | Hint used | Timeouts / errors |",
        "|---:|---:|---|---:|---:|---:|---|---:|---:|---:|---|",
    ]
    for row in sorted(cliff, key=lambda item: (item["year"], item["company_type_id"],
                                               next(i for i, p in enumerate(A_PLANS)
                                                    if p[0] == item["plan_name"]))):
        title_rows = title_counts[row["year"]]
        company_rows = company_counts[row["company_type_id"]]
        issue = row["error"] or (f"{row['timeout_count']} timeouts" if row["timeout_count"] else "—")
        lines.append(
            f"| {row['year']} | {row['company_type_id']} | {row['plan_name']} | "
            f"{display(row['median_ms'])} | {display(row['cv'], 4)} | "
            f"{row['successful_runs']}/5 | `{row['fingerprint'] or 'ERROR'}` | "
            f"{title_rows:,} | {company_rows:,} | "
            f"{'—' if row['hint_used'] is None else ('yes' if row['hint_used'] else 'no')} | {issue} |"
        )

    lines += [
        "",
        "## B. Paired re-measurement",
        "",
        "For each query, unhinted and hinted warm-ups were discarded. Seven paired blocks "
        "were run with unhinted/hinted order alternating ABAB; the starting arm and the "
        "order of query blocks were randomized. Speedup samples are paired block ratios "
        "(unhinted / hinted); the 95% interval bootstraps the median over 10,000 paired "
        "resamples. Identical fingerprints are ties by construction (speedup 1.0).",
        "",
        "| Query | Raw fastest order | Default median ms | Hint median ms | Same fingerprint | Median paired speedup | Bootstrap 95% CI | Valid pairs |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sorted(paired, key=lambda item: item["query_id"]):
        lines.append(
            f"| {row['query_id']} | `{row['order']}` | {display(row['default_median_ms'])} | "
            f"{display(row['hinted_median_ms'])} | {'yes' if row['same_fingerprint'] else 'no'} | "
            f"{display(row['speedup_median'], 4)}× | "
            f"[{display(row['speedup_ci'][0], 4)}, {display(row['speedup_ci'][1], 4)}] | "
            f"{row['valid_pairs']}/7 |"
        )

    low = [row for row in census if row.get("actual_rows") is not None
           and row["actual_rows"] <= 100]
    lines += [
        "",
        "## C. Empty-result census",
        "",
        f"Ran one unhinted `EXPLAIN (ANALYZE, FORMAT JSON)` per workload query: "
        f"{len(census)} queries; {sum(bool(row['error']) for row in census)} errors.",
        "Actual rows entering the top Aggregate are the first child node's `Actual Rows × Actual Loops`.",
        "",
        "| Query | Template | Params | Rows entering Aggregate | Never-executed nodes |",
        "|---|---|---|---:|---|",
    ]
    for row in sorted(low, key=lambda item: item["query_id"]):
        never = ", ".join(row["never_nodes"]) if row["never_nodes"] else "no"
        lines.append(
            f"| {row['query_id']} | {row['template_id']} | `{row['params']}` | "
            f"{row['actual_rows']} | {never} |"
        )
    if not low:
        lines.append("| — | — | — | No queries had ≤100 input rows | — |")

    lines += [
        "",
        "## D. Sensitivity from raw.csv",
        "",
        "Statistics follow `analyze_eval.py`: same-fingerprint query pairs are tied at 1.0; "
        "query bootstrap is the main 10,000-draw CI; template bootstrap resamples templates "
        "and is omitted below eight templates; noise-aware bands are `max(5%, 2 × default CV)`.",
        "",
        "| Cohort | Queries | Templates | Geometric mean speedup | Query-bootstrap 95% CI | Template-bootstrap 95% CI | Noise-aware win / tie / loss |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sensitivity:
        lines.append(
            f"| {row['cohort']} | {row['n_queries']} | {row['n_templates']} | "
            f"{display(row['geomean'], 4)}× | {format_ci(row['query_ci'])} | "
            f"{format_ci(row['template_ci'])} | "
            f"{row['wins']} / {row['ties']} / {row['losses']} |"
        )
    lines += [""]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    rng = random.Random(SEED)
    before_hashes = protected_hashes()
    conn = None
    try:
        params = run_eval.dsn()
        params["connect_timeout"] = 5
        conn = psycopg2.connect(**params)
        active = other_active_sessions(conn)
        print(f"Other active PostgreSQL sessions: {active}", flush=True)
        if active:
            print("Refusing to run; no measurements or output report were produced.", flush=True)
            return 2

        run_eval.set_session(conn, max_parallel=0)
        workload = build_queries(conn, extra_unseen=True)
        by_id = {query["query_id"]: query for query in workload}
        missing = set(B_QUERY_IDS) - set(by_id)
        if missing:
            raise RuntimeError(f"Workload is missing paired queries: {sorted(missing)}")
        t03_template = by_id["T03-1"]

        print("Starting A: randomized T03 cases", flush=True)
        cliff = run_cliff_cases(conn, t03_template, rng)
        print("Starting B: paired randomized ABAB blocks", flush=True)
        paired = run_paired_measurements(conn, by_id, rng)
        print("Starting C: one-shot unhinted empty-result census", flush=True)
        census = run_empty_result_census(conn, workload)

        # Count filtered relation rows after timed measurements so these full counts
        # do not pre-warm the data pages used by A or B.
        title_counts, company_counts = get_filter_row_counts(conn)
        sensitivity = sensitivity_rows(census)
        after_hashes = protected_hashes()
        hashes_unchanged = before_hashes == after_hashes
        if not hashes_unchanged:
            changed = sorted(str(path) for path in set(before_hashes) | set(after_hashes)
                             if before_hashes.get(path) != after_hashes.get(path))
            raise RuntimeError("Protected input/checkpoint hash changed: " + ", ".join(changed))

        write_report(cliff, title_counts, company_counts, paired, census,
                     sensitivity, active, hashes_unchanged)
        print(f"Wrote {REPORT_PATH}", flush=True)
        return 0
    except Exception as exc:
        print(f"Cliff isolation failed: {type(exc).__name__}: {exc}", flush=True)
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
