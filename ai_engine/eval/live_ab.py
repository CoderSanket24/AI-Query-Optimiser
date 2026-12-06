"""Three-block live comparison using the exact SQL captured by parity_check.py."""

from __future__ import annotations

import base64
import argparse
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

import psycopg2

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE))

import run_eval as harness
import analyze_eval
from workload import build_queries

DEFAULT_CHECKPOINT = ENGINE / "checkpoints" / "ppo_checkpoint_retrained_B.pt"
PARITY_REPORT = HERE / "results" / "parity_report.md"
OUTPUT = HERE / "results" / "live_ab_report.md"
SEED = 31415926
BLOCKS = 3
BOOTSTRAP_DRAWS = 10000


def read_parity_rows(path=PARITY_REPORT):
    text = path.read_text(encoding="utf-8")
    match = re.search(r"<!-- live-ab-payload-base64\s*(.*?)\s*-->", text, re.DOTALL)
    if not match:
        raise RuntimeError("parity_report.md has no embedded SQL payload; rerun parity_check.py")
    return json.loads(base64.b64decode(match.group(1)).decode("utf-8"))


def geometric_mean(values):
    return math.exp(sum(math.log(max(value, 1e-12)) for value in values) / len(values)) if values else float("nan")


def query_bootstrap(pairs, seed=SEED):
    rng = random.Random(seed)
    values = [ratio for _, ratio in pairs]
    draws = []
    for _ in range(BOOTSTRAP_DRAWS):
        draws.append(geometric_mean([rng.choice(values) for _ in values]))
    draws.sort()
    return draws[int(0.025 * BOOTSTRAP_DRAWS)], draws[int(0.975 * BOOTSTRAP_DRAWS)]


def resolve_engine_path(path: Path) -> Path:
    return (path if path.is_absolute() else ENGINE / path).resolve()


def tagged_report(path: Path, tag: str | None) -> Path:
    if tag is None:
        return path
    return path.with_name(f"{path.stem}_{tag}{path.suffix}")


def validate_checkpoint(parity, checkpoint: Path):
    recorded = {row.get("offline_checkpoint") for row in parity if row.get("offline_checkpoint")}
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
    parser.add_argument("--tag", help="read parity_report_<tag>.md and write live_ab_report_<tag>.md")
    args = parser.parse_args()
    if args.tag is not None and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.tag) is None:
        parser.error("--tag must contain only letters, digits, dot, underscore, or hyphen, and start with a letter or digit")
    checkpoint = resolve_engine_path(args.checkpoint)
    parity_path = tagged_report(PARITY_REPORT, args.tag)
    output_path = tagged_report(OUTPUT, args.tag)

    parity = read_parity_rows(parity_path)
    validate_checkpoint(parity, checkpoint)
    if len(parity) != 56:
        raise SystemExit(f"Expected 56 parity SQL rows, found {len(parity)}")
    by_id = {row["query_id"]: row for row in parity}
    conn = psycopg2.connect(**harness.dsn())
    measurements = {query_id: {"A": [], "B": []} for query_id in by_id}
    query_info = {}
    rng = random.Random(SEED)
    try:
        harness.set_session(conn, max_parallel=0)
        queries = build_queries(conn, extra_unseen=True)
        if len(queries) != 56:
            raise RuntimeError(f"Expected 56 workload queries, found {len(queries)}")
        for query in queries:
            query_id = query["query_id"]
            original_sql = harness.sql_for(conn, query)
            row = by_id[query_id]
            query_info[query_id] = {
                "template_id": query["template_id"],
                "original_sql": original_sql,
                "system_sql": row["executed_sql"],
                "same_sql": original_sql == row["executed_sql"],
            }

        for block in range(BLOCKS):
            query_ids = list(by_id)
            rng.shuffle(query_ids)
            for query_id in query_ids:
                arms = ["A", "B"]
                rng.shuffle(arms)
                for arm in arms:
                    sql = query_info[query_id]["original_sql" if arm == "A" else "system_sql"]
                    result = harness.execution(conn, sql)
                    exec_ms, _, timeout, _, error = result[:5]
                    if timeout or error:
                        print(f"{query_id} block {block + 1} arm {arm}: execution issue {error or 'timeout'}")
                    else:
                        measurements[query_id][arm].append(float(exec_ms))
    finally:
        conn.close()

    rows = []
    for query_id in sorted(by_id):
        a = measurements[query_id]["A"]
        b = measurements[query_id]["B"]
        if not a or not b:
            rows.append({"query_id": query_id, "template_id": query_info[query_id]["template_id"],
                         "median_A": None, "median_B": None, "speedup": None,
                         "cv_A": None, "tie_band": None, "outcome": "incomplete"})
            continue
        median_a, median_b = statistics.median(a), statistics.median(b)
        cv_a = statistics.stdev(a) / statistics.mean(a) if len(a) > 1 and statistics.mean(a) else 0.0
        speedup = 1.0 if query_info[query_id]["same_sql"] else median_a / max(median_b, 1e-12)
        tie_band = max(0.05, 2.0 * cv_a)
        outcome = "win" if speedup > 1.0 + tie_band else "loss" if speedup < 1.0 - tie_band else "tie"
        rows.append({"query_id": query_id, "template_id": query_info[query_id]["template_id"],
                     "median_A": median_a, "median_B": median_b, "speedup": speedup,
                     "cv_A": cv_a, "tie_band": tie_band, "outcome": outcome})

    paired = [(row["query_id"], row["speedup"]) for row in rows if row["speedup"] is not None]
    query_ci = query_bootstrap(paired)
    template_map = {row["query_id"]: row["template_id"] for row in rows}
    template_ci = analyze_eval.ci_geom(paired, template_map, draws=BOOTSTRAP_DRAWS, seed=SEED)
    gm = geometric_mean([ratio for _, ratio in paired])
    counts = {name: sum(row["outcome"] == name for row in rows) for name in ("win", "tie", "loss")}
    worst = min((ratio for _, ratio in paired), default=float("nan"))

    lines = [
        "# Live A/B deployment report", "",
        f"Offline greedy-order checkpoint: `{checkpoint}`.",
        f"Measured {len(paired)} of {len(rows)} queries in {BLOCKS} randomized AB/BA blocks; each arm had one execution per block.",
        "Config A is the unmodified query; config B is the exact executed_sql captured by parity_check.py.",
        "All times use run_eval.execution() under config A defaults. CV R=3; CV unreliable (R<4). The noise-aware band is max(5%, 2 × measured default CV).", "",
        f"Pooled geometric-mean speedup: **{gm:.4f}×** (query-bootstrap 95% CI {query_ci[0]:.4f}–{query_ci[1]:.4f}; template-bootstrap 95% CI {template_ci[0]:.4f}–{template_ci[1]:.4f}).",
        f"Noise-aware win/tie/loss: {counts['win']}/{counts['tie']}/{counts['loss']}; worst slowdown: {worst:.4f}×.", "",
        "| Query | Template | Default median ms | System median ms | Speedup | Default CV | Tie band | Result |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        def fmt(value):
            return "n/a" if value is None else f"{value:.4f}"
        lines.append(f"| {row['query_id']} | {row['template_id']} | {fmt(row['median_A'])} | {fmt(row['median_B'])} | {fmt(row['speedup'])} | {fmt(row['cv_A'])} | {fmt(row['tie_band'])} | {row['outcome']} |")
    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:7]))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
