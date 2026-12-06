"""Fit config B on queries with at least one non-losing measured order."""

from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import torch

sys.dont_write_bytecode = True
RETRAIN_DIR = Path(__file__).resolve().parent
ENGINE_DIR = RETRAIN_DIR.parent
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
import run_eval as harness
from build_dataset import dry_maps, measured_medians, read_csv
from train import SEED, load_data, train_records

RAW_PATH = EVAL_DIR / "results" / "raw.csv"
DRY_PATH = EVAL_DIR / "results" / "dry_run.csv"
CURRENT_B = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_retrained_B.pt"
OUTPUT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_retrained_B2.pt"
LIVE_TIES_REPORT = EVAL_DIR / "results" / "live_ab_ties_report.md"
GUARD = 1.24


def eligible(item):
    return any(
        option["plan_equals_default"]
        or option["default_ms"] / option["median_ms"] >= 1.0
        for option in item["orders"]
    )


def load_model(path):
    payload = torch.load(path, map_location="cpu", weights_only=True)
    width = int(payload["model_state_dict"]["feature_layer.weight"].shape[1])
    model = ExplainableJoinOptimizer(width, 32)
    model.load_state_dict(payload["model_state_dict"])
    model.eval()
    return PPOTrainer(model)


def score_order(query_id, item, order, default_costs, default_fps, dry_orders, medians):
    order_key = " ".join(order)
    dry = dry_orders.get((query_id, order_key))
    if dry is None or dry["cost"] is None:
        raise RuntimeError(f"Missing dry-run estimated cost for {query_id} order {order_key}")
    default_cost = default_costs.get(query_id)
    if default_cost is None or default_cost <= 0:
        raise RuntimeError(f"Missing query_validation cost for {query_id}")
    cost_ratio = dry["cost"] / default_cost
    vetoed = cost_ratio > GUARD

    default_fp = default_fps.get(query_id)
    default_ms = medians.get((query_id, default_fp)) if default_fp else None
    chosen_fp = dry["fingerprint"]
    plan_equals_default = bool(default_fp and chosen_fp and chosen_fp == default_fp)
    chosen_ms = medians.get((query_id, chosen_fp)) if chosen_fp else None
    if default_ms is None or chosen_ms is None:
        raise RuntimeError(f"Missing raw.csv measured median for {query_id} order {order_key}")
    expected_speedup = 1.0 if vetoed or plan_equals_default else default_ms / chosen_ms
    return {
        "order": order,
        "cost_ratio": cost_ratio,
        "vetoed": vetoed,
        "plan_equals_default": plan_equals_default,
        "speedup": expected_speedup,
    }


def predict(trainer, records, default_costs, default_fps, dry_orders, medians):
    scored = {}
    for query_id, item in sorted(records.items()):
        order = harness.order_for_agent(
            trainer, item["state"], item["aliases"],
            [tuple(edge) for edge in item["edges"]], True)
        scored[query_id] = score_order(
            query_id, item, order, default_costs, default_fps, dry_orders, medians)
    return scored


def geometric_mean(values):
    return math.exp(sum(math.log(max(value, 1e-12)) for value in values) / len(values))


def live_ties_geomean():
    if not LIVE_TIES_REPORT.exists():
        return None
    text = LIVE_TIES_REPORT.read_text(encoding="utf-8")
    match = re.search(r"Pooled geometric mean:\s*\*\*([0-9.]+)×\*\*", text)
    return float(match.group(1)) if match else None


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(f"Refusing to overwrite existing filtered checkpoint: {OUTPUT_PATH}")
    if not CURRENT_B.exists():
        raise SystemExit(f"Required current config B checkpoint is missing: {CURRENT_B}")

    records = load_data()
    if len(records) != 56:
        raise RuntimeError(f"Expected 56 query records; found {len(records)}")
    included = {query_id: item for query_id, item in records.items() if eligible(item)}
    excluded = sorted(set(records) - set(included))
    print(f"Filter-abstain training queries: {len(included)}/56")
    print("Excluded queries:", ", ".join(excluded) if excluded else "none")

    raw_rows = read_csv(RAW_PATH)
    dry_rows = read_csv(DRY_PATH)
    medians = measured_medians(raw_rows)
    default_costs, default_fps, dry_orders = dry_maps(dry_rows)
    current_trainer = load_model(CURRENT_B)
    current_scores = predict(current_trainer, records, default_costs, default_fps, dry_orders, medians)

    model, filtered_trainer = train_records(
        included, init="fresh", epochs=300, lr=1e-2, wd=0.0, ent=0.01,
        seed=SEED + 20261123)
    filtered_scores = predict(filtered_trainer, records, default_costs, default_fps, dry_orders, medians)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-2, weight_decay=0.0)
    checkpoint = {
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "baseline": 0.0,
        "train_count": 0,
        "total_loss": 0.0,
        "retrain_config": "B-filter-abstain",
        "training_query_count": len(included),
        "excluded_query_ids": excluded,
    }
    temporary = OUTPUT_PATH.with_suffix(".pt.tmp")
    torch.save(checkpoint, temporary)
    os.replace(temporary, OUTPUT_PATH)
    print(f"Saved filtered config B checkpoint: {OUTPUT_PATH}")

    print("\nAll-query predicted greedy orders, planner guard c=1.24, and raw.csv median speedups (in-sample / held-out-like estimates):")
    print("| Query | Filtered B2 order | Cost ratio | Guard | Speedup | Current B order | Cost ratio | Guard | Speedup |")
    print("|---|---|---:|---|---:|---|---:|---|---:|")
    for query_id in sorted(records):
        filtered = filtered_scores[query_id]
        current = current_scores[query_id]
        print(f"| {query_id} | {' '.join(filtered['order'])} | {filtered['cost_ratio']:.4f} | "
              f"{'VETO' if filtered['vetoed'] else 'ALLOW'} | {filtered['speedup']:.4f}× | "
              f"{' '.join(current['order'])} | {current['cost_ratio']:.4f} | "
              f"{'VETO' if current['vetoed'] else 'ALLOW'} | {current['speedup']:.4f}× |")

    filtered_gm = geometric_mean([item["speedup"] for item in filtered_scores.values()])
    current_gm = geometric_mean([item["speedup"] for item in current_scores.values()])
    print(f"\nFiltered B2 pooled geometric mean over 56 queries: {filtered_gm:.4f}×")
    print(f"Current B pooled geometric mean from raw.csv medians at c=1.24: {current_gm:.4f}×")
    live_check = live_ties_geomean()
    if live_check is not None:
        print(f"Current B live A/B tie-adjusted check (from live_ab_ties_report.md; separate live medians): {live_check:.4f}×")


if __name__ == "__main__":
    main()
