from __future__ import annotations

import csv
import argparse
import itertools
import math
import sys
from collections import defaultdict
from pathlib import Path

import torch

sys.dont_write_bytecode = True
ENGINE_DIR = Path(__file__).resolve().parents[1]
EVAL_DIR = ENGINE_DIR / "eval"
RETRAIN_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

from agent.ppo_agent import PPOTrainer
import analyze_eval
import run_eval as harness
from train import SEED, train_records

STATES_PATH = RETRAIN_DIR / "states.pt"
ORDERS_PATH = RETRAIN_DIR / "orders.csv"
DRY_PATH = EVAL_DIR / "results" / "dry_run.csv"
RAW_PATH = EVAL_DIR / "results" / "raw.csv"
REPORT_PATH = RETRAIN_DIR / "nested_cv_report.md"
FILTERED_REPORT_PATH = RETRAIN_DIR / "nested_cv_filtered_report.md"
CONFIGS = (
    {"name": "A", "epochs": 100, "wd": 1e-3, "init": "v2", "ent": 0.0},
    {"name": "B", "epochs": 300, "wd": 0.0, "init": "fresh", "ent": 0.01},
)
GUARDS = (1.0, 1.05, 1.1, 1.2, 1.3, 1.5, None)
LR = 1e-2


def load_state_bundle():
    payload = torch.load(STATES_PATH, map_location="cpu", weights_only=True)
    bundle = payload["queries"]
    if len(bundle) != 56:
        raise RuntimeError(f"Expected 56 saved states; found {len(bundle)}")
    table_sets = sorted({item["table_set"] for item in bundle.values()})
    if len(table_sets) != 11:
        raise RuntimeError(f"Expected 11 table-set groups; found {len(table_sets)}")
    return bundle, table_sets


def read_records_for(query_ids, state_bundle):
    """Read measured outcomes only for the explicitly requested query IDs."""
    wanted = set(query_ids)
    by_query = defaultdict(list)
    with ORDERS_PATH.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            query_id = row.get("query_id", "")
            if query_id not in wanted:
                continue
            if not row.get("median_ms") or not row.get("default_ms"):
                continue
            median_ms = float(row["median_ms"])
            default_ms = float(row["default_ms"])
            if median_ms <= 0 or default_ms <= 0:
                continue
            same = row.get("plan_equals_default", "").lower() == "true"
            reward = 0.0 if same else max(-3.0, min(3.0, math.log(default_ms / median_ms)))
            by_query[query_id].append({
                "order": row["order"].split(),
                "reward": reward,
                "plan_equals_default": same,
                "cost_ratio": float(row["cost_ratio"]) if row.get("cost_ratio") else None,
                "median_ms": median_ms,
                "default_ms": default_ms,
                "speedup": 1.0 if same else default_ms / median_ms,
            })
    missing = wanted - set(by_query)
    if missing:
        raise RuntimeError(f"No complete order measurements in orders.csv for {sorted(missing)}")
    return {query_id: {**state_bundle[query_id], "orders": by_query[query_id]}
            for query_id in sorted(wanted)}


def read_heur_large_orders(query_ids):
    """Read heur_large order rows only for the requested (inner or scored) IDs."""
    wanted = set(query_ids)
    result = {}
    with DRY_PATH.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            query_id = row.get("query_id", "")
            if query_id not in wanted or row.get("arm") != "heur_large":
                continue
            if row.get("hint_used", "").lower() != "true" or not row.get("order"):
                continue
            result.setdefault(query_id, row["order"].split())
    missing = wanted - set(result)
    if missing:
        raise RuntimeError(f"Missing hinted heur_large orders for {sorted(missing)}")
    return result


def option_for_order(item, order):
    wanted = list(order)
    for option in item["orders"]:
        if option["order"] == wanted:
            return option
    raise RuntimeError(f"Order {' '.join(wanted)} is absent from {item['query_id']} order data")


def predict_group(model, items):
    trainer = PPOTrainer(model)
    predictions = {}
    for query_id, item in items.items():
        order = harness.order_for_agent(
            trainer, item["state"], item["aliases"],
            [tuple(edge) for edge in item["edges"]], True)
        predictions[query_id] = {"order": order, "option": option_for_order(item, order)}
    return predictions


def guarded_speed(speedup, cost_ratio, guard):
    if guard is not None and cost_ratio is not None and cost_ratio > guard:
        return 1.0
    return speedup


def geometric_mean(values):
    if not values:
        return float("nan")
    return math.exp(sum(math.log(max(value, 1e-12)) for value in values) / len(values))


def filter_abstain_training(records):
    """Keep only training queries with a measured non-losing or default-equal order."""
    return {
        query_id: item for query_id, item in records.items()
        if any(option["plan_equals_default"] or option["speedup"] >= 1.0
               for option in item["orders"])
    }


def select_model_and_guard(outer_train_records, table_sets, outer_index,
                           configs=None, filter_abstain=False):
    """Nested LOSO selection; this function receives no outer-test outcomes."""
    configs = CONFIGS if configs is None else configs
    inner_predictions = {}
    for config_index, config in enumerate(configs):
        predictions = {}
        for inner_index, held_table_set in enumerate(table_sets):
            inner_validation_ids = [qid for qid, item in outer_train_records.items()
                                    if item["table_set"] == held_table_set]
            inner_training = {qid: item for qid, item in outer_train_records.items()
                              if item["table_set"] != held_table_set}
            if filter_abstain:
                unfiltered_count = len(inner_training)
                inner_training = filter_abstain_training(inner_training)
                print(f"outer {outer_index + 1}/11 inner {config['name']} "
                      f"{inner_index + 1}/10 training filter: {len(inner_training)}/{unfiltered_count} kept")
            if not inner_validation_ids:
                raise RuntimeError(f"Empty inner fold for {held_table_set}")
            if not inner_training:
                raise RuntimeError(f"No eligible training queries for outer {outer_index + 1}, inner {held_table_set}")
            model, _ = train_records(
                inner_training, init=config["init"], epochs=config["epochs"],
                lr=LR, wd=config["wd"], ent=config["ent"],
                seed=SEED + outer_index * 100000 + config_index * 1000 + inner_index)
            validation_items = {qid: outer_train_records[qid] for qid in inner_validation_ids}
            predictions.update(predict_group(model, validation_items))
            print(f"outer {outer_index + 1}/11 inner {config['name']} "
                  f"{inner_index + 1}/10: {held_table_set}")
        inner_predictions[config["name"]] = predictions

    # Stable tie-break: config A before B; thresholds in the requested order,
    # with no guard last. No metric from the outer test set is available here.
    candidates = []
    for config in configs:
        predictions = inner_predictions[config["name"]]
        for guard in GUARDS:
            speeds = [guarded_speed(pred["option"]["speedup"],
                                    pred["option"]["cost_ratio"], guard)
                      for pred in predictions.values()]
            candidates.append({"config": config, "guard": guard,
                               "inner_gm": geometric_mean(speeds)})
    selected = max(candidates, key=lambda row: row["inner_gm"])
    selected["inner_predictions"] = inner_predictions[selected["config"]["name"]]
    return selected


def select_heur_guard(outer_train_records, table_sets, heur_orders):
    """Inner LOSO cost-guard tuning for the fixed heur_large baseline."""
    inner_scores = {}
    for held_table_set in table_sets:
        held_ids = [qid for qid, item in outer_train_records.items()
                    if item["table_set"] == held_table_set]
        if not held_ids:
            raise RuntimeError(f"Empty heuristic inner fold for {held_table_set}")
        for query_id in held_ids:
            option = option_for_order(outer_train_records[query_id], heur_orders[query_id])
            inner_scores[query_id] = option
    choices = []
    for guard in GUARDS:
        scores = [guarded_speed(option["speedup"], option["cost_ratio"], guard)
                  for option in inner_scores.values()]
        choices.append({"guard": guard, "inner_gm": geometric_mean(scores)})
    return max(choices, key=lambda row: row["inner_gm"])


def load_default_cvs():
    # This is used only after every outer prediction and guard choice is fixed.
    runs = defaultdict(dict)
    with RAW_PATH.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row.get("phase") != "measured" or row.get("arm") != "default":
                continue
            fingerprint = row.get("plan_fingerprint", "")
            if not fingerprint or not row.get("exec_ms"):
                continue
            try:
                elapsed = float(row["exec_ms"])
            except ValueError:
                continue
            runs[row["query_id"]].setdefault((fingerprint, row.get("repeat", "")), elapsed)
    cvs = {}
    for query_id, values in runs.items():
        times = list(values.values())
        if len(times) < 2 or not sum(times):
            cvs[query_id] = None
            continue
        mean = sum(times) / len(times)
        variance = sum((value - mean) ** 2 for value in times) / (len(times) - 1)
        cvs[query_id] = math.sqrt(variance) / mean
    return cvs


def summarize(pairs, template_by_query, default_cvs):
    # pairs are (query_id, speedup). The bootstrap helper matches analyze_eval.
    query_pairs = list(pairs)
    speeds = [speedup for _, speedup in query_pairs]
    query_ci = analyze_eval.ci_geom(
        query_pairs, {query_id: query_id for query_id, _ in query_pairs}, draws=10000)
    template_ci = analyze_eval.ci_geom(
        query_pairs, template_by_query, draws=10000)
    wins = ties = losses = 0
    for query_id, speedup in query_pairs:
        cv = default_cvs.get(query_id)
        band = max(0.05, 2 * cv) if cv is not None else 0.05
        if speedup > 1 + band:
            wins += 1
        elif speedup < 1 / (1 + band):
            losses += 1
        else:
            ties += 1
    return {
        "n": len(query_pairs),
        "gm": geometric_mean(speeds),
        "query_ci": query_ci,
        "template_ci": template_ci,
        "wtl": (wins, ties, losses),
        "worst_slowdown": max([1.0] + [1 / max(x, 1e-12) for x in speeds]),
    }


def format_guard(guard):
    return "none" if guard is None else f"{guard:g}"


def run_nested_cv(filter_abstain=False):
    state_bundle, all_table_sets = load_state_bundle()
    configs = (CONFIGS[1],) if filter_abstain else CONFIGS
    table_set_queries = defaultdict(list)
    for query_id, item in state_bundle.items():
        table_set_queries[item["table_set"]].append(query_id)

    outer_policy_pairs = []
    outer_default_pairs = []
    outer_heur_pairs = []
    outer_heur_guard_pairs = []
    fold_rows = []

    for outer_index, outer_table_set in enumerate(all_table_sets):
        outer_test_ids = sorted(table_set_queries[outer_table_set])
        outer_train_ids = sorted(query_id for query_id, item in state_bundle.items()
                                 if item["table_set"] != outer_table_set)
        # Results for the current outer table set are not loaded until after
        # config/guard selection and model retraining have both completed.
        outer_train_records = read_records_for(outer_train_ids, state_bundle)
        outer_train_sets = sorted({item["table_set"] for item in outer_train_records.values()})
        if len(outer_train_sets) != 10:
            raise RuntimeError(f"Outer fold {outer_table_set}: expected 10 training sets")
        train_heur_orders = read_heur_large_orders(outer_train_ids)

        selected = select_model_and_guard(
            outer_train_records, outer_train_sets, outer_index,
            configs=configs, filter_abstain=filter_abstain)
        heuristic_guard = select_heur_guard(outer_train_records, outer_train_sets, train_heur_orders)

        # Retrain the chosen policy using all ten outer-training table sets.
        config = selected["config"]
        outer_fit_records = (filter_abstain_training(outer_train_records)
                             if filter_abstain else outer_train_records)
        if not outer_fit_records:
            raise RuntimeError(f"No eligible outer training queries for {outer_table_set}")
        model, trainer = train_records(
            outer_fit_records, init=config["init"], epochs=config["epochs"],
            lr=LR, wd=config["wd"], ent=config["ent"],
            seed=SEED + 900000 + outer_index)

        # Only now expose the held-out measured outcomes and heuristic orders.
        outer_test_records = read_records_for(outer_test_ids, state_bundle)
        test_predictions = predict_group(model, outer_test_records)
        test_heur_orders = read_heur_large_orders(outer_test_ids)

        policy_fold_speeds = []
        heuristic_fold_speeds = []
        for query_id in outer_test_ids:
            option = test_predictions[query_id]["option"]
            policy_speed = guarded_speed(option["speedup"], option["cost_ratio"], selected["guard"])
            heur_option = option_for_order(outer_test_records[query_id], test_heur_orders[query_id])
            heur_speed = heur_option["speedup"]
            heur_guard_speed = guarded_speed(heur_speed, heur_option["cost_ratio"], heuristic_guard["guard"])
            outer_policy_pairs.append((query_id, policy_speed))
            outer_default_pairs.append((query_id, 1.0))
            outer_heur_pairs.append((query_id, heur_speed))
            outer_heur_guard_pairs.append((query_id, heur_guard_speed))
            policy_fold_speeds.append(policy_speed)
            heuristic_fold_speeds.append(heur_guard_speed)

        fold_rows.append({
            "table_set": outer_table_set,
            "queries": len(outer_test_ids),
            "training_queries": len(outer_fit_records),
            "excluded_training_queries": len(outer_train_records) - len(outer_fit_records),
            "config": config,
            "guard": selected["guard"],
            "inner_gm": selected["inner_gm"],
            "heur_guard": heuristic_guard["guard"],
            "heur_inner_gm": heuristic_guard["inner_gm"],
            "outer_gm": geometric_mean(policy_fold_speeds),
            "heur_guard_outer_gm": geometric_mean(heuristic_fold_speeds),
        })
        print(f"outer {outer_index + 1}/11 {outer_table_set}: chose {config['name']} "
              f"c={format_guard(selected['guard'])}; heur_large c={format_guard(heuristic_guard['guard'])}")

    # Noise and bootstrap summaries are deliberately computed after all nested
    # selections and outer scores have been fixed.
    default_cvs = load_default_cvs()
    template_by_query = {query_id: item["template_id"] for query_id, item in state_bundle.items()}
    methods = [
        ("Nested policy + nested cost guard", outer_policy_pairs),
        ("Default", outer_default_pairs),
        ("heur_large", outer_heur_pairs),
        ("heur_large + nested cost guard", outer_heur_guard_pairs),
    ]
    method_stats = {
        label: summarize(pairs, template_by_query, default_cvs)
        for label, pairs in methods
    }

    report_path = FILTERED_REPORT_PATH if filter_abstain else REPORT_PATH
    if filter_abstain:
        filtered_gm = method_stats["Nested policy + nested cost guard"]["gm"]
        comparison_note = (
            f"Filtered outer held-out GM: {filtered_gm:.4f}× versus the existing 1.0811× "
            f"(change {filtered_gm - 1.0811:+.4f}×; {((filtered_gm / 1.0811) - 1) * 100:+.2f}%)."
        )
        opening = [
            "# Filtered nested leave-one-table-set-out retraining", "",
            "Filter-abstain mode trains config B only (fresh, 300 epochs, wd=0, ent=0.01, lr=1e-2). A training query is kept only when at least one measured valid order has speedup ≥1.0 or equals the default plan. This filter is applied separately to each inner training fold and each outer training fold; inner validation and outer held-out queries remain unfiltered and are scored as available.",
            comparison_note,
        ]
    else:
        opening = ["# Nested leave-one-table-set-out retraining", ""]
    config_note = (
        "Only config B is considered; its guard is selected from the same c grid: 1.0, 1.05, 1.1, 1.2, 1.3, 1.5, or none."
        if filter_abstain else
        "Candidate A: 100 epochs, wd=1e-3, v2, ent=0; B: 300 epochs, wd=0, fresh, ent=0.01; lr=1e-2. Candidate guards: c=1.0, 1.05, 1.1, 1.2, 1.3, 1.5, or none."
    )
    report = opening + [
        "Each outer table set was excluded from inner config/guard selection and from final fold training. Outer order measurements and costs are loaded only after that fold's inner selection and model retraining are complete.",
        "Inner selection maximizes pooled guarded geometric-mean speedup. " + config_note,
        "Guard rule: veto the chosen hint when hinted/unhinted estimated cost exceeds c; use default with speedup 1.0. `heur_large` guard c is selected independently by the same inner pooled objective for each outer fold.",
        "", "## Pooled outer held-out results", "",
        "Query and template bootstrap intervals use 10,000 draws with `analyze_eval.ci_geom`. Noise-aware win/tie/loss uses `max(5%, 2 × default-plan CV)`.", "",
        "| Method | Queries | Geometric mean speedup | Query bootstrap 95% CI | Template bootstrap 95% CI | Noise-aware W/T/L | Worst slowdown |",
        "|---|---:|---:|---|---|---:|---:|",
    ]
    for label, _ in methods:
        stats = method_stats[label]
        report.append(
            f"| {label} | {stats['n']} | {stats['gm']:.4f}x | "
            f"[{stats['query_ci'][0]:.4f}, {stats['query_ci'][1]:.4f}] | "
            f"[{stats['template_ci'][0]:.4f}, {stats['template_ci'][1]:.4f}] | "
            f"{'/'.join(str(v) for v in stats['wtl'])} | {stats['worst_slowdown']:.4f}x |"
        )
    report += [
        "", "## Choices and outer-fold outcomes", "",
        "The inner GM columns are selection scores from the ten outer-training table sets only. Outer GM columns are reported after selection and retraining.", "",
        ("| Outer table set | Queries | Fit train queries | Excluded train queries | Chosen config | Chosen c | Inner policy GM | heur_large c | Inner heur GM | Outer policy GM | Outer heur+guard GM |"
         if filter_abstain else
         "| Outer table set | Queries | Chosen config | Chosen c | Inner policy GM | heur_large c | Inner heur GM | Outer policy GM | Outer heur+guard GM |"),
        ("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|"
         if filter_abstain else "|---|---:|---|---:|---:|---:|---:|---:|---:|"),
    ]
    for row in fold_rows:
        row_text = (
            f"| {row['table_set']} | {row['queries']} | "
            + (f"{row['training_queries']} | {row['excluded_training_queries']} | " if filter_abstain else "")
            + f"{row['config']['name']} (e={row['config']['epochs']}, wd={row['config']['wd']:g}, {row['config']['init']}, ent={row['config']['ent']:g}) | "
            f"{format_guard(row['guard'])} | {row['inner_gm']:.4f}x | "
            f"{format_guard(row['heur_guard'])} | {row['heur_inner_gm']:.4f}x | "
            f"{row['outer_gm']:.4f}x | {row['heur_guard_outer_gm']:.4f}x |"
        )
        report.append(row_text)
    report.append("")
    report_path.write_text("\n".join(report), encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--filter-abstain", action="store_true",
                        help="train config B only, filtering each model-training fold by available non-losing orders")
    args = parser.parse_args()
    run_nested_cv(filter_abstain=args.filter_abstain)
