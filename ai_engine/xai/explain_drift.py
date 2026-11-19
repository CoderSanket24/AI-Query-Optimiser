from __future__ import annotations

import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

import argparse
import copy
import io
import os
import random
import traceback
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import torch

from agent.ppo_agent import ExplainableJoinOptimizer
from explain_counterfactual import greedy_order, inverse_normalized_feature
from explain_shap import (
    ALL_TABLES,
    CASES,
    HIDDEN_DIM,
    INPUT_DIM,
    SEED,
    set_seeds,
)
from vectorizer.schema_vectorizer import _build_feature_vector

XAI_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_v1.pt"
SAMPLE_STATE_PATH = XAI_DIR / "sample_state.pt"
REPORT_PATH = XAI_DIR / "drift_report.md"

DELTAS = (0.02, 0.05, 0.10, 0.20)
TRIALS = 200
WILSON_Z = 1.959963984540054
RAW_KEYS = (
    "row_count", "page_count", "size_bytes", "col_count",
    "index_count", "has_pk", "has_fk",
)


def recover_raw_stats(state):
    row_count = inverse_normalized_feature(0, float(state[0]))[1]
    page_count = inverse_normalized_feature(1, float(state[1]))[1]
    col_count = inverse_normalized_feature(2, float(state[2]))[1]
    index_count = inverse_normalized_feature(3, float(state[3]))[1]
    size_bytes = inverse_normalized_feature(6, float(state[6]))[1]
    return {
        "row_count": row_count,
        "page_count": page_count,
        "col_count": col_count,
        "index_count": index_count,
        "has_pk": float(state[4]),
        "has_fk": float(state[5]),
        "size_bytes": size_bytes,
        "growth_rate_norm": 0.0,
    }


def vectorize_raw_stats(stats_for_tables):
    return torch.tensor(
        [_build_feature_vector(stats) for stats in stats_for_tables],
        dtype=torch.float32,
        device="cpu",
    )


def wilson_interval(successes, trials):
    proportion = successes / trials
    z_squared = WILSON_Z * WILSON_Z
    denominator = 1.0 + z_squared / trials
    center = (proportion + z_squared / (2.0 * trials)) / denominator
    half_width = (
        WILSON_Z
        * ((proportion * (1.0 - proportion) / trials
            + z_squared / (4.0 * trials * trials)) ** 0.5)
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def simulate_trial(model, base_stats, aliases, join_conditions, mode, delta, rng):
    signs = [rng.choice((-1, 1)) for _ in base_stats]
    changed_stats = copy.deepcopy(base_stats)
    for table_index, sign in enumerate(signs):
        factor = 1.0 + sign * delta
        if mode == "real_growth":
            for key in ("row_count", "page_count", "size_bytes"):
                changed_stats[table_index][key] *= factor
        elif mode == "stale_reltuples":
            changed_stats[table_index]["row_count"] *= factor
        else:
            raise ValueError(f"Unknown drift mode: {mode}")
        # This demo models table statistics without a live growth-rate signal.
        changed_stats[table_index]["growth_rate_norm"] = 0.0

    changed_state = vectorize_raw_stats(changed_stats)
    changed_order = greedy_order(model, changed_state, aliases, join_conditions)
    return signs, changed_stats, changed_state, changed_order


def rollback_causal_tables(model, base_stats, changed_stats, base_order,
                           aliases, join_conditions):
    necessary = []
    for table_index, alias in enumerate(aliases):
        rolled_back = copy.deepcopy(changed_stats)
        rolled_back[table_index] = copy.deepcopy(base_stats[table_index])
        rolled_back_state = vectorize_raw_stats(rolled_back)
        if greedy_order(model, rolled_back_state, aliases, join_conditions) == base_order:
            necessary.append(alias)
    return necessary


def run_configuration(model, base_stats, aliases, join_conditions, base_order,
                      query_seed, mode, delta):
    rng = random.Random(query_seed)
    flip_count = 0
    flipped_orders = Counter()
    causal_counts = Counter()
    for _ in range(TRIALS):
        _, changed_stats, _, changed_order = simulate_trial(
            model, base_stats, aliases, join_conditions, mode, delta, rng
        )
        if changed_order == base_order:
            continue
        flip_count += 1
        flipped_orders[changed_order] += 1
        necessary = rollback_causal_tables(
            model, base_stats, changed_stats, base_order, aliases, join_conditions
        )
        if necessary:
            causal_counts.update(necessary)
        else:
            causal_counts["interaction/no single-table rollback restores baseline"] += 1

    low, high = wilson_interval(flip_count, TRIALS)
    if flipped_orders:
        common_order, common_count = sorted(
            flipped_orders.items(),
            key=lambda item: (-item[1], item[0]),
        )[0]
        joined_order = " → ".join(common_order)
        common_order_text = f"{joined_order} ({common_count}/{flip_count} flips)"
    else:
        common_order_text = "none"
    table_cause_items = [
        (alias, count) for alias, count in causal_counts.items() if alias in aliases
    ]
    if table_cause_items:
        top_count = max(count for _, count in table_cause_items)
        top_tables = [alias for alias, count in table_cause_items if count == top_count]
        if len(top_tables) == 1:
            most_common_cause = f"{top_tables[0]} ({top_count} necessity hits)"
        else:
            most_common_cause = (
                f"tie: {', '.join(top_tables)} ({top_count} necessity hits each)"
            )
        cause_summary = ", ".join(f"{alias}={count}" for alias, count in table_cause_items)
    elif causal_counts:
        most_common_cause = "interaction; no single-table rollback restored baseline"
        cause_summary = "interaction=" + str(causal_counts["interaction/no single-table rollback restores baseline"])
    else:
        most_common_cause = "none (no order flips)"
        cause_summary = "none"
    return {
        "flips": flip_count,
        "fraction": flip_count / TRIALS,
        "wilson_low": low,
        "wilson_high": high,
        "common_order": common_order_text,
        "most_common_cause": most_common_cause,
        "cause_summary": cause_summary,
    }


def explain_case(case, state, seven_table_state, model, case_index):
    aliases = case["aliases"]
    table_names = case["real_names"]
    join_conditions = case["join_conditions"]
    raw_seven = [recover_raw_stats(row) for row in seven_table_state]
    table_to_stats = {name: stats for name, stats in zip(ALL_TABLES, raw_seven)}
    base_stats = [copy.deepcopy(table_to_stats[name]) for name in table_names]
    rebuilt_state = vectorize_raw_stats(base_stats)
    original_state = state.detach().clone().to(dtype=torch.float32, device="cpu")
    max_roundtrip_error = float(torch.max(torch.abs(rebuilt_state - original_state)))
    base_order = greedy_order(model, rebuilt_state, aliases, join_conditions)
    saved_order = greedy_order(model, original_state, aliases, join_conditions)

    print(f"\n## {case['label']}")
    print(f"Query: {case['sql']}")
    print(f"Tables: {table_names}; aliases: {aliases}")
    print("Base order: " + " → ".join(base_order))
    print(f"Raw-stat round-trip max feature error: {max_roundtrip_error:.12g}")
    print(f"Greedy order preserved after raw-stat reconstruction: {base_order == saved_order}")
    print("Reconstructed statistics (derived width/density shown for confirmation):")
    print("| Table | Rows | Pages | Columns | Size bytes | Avg width bytes/row | Rows/page |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name, stats in zip(table_names, base_stats):
        avg_width = stats["size_bytes"] / max(stats["row_count"], 1.0)
        density = stats["row_count"] / max(stats["page_count"], 1.0)
        print(
            f"| {name} | {stats['row_count']:.2f} | {stats['page_count']:.2f} | "
            f"{stats['col_count']:.4f} | {stats['size_bytes']:.2f} | "
            f"{avg_width:.6f} | {density:.6f} |"
        )

    modes = (
        (
            "real_growth",
            "Mode A — real growth: rows, pages, and size share each table's 1 ± δ factor",
        ),
        (
            "stale_reltuples",
            "Mode B — stale estimate: only row_count changes; pages and size stay fixed",
        ),
    )
    print("\nAll trials rebuild the 11 features through schema_vectorizer._build_feature_vector; row_growth_rate is fixed at 0.")
    print("Signs are independently sampled per table, and each configuration has 200 trials.")
    print("Cause attribution: a table is counted when rolling its primitive stats back alone restores the baseline order; otherwise the flip is marked interaction.")
    print("| Mode | δ | Flip fraction | 95% Wilson interval | Most common new order | Most frequent table cause | Cause counts |")
    print("|---|---:|---:|---:|---|---|---|")
    for mode_index, (mode, mode_label) in enumerate(modes):
        print(f"\n{mode_label}")
        for delta_index, delta in enumerate(DELTAS):
            result = run_configuration(
                model,
                base_stats,
                aliases,
                join_conditions,
                base_order,
                SEED + case_index * 100_000 + mode_index * 10_000 + delta_index * 100,
                mode,
                delta,
            )
            print(
                f"| {mode} | {delta:.0%} | {result['flips']}/{TRIALS} "
                f"({result['fraction']:.3f}) | "
                f"[{result['wilson_low']:.3f}, {result['wilson_high']:.3f}] | "
                f"{result['common_order']} | {result['most_common_cause']} | "
                f"{result['cause_summary']} |"
            )


def run_demo():
    set_seeds(torch, __import__("numpy"))
    checkpoint = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=True)
    model = ExplainableJoinOptimizer(input_dim=INPUT_DIM, hidden_dim=HIDDEN_DIM)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    print("# JoinSense statistics drift sensitivity")
    print(f"Checkpoint train_count: {int(checkpoint.get('train_count', 0))} | baseline: {float(checkpoint.get('baseline', 0.0)):.8f}")
    print(f"Fixed base seed: {SEED}")
    print(f"State source: offline bundle ({SAMPLE_STATE_PATH})")
    print("No database access is performed.")
    print("Raw inversion uses explain_counterfactual.inverse_normalized_feature; derived values and all features are rebuilt with schema_vectorizer._build_feature_vector.")

    bundle = torch.load(SAMPLE_STATE_PATH, map_location="cpu", weights_only=True)
    query_state = bundle["query_state"].to(dtype=torch.float32, device="cpu")
    seven_table_state = bundle["seven_table_state"].to(dtype=torch.float32, device="cpu")
    if tuple(seven_table_state.shape) != (len(ALL_TABLES), INPUT_DIM):
        raise ValueError(
            f"Expected seven-table state shape ({len(ALL_TABLES)}, {INPUT_DIM}), "
            f"got {tuple(seven_table_state.shape)}"
        )
    all_raw_stats = [recover_raw_stats(row) for row in seven_table_state]
    all_rebuilt_state = vectorize_raw_stats(all_raw_stats)
    all_roundtrip_error = float(torch.max(torch.abs(all_rebuilt_state - seven_table_state)))
    print("\n## Recovered raw statistics for all seven saved tables")
    print(f"Round-trip max feature error after rebuilding all 11 features: {all_roundtrip_error:.12g}")
    print("| Table | Rows | Pages | Columns | Size bytes | Avg width bytes/row | Rows/page |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name, stats in zip(ALL_TABLES, all_raw_stats):
        avg_width = stats["size_bytes"] / max(stats["row_count"], 1.0)
        density = stats["row_count"] / max(stats["page_count"], 1.0)
        print(
            f"| {name} | {stats['row_count']:.2f} | {stats['page_count']:.2f} | "
            f"{stats['col_count']:.4f} | {stats['size_bytes']:.2f} | "
            f"{avg_width:.6f} | {density:.6f} |"
        )
    four_indices = [ALL_TABLES.index(name) for name in CASES[1]["real_names"]]
    cases = [
        (CASES[0], query_state),
        (CASES[1], seven_table_state[four_indices]),
    ]
    for case_index, (case, state) in enumerate(cases):
        explain_case(case, state, seven_table_state, model, case_index)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Measure greedy join-order sensitivity to coherent statistic drift."
    )
    parser.parse_args()
    captured = io.StringIO()
    status = 0
    with redirect_stdout(captured), redirect_stderr(captured):
        try:
            run_demo()
        except Exception:
            status = 1
            print("\n## Run failure")
            traceback.print_exc(file=sys.stdout)

    report = captured.getvalue()
    report += f"\nFull output saved to `{REPORT_PATH.relative_to(ENGINE_DIR).as_posix()}`.\n"
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write(report)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
