from __future__ import annotations

import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

import argparse
import io
import itertools
import math
import os
import random
import traceback
from contextlib import redirect_stderr, redirect_stdout

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

XAI_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_v1.pt"
SAMPLE_STATE_PATH = XAI_DIR / "sample_state.pt"
REPORT_PATH = XAI_DIR / "shap_report.md"

SEED = 20261026
INPUT_DIM = 11
HIDDEN_DIM = 32
ALL_TABLES = [
    "title", "cast_info", "movie_keyword", "movie_companies",
    "name", "keyword", "company_name",
]
FEATURE_NAMES = [
    "log_row_count",
    "log_page_count",
    "log_col_count",
    "log_index_count",
    "has_primary_key",
    "has_foreign_key",
    "log_table_size_bytes",
    "avg_row_width_norm",
    "row_density",
    "is_in_query",
    "row_growth_rate",
]
VARYING_INDICES = [0, 1, 2, 6, 7, 8]
CONSTANT_INDICES = [3, 4, 5, 9, 10]

CASES = [
    {
        "label": "Three-table query",
        "sql": "SELECT t.title, n.name FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN name n ON ci.person_id=n.id WHERE t.production_year=1990 LIMIT 10",
        "real_names": ["title", "cast_info", "name"],
        "aliases": ["t", "ci", "n"],
        "join_conditions": ["t,ci", "ci,n"],
        "offline_key": "query_state",
    },
    {
        "label": "Four-table query (T06 parameter example)",
        "sql": "SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=1990 AND t.kind_id=1",
        "real_names": ["title", "cast_info", "movie_keyword", "keyword"],
        "aliases": ["t", "ci", "mk", "k"],
        "join_conditions": ["t,ci", "t,mk", "mk,k"],
        "offline_key": None,
    },
]


def set_seeds(torch, np) -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)


def format_order(order) -> str:
    return " → ".join(order)


def shapley_values(player_count, coalition_values):
    values = []
    factorial = math.factorial
    denominator = factorial(player_count)
    for player in range(player_count):
        contribution = 0.0
        bit = 1 << player
        for coalition in range(1 << player_count):
            if coalition & bit:
                continue
            size = coalition.bit_count()
            weight = factorial(size) * factorial(player_count - size - 1) / denominator
            contribution += weight * (
                coalition_values[coalition | bit] - coalition_values[coalition]
            )
        values.append(contribution)
    return values


def rankdata(values):
    ordered = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        average_rank = ((start + 1) + end) / 2.0
        for position in range(start, end):
            ranks[ordered[position]] = average_rank
        start = end
    return ranks


def spearman_correlation(left, right):
    left_ranks = rankdata(left)
    right_ranks = rankdata(right)
    left_mean = sum(left_ranks) / len(left_ranks)
    right_mean = sum(right_ranks) / len(right_ranks)
    numerator = sum(
        (a - left_mean) * (b - right_mean)
        for a, b in zip(left_ranks, right_ranks)
    )
    left_norm = sum((a - left_mean) ** 2 for a in left_ranks)
    right_norm = sum((b - right_mean) ** 2 for b in right_ranks)
    if left_norm == 0.0 or right_norm == 0.0:
        return float("nan")
    return numerator / math.sqrt(left_norm * right_norm)


def print_connected_orders(trainer, state, aliases, join_conditions, torch):
    valid_orders = []
    for order in itertools.permutations(aliases):
        try:
            log_probability = trainer.sequence_log_prob(
                state, aliases, list(order), join_conditions
            )
            valid_orders.append((order, float(torch.exp(log_probability).detach())))
        except Exception as exc:
            print(f"Skipped {format_order(order)}: {type(exc).__name__}: {exc}")
    if not valid_orders:
        raise RuntimeError("No connected-prefix order was accepted by the policy")
    for order, probability in valid_orders:
        print(f"- [{format_order(order)}]: {probability:.12f}")
    probability_sum = sum(probability for _, probability in valid_orders)
    print(f"Probability sum over accepted orders: {probability_sum:.12f}")
    return valid_orders


def build_feature_coalitions(f_for_order, input_state, baseline, torch):
    coalition_values = {}
    for coalition in range(1 << len(VARYING_INDICES)):
        masked = baseline.clone()
        for bit, feature_index in enumerate(VARYING_INDICES):
            if coalition & (1 << bit):
                masked[:, :, feature_index] = input_state[:, :, feature_index]
        with torch.no_grad():
            coalition_values[coalition] = float(f_for_order(masked)[0])
    return coalition_values


def build_table_coalitions(f_for_order, input_state, baseline, table_count, torch):
    coalition_values = {}
    for coalition in range(1 << table_count):
        masked = baseline.clone()
        for table_index in range(table_count):
            if coalition & (1 << table_index):
                masked[:, table_index, :] = input_state[:, table_index, :]
        with torch.no_grad():
            coalition_values[coalition] = float(f_for_order(masked)[0])
    return coalition_values


def print_exact_shap(
    f_for_order, input_state, baseline, table_names, aliases, torch
):
    feature_values = build_feature_coalitions(
        f_for_order, input_state, baseline, torch
    )
    feature_players = shapley_values(len(VARYING_INDICES), feature_values)
    feature_attribution = {index: 0.0 for index in range(len(FEATURE_NAMES))}
    for index, value in zip(VARYING_INDICES, feature_players):
        feature_attribution[index] = value

    feature_sum = sum(feature_players)
    feature_difference = feature_values[(1 << len(VARYING_INDICES)) - 1] - feature_values[0]
    feature_error = feature_sum - feature_difference
    print("\n### Exact Shapley at feature-group level")
    print("Players: the six varying features, each changed jointly across all tables.")
    print(f"Coalitions evaluated: {len(feature_values)}")
    print("| Feature | Shapley value | |Shapley value| |")
    print("|---|---:|---:|")
    for index, feature in enumerate(FEATURE_NAMES):
        value = feature_attribution[index]
        marker = " (constant; zero by construction)" if index in CONSTANT_INDICES else ""
        print(f"| {feature}{marker} | {value:.12f} | {abs(value):.12f} |")
    print("Feature-group efficiency check:")
    print(f"- sum(Shapley values): {feature_sum:.12f}")
    print(f"- f(x) - f(mean baseline): {feature_difference:.12f}")
    print(f"- difference: {feature_error:.12g}")
    print(f"- within 1e-6: {'PASS' if abs(feature_error) <= 1e-6 else 'FAIL'}")

    table_values = build_table_coalitions(
        f_for_order, input_state, baseline, len(aliases), torch
    )
    table_players = shapley_values(len(aliases), table_values)
    table_sum = sum(table_players)
    table_difference = table_values[(1 << len(aliases)) - 1] - table_values[0]
    table_error = table_sum - table_difference
    print("\n### Exact Shapley at table level")
    print(f"Players: {len(aliases)} tables; coalitions evaluated: {len(table_values)}")
    print("| Table | Alias | Shapley value | |Shapley value| |")
    print("|---|---|---:|---:|")
    for table, alias, value in zip(table_names, aliases, table_players):
        print(f"| {table} | {alias} | {value:.12f} | {abs(value):.12f} |")
    print("Table-level efficiency check:")
    print(f"- sum(Shapley values): {table_sum:.12f}")
    print(f"- f(x) - f(mean baseline): {table_difference:.12f}")
    print(f"- difference: {table_error:.12g}")
    print(f"- within 1e-6: {'PASS' if abs(table_error) <= 1e-6 else 'FAIL'}")
    if abs(feature_error) > 1e-6 or abs(table_error) > 1e-6:
        raise AssertionError("Exact Shapley efficiency check exceeded 1e-6")
    return feature_attribution, table_players


def print_position_table(attributions, table_names, aliases, np, label):
    values = attributions.detach().cpu().numpy()[0]
    print(f"\n### {label} position attributions")
    print("| Table | " + " | ".join(FEATURE_NAMES) + " |")
    print("|---|" + "---:|" * len(FEATURE_NAMES))
    for table, alias, row in zip(table_names, aliases, values):
        print(
            f"| {table} ({alias}) | "
            + " | ".join(f"{float(value):.8f}" for value in row)
            + " |"
        )
    feature_totals = np.abs(values).sum(axis=0)
    table_totals = np.abs(values).sum(axis=1)
    print("\nPer-table totals of |attribution|:")
    for table, alias, total in zip(table_names, aliases, table_totals):
        print(f"- {table} ({alias}): {float(total):.10f}")
    print("\nPer-feature totals of |attribution|:")
    for feature, total in zip(FEATURE_NAMES, feature_totals):
        print(f"- {feature}: {float(total):.10f}")
    return feature_totals.tolist(), values, values.sum(axis=0).tolist(), values.sum(axis=1).tolist()


def explain_case(case, state, mean_features, trainer, torch, np):
    table_names = case["real_names"]
    aliases = case["aliases"]
    join_conditions = case["join_conditions"]
    state = state.detach().clone().to(dtype=torch.float32, device="cpu")
    max_constant_roundoff = 0.0
    for index in CONSTANT_INDICES:
        deviations = torch.abs(state[:, index] - mean_features[index])
        max_constant_roundoff = max(max_constant_roundoff, float(deviations.max()))
        if float(deviations.max()) > 1e-6:
            raise AssertionError(
                f"{FEATURE_NAMES[index]} is not constant relative to the mean baseline"
            )
        # The saved per-query vector and seven-table mean were rounded through
        # separate float32 reductions; align roundoff-level differences exactly.
        state[:, index] = mean_features[index]
    input_state = state.unsqueeze(0)
    baseline = mean_features.reshape(1, 1, -1).expand_as(input_state).clone()
    if tuple(state.shape) != (len(aliases), INPUT_DIM):
        raise ValueError(
            f"{case['label']}: expected state shape ({len(aliases)}, {INPUT_DIM}), "
            f"got {tuple(state.shape)}"
        )

    print(f"\n## {case['label']}")
    print(f"Query: {case['sql']}")
    print(f"Tables: {table_names}; aliases: {aliases}")
    print("Join conditions: " + ", ".join(join_conditions))
    print(
        "Constant-feature normalization: aligned roundoff to mean baseline; "
        f"maximum adjustment={max_constant_roundoff:.12g}."
    )
    print("\nConnected-prefix order probabilities:")
    valid_orders = print_connected_orders(
        trainer, state, aliases, join_conditions, torch
    )
    chosen_order, chosen_probability = max(valid_orders, key=lambda item: item[1])
    print(
        f"Explained order (most probable): {format_order(chosen_order)} "
        f"(π={chosen_probability:.12f})"
    )

    def f_for_order(batch):
        scores = []
        for sample in batch:
            scores.append(
                trainer.sequence_log_prob(
                    sample, aliases, list(chosen_order), join_conditions
                )
            )
        return torch.stack(scores).reshape(-1)

    with torch.no_grad():
        input_value = float(f_for_order(input_state)[0])
        baseline_value = float(f_for_order(baseline)[0])
    print(f"f(x): {input_value:.12f}")
    print(f"f(mean baseline): {baseline_value:.12f}")
    print(f"f(x) - f(mean baseline): {input_value - baseline_value:.12f}")

    for index in CONSTANT_INDICES:
        same = torch.equal(input_state[:, :, index], baseline[:, :, index])
        masked_value = input_state.clone()
        masked_value[:, :, index] = baseline[:, :, index]
        with torch.no_grad():
            masked_score = float(f_for_order(masked_value)[0])
        delta = masked_score - input_value
        print(
            f"Constant feature check {FEATURE_NAMES[index]}: "
            f"input==baseline={'PASS' if same else 'FAIL'}, "
            f"masking delta={delta:.12g}, "
            f"attribution=0.000000000000"
        )
        if not same or delta != 0.0:
            raise AssertionError(
                f"Expected constant feature {FEATURE_NAMES[index]} to equal its baseline"
            )

    feature_shap, table_shap = print_exact_shap(
        f_for_order, input_state, baseline, table_names, aliases, torch
    )

    from captum.attr import GradientShap, IntegratedGradients

    print("\n### Captum GradientShap cross-check (Monte Carlo variant of Integrated Gradients)")
    print("Baseline: seven-table mean vector; stdevs=0; n_samples=200.")
    gradient_shap = GradientShap(f_for_order).attribute(
        input_state,
        baselines=baseline,
        n_samples=200,
        stdevs=0.0,
    )
    gradient_totals, gradient_values, _, _ = print_position_table(
        gradient_shap, table_names, aliases, np, "GradientShap"
    )
    constant_position_max = max(
        abs(float(gradient_values[table_index, feature_index]))
        for table_index in range(len(table_names))
        for feature_index in CONSTANT_INDICES
    )
    print(
        "Five constant features exactly zero in GradientShap positions: "
        f"{'PASS' if constant_position_max == 0.0 else 'FAIL'} "
        f"(max |attribution|={constant_position_max:.12g})"
    )
    if constant_position_max != 0.0:
        raise AssertionError("GradientShap assigned a nonzero value to a constant feature")

    print("\n### Integrated Gradients comparison")
    print("Captum IntegratedGradients: mean baseline, n_steps=100.")
    integrated = IntegratedGradients(f_for_order).attribute(
        input_state, baselines=baseline, n_steps=100
    )
    ig_totals, ig_values, ig_signed_features, ig_signed_tables = print_position_table(
        integrated, table_names, aliases, np, "Integrated Gradients"
    )
    shap_features = [feature_shap[index] for index in VARYING_INDICES]
    ig_features = [ig_signed_features[index] for index in VARYING_INDICES]
    feature_differences = [abs(shap - ig) for shap, ig in zip(shap_features, ig_features)]
    feature_relative = [
        difference / max(abs(shap), 1e-12)
        for difference, shap in zip(feature_differences, shap_features)
    ]
    correlation = spearman_correlation(shap_features, ig_features)
    print("\n### Exact SHAP and net IG comparison")
    print("Feature comparison sums signed IG position attributions over tables and compares them with exact feature-group Shapley.")
    print("| Feature | Exact group SHAP | Signed IG sum | Absolute difference | Relative difference |")
    print("|---|---:|---:|---:|---:|")
    for feature_index, shap_value, ig_value, difference, relative in zip(
        VARYING_INDICES, shap_features, ig_features, feature_differences, feature_relative
    ):
        print(
            f"| {FEATURE_NAMES[feature_index]} | {shap_value:.10f} | "
            f"{ig_value:.10f} | {difference:.10f} | {relative:.6%} |"
        )
    print(f"Spearman correlation (six varying features): {correlation:.8f}")
    print(f"Maximum absolute difference: {max(feature_differences):.10f}")
    print(f"Maximum relative difference: {max(feature_relative):.6%} (denominator=max(|SHAP|, 1e-12))")

    table_differences = [
        abs(shap - ig) for shap, ig in zip(table_shap, ig_signed_tables)
    ]
    table_relative = [
        difference / max(abs(shap), 1e-12)
        for difference, shap in zip(table_differences, table_shap)
    ]
    table_correlation = spearman_correlation(table_shap, ig_signed_tables)
    print("\n### Exact table SHAP and net IG comparison")
    print("Table comparison sums signed IG attributions across all features for each table and compares them with exact table Shapley.")
    print("| Table | Alias | Exact table SHAP | Signed IG row sum | Absolute difference | Relative difference |")
    print("|---|---|---:|---:|---:|---:|")
    for table, alias, shap_value, ig_value, difference, relative in zip(
        table_names, aliases, table_shap, ig_signed_tables, table_differences, table_relative
    ):
        print(
            f"| {table} | {alias} | {shap_value:.10f} | {ig_value:.10f} | "
            f"{difference:.10f} | {relative:.6%} |"
        )
    print(f"Table-level Spearman correlation: {table_correlation:.8f}")
    print(f"Maximum absolute table difference: {max(table_differences):.10f}")
    print(f"Maximum relative table difference: {max(table_relative):.6%} (denominator=max(|SHAP|, 1e-12))")


def run_demo(args):
    import numpy as np
    import torch
    from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer

    set_seeds(torch, np)
    checkpoint = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=True)
    model = ExplainableJoinOptimizer(input_dim=INPUT_DIM, hidden_dim=HIDDEN_DIM)
    trainer = PPOTrainer(model)
    model.load_state_dict(checkpoint["model_state_dict"])
    trainer.train_count = int(checkpoint.get("train_count", 0))
    trainer.baseline = float(checkpoint.get("baseline", 0.0))
    model.eval()

    print(
        f"Checkpoint train_count: {trainer.train_count} | "
        f"baseline: {trainer.baseline:.8f}"
    )
    print("# Exact Shapley and GradientShap for the PPO join-order policy")
    print(f"Fixed random seed: {SEED}")
    print(f"State bundle: {SAMPLE_STATE_PATH.name}")
    if args.offline:
        bundle = torch.load(SAMPLE_STATE_PATH, map_location="cpu", weights_only=True)
        query_state = bundle["query_state"].to(dtype=torch.float32, device="cpu")
        table_state = bundle["seven_table_state"].to(dtype=torch.float32, device="cpu")
        mean_features = bundle["mean_features"].to(dtype=torch.float32, device="cpu")
        print(f"State source: offline bundle ({SAMPLE_STATE_PATH})")
    else:
        from vectorizer.schema_vectorizer import build_state_tensor

        query_state = build_state_tensor(CASES[0]["real_names"])
        table_state = build_state_tensor(ALL_TABLES)
        mean_features = table_state.mean(dim=0)
        print("State source: live PostgreSQL via build_state_tensor")

    query_state = query_state.detach().clone().to(dtype=torch.float32, device="cpu")
    table_state = table_state.detach().clone().to(dtype=torch.float32, device="cpu")
    mean_features = mean_features.detach().clone().to(dtype=torch.float32, device="cpu")
    if tuple(table_state.shape) != (len(ALL_TABLES), INPUT_DIM):
        raise ValueError(
            f"Expected seven-table state shape ({len(ALL_TABLES)}, {INPUT_DIM}), "
            f"got {tuple(table_state.shape)}"
        )

    print("\n## Seven-table mean feature vector")
    print("| Feature | Mean |")
    print("|---|---:|")
    for feature, value in zip(FEATURE_NAMES, mean_features):
        print(f"| {feature} | {float(value):.8f} |")

    four_names = CASES[1]["real_names"]
    table_indices = [ALL_TABLES.index(name) for name in four_names]
    four_table_state = table_state[table_indices]
    cases = [
        (CASES[0], query_state),
        (CASES[1], four_table_state),
    ]
    print("\nConstant features expected from the saved seven-table statistics: "
          + ", ".join(FEATURE_NAMES[index] for index in CONSTANT_INDICES))
    for case, state in cases:
        explain_case(case, state, mean_features, trainer, torch, np)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Exact Shapley and GradientShap demo for the JoinSense PPO policy."
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use the saved xai/sample_state.pt bundle instead of querying PostgreSQL.",
    )
    args = parser.parse_args()

    captured = io.StringIO()
    status = 0
    with redirect_stdout(captured), redirect_stderr(captured):
        try:
            run_demo(args)
        except Exception:
            status = 1
            if "Checkpoint train_count:" not in captured.getvalue():
                print(
                    "Checkpoint train_count: unavailable | baseline: unavailable "
                    "(run failed before checkpoint load)"
                )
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
