from __future__ import annotations

import os
import statistics
import sys
from pathlib import Path

import torch

sys.dont_write_bytecode = True
RETRAIN_DIR = Path(__file__).resolve().parent
ENGINE_DIR = RETRAIN_DIR.parent
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))
sys.path.insert(0, str(RETRAIN_DIR))

import run_eval as harness
from build_dataset import dry_maps, measured_medians, read_csv
from final_fit_filtered import eligible, geometric_mean, score_order
from train import load_data, train_records

RAW_PATH = EVAL_DIR / "results" / "raw.csv"
DRY_PATH = EVAL_DIR / "results" / "dry_run.csv"
OUTPUT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_retrained_B2_median.pt"
REPORT_PATH = RETRAIN_DIR / "seed_sweep_report.md"
GUARD = 1.24
SEEDS = range(20)
T69_IDS = tuple(f"T{template:02d}-{parameter}" for template in (6, 9) for parameter in range(1, 5))
TARGET_T69_ORDER = ("ci", "t", "mk", "k")


def stats(values):
    return {
        "mean": statistics.mean(values),
        "sd": statistics.stdev(values) if len(values) > 1 else 0.0,
        "min": min(values),
        "median": statistics.median(values),
        "max": max(values),
    }


def fmt_stats(label, values):
    s = stats(values)
    return (f"| {label} | {s['mean']:.4f}× | {s['sd']:.4f} | {s['min']:.4f}× | "
            f"{s['median']:.4f}× | {s['max']:.4f}× |")


def predict_all(trainer, records, default_costs, default_fps, dry_orders, medians):
    scored = {}
    for query_id, item in sorted(records.items()):
        order = harness.order_for_agent(
            trainer, item["state"], item["aliases"],
            [tuple(edge) for edge in item["edges"]], True)
        scored[query_id] = score_order(
            query_id, item, order, default_costs, default_fps, dry_orders, medians)
    return scored


def build_report(records, excluded, runs, median_seed):
    lines = [
        "# Config B seed sweep",
        "",
        "Offline run using cached `states.pt`, `orders.csv`, `raw.csv`, and `dry_run.csv`; no database or services were accessed.",
        "Both variants use fresh initialization, config B (300 epochs, lr=0.01, wd=0, ent=0.01), and `torch.manual_seed(seed)` for seeds 0–19.",
        f"The filtered variant trained on {len(records) - len(excluded)}/56 queries; excluded: {', '.join(excluded) if excluded else 'none'}.",
        f"Guard threshold: c={GUARD}; vetoed or default-fingerprint-equal decisions score 1.0×. Otherwise speedup is default median / selected-plan median.",
        f"The saved filtered checkpoint is seed {median_seed}, selected by minimum distance from the median of the 20 filtered all-query geometric means.",
        "",
        "## Pooled geometric mean by variant",
        "",
        "| Variant | Mean | SD | Min | Median | Max |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for variant in ("filtered 48", "all 56"):
        lines.append(fmt_stats(variant, [runs[seed][variant]["all_gm"] for seed in SEEDS]))

    lines.extend([
        "",
        "## Per-seed geometric means",
        "",
        "| Seed | Filtered all 56 | All-query fit 56 | Filtered T06/T09 | All-query-fit T06/T09 | Filtered other 48 | All-query-fit other 48 |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for seed in SEEDS:
        f = runs[seed]["filtered 48"]
        a = runs[seed]["all 56"]
        lines.append(
            f"| {seed} | {f['all_gm']:.4f}× | {a['all_gm']:.4f}× | "
            f"{f['t69_gm']:.4f}× | {a['t69_gm']:.4f}× | "
            f"{f['other_gm']:.4f}× | {a['other_gm']:.4f}× |"
        )

    lines.extend([
        "",
        "## Subgroup geometric-mean distributions",
        "",
        "Each cell summarizes the 20 per-seed geometric means; SD is sample SD.",
        "",
        "| Variant / query group | Mean | SD | Min | Median | Max |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for variant in ("filtered 48", "all 56"):
        for group, field in (("T06/T09 (8)", "t69_gm"), ("Other queries (48)", "other_gm")):
            lines.append(fmt_stats(
                f"{variant}: {group}", [runs[seed][variant][field] for seed in SEEDS]))

    lines.extend([
        "",
        "## T06/T09 decision frequencies",
        "",
        "`Veto or default-equal` means the guard vetoes the hint or the selected order's fingerprint matches the unhinted plan. `ci t mk k` is an exact alias-order match.",
        "The seed fraction is the number of seeds where all eight T06/T09 queries satisfy the condition, divided by 20. Decision share is the fraction over all 160 seed-query decisions.",
        "",
        "| Variant | Condition | Seeds with all 8 | Seed fraction | Decision share (of 160) |",
        "|---|---|---:|---:|---:|",
    ])
    for variant in ("filtered 48", "all 56"):
        for field, label in (("safe", "Veto or default-equal"), ("target_order", "Uses ci t mk k")):
            all_seed_count = sum(all(runs[seed][variant]["t69_flags"][qid][field]
                                     for qid in T69_IDS) for seed in SEEDS)
            decision_count = sum(runs[seed][variant]["t69_flags"][qid][field]
                                 for seed in SEEDS for qid in T69_IDS)
            lines.append(
                f"| {variant} | {label} | {all_seed_count}/20 | {all_seed_count / 20:.1%} | {decision_count / 160:.1%} |"
            )

    lines.extend([
        "",
        "### Per-query seed fractions",
        "",
        "| Variant | Query | Veto/default-equal seeds | `ci t mk k` seeds |",
        "|---|---|---:|---:|",
    ])
    for variant in ("filtered 48", "all 56"):
        for query_id in T69_IDS:
            safe_n = sum(runs[seed][variant]["t69_flags"][query_id]["safe"] for seed in SEEDS)
            target_n = sum(runs[seed][variant]["t69_flags"][query_id]["target_order"] for seed in SEEDS)
            lines.append(f"| {variant} | {query_id} | {safe_n}/20 ({safe_n / 20:.1%}) | {target_n}/20 ({target_n / 20:.1%}) |")

    lines.extend([
        "",
        "## Median-estimate filtered seed",
        "",
        f"Selected seed: **{median_seed}**. Its pooled filtered geometric mean was {runs[median_seed]['filtered 48']['all_gm']:.4f}×.",
        f"Its checkpoint was saved to `{OUTPUT_PATH.relative_to(ENGINE_DIR).as_posix()}`.",
        "",
        "The estimates are in-sample-like policy scores on cached measurements: the filtered model trains on the eligible 48 queries, then every model is evaluated on all 56 queries. No new SQL executions were performed.",
        "",
    ])
    return "\n".join(lines)


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(f"Refusing to overwrite existing checkpoint: {OUTPUT_PATH}")
    if REPORT_PATH.exists():
        raise SystemExit(f"Refusing to overwrite existing report: {REPORT_PATH}")

    records = load_data()
    if len(records) != 56:
        raise RuntimeError(f"Expected 56 workload queries; found {len(records)}")
    filtered_records = {qid: item for qid, item in records.items() if eligible(item)}
    excluded = sorted(set(records) - set(filtered_records))
    if len(filtered_records) != 48:
        raise RuntimeError(f"Expected the same 48-query filtered set; found {len(filtered_records)}")

    medians = measured_medians(read_csv(RAW_PATH))
    default_costs, default_fps, dry_orders = dry_maps(read_csv(DRY_PATH))
    missing_ids = set(records) - set(default_costs)
    if missing_ids:
        raise RuntimeError(f"Missing unhinted planner costs for {sorted(missing_ids)}")

    runs = {}
    filtered_state_dicts = {}
    for seed in SEEDS:
        print(f"Seed {seed}/19: training filtered 48-query config B...", flush=True)
        filtered_model, filtered_trainer = train_records(
            filtered_records, init="fresh", epochs=300, lr=1e-2,
            wd=0.0, ent=0.01, seed=seed)
        filtered_scores = predict_all(
            filtered_trainer, records, default_costs, default_fps, dry_orders, medians)
        filtered_state_dicts[seed] = {
            key: value.detach().cpu().clone()
            for key, value in filtered_model.state_dict().items()
        }

        print(f"Seed {seed}/19: training all-56 config B...", flush=True)
        all_model, all_trainer = train_records(
            records, init="fresh", epochs=300, lr=1e-2,
            wd=0.0, ent=0.01, seed=seed)
        all_scores = predict_all(
            all_trainer, records, default_costs, default_fps, dry_orders, medians)

        per_variant = {}
        for variant, scores in (("filtered 48", filtered_scores), ("all 56", all_scores)):
            t69_flags = {}
            for query_id in T69_IDS:
                decision = scores[query_id]
                t69_flags[query_id] = {
                    "safe": bool(decision["vetoed"] or decision["plan_equals_default"]),
                    "target_order": tuple(alias.lower() for alias in decision["order"]) == TARGET_T69_ORDER,
                }
            per_variant[variant] = {
                "all_gm": geometric_mean([scores[qid]["speedup"] for qid in records]),
                "t69_gm": geometric_mean([scores[qid]["speedup"] for qid in T69_IDS]),
                "other_gm": geometric_mean([scores[qid]["speedup"] for qid in records if qid not in T69_IDS]),
                "t69_flags": t69_flags,
                "scores": scores,
            }
        runs[seed] = per_variant
        print(f"  pooled GM: filtered={per_variant['filtered 48']['all_gm']:.4f}×; "
              f"all-56={per_variant['all 56']['all_gm']:.4f}×", flush=True)

    filtered_gms = [runs[seed]["filtered 48"]["all_gm"] for seed in SEEDS]
    median_estimate = statistics.median(filtered_gms)
    median_seed = min(SEEDS, key=lambda seed: (abs(filtered_gms[seed] - median_estimate), seed))

    from agent.ppo_agent import ExplainableJoinOptimizer

    selected_model = ExplainableJoinOptimizer(14, 32)
    selected_model.load_state_dict(filtered_state_dicts[median_seed])
    optimizer = torch.optim.Adam(selected_model.parameters(), lr=1e-2, weight_decay=0.0)
    checkpoint = {
        "model_state_dict": selected_model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "baseline": 0.0,
        "train_count": 0,
        "total_loss": 0.0,
        "retrain_config": "B-filter-abstain-seed-sweep",
        "training_query_count": len(filtered_records),
        "excluded_query_ids": excluded,
        "seed": median_seed,
        "seed_sweep_median_geomean": median_estimate,
        "config": {"name": "B", "init": "fresh", "epochs": 300, "lr": 1e-2,
                   "wd": 0.0, "ent": 0.01},
    }
    temporary = OUTPUT_PATH.with_suffix(".pt.tmp")
    torch.save(checkpoint, temporary)
    os.replace(temporary, OUTPUT_PATH)

    report = build_report(records, excluded, runs, median_seed)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"\nMedian filtered seed: {median_seed} ({filtered_gms[median_seed]:.4f}×; median {median_estimate:.4f}×)")
    print(f"Saved checkpoint: {OUTPUT_PATH}")
    print(f"Saved report: {REPORT_PATH}")
    print("\n" + report)


if __name__ == "__main__":
    main()
