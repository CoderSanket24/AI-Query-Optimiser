"""Project a legacy 14-feature policy onto the current 12-feature schema.

The removed inputs were constant in the static IMDb workload:
``is_in_query`` was always one and ``row_growth_rate`` was always zero.
Their contribution is folded into the first-layer bias, preserving the old
policy exactly for those inputs. This creates a warm start, not a retrained
JOB policy.
"""

from __future__ import annotations

import os
from pathlib import Path

import torch

ENGINE_DIR = Path(__file__).resolve().parents[1]
CHECKPOINT_DIR = ENGINE_DIR / "checkpoints"
SOURCE = CHECKPOINT_DIR / "ppo_checkpoint_retrained_B2_median.pt"
OUTPUT = CHECKPOINT_DIR / "ppo_checkpoint_B2_12f_bootstrap.pt"
KEEP = tuple(range(9)) + (11, 12, 13)
IS_IN_QUERY_INDEX = 9
ROW_GROWTH_INDEX = 10


def project_state_dict(state_dict: dict[str, torch.Tensor]) -> dict[str, torch.Tensor]:
    weight = state_dict.get("feature_layer.weight")
    bias = state_dict.get("feature_layer.bias")
    if weight is None or tuple(weight.shape) != (32, 14):
        raise ValueError("Expected a 14-feature checkpoint with 32 hidden units")
    if bias is None or tuple(bias.shape) != (32,):
        raise ValueError("Checkpoint is missing the expected feature-layer bias")

    projected = {name: tensor.detach().clone() for name, tensor in state_dict.items()}
    projected["feature_layer.weight"] = weight[:, KEEP].clone()
    projected["feature_layer.bias"] = (
        bias + weight[:, IS_IN_QUERY_INDEX]
        + weight[:, ROW_GROWTH_INDEX] * 0.0
    ).clone()
    return projected


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Source checkpoint not found: {SOURCE}")
    if OUTPUT.exists():
        raise FileExistsError(f"Refusing to overwrite warm start: {OUTPUT}")

    source = torch.load(SOURCE, map_location="cpu", weights_only=True)
    payload = dict(source)
    payload["model_state_dict"] = project_state_dict(source["model_state_dict"])
    # Adam moments refer to the old 14-wide tensor and must not be reused.
    payload.pop("optimizer_state_dict", None)
    payload["feature_schema"] = [
        "log_row_count", "log_page_count", "log_col_count", "log_index_count",
        "has_primary_key", "has_foreign_key", "log_table_size_bytes",
        "avg_row_width_norm", "row_density", "log_filtered_rows",
        "filter_selectivity", "has_filter",
    ]
    payload["projection_status"] = "warm-start-only; JOB retraining pending"

    temporary = OUTPUT.with_suffix(".pt.tmp")
    torch.save(payload, temporary)
    os.replace(temporary, OUTPUT)
    print(f"Wrote 12-feature policy warm start: {OUTPUT}")


if __name__ == "__main__":
    main()
