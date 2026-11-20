from __future__ import annotations

import itertools
import math
import sys
from collections import defaultdict
from pathlib import Path

import torch

sys.dont_write_bytecode = True
ENGINE_DIR = Path(__file__).resolve().parents[1]
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

from agent.ppo_agent import PPOTrainer
import analyze_eval
import run_eval as harness
from train import BASE_DIR, SEED, load_data, train_records

GRID = [(epochs, wd, init, ent)
        for epochs, wd, init, ent in itertools.product(
            (100, 300), (0.0, 1e-3), ("v2", "fresh"), (0.0, 0.01))]


def load_default_cvs():
    from collections import defaultdict
    import csv
    rows = list(csv.DictReader((EVAL_DIR / "results" / "raw.csv").open(newline="", encoding="utf-8")))
    default_runs = defaultdict(dict)
    for row in rows:
        if row.get("phase") != "measured" or row.get("arm") != "default" or not row.get("plan_fingerprint"):
            continue
        try:
            elapsed = float(row["exec_ms"])
        except (TypeError, ValueError):
            continue
        default_runs[row["query_id"]].setdefault((row["plan_fingerprint"], row.get("repeat", "")), elapsed)
    cvs = {}
    for query_id, values in default_runs.items():
        times = list(values.values())
        if len(times) > 1 and sum(times) != 0:
            mean = sum(times) / len(times)
            variance = sum((x - mean) ** 2 for x in times) / (len(times) - 1)
            cvs[query_id] = math.sqrt(variance) / mean
        else:
            cvs[query_id] = None
    return cvs


def greedy_order(model, item):
    trainer = PPOTrainer(model)
    return harness.order_for_agent(trainer, item["state"], item["aliases"],
                                   [tuple(edge) for edge in item["edges"]], True)


def option_for_order(item, order):
    wanted = " ".join(order)
    for option in item["orders"]:
        if " ".join(option["order"]) == wanted:
            return option
    raise RuntimeError(f"Greedy order {' '.join(order)} was not in the valid-order data for {item['query_id']}")


def summarize(pairs, query_meta, default_cvs, draws=10000):
    if not pairs:
        return {"n": 0, "gm": float("nan"), "q_ci": (float("nan"), float("nan")),
                "t_ci": None, "wtl": (0, 0, 0), "worst": float("nan"), "hinted": 0}
    logs = [math.log(max(speed, 1e-12)) for _, speed, _ in pairs]
    gm = math.exp(sum(logs) / len(logs))
    q_pairs = [(qid, speed) for qid, speed, _ in pairs]
    q_ci = analyze_eval.ci_geom(q_pairs, {qid: qid for qid, _ in q_pairs}, draws=draws)
    templates = {qid: query_meta[qid]["template_id"] for qid, _, _ in pairs}
    t_ci = analyze_eval.ci_geom(q_pairs, templates, draws=draws) if len(set(templates.values())) >= 8 else None
    wins = ties = losses = hinted = 0
    worst = 1.0
    for qid, speed, did_hint in pairs:
        hinted += int(did_hint)
        cv = default_cvs.get(qid)
        tie_band = max(0.05, 2 * cv) if cv is not None else 0.05
        if speed > 1 + tie_band:
            wins += 1
        elif speed < 1 / (1 + tie_band):
            losses += 1
        else:
            ties += 1
        worst = max(worst, 1 / max(speed, 1e-12))
    return {"n": len(pairs), "gm": gm, "q_ci": q_ci, "t_ci": t_ci,
            "wtl": (wins, ties, losses), "worst": worst, "hinted": hinted}


def policy_pairs(predictions, guard=None):
    pairs = []
    for query_id, prediction in predictions.items():
        order = prediction["option"]
        veto = guard is not None and order["cost_ratio"] is not None and order["cost_ratio"] > guard
        speed = 1.0 if veto else order["speedup"]
        pairs.append((query_id, speed, not veto))
    return pairs


def baseline_pairs(records, baseline, guard=None):
    pairs = []
    for query_id, item in records.items():
        if baseline == "default":
            pairs.append((query_id, 1.0, False))
            continue
        option = next((x for x in item["orders"] if x["order"] == item["heur_large_order"]), None)
        if option is None:
            raise RuntimeError(f"Missing heur_large order for {query_id}")
        veto = guard is not None and option["cost_ratio"] is not None and option["cost_ratio"] > guard
        pairs.append((query_id, 1.0 if veto else option["speedup"], not veto))
    return pairs


def prepare_records():
    records = load_data()
    # Attach raw fingerprint equality-derived speedups and planner heuristic orders.
    import csv
    dry_rows = list(csv.DictReader((EVAL_DIR / "results" / "dry_run.csv").open(newline="", encoding="utf-8")))
    for query_id, item in records.items():
        for option in item["orders"]:
            option["speedup"] = 1.0 if option["plan_equals_default"] else option["default_ms"] / option["median_ms"]
        heur_rows = [r for r in dry_rows if r.get("query_id") == query_id and r.get("arm") == "heur_large"
                     and r.get("hint_used", "").lower() == "true" and r.get("order")]
        if not heur_rows:
            raise RuntimeError(f"No hinted heur_large order in dry_run.csv for {query_id}")
        item["heur_large_order"] = heur_rows[0]["order"].split()
        option_for_order(item, item["heur_large_order"])
    return records


def run_cv():
    records = prepare_records()
    query_meta = {qid: {"template_id": item["template_id"], "table_set": item["table_set"]}
                  for qid, item in records.items()}
    default_cvs = load_default_cvs()
    groups = defaultdict(list)
    for qid, item in records.items():
        groups[item["table_set"]].append(qid)
    if len(groups) != 11:
        raise RuntimeError(f"Expected 11 table-set folds; found {len(groups)}")

    grid_results = []
    best_predictions_by_config = {}
    for config_index, (epochs, wd, init, ent) in enumerate(GRID):
        predictions = {}
        for fold_index, (held_set, held_query_ids) in enumerate(sorted(groups.items())):
            training = {qid: item for qid, item in records.items() if item["table_set"] != held_set}
            seed = SEED + config_index * 1000 + fold_index
            model, _ = train_records(training, init=init, epochs=epochs, lr=1e-2,
                                     wd=wd, ent=ent, seed=seed)
            for qid in held_query_ids:
                order = greedy_order(model, records[qid])
                chosen = option_for_order(records[qid], order)
                predictions[qid] = {"order": order, "option": chosen}
            print(f"CV {config_index + 1}/{len(GRID)}: {held_set} held out ({len(held_query_ids)} queries)")

        config = {"epochs": epochs, "wd": wd, "init": init, "ent": ent}
        best_predictions_by_config[(epochs, wd, init, ent)] = predictions
        for guard_name, guard in (("none", None), ("c=1.1", 1.1), ("c=1.3", 1.3)):
            pairs = policy_pairs(predictions, guard)
            stats = summarize(pairs, query_meta, default_cvs)
            grid_results.append({**config, "guard": guard_name, **stats})
        unguarded = summarize(policy_pairs(predictions), query_meta, default_cvs, draws=1000)
        print(f"Finished {config}: held-out GM={unguarded['gm']:.4f}")

    best_config = max(GRID, key=lambda config: summarize(
        policy_pairs(best_predictions_by_config[config]), query_meta, default_cvs, draws=1000)["gm"])
    best_predictions = best_predictions_by_config[best_config]

    # Full held-out comparison table, plus non-learned baselines.
    pooled_rows = []
    for row in grid_results:
        label = f"grid e={row['epochs']} wd={row['wd']:g} init={row['init']} ent={row['ent']:g}"
        pooled_rows.append({"method": label, **row})
    for label, guard in (("default", None), ("heur_large", None),
                         ("heur_large + guard c=1.1", 1.1), ("heur_large + guard c=1.3", 1.3)):
        is_default = label == "default"
        pairs = baseline_pairs(records, "default" if is_default else "heur_large", guard)
        pooled_rows.append({"method": label, "epochs": "", "wd": "", "init": "", "ent": "",
                            "guard": "baseline", **summarize(pairs, query_meta, default_cvs)})

    # Per-table-set performance of the best CV-selected configuration and baselines.
    per_set_rows = []
    for table_set, qids in sorted(groups.items()):
        for method, pairs_by_query in (
            ("best/un-guarded", policy_pairs(best_predictions)),
            ("best/guard-c=1.1", policy_pairs(best_predictions, 1.1)),
            ("best/guard-c=1.3", policy_pairs(best_predictions, 1.3)),
            ("default", baseline_pairs(records, "default")),
            ("heur_large", baseline_pairs(records, "heur_large")),
            ("heur_large+guard-c=1.1", baseline_pairs(records, "heur_large", 1.1)),
            ("heur_large+guard-c=1.3", baseline_pairs(records, "heur_large", 1.3)),
        ):
            subset = [(qid, speed, used) for qid, speed, used in pairs_by_query if qid in qids]
            stats = summarize(subset, query_meta, default_cvs, draws=1000)
            per_set_rows.append((table_set, method, stats))

    # Train the selected hyperparameters on all queries and save only under retrain/.
    epochs, wd, init, ent = best_config
    full_model, full_trainer = train_records(records, init=init, epochs=epochs, lr=1e-2,
                                             wd=wd, ent=ent, seed=SEED + 999999)
    checkpoint_path = BASE_DIR / "ppo_retrained.pt"
    torch.save({"model_state_dict": full_model.state_dict(),
                "baseline": 0.0,
                "train_count": len(records) * epochs,
                "config": {"epochs": epochs, "lr": 1e-2, "wd": wd, "init": init, "ent": ent}},
               checkpoint_path)
    in_sample = []
    for qid, item in records.items():
        order = greedy_order(full_model, item)
        selected = option_for_order(item, order)
        in_sample.append((qid, item["table_set"], " ".join(order), selected["speedup"]))

    best_key = best_config
    best_stat = summarize(policy_pairs(best_predictions), query_meta, default_cvs)
    report = [
        "# Offline join-order retraining experiment", "",
        "All policy scores below are grouped leave-one-table-set-out held-out results. The hyperparameter grid was selected on these same held-out results, so the marked best row is optimistic and is not an independent estimate.",
        "Reward is `clip(ln(default_ms / median_ms), -3, 3)`; orders fingerprint-equal to the unhinted plan receive exactly 0 reward and 1.0 speedup. Inputs are read from `eval/results/raw.csv` and `dry_run.csv`; neither was modified.",
        "", f"Table-set folds: {len(groups)}; queries: {len(records)}. Best configuration (optimistic): epochs={epochs}, wd={wd:g}, init={init}, ent={ent:g}, lr=0.01.",
        f"Best unguarded pooled held-out geometric mean speedup: {best_stat['gm']:.4f}x.",
        f"Saved full-data retraining weights to `{checkpoint_path.name}` only.", "",
        "## Pooled held-out grid and baselines", "",
        "Query bootstrap and template-cluster bootstrap use 10,000 draws (the same procedure as `analyze_eval.py`). Noise-aware ties use `max(5%, 2 × default-plan CV)`. Worst slowdown is the maximum of 1 and inverse per-query speedup.", "",
        "| Method | Epochs | WD | Init | Ent | Guard | Hint count | GM speedup | Query bootstrap 95% CI | Template bootstrap 95% CI | W/T/L | Worst slowdown |",
        "|---|---:|---:|---|---:|---|---:|---:|---|---|---:|---:|",
    ]
    for row in pooled_rows:
        tpl_ci = "n/a" if row["t_ci"] is None else f"[{row['t_ci'][0]:.4f}, {row['t_ci'][1]:.4f}]"
        is_best = (
            row.get("method", "").startswith("grid ")
            and row.get("epochs") == best_key[0]
            and row.get("wd") == best_key[1]
            and row.get("init") == best_key[2]
            and row.get("ent") == best_key[3]
            and row.get("guard") == "none"
        )
        marker = " **BEST (optimistic)**" if is_best else ""
        report.append(f"| {row['method']}{marker} | {row.get('epochs','')} | {row.get('wd','')} | {row.get('init','')} | {row.get('ent','')} | {row.get('guard','')} | {row['hinted']} | {row['gm']:.4f} | [{row['q_ci'][0]:.4f}, {row['q_ci'][1]:.4f}] | {tpl_ci} | {'/'.join(str(x) for x in row['wtl'])} | {row['worst']:.4f}x |")
    report += ["", "## Best configuration and baselines by table set", "",
               "The `best` rows refer to the single grid-selected configuration above; all results are held out by table set.", "",
               "| Table set | Method | Queries | GM speedup | Noise-aware W/T/L | Worst slowdown |", "|---|---|---:|---:|---:|---:|"]
    for table_set, method, stats in per_set_rows:
        report.append(f"| {table_set} | {method} | {stats['n']} | {stats['gm']:.4f} | {'/'.join(str(x) for x in stats['wtl'])} | {stats['worst']:.4f}x |")
    report += ["", "## In-sample greedy orders after full-data training", "",
               "These orders are training-set outputs, not generalization results.", "",
               "| Query | Table set | Greedy order | Measured speedup vs default |", "|---|---|---|---:|"]
    for qid, table_set, order, speedup in in_sample:
        report.append(f"| {qid} | {table_set} | {order} | {speedup:.4f}x |")
    report.append("")
    report_path = BASE_DIR / "retrain_report.md"
    report_path.write_text("\n".join(report), encoding="utf-8")

    print(f"Best configuration (optimistic): epochs={epochs}, wd={wd:g}, init={init}, ent={ent:g}")
    print(f"Pooled unguarded held-out GM={best_stat['gm']:.4f}; saved {checkpoint_path}")
    print(report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    run_cv()
