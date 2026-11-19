"""Widen the PPO input layer from 11 to 14 features without retraining."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import torch

from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer

ENGINE_DIR = Path(__file__).resolve().parents[1]
CHECKPOINT_DIR = ENGINE_DIR / "checkpoints"
CHECKPOINT_PATH = CHECKPOINT_DIR / "ppo_checkpoint.pt"
V1_CHECKPOINT_PATH = CHECKPOINT_DIR / "ppo_checkpoint_v1.pt"
INPUT_DIM_V1 = 11
INPUT_DIM_V2 = 14
HIDDEN_DIM = 32


def expand_model_state_dict(model_state_dict, input_dim=INPUT_DIM_V2):
    """Copy every tensor, padding only feature_layer.weight with zero columns."""
    old_weight = model_state_dict.get("feature_layer.weight")
    if old_weight is None or old_weight.ndim != 2:
        raise ValueError("Checkpoint is missing a two-dimensional feature_layer.weight")
    old_width = int(old_weight.shape[1])
    if old_width != INPUT_DIM_V1:
        raise ValueError(f"Expected a v1 input width of {INPUT_DIM_V1}, got {old_width}")
    if input_dim < old_width:
        raise ValueError("New input width cannot be smaller than the saved width")

    expanded = {name: tensor.detach().clone() for name, tensor in model_state_dict.items()}
    padded_weight = old_weight.new_zeros((old_weight.shape[0], input_dim))
    padded_weight[:, :old_width] = old_weight
    expanded["feature_layer.weight"] = padded_weight
    return expanded


def migrate_checkpoint():
    if not CHECKPOINT_PATH.exists():
        raise FileNotFoundError(f"Checkpoint not found: {CHECKPOINT_PATH}")

    if not V1_CHECKPOINT_PATH.exists():
        current = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=True)
        current_weight = current["model_state_dict"]["feature_layer.weight"]
        if current_weight.shape[1] != INPUT_DIM_V1:
            raise ValueError(
                "Refusing to create ppo_checkpoint_v1.pt from a non-v1 checkpoint "
                f"(feature width={current_weight.shape[1]})."
            )
        shutil.copy2(CHECKPOINT_PATH, V1_CHECKPOINT_PATH)
        print(f"Saved v1 checkpoint without overwriting: {V1_CHECKPOINT_PATH}")
    else:
        print(f"Preserving existing v1 checkpoint: {V1_CHECKPOINT_PATH}")

    checkpoint_v1 = torch.load(V1_CHECKPOINT_PATH, map_location="cpu", weights_only=True)
    expanded_state = expand_model_state_dict(checkpoint_v1["model_state_dict"])
    model = ExplainableJoinOptimizer(input_dim=INPUT_DIM_V2, hidden_dim=HIDDEN_DIM)
    model.load_state_dict(expanded_state)
    trainer = PPOTrainer(model=model, lr=1e-3)

    checkpoint_v2 = dict(checkpoint_v1)
    checkpoint_v2["model_state_dict"] = expanded_state
    checkpoint_v2["optimizer_state_dict"] = trainer.optimizer.state_dict()
    checkpoint_v2["baseline"] = checkpoint_v1.get("baseline", 0.0)
    checkpoint_v2["train_count"] = checkpoint_v1.get("train_count", 0)

    temporary_path = CHECKPOINT_PATH.with_suffix(".pt.tmp")
    torch.save(checkpoint_v2, temporary_path)
    os.replace(temporary_path, CHECKPOINT_PATH)
    print(
        f"Wrote v2 checkpoint: input_width={INPUT_DIM_V2}, "
        f"train_count={checkpoint_v2['train_count']}, "
        f"baseline={checkpoint_v2['baseline']}"
    )


if __name__ == "__main__":
    migrate_checkpoint()
