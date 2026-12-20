"""
queryOptimizer.py
-----------------
Layer 1: PPO-based join order optimization.

Bug fixes applied
-----------------
1. Alias handling    : `state.tables` carries aliases (pg_hint_plan identifiers);
                       `state.real_names` carries physical names for schema stats.
2. Hint direction    : Leading hint uses nested-parenthesis left-deep form
                       Leading((((a b) c) d)) instead of flat Leading(a b c).
3. PPO execution     : log_prob_old is stored server-side and never exposed in the
                       HTTP response, so the client cannot tamper with it.
4. Stochastic policy : join order is SAMPLED from a Categorical distribution over
                       attention weights, not taken as the argmax.  The log-prob of
                       the full permutation sequence is computed and stored.
5. Join graph: join_conditions (ON and WHERE equality edges from Java) are
                threaded through sample_action() so the sampler extends a
                connected prefix when the SQL exposes join predicates.
6. Alias injection   : aliases_safe=False (set by Java whitelist check) forces the
                       hint to be omitted entirely; original SQL runs unhinted.

Per-stage latency instrumentation
----------------------------------
server_timings_ms keys (all fractional ms via time.perf_counter()):
  vectorize       -- build_state_tensor() (schema stats fetch + tensor build)
  sample          -- trainer.sample_action() (PPO forward + categorical sample)
  sample_lock_wait-- time sample_action spent waiting for the trainer RLock
  attention       -- ai_model forward pass for XAI weights (torch.no_grad())
  hint_build      -- _nested_leading() + final SQL assembly
  optimize_total  -- entire endpoint wall-clock (superset of the above)
"""

import secrets
import time
import re
import math
from fastapi import APIRouter
from models.model import QueryState
from agent.trainer_instance import trainer, release_status
from agent.project_checkpoint_14_to_12 import FEATURE_NAMES as JOB_FEATURES, KEEP
from agent.runtime_config import policy_mode
from agent.experience_buffer import store_pending
from vectorizer.schema_vectorizer import build_state_tensor, FEATURE_NAMES
from analytics.analytics_store import new_record

router   = APIRouter()

# Same whitelist as QueryController.java — validated again server-side for
# defence in depth (the Java value could be misconfigured).
_SAFE_ALIAS = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def _aliases_safe(aliases: list[str]) -> bool:
    return all(_SAFE_ALIAS.match(a) for a in aliases)


def _nested_leading(order: list[str]) -> str:
    """
    Build the nested-parenthesis Leading hint for a left-deep join tree.

    order = [a, b, c, d]  →  Leading((((a b) c) d))

    pg_hint_plan treats nested pairs as "join the inner group first",
    so this fully pins the join tree direction — unlike flat Leading(a b c)
    which leaves the planner free to reorder.
    """
    if len(order) == 1:
        return order[0]
    result = f"({order[0]} {order[1]})"
    for table in order[2:]:
        result = f"({result} {table})"
    return result


def _choose_action(action_trainer, state_tensor, aliases, join_conditions, mode=None):
    """Choose a graph-constrained order using the configured policy mode."""
    mode = policy_mode() if mode is None else mode
    if mode == "greedy":
        return action_trainer.greedy_action(state_tensor, aliases, join_conditions)
    if mode == "sample":
        return action_trainer.sample_action(state_tensor, aliases, join_conditions)
    raise ValueError("policy mode must be 'greedy' or 'sample'")


def _decision_steps(aliases, join_conditions, order, attention_weights):
    """Explain each returned choice using its eligible set and policy weight."""
    adjacency = {alias: set() for alias in aliases}
    for edge in join_conditions or []:
        parts = edge.split(",", 1)
        if len(parts) != 2:
            continue
        left, right = (part.strip() for part in parts)
        if left in adjacency and right in adjacency:
            adjacency[left].add(right)
            adjacency[right].add(left)

    alias_index = {alias: index for index, alias in enumerate(aliases)}
    remaining = list(aliases)
    placed = set()
    steps = []
    for position, selected in enumerate(order, start=1):
        if not placed:
            candidates = list(remaining)
            eligibility = "Any referenced table can start the join order."
        else:
            connected = [alias for alias in remaining if adjacency[alias] & placed]
            candidates = connected if connected else list(remaining)
            if connected:
                eligibility = "Eligible because it joins to the existing prefix."
            else:
                eligibility = "No remaining join edge extended the prefix; all remaining tables were eligible."

        raw_weights = [float(attention_weights[alias_index[alias]].item()) for alias in candidates]
        total_weight = sum(raw_weights)
        if total_weight <= 0:
            conditional = [1.0 / len(candidates)] * len(candidates)
        else:
            conditional = [weight / total_weight for weight in raw_weights]
        choices = [
            {"table": alias, "probability_pct": round(probability * 100.0, 2)}
            for alias, probability in zip(candidates, conditional)
        ]
        selected_probability = next(
            (choice["probability_pct"] for choice in choices if choice["table"] == selected),
            0.0,
        )
        steps.append({
            "position": position,
            "selected_table": selected,
            "selected_probability_pct": selected_probability,
            "eligible_tables": choices,
            "joins_to_prefix": sorted(adjacency.get(selected, set()) & placed),
            "eligibility_reason": eligibility,
        })
        placed.add(selected)
        if selected in remaining:
            remaining.remove(selected)
    return steps


def _live_feature_attributions(state_tensor, aliases, order, join_conditions, action_trainer, steps=16):
    """Approximate Integrated Gradients for this order vs. a query-mean baseline."""
    import torch

    baseline = state_tensor.detach().mean(dim=0, keepdim=True).expand_as(state_tensor).clone()
    delta = state_tensor.detach() - baseline
    gradient_total = torch.zeros_like(state_tensor)
    with torch.enable_grad():
        for step in range(steps + 1):
            alpha = step / steps
            point = (baseline + alpha * delta).detach().requires_grad_(True)
            log_probability = action_trainer.sequence_log_prob(
                point, aliases, order, join_conditions
            )
            gradient = torch.autograd.grad(log_probability, point)[0]
            gradient_total += gradient.detach() * (0.5 if step in (0, steps) else 1.0)
    attributions = delta * (gradient_total / steps)
    effects = []
    names = JOB_FEATURES if state_tensor.shape[1] == len(JOB_FEATURES) else FEATURE_NAMES
    for table_index, alias in enumerate(aliases):
        for feature_index, feature_name in enumerate(names):
            value = float(attributions[table_index, feature_index].item())
            effects.append({
                "table": alias,
                "feature": feature_name,
                "effect_log_probability": round(value, 6),
                "direction": "supports" if value >= 0 else "opposes",
            })
    effects = [item for item in effects if abs(item["effect_log_probability"]) > 1e-8]
    effects.sort(key=lambda item: abs(item["effect_log_probability"]), reverse=True)
    with torch.no_grad():
        input_log_probability = float(action_trainer.sequence_log_prob(
            state_tensor, aliases, order, join_conditions
        ).item())
        baseline_log_probability = float(action_trainer.sequence_log_prob(
            baseline, aliases, order, join_conditions
        ).item())
    return {
        "method": "16-step trapezoidal Integrated Gradients",
        "baseline": "Each table uses the per-feature mean of the tables in this query.",
        "target": "Log probability of the returned join order under the graph-constrained PPO policy.",
        "order_probability_pct": round(100.0 * math.exp(input_log_probability), 4),
        "baseline_order_probability_pct": round(100.0 * math.exp(baseline_log_probability), 4),
        "attribution_sum": round(sum(item["effect_log_probability"] for item in effects), 6),
        "input_delta_log_probability": round(input_log_probability - baseline_log_probability, 6),
        "effects": effects[:6],
    }


@router.post("/optimize")
async def optimize_query(state: QueryState):
    _opt_start = time.perf_counter()

    # aliases    → identifiers pg_hint_plan matches in the SQL
    # stat_names → physical table names for schema statistics
    if not release_status["verified"]:
        return {"status": "postgres_fallback", "chosen_order": state.tables,
                "optimized_query": state.original_sql, "hint_applied": False,
                "xai_explanation": {}, "model_release": release_status}
    aliases         = state.tables
    stat_names      = state.real_names if state.real_names else state.tables
    join_conditions = state.join_conditions   # list of "leftAlias,rightAlias" strings
    filtered_by_alias = state.filtered_rows or {}
    aligned_filtered_rows = [filtered_by_alias.get(alias) for alias in aliases]

    print(f"[Optimize] Aliases={aliases}  StatNames={stat_names}  "
          f"Edges={join_conditions}  FilteredRows={filtered_by_alias}  "
          f"AliasesSafe={state.aliases_safe}")

    # 1. Build state tensor using REAL table names (accurate schema stats)
    _t0 = time.perf_counter()
    state_tensor = build_state_tensor(stat_names, aligned_filtered_rows)
    if trainer.model.feature_layer.in_features == len(JOB_FEATURES):
        state_tensor = state_tensor[:, KEEP]
    vectorize_ms = (time.perf_counter() - _t0) * 1000.0

    # 2. Graph-aware sampling or greedy decode, selected by runtime config.
    _t0 = time.perf_counter()
    optimized_order, log_prob_old = _choose_action(
        trainer, state_tensor, aliases, join_conditions)
    sample_ms = (time.perf_counter() - _t0) * 1000.0

    # 3. Live, query-specific explanation. The first part shows each actual
    #    choice and its conditional policy probability. The second attributes
    #    the complete returned order's log probability to the current table
    #    features relative to an equal-feature baseline for this query.
    #    Keep the model lock for the full explanation so training cannot change
    #    weights between the attention, decision path, and gradient calculation.
    import torch
    _t0 = time.perf_counter()
    with trainer.lock:
        _attention_t0 = time.perf_counter()
        with torch.no_grad():
            _, attention_weights = trainer.model(state_tensor)
        attention_ms = (time.perf_counter() - _attention_t0) * 1000.0
        decision_steps = _decision_steps(
            aliases, join_conditions, optimized_order, attention_weights
        )
        try:
            feature_attribution = _live_feature_attributions(
                state_tensor, aliases, optimized_order, join_conditions, trainer
            )
        except Exception as exc:
            print(f"[XAI] Live feature attribution unavailable: {type(exc).__name__}: {exc}")
            feature_attribution = {
                "method": "unavailable",
                "baseline": "",
                "target": "",
                "order_probability_pct": None,
                "baseline_order_probability_pct": None,
                "attribution_sum": None,
                "input_delta_log_probability": None,
                "effects": [],
            }
    explanation_ms = (time.perf_counter() - _t0) * 1000.0
    xai_explanation = {
        alias: round(attention_weights[i].item() * 100, 2)
        for i, alias in enumerate(aliases)
    }
    xai_details = {
        "decision_steps": decision_steps,
        "feature_attribution": feature_attribution,
    }

    # 4. Build hint SQL — or fall back to the original SQL when aliases are
    #    unsafe (Bug 6: comment-injection guard, defence-in-depth layer).
    #    Java already set aliases_safe=False and logged the offending aliases;
    #    we honour that flag here regardless of _aliases_safe() result so a
    #    misconfigured Java side cannot bypass the check.
    _t0 = time.perf_counter()
    hint_allowed = state.aliases_safe and _aliases_safe(aliases)
    if hint_allowed and len(optimized_order) > 1:
        leading_expr = _nested_leading(optimized_order)
        final_sql    = f"/*+ Leading({leading_expr}) */ {state.original_sql}"
    else:
        # Unsafe aliases or single-table query → run without hint
        final_sql = state.original_sql
        if not hint_allowed:
            print("[SECURITY] Hint suppressed — unsafe alias(es) detected.")
    hint_build_ms = (time.perf_counter() - _t0) * 1000.0

    # 5. Create pending analytics record (outcome filled by /feedback)
    rec = new_record(
        tables        = aliases,
        original_sql  = state.original_sql,
        chosen_order  = optimized_order,
        is_anomalous  = False,
        anomaly_score = 0.0,
    )

    # 6. Store log_prob_old SERVER-SIDE — never sent to client.
    execution_id = secrets.token_urlsafe(32)
    store_pending(
        execution_id    = execution_id,
        chosen_order    = optimized_order,
        query_id        = rec.query_id,
        state_tensor    = state_tensor,
        log_prob_old    = log_prob_old,
        aliases         = aliases,
        stat_names      = stat_names,
        join_conditions = join_conditions,
    )

    optimize_total_ms = (time.perf_counter() - _opt_start) * 1000.0

    return {
        "status":          "success",
        "optimizer_features": state_tensor.shape[1],
        "execution_id":    execution_id,
        "optimized_query": final_sql,
        "chosen_order":    optimized_order,
        "xai_explanation": xai_explanation,
        "xai_details":     xai_details,
        "query_id":        rec.query_id,
        "hint_applied":    hint_allowed and len(optimized_order) > 1,
        # log_prob_old intentionally NOT returned — stored server-side only
        "server_timings_ms": {
            "vectorize":      round(vectorize_ms,      3),
            "sample":         round(sample_ms,         3),
            "sample_lock_wait": round(trainer.last_lock_wait_ms, 3),
            "attention":      round(attention_ms,      3),
            "decision_explanation": round(explanation_ms, 3),
            "hint_build":     round(hint_build_ms,     3),
            "optimize_total": round(optimize_total_ms, 3),
        },
    }
