from __future__ import annotations

import sys
import os
from pathlib import Path

import torch

sys.dont_write_bytecode = True
RETRAIN_DIR = Path(__file__).resolve().parent
ENGINE_DIR = RETRAIN_DIR.parent
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

from agent.ppo_agent import PPOTrainer
import run_eval as harness
from train import SEED, load_data, train_records

OUTPUT_PATH = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_retrained_B.pt"


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(f"Refusing to overwrite existing retrained checkpoint: {OUTPUT_PATH}")

    records = load_data()
    if len(records) != 56:
        raise RuntimeError(f"Expected 56 query records; found {len(records)}")
    print("Training config B on all 56 queries (300 epochs, lr=0.01, wd=0, ent=0.01)...", flush=True)
    model, trainer = train_records(
        records, init="fresh", epochs=300, lr=1e-2, wd=0.0, ent=0.01,
        seed=SEED + 20261121)
    fresh_optimizer = torch.optim.Adam(model.parameters(), lr=1e-2, weight_decay=0.0)

    payload = {
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": fresh_optimizer.state_dict(),
        "baseline": 0.0,
        "train_count": 0,
        "total_loss": 0.0,
        "retrain_config": "B",
    }
    temporary_path = OUTPUT_PATH.with_suffix(".pt.tmp")
    torch.save(payload, temporary_path)
    os.replace(temporary_path, OUTPUT_PATH)

    print("In-sample greedy orders (final fit trained on all 56 workload queries):")
    for query_id, item in records.items():
        order = harness.order_for_agent(
            trainer, item["state"], item["aliases"],
            [tuple(edge) for edge in item["edges"]], True)
        print(f"{query_id}: {' '.join(order)}")
    print(f"Saved config B checkpoint: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
