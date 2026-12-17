"""Fine-tune a separate JOB PPO candidate from repeated execution feedback.

This is an in-sample experiment. It does not change the serving checkpoint.
Timeout comparisons use the configured timeout as a conservative lower bound
for the slower arm; timed-out candidates receive a clipped negative reward.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

import torch

from benchmarks.job.job_pipeline import ENGINE_DIR, FEATURE_NAMES, load_model


RESULTS = Path(__file__).resolve().parent / "results"
CHECKPOINTS = ENGINE_DIR / "checkpoints"
SOURCE_ROWS = RESULTS / "job_initial.csv"
BASELINE_EVAL = RESULTS / "job_candidate_eval_83x3.csv"
TIMEOUT_EVAL = RESULTS / "job_timeout_extended_120s_3runs.csv"
NEAR_GUARD_EVAL = RESULTS / "job_timeout_near_guard_120s_3runs.csv"
PLAN_DIAGNOSTICS = RESULTS / "job_plan_diagnostics_120s.json"
INPUT_CHECKPOINT = CHECKPOINTS / "ppo_checkpoint_JOB_12f_candidate.pt"
FEEDBACK_IDS = ("8a", "8b", "9a", "19a", "19b", "25a")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def medians_for_pair(rows: list[dict[str, str]], query_id: str,
                     baseline_arm: str, candidate_arm: str) -> tuple[float, float, int]:
    by_repeat: dict[str, dict[str, dict[str, str]]] = {}
    for row in rows:
        if row["query_id"] == query_id:
            by_repeat.setdefault(row["repeat"], {})[row["arm"]] = row
    baseline_times: list[float] = []
    candidate_times: list[float] = []
    timeout_cap = 0.0
    for arms in by_repeat.values():
        base, candidate = arms.get(baseline_arm), arms.get(candidate_arm)
        if not base or not candidate:
            continue
        timeout_cap = max(timeout_cap, float(base.get("timeout_cap_ms") or 0))
        if base.get("execution_ms") and candidate.get("execution_ms"):
            baseline_times.append(float(base["execution_ms"]))
            candidate_times.append(float(candidate["execution_ms"]))
        elif base.get("timeout", "").lower() == "true" and candidate.get("execution_ms"):
            # The baseline is known to be slower than the statement timeout.
            baseline_times.append(float(base.get("timeout_cap_ms") or 0))
            candidate_times.append(float(candidate["execution_ms"]))
    if not baseline_times or not candidate_times:
        raise RuntimeError(f"No usable paired execution data for JOB {query_id}")
    return statistics.median(baseline_times), statistics.median(candidate_times), int(timeout_cap)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New, offline feedback checkpoint")
    output = parser.parse_args().output
    metadata = output.with_suffix(".feedback.json")
    if output.exists() or metadata.exists():
        raise FileExistsError("Refusing to replace a feedback checkpoint or its report")
    output.parent.mkdir(parents=True, exist_ok=True)
    source_rows = read_csv(SOURCE_ROWS)
    state_by_query = {}
    for row in source_rows:
        if row["query_id"] in FEEDBACK_IDS and "policy_sample" in row["arm"].split("+"):
            state_by_query[row["query_id"]] = row
    if set(state_by_query) != set(FEEDBACK_IDS):
        raise RuntimeError("The initial JOB collection is missing one or more feedback query states")

    baseline_rows = read_csv(BASELINE_EVAL)
    timeout_rows = read_csv(TIMEOUT_EVAL)
    near_guard_rows = read_csv(NEAR_GUARD_EVAL)
    diagnostic_rows = json.loads(PLAN_DIAGNOSTICS.read_text(encoding="utf-8"))

    model, trainer = load_model(INPUT_CHECKPOINT)
    experiences = []
    feedback_report = []
    source_paths = [SOURCE_ROWS, BASELINE_EVAL, TIMEOUT_EVAL,
                    NEAR_GUARD_EVAL, PLAN_DIAGNOSTICS]

    for query_id in FEEDBACK_IDS:
        state_row = state_by_query[query_id]
        state = torch.tensor(json.loads(state_row["state_json"]), dtype=torch.float32)
        aliases = json.loads(state_row["aliases_json"])
        edges = [f"{a},{b}" for a, b in json.loads(state_row["edges_json"])]
        chosen_order, log_prob_old = trainer.greedy_action(state, aliases, edges)
        recorded_orders = []

        if query_id == "8a":
            eval_rows = [r for r in baseline_rows if r["query_id"] == query_id]
            recorded_orders.extend(r["order"] for r in eval_rows if r["arm"] == "policy_greedy")
            plan_record = next(r for r in diagnostic_rows
                               if r["query_id"] == query_id and r["arm"] == "policy_greedy")
            recorded_orders.append(" ".join(plan_record["candidate_order"]))
            if sum(r["timeout"] == "True" for r in eval_rows if r["arm"] == "policy_greedy") < 2:
                raise RuntimeError("Missing repeated candidate timeout evidence for 8a")
            reward = -3.0
            baseline_ms = statistics.median(float(r["execution_ms"]) for r in eval_rows
                                            if r["arm"] == "postgres_default")
            candidate_ms = float(plan_record["timeout_cap_ms"])
            source = "candidate timeout penalty"
        elif query_id == "8b":
            eval_rows = [r for r in baseline_rows if r["query_id"] == query_id]
            baseline_ms, candidate_ms, _ = medians_for_pair(
                eval_rows, query_id, "postgres_default", "policy_greedy"
            )
            recorded_orders.extend(r["order"] for r in eval_rows if r["arm"] == "policy_greedy")
            reward = max(-3.0, min(3.0, math.log(baseline_ms / candidate_ms)))
            source = BASELINE_EVAL.relative_to(ENGINE_DIR).as_posix()
        elif query_id in {"9a", "19a", "19b"}:
            baseline_ms, candidate_ms, _ = medians_for_pair(
                timeout_rows, query_id, "postgres_default", "policy_greedy"
            )
            recorded_orders.extend(r["candidate_order"] for r in timeout_rows
                                   if r["query_id"] == query_id)
            reward = max(-3.0, min(3.0, math.log(baseline_ms / candidate_ms)))
            source = TIMEOUT_EVAL.relative_to(ENGINE_DIR).as_posix()
        else:  # 25a: near the cost-guard boundary, measured separately.
            baseline_ms, candidate_ms, _ = medians_for_pair(
                near_guard_rows, query_id, "postgres_default", "policy_greedy"
            )
            recorded_orders.extend(r["candidate_order"] for r in near_guard_rows
                                   if r["query_id"] == query_id)
            reward = max(-3.0, min(3.0, math.log(baseline_ms / candidate_ms)))
            source = NEAR_GUARD_EVAL.relative_to(ENGINE_DIR).as_posix()

        if any(order != " ".join(chosen_order) for order in recorded_orders):
            raise RuntimeError(f"Measured action for JOB {query_id} differs from the candidate checkpoint")
        experiences.append({
            "state_tensor": state,
            "aliases": aliases,
            "chosen_order": chosen_order,
            "join_conditions": edges,
            "log_prob_old": log_prob_old,
            "reward": reward,
        })
        feedback_report.append({
            "query_id": query_id,
            "order": chosen_order,
            "baseline_median_or_lower_bound_ms": baseline_ms,
            "candidate_median_or_timeout_bound_ms": candidate_ms,
            "reward": reward,
            "measurement_source": source,
        })

    trainer.train_batch(experiences)
    source_hashes = {str(p.name): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in source_paths}
    payload = {
        "model_state_dict": model.state_dict(),
        "config": {
            "algorithm": "PPO clipped feedback refinement",
            "input_dim": len(FEATURE_NAMES),
            "hidden_dim": 32,
            "ppo_epochs": trainer.PPO_EPOCHS,
            "guard_ratio": 1.24,
            "base_checkpoint": INPUT_CHECKPOINT.name,
        },
        "feature_schema": FEATURE_NAMES,
        "training_workload": "JOB measured feedback refinement; in-sample diagnostic",
        "training_query_count": len(experiences),
        "training_experience_count": len(experiences),
        "feedback_source_sha256": source_hashes,
    }
    with output.open("xb") as stream:
        torch.save(payload, stream)
    report = {
        "input_checkpoint": INPUT_CHECKPOINT.relative_to(ENGINE_DIR).as_posix(),
        "output_checkpoint": output.name,
        "in_sample_feedback": True,
        "experiences": feedback_report,
        "note": "Timeout-derived rewards use a conservative cap bound; this candidate requires independent evaluation before promotion.",
    }
    metadata.write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
