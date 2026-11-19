from __future__ import annotations

import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

import argparse
import io
import math
import os
import random
import traceback
from contextlib import redirect_stderr, redirect_stdout

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import torch
import torch.nn.functional as F

from agent.ppo_agent import (
    ExplainableJoinOptimizer,
    PPOTrainer,
    _connected_candidates,
    _parse_join_graph,
)
from vectorizer.schema_vectorizer import _build_feature_vector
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
)

XAI_DIR = Path(__file__).resolve().parent
CHECKPOINT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_v1.pt"
SAMPLE_STATE_PATH = XAI_DIR / "sample_state.pt"
REPORT_PATH = XAI_DIR / "counterfactual_report.md"

LOG_MAXIMUMS = {
    0: ("equivalent row count", 4e7),
    1: ("equivalent page count", 3e5),
    2: ("equivalent column count", 20),
    3: ("equivalent index count", 10),
    6: ("equivalent table size (bytes)", 2.5e9),
    7: ("equivalent average row width (bytes/row)", 2000),
}
ROW_DENSITY_MAX = 500.0
GRID_STEPS = 257
BISECTION_STEPS = 48
ADAM_STEPS = 500
ADAM_LR = 0.01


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


def greedy_orders_for_batch(model, states, aliases, join_conditions):
    adjacency = _parse_join_graph(aliases, join_conditions)
    with torch.no_grad():
        features = F.relu(model.feature_layer(states))
        scores = model.attention_layer(features).squeeze(-1)
        weights = torch.softmax(scores, dim=1)
    orders = []
    for row in weights:
        remaining = list(aliases)
        placed = set()
        order = []
        for _ in aliases:
            choices = _connected_candidates(remaining, placed, adjacency)
            chosen = max(
                choices,
                key=lambda alias: (
                    float(row[aliases.index(alias)]),
                    -aliases.index(alias),
                ),
            )
            order.append(chosen)
            remaining.remove(chosen)
            placed.add(chosen)
        orders.append(tuple(order))
    return orders


def greedy_orders_for_batch(model, states, aliases, join_conditions):
    adjacency = _parse_join_graph(aliases, join_conditions)
    with torch.no_grad():
        features = F.relu(model.feature_layer(states))
        scores = model.attention_layer(features).squeeze(-1)
        weights = torch.softmax(scores, dim=1)
    orders = []
    for row in weights:
        remaining = list(aliases)
        placed = set()
        order = []
        for _ in aliases:
            choices = _connected_candidates(remaining, placed, adjacency)
            chosen = max(
                choices,
                key=lambda alias: (
                    float(row[aliases.index(alias)]),
                    -aliases.index(alias),
                ),
            )
            order.append(chosen)
            remaining.remove(chosen)
            placed.add(chosen)
        orders.append(tuple(order))
    return orders


def order_candidates(aliases, join_conditions, baseline_order):
    adjacency = _parse_join_graph(aliases, join_conditions)
    remaining = list(aliases)
    placed = set()
    targets = []
    for step, chosen in enumerate(baseline_order):
        choices = _connected_candidates(remaining, placed, adjacency)
        for alternative in choices:
            if alternative != chosen:
                targets.append((step, chosen, alternative))
        remaining.remove(chosen)
        placed.add(chosen)
    return targets


def bisect_first_flip(model, state, table_index, feature_index, endpoint,
                      baseline_order, aliases, join_conditions, start_value):
    same_value = float(start_value)
    flip_value = float(endpoint)
    if same_value == flip_value:
        return None
    values = torch.linspace(same_value, flip_value, GRID_STEPS + 1)[1:]
    candidate_states = state.unsqueeze(0).repeat(len(values), 1, 1)
    candidate_states[:, table_index, feature_index] = values
    orders = greedy_orders_for_batch(model, candidate_states, aliases, join_conditions)

    last_same = same_value
    first_flip = None
    for value, order in zip(values.tolist(), orders):
        if order != baseline_order:
            first_flip = float(value)
            break
        last_same = float(value)
    if first_flip is None:
        return None

    for _ in range(BISECTION_STEPS):
        midpoint = (last_same + first_flip) / 2.0
        if midpoint == last_same or midpoint == first_flip:
            break
        candidate = state.clone()
        candidate[table_index, feature_index] = midpoint
        if greedy_order(model, candidate, aliases, join_conditions) == baseline_order:
            last_same = midpoint
        else:
            first_flip = midpoint

    counterfactual = state.clone()
    counterfactual[table_index, feature_index] = first_flip
    changed_order = greedy_order(model, counterfactual, aliases, join_conditions)
    if changed_order == baseline_order:
        return None
    return {
        "state": counterfactual,
        "order": changed_order,
        "table_index": table_index,
        "feature_index": feature_index,
        "normalized_delta": abs(first_flip - start_value),
        "normalized_from": float(start_value),
        "normalized_to": first_flip,
        "endpoint": endpoint,
    }


def find_single_position_counterfactual(model, state, lower, upper, aliases,
                                        join_conditions, baseline_order):
    candidates = []
    for table_index in range(len(aliases)):
        for feature_index in VARYING_INDICES:
            original = float(state[table_index, feature_index])
            for endpoint in (
                float(lower[table_index, feature_index]),
                float(upper[table_index, feature_index]),
            ):
                candidate = bisect_first_flip(
                    model,
                    state,
                    table_index,
                    feature_index,
                    endpoint,
                    baseline_order,
                    aliases,
                    join_conditions,
                    original,
                )
                if candidate is not None:
                    candidates.append(candidate)
    if not candidates:
        return None
    return min(candidates, key=lambda item: item["normalized_delta"])


def first_flip_on_segment(model, origin, destination, aliases, join_conditions,
                          baseline_order):
    fractions = torch.linspace(0.0, 1.0, GRID_STEPS + 1)[1:]
    candidate_states = torch.stack(
        [origin + float(fraction) * (destination - origin) for fraction in fractions]
    )
    orders = greedy_orders_for_batch(model, candidate_states, aliases, join_conditions)
    last_same = 0.0
    first_flip = None
    for fraction, order in zip(fractions.tolist(), orders):
        if order != baseline_order:
            first_flip = float(fraction)
            break
        last_same = float(fraction)
    if first_flip is None:
        return None

    for _ in range(BISECTION_STEPS):
        midpoint = (last_same + first_flip) / 2.0
        if midpoint == last_same or midpoint == first_flip:
            break
        candidate = origin + midpoint * (destination - origin)
        if greedy_order(model, candidate, aliases, join_conditions) == baseline_order:
            last_same = midpoint
        else:
            first_flip = midpoint
    result = origin + first_flip * (destination - origin)
    result_order = greedy_order(model, result, aliases, join_conditions)
    if result_order == baseline_order:
        return None
    return result, result_order


def gradient_counterfactual_for_target(
    model, state, lower, upper, aliases, join_conditions, baseline_order,
    target, initial_state=None, search_steps=ADAM_STEPS,
):
    _, chosen_alias, alternative_alias = target
    alias_indices = {alias: index for index, alias in enumerate(aliases)}
    chosen_index = alias_indices[chosen_alias]
    alternative_index = alias_indices[alternative_alias]
    variable_mask = torch.zeros_like(state)
    variable_mask[:, VARYING_INDICES] = 1.0
    start_state = state if initial_state is None else initial_state
    candidate = torch.nn.Parameter(start_state.detach().clone())
    optimizer = torch.optim.Adam([candidate], lr=ADAM_LR)
    best = None

    if greedy_order(model, candidate.detach(), aliases, join_conditions) != baseline_order:
        refined = first_flip_on_segment(
            model,
            state,
            candidate.detach(),
            aliases,
            join_conditions,
            baseline_order,
        )
        if refined is not None:
            refined_state, changed_order = refined
            best = {
                "state": refined_state.detach().clone(),
                "order": changed_order,
                "l1": float(torch.abs(refined_state - state).sum()),
                "target": target,
                "steps": 0,
            }

    for step in range(search_steps):
        optimizer.zero_grad()
        features = F.relu(model.feature_layer(candidate))
        score = model.attention_layer(features).squeeze(-1)
        margin = score[alternative_index] - score[chosen_index]
        l1_change = torch.abs(candidate - state).sum()
        margin_penalty = 5.0 * 0.05 * F.softplus((1e-3 - margin) / 0.05)
        loss = l1_change + margin_penalty
        loss.backward()
        candidate.grad.mul_(variable_mask)
        optimizer.step()
        with torch.no_grad():
            candidate.copy_(torch.maximum(torch.minimum(candidate, upper), lower))
            candidate[:, CONSTANT_INDICES] = state[:, CONSTANT_INDICES]

        if step % 5 == 0 or step == search_steps - 1:
            if greedy_order(model, candidate.detach(), aliases, join_conditions) != baseline_order:
                refined = first_flip_on_segment(
                    model,
                    state,
                    candidate.detach(),
                    aliases,
                    join_conditions,
                    baseline_order,
                )
                if refined is not None:
                    refined_state, changed_order = refined
                    distance = float(torch.abs(refined_state - state).sum())
                    if best is None or distance < best["l1"]:
                        best = {
                            "state": refined_state.detach().clone(),
                            "order": changed_order,
                            "l1": distance,
                            "target": target,
                            "steps": step + 1,
                        }
    return best


def find_gradient_counterfactual(model, state, lower, upper, aliases,
                                 join_conditions, baseline_order, single_seed=None):
    candidates = []
    seed_target = None
    if single_seed is not None:
        changed_order = single_seed["order"]
        first_changed_step = next(
            index for index, (before, after) in enumerate(
                zip(baseline_order, changed_order)
            ) if before != after
        )
        seed_target = (
            first_changed_step,
            baseline_order[first_changed_step],
            changed_order[first_changed_step],
        )
    for target in order_candidates(aliases, join_conditions, baseline_order):
        result = gradient_counterfactual_for_target(
            model,
            state,
            lower,
            upper,
            aliases,
            join_conditions,
            baseline_order,
            target,
            initial_state=(single_seed["state"] if target == seed_target else None)
            if single_seed is not None else None,
        )
        if result is not None:
            candidates.append(result)
    if not candidates:
        return None
    return min(candidates, key=lambda item: item["l1"])


def inverse_normalized_feature(feature_index, value):
    if feature_index in LOG_MAXIMUMS:
        label, maximum = LOG_MAXIMUMS[feature_index]
        real_value = math.expm1(float(value) * math.log1p(maximum))
        return label, real_value
    if feature_index == 8:
        return "equivalent rows per page", float(value) * ROW_DENSITY_MAX
    raise ValueError(f"No real-unit inverse for varying feature {feature_index}")


def format_real(feature_index, normalized_value):
    label, real_value = inverse_normalized_feature(feature_index, normalized_value)
    if feature_index in (0, 1, 2, 6):
        value_text = f"{real_value:,.2f}"
    else:
        value_text = f"{real_value:,.4f}"
    return f"{value_text} {label}"


def print_change_details(result, state, table_names, aliases, label, np):
    if result is None:
        print(f"{label}: no valid order-flipping counterfactual found within the observed bounds.")
        return
    candidate = result["state"]
    delta = candidate - state
    positions = [
        (table_index, feature_index)
        for table_index in range(len(table_names))
        for feature_index in VARYING_INDICES
        if abs(float(delta[table_index, feature_index])) > 1e-6
    ]
    valid = tuple(result["order"]) != tuple(result.get("baseline_order", ()))
    print(f"\n### {label}")
    print(f"Validity: {'PASS (greedy order flipped)' if valid else 'FAIL'}")
    print(f"Greedy order: {format_order(result['baseline_order'])}")
    print(f"Counterfactual order: {format_order(result['order'])}")
    print(f"Changed table-feature positions: {len(positions)}")
    if "l1" in result:
        print(f"Normalized-state L1 change: {result['l1']:.10f}")
        if result["steps"] == 0:
            print("Adam did not improve the validated single-position bisection seed.")
        else:
            print(f"Adam target choice: step={result['target'][0] + 1}, "
                  f"{result['target'][1]} → {result['target'][2]}; "
                  f"iterations={result['steps']} (best valid checkpoint)")
    else:
        print(f"Normalized-state L1 change: {result['normalized_delta']:.10f}")
    if not positions:
        print("No varying position exceeded the 1e-6 reporting threshold.")
    else:
        print("| Table | Alias | Feature | State before | State after | |Δ state| | Real units before | Real units after | |Δ real units| |")
        print("|---|---|---|---:|---:|---:|---|---|---:|")
        for table_index, feature_index in positions:
            before = float(state[table_index, feature_index])
            after = float(candidate[table_index, feature_index])
            before_label, before_real = inverse_normalized_feature(feature_index, before)
            _, after_real = inverse_normalized_feature(feature_index, after)
            print(
                f"| {table_names[table_index]} | {aliases[table_index]} | "
                f"{FEATURE_NAMES[feature_index]} | {before:.8f} | {after:.8f} | "
                f"{abs(after - before):.8f} | {format_real(feature_index, before)} | "
                f"{format_real(feature_index, after)} | {abs(after_real - before_real):,.4f} {before_label} |"
            )
    if "table_index" in result:
        index = result["table_index"]
        feature_index = result["feature_index"]
        print(
            "Single-position result: "
            f"{table_names[index]} ({aliases[index]}) / {FEATURE_NAMES[feature_index]} "
            f"clipped range [{float(result['endpoint']):.8f} bound, "
            f"{float(result['normalized_from']):.8f} input] search direction; "
            f"real change {format_real(feature_index, result['normalized_from'])} → "
            f"{format_real(feature_index, result['normalized_to'])}."
        )
    if not valid:
        raise AssertionError(f"{label} reported a result that did not flip the order")


def recover_primitive_statistics(state):
    return {
        "row_count": inverse_normalized_feature(0, float(state[0]))[1],
        "page_count": inverse_normalized_feature(1, float(state[1]))[1],
        "col_count": inverse_normalized_feature(2, float(state[2]))[1],
        "index_count": inverse_normalized_feature(3, float(state[3]))[1],
        "has_pk": float(state[4]),
        "has_fk": float(state[5]),
        "size_bytes": inverse_normalized_feature(6, float(state[6]))[1],
        "growth_rate_norm": 0.0,
    }


def vectorize_primitive_statistics(stats_by_table):
    return torch.tensor(
        [_build_feature_vector(stats) for stats in stats_by_table],
        dtype=torch.float32,
        device="cpu",
    )


def primitive_candidate_state(base_stats, table_index, primitive, value):
    changed_stats = [dict(stats) for stats in base_stats]
    changed_stats[table_index][primitive] = float(value)
    changed_stats[table_index]["growth_rate_norm"] = 0.0
    return changed_stats, vectorize_primitive_statistics(changed_stats)


def find_consistent_primitive_counterfactual(
    model, state, base_stats, seven_table_stats, aliases, join_conditions,
    baseline_order,
):
    primitive_fields = ("row_count", "page_count", "size_bytes", "col_count")
    candidates = []
    for table_index in range(len(aliases)):
        for primitive in primitive_fields:
            original = float(base_stats[table_index][primitive])
            observed = [float(stats[primitive]) for stats in seven_table_stats]
            low, high = min(observed), max(observed)
            if high <= low:
                continue
            if primitive == "col_count":
                possible_values = sorted(
                    {int(round(value)) for value in observed},
                    key=lambda value: (abs(value - original), value),
                )
                for value in possible_values:
                    if abs(float(value) - original) <= 1e-6:
                        continue
                    changed_stats, candidate_state = primitive_candidate_state(
                        base_stats, table_index, primitive, value
                    )
                    order = greedy_order(model, candidate_state, aliases, join_conditions)
                    if order != baseline_order:
                        candidates.append({
                            "stats": changed_stats,
                            "state": candidate_state,
                            "order": order,
                            "table_index": table_index,
                            "primitive": primitive,
                            "from": original,
                            "to": float(value),
                            "l1": float(torch.abs(candidate_state - state).sum()),
                        })
                continue

            for endpoint in (low, high):
                if endpoint == original:
                    continue
                values = torch.linspace(original, endpoint, GRID_STEPS + 1)[1:]
                states = []
                stats_candidates = []
                for value in values.tolist():
                    changed_stats, candidate_state = primitive_candidate_state(
                        base_stats, table_index, primitive, float(value)
                    )
                    states.append(candidate_state)
                    stats_candidates.append(changed_stats)
                orders = greedy_orders_for_batch(
                    model, torch.stack(states), aliases, join_conditions
                )
                last_same = original
                first_flip = None
                first_flip_order = None
                for value, changed_order in zip(values.tolist(), orders):
                    if changed_order != baseline_order:
                        first_flip = float(value)
                        first_flip_order = changed_order
                        break
                    last_same = float(value)
                if first_flip is None:
                    continue

                for _ in range(BISECTION_STEPS):
                    midpoint = (last_same + first_flip) / 2.0
                    if midpoint == last_same or midpoint == first_flip:
                        break
                    changed_stats, candidate_state = primitive_candidate_state(
                        base_stats, table_index, primitive, midpoint
                    )
                    order = greedy_order(model, candidate_state, aliases, join_conditions)
                    if order == baseline_order:
                        last_same = midpoint
                    else:
                        first_flip = midpoint
                        first_flip_order = order

                changed_stats, candidate_state = primitive_candidate_state(
                    base_stats, table_index, primitive, first_flip
                )
                order = greedy_order(model, candidate_state, aliases, join_conditions)
                if order != baseline_order:
                    candidates.append({
                        "stats": changed_stats,
                        "state": candidate_state,
                        "order": order,
                        "table_index": table_index,
                        "primitive": primitive,
                        "from": original,
                        "to": first_flip,
                        "l1": float(torch.abs(candidate_state - state).sum()),
                    })
    if not candidates:
        return None
    return min(candidates, key=lambda item: item["l1"])


def print_consistent_primitive_result(result, state, base_stats, table_names,
                                      aliases, baseline_order):
    print("\n### Consistent primitive-stat counterfactual")
    print("Search changes one observed primitive statistic per table at a time; row width and density are recomputed from size/rows and rows/pages.")
    print("Continuous row/page/size statistics use scan plus bisection; column count is tested at observed integer values.")
    print("Index count and key flags stay fixed because they have no variation in the saved seven-table state; row_growth_rate is fixed at 0.")
    print("The selected result minimizes recomputed-state L1 among these single-primitive searches.")
    if result is None:
        print("Validity: no order-flipping primitive change found within the seven-table observed ranges.")
        return
    table_index = result["table_index"]
    primitive = result["primitive"]
    original_stats = base_stats[table_index]
    changed_stats = result["stats"][table_index]
    original_width = original_stats["size_bytes"] / max(original_stats["row_count"], 1.0)
    changed_width = changed_stats["size_bytes"] / max(changed_stats["row_count"], 1.0)
    original_density = original_stats["row_count"] / max(original_stats["page_count"], 1.0)
    changed_density = changed_stats["row_count"] / max(changed_stats["page_count"], 1.0)
    changed_features = [
        (FEATURE_NAMES[index], float(state[table_index, index]),
         float(result["state"][table_index, index]))
        for index in range(INPUT_DIM)
        if abs(float(result["state"][table_index, index] - state[table_index, index])) > 1e-6
    ]
    print("Validity: " + ("PASS (greedy order flipped)" if result["order"] != baseline_order else "FAIL"))
    print(f"Greedy order: {format_order(baseline_order)}")
    print(f"Counterfactual order: {format_order(result['order'])}")
    print(f"Normalized-state L1 change: {result['l1']:.10f}")
    primitive_units = {
        "row_count": "rows",
        "page_count": "pages",
        "size_bytes": "bytes",
        "col_count": "columns",
    }
    before = result["from"]
    after = result["to"]
    print(
        f"Changed primitive: {table_names[table_index]} ({aliases[table_index]}) / "
        f"{primitive}: {before:,.6f} → {after:,.6f} {primitive_units[primitive]} "
        f"(absolute change {abs(after - before):,.6f} {primitive_units[primitive]})."
    )
    print(
        f"Recomputed derived values for {table_names[table_index]}: "
        f"avg_row_width {original_width:.6f} → {changed_width:.6f} bytes/row; "
        f"row_density {original_density:.6f} → {changed_density:.6f} rows/page."
    )
    print("Changed normalized feature positions:")
    print("| Feature | Before | After |")
    print("|---|---:|---:|")
    for feature, feature_before, feature_after in changed_features:
        print(f"| {feature} | {feature_before:.8f} | {feature_after:.8f} |")
    if result["order"] == baseline_order:
        raise AssertionError("Consistent primitive result did not flip the greedy order")


def format_order(order):
    return " → ".join(order)


def explain_case(case, state, seven_table_state, mean_features, model, np):
    table_names = case["real_names"]
    aliases = case["aliases"]
    join_conditions = case["join_conditions"]
    state = state.detach().clone().to(dtype=torch.float32, device="cpu")
    mean_features = mean_features.detach().clone().to(dtype=torch.float32, device="cpu")
    for feature_index in CONSTANT_INDICES:
        if float(torch.max(torch.abs(state[:, feature_index] - mean_features[feature_index]))) > 1e-6:
            raise AssertionError(
                f"{case['label']} has a nonconstant {FEATURE_NAMES[feature_index]} value"
            )
        state[:, feature_index] = mean_features[feature_index]
    base_stats = [recover_primitive_statistics(row) for row in state]
    seven_table_stats = [
        recover_primitive_statistics(row) for row in seven_table_state
    ]
    consistent_base_state = vectorize_primitive_statistics(base_stats)

    feature_mins = seven_table_state[:, VARYING_INDICES].min(dim=0).values
    feature_maxs = seven_table_state[:, VARYING_INDICES].max(dim=0).values
    lower = state.clone()
    upper = state.clone()
    lower[:, VARYING_INDICES] = feature_mins.unsqueeze(0).expand(len(aliases), -1)
    upper[:, VARYING_INDICES] = feature_maxs.unsqueeze(0).expand(len(aliases), -1)
    baseline_order = greedy_order(model, state, aliases, join_conditions)

    print(f"\n## {case['label']}")
    print(f"Query: {case['sql']}")
    print(f"Greedy baseline order: {format_order(baseline_order)}")
    print("Search bounds for each varying feature use its observed min/max across all seven saved table states.")
    print("Constant features are frozen. Reported state distance is L1 in normalized feature space.")

    single = find_single_position_counterfactual(
        model, state, lower, upper, aliases, join_conditions, baseline_order
    )
    if single is not None:
        single["baseline_order"] = baseline_order
    print_change_details(
        single, state, table_names, aliases, "Smallest single-position bisection result", np
    )

    gradient = find_gradient_counterfactual(
        model, state, lower, upper, aliases, join_conditions, baseline_order,
        single_seed=single,
    )
    if gradient is not None:
        gradient["baseline_order"] = baseline_order
    print_change_details(
        gradient, state, table_names, aliases, "Adam projected gradient-search result", np
    )

    consistent_baseline_order = greedy_order(
        model, consistent_base_state, aliases, join_conditions
    )
    if consistent_baseline_order != baseline_order:
        raise AssertionError("Raw-stat reconstruction changed the baseline greedy order")
    consistent = find_consistent_primitive_counterfactual(
        model,
        consistent_base_state,
        base_stats,
        seven_table_stats,
        aliases,
        join_conditions,
        baseline_order,
    )
    print_consistent_primitive_result(
        consistent,
        consistent_base_state,
        base_stats,
        table_names,
        aliases,
        baseline_order,
    )


def run_demo():
    import numpy as np

    set_seeds(torch, np)
    checkpoint = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=True)
    model = ExplainableJoinOptimizer(input_dim=INPUT_DIM, hidden_dim=HIDDEN_DIM)
    trainer = PPOTrainer(model)
    model.load_state_dict(checkpoint["model_state_dict"])
    trainer.train_count = int(checkpoint.get("train_count", 0))
    trainer.baseline = float(checkpoint.get("baseline", 0.0))
    model.eval()

    print("# Greedy-order counterfactual search")
    print(f"Checkpoint train_count: {trainer.train_count} | baseline: {trainer.baseline:.8f}")
    print(f"Fixed random seed: {SEED}")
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

    four_names = CASES[1]["real_names"]
    four_indices = [ALL_TABLES.index(name) for name in four_names]
    cases = [
        (CASES[0], query_state),
        (CASES[1], seven_table_state[four_indices]),
    ]
    for case, state in cases:
        explain_case(case, state, seven_table_state, mean_features, model, np)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Find small state counterfactuals that change the greedy JoinSense order."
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
