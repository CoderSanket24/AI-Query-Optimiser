"""Recompute live A/B speedups with identical-plan, unhinted, and veto ties."""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import re
import random
import re
from pathlib import Path

import analyze_eval

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
LIVE_REPORT = RESULTS / "live_ab_report.md"
PARITY_REPORT = RESULTS / "parity_report.md"
ORDERS = HERE.parent / "retrain" / "orders.csv"
OUTPUT = RESULTS / "live_ab_ties_report.md"
DEFAULT_CHECKPOINT = HERE.parent / "checkpoints" / "ppo_checkpoint_retrained_B.pt"
BOOTSTRAP_DRAWS = 10000
SEED = 20261123
HINT_PREFIX = re.compile(r"^\s*/\*\+\s*Leading\s*\(", re.IGNORECASE)


def normalize_order(value):
    if value is None:
        return None
    if isinstance(value, str):
        values = value.split()
    elif isinstance(value, (list, tuple)):
        values = value
    else:
        return None
    return tuple(str(alias).strip().lower() for alias in values)


def read_live_report(path=LIVE_REPORT):
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| T"):
            continue
        fields = [part.strip() for part in line.strip().strip("|").split("|")]
        if len(fields) < 8:
            continue
        query_id = fields[0]
        try:
            rows[query_id] = {
                "template_id": fields[1],
                "default_median_ms": float(fields[2]),
                "system_median_ms": float(fields[3]),
                "live_speedup": float(fields[4]),
                "default_cv": float(fields[5]),
                "tie_band": float(fields[6]),
            }
        except ValueError:
            continue
    return rows


def read_parity_payload(path=PARITY_REPORT):
    text = path.read_text(encoding="utf-8")
    match = re.search(r"<!-- live-ab-payload-base64\s*(.*?)\s*-->", text, re.DOTALL)
    if not match:
        raise RuntimeError("parity_report.md is missing its embedded live A/B payload")
    return json.loads(base64.b64decode(match.group(1)).decode("utf-8"))


def read_order_default_flags(path=ORDERS):
    flags = {}
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            order = normalize_order(row.get("order", ""))
            if order is not None:
                flags[(row["query_id"], order)] = row.get("plan_equals_default", "").lower() == "true"
    return flags


def geometric_mean(values):
    if not values:
        return float("nan")
    return math.exp(sum(math.log(max(value, 1e-12)) for value in values) / len(values))


def query_bootstrap(pairs):
    rng = random.Random(SEED)
    values = [speedup for _, speedup in pairs]
    estimates = []
    for _ in range(BOOTSTRAP_DRAWS):
        estimates.append(geometric_mean([rng.choice(values) for _ in values]))
    estimates.sort()
    return estimates[int(0.025 * BOOTSTRAP_DRAWS)], estimates[int(0.975 * BOOTSTRAP_DRAWS)]


def resolve_engine_path(path: Path) -> Path:
    engine = HERE.parent
    return (path if path.is_absolute() else engine / path).resolve()


def tagged_report(path: Path, tag: str | None) -> Path:
    if tag is None:
        return path
    return path.with_name(f"{path.stem}_{tag}{path.suffix}")


def validate_checkpoint(parity_rows, checkpoint: Path):
    recorded = {row.get("offline_checkpoint") for row in parity_rows if row.get("offline_checkpoint")}
    if recorded and recorded != {str(checkpoint)}:
        raise SystemExit(
            "Parity report checkpoint does not match --checkpoint: "
            f"recorded={sorted(recorded)}, requested={checkpoint}"
        )
    if not recorded and checkpoint != DEFAULT_CHECKPOINT.resolve():
        raise SystemExit("Parity report has no checkpoint metadata; rerun parity_check.py with this --checkpoint and --tag")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/ppo_checkpoint_retrained_B.pt"),
                        help="checkpoint provenance for the offline greedy orders in the parity report")
    parser.add_argument("--tag", help="read matching live_ab_report_<tag>.md and parity_report_<tag>.md; write live_ab_ties_report_<tag>.md")
    parser.add_argument("--live-report", type=Path)
    parser.add_argument("--parity-report", type=Path)
    parser.add_argument("--orders", type=Path, default=ORDERS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.tag is not None and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.tag) is None:
        parser.error("--tag must contain only letters, digits, dot, underscore, or hyphen, and start with a letter or digit")
    checkpoint = resolve_engine_path(args.checkpoint)
    live_report_path = args.live_report or tagged_report(LIVE_REPORT, args.tag)
    parity_report_path = args.parity_report or tagged_report(PARITY_REPORT, args.tag)
    output_path = args.output or tagged_report(OUTPUT, args.tag)

    live = read_live_report(live_report_path)
    parity_rows = read_parity_payload(parity_report_path)
    validate_checkpoint(parity_rows, checkpoint)
    order_flags = read_order_default_flags(args.orders)

    parity = {row["query_id"]: row for row in parity_rows}
    query_ids = sorted(live)
    if len(query_ids) != 56 or len(parity) != 56:
        raise RuntimeError(f"Expected 56 live and parity rows; found {len(query_ids)} and {len(parity)}")

    results = []
    for query_id in query_ids:
        live_row = live[query_id]
        parity_row = parity.get(query_id)
        if parity_row is None:
            raise RuntimeError(f"Missing parity result for {query_id}")
        order = normalize_order(parity_row.get("chosen_order"))
        if order is None:
            order = normalize_order(parity_row.get("offline_order"))
        if order is None or (query_id, order) not in order_flags:
            raise RuntimeError(f"No orders.csv plan-equality row for {query_id} order {order}")

        plan_equals_default = order_flags[(query_id, order)]
        vetoed = bool(parity_row.get("hint_vetoed"))
        executed_sql = parity_row.get("executed_sql", "")
        unhinted = not HINT_PREFIX.match(executed_sql)
        if vetoed or unhinted or plan_equals_default:
            adjusted_speedup = 1.0
            reason = "vetoed" if vetoed else "unhinted" if unhinted else "plan equals default"
        else:
            adjusted_speedup = live_row["live_speedup"]
            reason = "measured live speedup"

        results.append({
            "query_id": query_id,
            "template_id": live_row["template_id"],
            "order": order,
            "plan_differs": not plan_equals_default,
            "plan_equals_default": plan_equals_default,
            "unhinted": unhinted,
            "vetoed": vetoed,
            "reason": reason,
            "speedup": adjusted_speedup,
            "default_cv": live_row["default_cv"],
            "tie_band": live_row["tie_band"],
        })

    pairs = [(row["query_id"], row["speedup"]) for row in results]
    gm = geometric_mean([ratio for _, ratio in pairs])
    query_ci = query_bootstrap(pairs)
    template_map = {row["query_id"]: row["template_id"] for row in results}
    template_ci = analyze_eval.ci_geom(pairs, template_map, draws=BOOTSTRAP_DRAWS, seed=SEED)

    different = [row for row in results if row["plan_differs"]]
    wins = sum(row["speedup"] > 1.0 + row["tie_band"] for row in different)
    losses = sum(row["speedup"] < 1.0 - row["tie_band"] for row in different)
    ties = len(different) - wins - losses

    lines = [
        "# Live A/B speedups with plan-equivalent ties", "",
        f"Offline greedy-order checkpoint: `{checkpoint}`.",
        "For each query, speedup is forced to 1.0 when the executed SQL is unhinted, the chosen order is marked `plan_equals_default` in orders.csv, or the hint was vetoed. Other queries use the measured live A/B speedup.",
        f"Pooled geometric mean: **{gm:.4f}×**; query-bootstrap 95% CI **{query_ci[0]:.4f}–{query_ci[1]:.4f}**; template-bootstrap 95% CI **{template_ci[0]:.4f}–{template_ci[1]:.4f}** ({BOOTSTRAP_DRAWS:,} draws each).", 
        f"Noise-aware win/tie/loss among plan-different chosen orders: **{wins}/{ties}/{losses}** (n={len(different)}). The per-query tie band is read from live_ab_report.md (`max(5%, 2 × default CV)`); CV uses R=3 and is unreliable (R<4).", "",
        "## Plan-different chosen orders", "",
        "| Query | Chosen order | Adjusted speedup | Default CV | Tie band | Why speedup was assigned |",
        "|---|---|---:|---:|---:|---|",
    ]
    for row in different:
        lines.append(f"| {row['query_id']} | {' '.join(row['order'])} | {row['speedup']:.4f}× | {row['default_cv']:.4f} | {row['tie_band']:.4f} | {row['reason']} |")
    lines += ["", "## Per-query adjusted speedups", "", "| Query | Plan differs | Speedup | Reason |", "|---|---:|---:|---|"]
    for row in results:
        lines.append(f"| {row['query_id']} | {row['plan_differs']} | {row['speedup']:.4f}× | {row['reason']} |")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:6]))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
