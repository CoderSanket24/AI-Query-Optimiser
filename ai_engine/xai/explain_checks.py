from __future__ import annotations

import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

import argparse
import copy
import io
import math
import os
import random
import traceback
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
import torch
from captum.attr import GradientShap

from agent.ppo_agent import (
    ExplainableJoinOptimizer,
    PPOTrainer,
    _connected_candidates,
    _parse_join_graph,
)
from explain_shap import (
    ALL_TABLES,
    CASES,
    CONSTANT_INDICES,
    FEATURE_NAMES,
    HIDDEN_DIM,
    INPUT_DIM,
    SEED,
    VARYING_INDICES,
    set_seeds,
    shapley_values,
    spearman_correlation,
)

XAI_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_v1.pt"
SAMPLE_STATE_PATH = XAI_DIR / "sample_state.pt"
REPORT_PATH = XAI_DIR / "explain_checks_report.md"
GRADIENT_SHAP_SAMPLES = 200
STABILITY_RUNS = 20
RANDOMIZATION_RUNS = 30
NULL_MODEL_PAIRS = 30


def format_order(order):
    return " → ".join(order)


def greedy_order(model, state, aliases, join_conditions):
    adjacency = _parse_join_graph(aliases, join_conditions)
    with torch.no_grad():
        _, weights = model(state)
    remaining = list(aliases)
    placed = set()
    order = []
    for _ in aliases:
        choices = _connected_candidates(remaining, placed, adjacency)
        chosen = max(
            choices,
            key=lambda alias: (
                float(weights[aliases.index(alias)]),
                -aliases.index(alias),
            ),
        )
        order.append(chosen)
        remaining.remove(chosen)
        placed.add(chosen)
    return tuple(order)


def make_f_for_order(trainer, aliases, order, join_conditions, torch_module):
    def f_for_order(batch):
        scores = []
        for sample in batch:
            scores.append(
                trainer.sequence_log_prob(
                    sample, aliases, list(order), join_conditions
                )
            )
        return torch_module.stack(scores).reshape(-1)
    return f_for_order


def exact_feature_group_shap(f_for_order, input_state, baseline):
    coalition_values = {}
    varying_count = len(VARYING_INDICES)
    for coalition in range(1 << varying_count):
        masked = baseline.clone()
        for bit, feature_index in enumerate(VARYING_INDICES):
            if coalition & (1 << bit):
                masked[:, :, feature_index] = input_state[:, :, feature_index]
        with torch.no_grad():
            coalition_values[coalition] = float(f_for_order(masked)[0])
    values = shapley_values(varying_count, coalition_values)
    return {feature_index: value for feature_index, value in zip(VARYING_INDICES, values)}


def spearman_abs_shapley(left, right):
    return spearman_correlation(
        [abs(left[index]) for index in VARYING_INDICES],
        [abs(right[index]) for index in VARYING_INDICES],
    )


def mean_and_sample_sd(values, np_module):
    finite_values = np_module.asarray(values, dtype=float)
    finite_values = finite_values[np_module.isfinite(finite_values)]
    if finite_values.size == 0:
        return float("nan"), float("nan")
    mean = float(finite_values.mean())
    deviation = float(finite_values.std(ddof=1)) if finite_values.size > 1 else 0.0
    return mean, deviation


def evaluate_randomized_model(model, aliases, order, join_conditions,
                              input_state, baseline, trained_shap,
                              trained_log_probability):
    model.eval()
    trainer = PPOTrainer(model)
    function = make_f_for_order(trainer, aliases, order, join_conditions, torch)
    shapley = exact_feature_group_shap(function, input_state, baseline)
    with torch.no_grad():
        log_probability = float(function(input_state)[0])
    rho = spearman_abs_shapley(trained_shap, shapley)
    return rho, abs(rho), log_probability - trained_log_probability


def print_randomization_statistics(cascading, independent, null_correlations,
                                   np_module):
    print("\n### Model-randomization sanity test")
    print(f"{RANDOMIZATION_RUNS} deterministic random seeds per layer and reset mode; statistics use sample SD (ddof=1).")
    print("Cascading resets cumulative layers in order policy_head → attention_layer → feature_layer.")
    print("Independent resets start from the trained model and reinitialize only the named layer.")
    print("Spearman uses absolute feature-group Shapley ranks over the six varying features.")
    print("| Reset mode | Layer | Spearman mean ± SD | |Spearman| mean ± SD | Δ log π(order) mean ± SD |")
    print("|---|---|---:|---:|---:|")
    for mode, samples in (("Cascading", cascading), ("Independent", independent)):
        for layer_name in ("policy_head", "attention_layer", "feature_layer"):
            rho_values = [item[0] for item in samples[layer_name]]
            abs_rho_values = [item[1] for item in samples[layer_name]]
            log_changes = [item[2] for item in samples[layer_name]]
            rho_mean, rho_sd = mean_and_sample_sd(rho_values, np_module)
            abs_mean, abs_sd = mean_and_sample_sd(abs_rho_values, np_module)
            change_mean, change_sd = mean_and_sample_sd(log_changes, np_module)
            print(
                f"| {mode} | {layer_name} | {rho_mean:.6f} ± {rho_sd:.6f} | "
                f"{abs_mean:.6f} ± {abs_sd:.6f} | "
                f"{change_mean:+.8f} ± {change_sd:.8f} |"
            )
    null_mean, null_sd = mean_and_sample_sd(null_correlations, np_module)
    null_abs_mean, null_abs_sd = mean_and_sample_sd(
        [abs(value) for value in null_correlations], np_module
    )
    print("\nNull baseline: Shapley rank correlation between two independently randomized models.")
    print(f"Each model independently reinitializes all three layers; {NULL_MODEL_PAIRS} independent model pairs.")
    print(f"Signed Spearman mean ± SD: {null_mean:.6f} ± {null_sd:.6f}")
    print(f"Absolute Spearman mean ± SD: {null_abs_mean:.6f} ± {null_abs_sd:.6f}")


def explain_case(case, state, seven_table_state, mean_features, trained_model, np_module):
    aliases = case["aliases"]
    table_names = case["real_names"]
    join_conditions = case["join_conditions"]
    state = state.detach().clone().to(dtype=torch.float32, device="cpu")
    mean_features = mean_features.detach().clone().to(dtype=torch.float32, device="cpu")
    for feature_index in CONSTANT_INDICES:
        if float(torch.max(torch.abs(state[:, feature_index] - mean_features[feature_index]))) > 1e-6:
            raise AssertionError(
                f"{case['label']} has nonconstant {FEATURE_NAMES[feature_index]}"
            )
        state[:, feature_index] = mean_features[feature_index]
    input_state = state.unsqueeze(0)
    baseline = mean_features.reshape(1, 1, -1).expand_as(input_state).clone()
    trained_trainer = PPOTrainer(trained_model)
    order = greedy_order(trained_model, state, aliases, join_conditions)
    trained_f = make_f_for_order(
        trained_trainer, aliases, order, join_conditions, torch
    )
    with torch.no_grad():
        trained_log_probability = float(trained_f(input_state)[0])
    trained_shap = exact_feature_group_shap(trained_f, input_state, baseline)
    shap_rank = sorted(
        VARYING_INDICES,
        key=lambda index: (-abs(trained_shap[index]), index),
    )

    print(f"\n## {case['label']}")
    print(f"Query: {case['sql']}")
    print(f"Trained greedy order: {format_order(order)}")
    print("This trained order is held fixed for randomization, stability, and deletion log π scores.")
    print(f"Trained log π(order | x): {trained_log_probability:.12f}")
    print("Trained exact feature-group Shapley ranking:")
    print("| Rank | Feature | Shapley value | |Shapley| |")
    print("|---:|---|---:|---:|")
    for rank, feature_index in enumerate(shap_rank, start=1):
        value = trained_shap[feature_index]
        print(f"| {rank} | {FEATURE_NAMES[feature_index]} | {value:.10f} | {abs(value):.10f} |")

    layer_names = ("policy_head", "attention_layer", "feature_layer")
    cascading = {name: [] for name in layer_names}
    independent = {name: [] for name in layer_names}
    for run_index in range(RANDOMIZATION_RUNS):
        run_seed = SEED + 9100 + run_index
        cascading_model = copy.deepcopy(trained_model)
        torch.manual_seed(run_seed)
        for layer_name in layer_names:
            getattr(cascading_model, layer_name).reset_parameters()
            cascading[layer_name].append(
                evaluate_randomized_model(
                    cascading_model, aliases, order, join_conditions,
                    input_state, baseline, trained_shap, trained_log_probability,
                )
            )
        for layer_index, layer_name in enumerate(layer_names):
            independent_model = copy.deepcopy(trained_model)
            torch.manual_seed(run_seed + 1000 * (layer_index + 1))
            getattr(independent_model, layer_name).reset_parameters()
            independent[layer_name].append(
                evaluate_randomized_model(
                    independent_model, aliases, order, join_conditions,
                    input_state, baseline, trained_shap, trained_log_probability,
                )
            )

    null_correlations = []
    for pair_index in range(NULL_MODEL_PAIRS):
        pair_seed = SEED + 30000 + pair_index * 2
        randomized_models = []
        for model_seed in (pair_seed, pair_seed + 1):
            randomized_model = copy.deepcopy(trained_model)
            torch.manual_seed(model_seed)
            for layer_name in layer_names:
                getattr(randomized_model, layer_name).reset_parameters()
            randomized_models.append(randomized_model)
        first_shap = []
        for randomized_model in randomized_models:
            randomized_trainer = PPOTrainer(randomized_model)
            randomized_f = make_f_for_order(
                randomized_trainer, aliases, order, join_conditions, torch
            )
            first_shap.append(
                exact_feature_group_shap(randomized_f, input_state, baseline)
            )
        null_correlations.append(
            spearman_abs_shapley(first_shap[0], first_shap[1])
        )
    print_randomization_statistics(
        cascading, independent, null_correlations, np_module
    )

    print("\n### GradientShap seed stability")
    print(
        f"Captum GradientShap: {GRADIENT_SHAP_SAMPLES} samples/run, "
        "stdevs=0; feature score is |signed sum over table positions|."
    )
    seed_profiles = []
    for run_index in range(STABILITY_RUNS):
        local_seed = SEED + 1000 + run_index
        torch.manual_seed(local_seed)
        np_module.random.seed(local_seed)
        random.seed(local_seed)
        attribution = GradientShap(trained_f).attribute(
            input_state,
            baselines=baseline,
            n_samples=GRADIENT_SHAP_SAMPLES,
            stdevs=0.0,
        )
        signed_feature_totals = attribution.detach().cpu().numpy()[0].sum(axis=0)
        seed_profiles.append(
            [abs(float(signed_feature_totals[index])) for index in VARYING_INDICES]
        )
    seed_correlations = [
        spearman_correlation(seed_profiles[left], seed_profiles[right])
        for left in range(STABILITY_RUNS)
        for right in range(left + 1, STABILITY_RUNS)
    ]
    seed_tops = [
        VARYING_INDICES[max(range(len(VARYING_INDICES)), key=lambda index: profile[index])]
        for profile in seed_profiles
    ]
    seed_top_counts = Counter(FEATURE_NAMES[index] for index in seed_tops)
    print(f"Seeds: {STABILITY_RUNS}; pairwise comparisons: {len(seed_correlations)}")
    print(f"Mean pairwise Spearman: {float(np_module.nanmean(seed_correlations)):.8f}")
    print("Top-ranked feature counts: " + ", ".join(
        f"{name}={count}" for name, count in sorted(seed_top_counts.items())
    ))
    print(f"Distinct top-ranked features: {len(seed_top_counts)} of {len(VARYING_INDICES)}")

    print("\n### State-perturbation stability")
    print("Twenty independent Gaussian state perturbations; σ=1% of each feature's seven-table range; values clipped to observed ranges; constants frozen.")
    feature_min = seven_table_state.min(dim=0).values
    feature_max = seven_table_state.max(dim=0).values
    feature_range = feature_max - feature_min
    sigma = feature_range * 0.01
    perturbed_profiles = []
    for run_index in range(STABILITY_RUNS):
        local_seed = SEED + 2000 + run_index
        generator = torch.Generator(device="cpu").manual_seed(local_seed)
        noise = torch.randn(input_state.shape, generator=generator) * sigma.reshape(1, 1, -1)
        perturbed = torch.maximum(
            torch.minimum(input_state + noise, feature_max.reshape(1, 1, -1)),
            feature_min.reshape(1, 1, -1),
        )
        for feature_index in CONSTANT_INDICES:
            perturbed[:, :, feature_index] = baseline[:, :, feature_index]
        torch.manual_seed(local_seed + 5000)
        attribution = GradientShap(trained_f).attribute(
            perturbed,
            baselines=baseline,
            n_samples=GRADIENT_SHAP_SAMPLES,
            stdevs=0.0,
        )
        signed_feature_totals = attribution.detach().cpu().numpy()[0].sum(axis=0)
        perturbed_profiles.append(
            [abs(float(signed_feature_totals[index])) for index in VARYING_INDICES]
        )
    perturb_correlations = [
        spearman_correlation(perturbed_profiles[left], perturbed_profiles[right])
        for left in range(STABILITY_RUNS)
        for right in range(left + 1, STABILITY_RUNS)
    ]
    perturb_tops = [
        VARYING_INDICES[max(range(len(VARYING_INDICES)), key=lambda index: profile[index])]
        for profile in perturbed_profiles
    ]
    perturb_top_counts = Counter(FEATURE_NAMES[index] for index in perturb_tops)
    print(f"Perturbations: {STABILITY_RUNS}; pairwise comparisons: {len(perturb_correlations)}")
    print(f"Mean pairwise Spearman: {float(np_module.nanmean(perturb_correlations)):.8f}")
    print("Top-ranked feature counts: " + ", ".join(
        f"{name}={count}" for name, count in sorted(perturb_top_counts.items())
    ))
    print(f"Distinct top-ranked features: {len(perturb_top_counts)} of {len(VARYING_INDICES)}")

    print("\n### Shapley deletion test")
    print("Deletion replaces each selected feature jointly across all tables with its mean-baseline value.")
    print("Random reference averages 20 seeded feature permutations; values shown are log π(order | masked x).")
    random_generator = random.Random(SEED + 3000)
    random_orders = []
    for _ in range(STABILITY_RUNS):
        permutation = list(VARYING_INDICES)
        random_generator.shuffle(permutation)
        random_orders.append(permutation)
    deletion_rows = []
    for k in range(1, len(VARYING_INDICES) + 1):
        top_removed = shap_rank[:k]
        masked = input_state.clone()
        masked[:, :, top_removed] = baseline[:, :, top_removed]
        with torch.no_grad():
            shap_log_probability = float(trained_f(masked)[0])
        random_scores = []
        for permutation in random_orders:
            random_masked = input_state.clone()
            removed = permutation[:k]
            random_masked[:, :, removed] = baseline[:, :, removed]
            with torch.no_grad():
                random_scores.append(float(trained_f(random_masked)[0]))
        random_mean = float(np_module.mean(random_scores))
        random_std = float(np_module.std(random_scores, ddof=1))
        deletion_rows.append((k, shap_log_probability, random_mean, random_std))
    print("Shapley removal order: " + " → ".join(FEATURE_NAMES[index] for index in shap_rank))
    print("| k | Shapley-ranked log π | Random mean | Random SD (20 sets) |")
    print("|---:|---:|---:|---:|")
    for k, shap_score, random_mean, random_std in deletion_rows:
        print(f"| {k} | {shap_score:.12f} | {random_mean:.12f} | {random_std:.12f} |")


def run_demo():
    set_seeds(torch, np)
    checkpoint = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=True)
    trained_model = ExplainableJoinOptimizer(input_dim=INPUT_DIM, hidden_dim=HIDDEN_DIM)
    trainer = PPOTrainer(trained_model)
    trained_model.load_state_dict(checkpoint["model_state_dict"])
    trainer.train_count = int(checkpoint.get("train_count", 0))
    trainer.baseline = float(checkpoint.get("baseline", 0.0))
    trained_model.eval()

    print("# JoinSense explanation sanity and stability checks")
    print(f"Checkpoint train_count: {trainer.train_count} | baseline: {trainer.baseline:.8f}")
    print(f"Fixed base seed: {SEED}")
    print(f"State source: offline bundle ({SAMPLE_STATE_PATH})")
    print("No database access is performed.")

    bundle = torch.load(SAMPLE_STATE_PATH, map_location="cpu", weights_only=True)
    query_state = bundle["query_state"].to(dtype=torch.float32, device="cpu")
    seven_table_state = bundle["seven_table_state"].to(dtype=torch.float32, device="cpu")
    mean_features = bundle["mean_features"].to(dtype=torch.float32, device="cpu")
    if tuple(seven_table_state.shape) != (len(ALL_TABLES), INPUT_DIM):
        raise ValueError(
            f"Expected seven-table state shape ({len(ALL_TABLES)}, {INPUT_DIM}), "
            f"got {tuple(seven_table_state.shape)}"
        )

    four_indices = [ALL_TABLES.index(name) for name in CASES[1]["real_names"]]
    cases = [
        (CASES[0], query_state),
        (CASES[1], seven_table_state[four_indices]),
    ]
    for case, state in cases:
        explain_case(case, state, seven_table_state, mean_features, trained_model, np)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run model-randomization, attribution stability, and deletion checks."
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
