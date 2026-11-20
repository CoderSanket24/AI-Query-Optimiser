from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from pathlib import Path

import torch

sys.dont_write_bytecode = True
ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))
from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer

BASE_DIR = Path(__file__).resolve().parent
CHECKPOINT_V2 = ENGINE_DIR / "checkpoints" / "ppo_checkpoint.pt"
SEED = 20261120


def load_data():
    bundle = torch.load(BASE_DIR / "states.pt", map_location="cpu", weights_only=True)["queries"]
    with (BASE_DIR / "orders.csv").open(newline="", encoding="utf-8") as stream:
        order_rows = list(csv.DictReader(stream))
    by_query = {}
    for row in order_rows:
        by_query.setdefault(row["query_id"], []).append(row)
    records = {}
    for query_id, info in bundle.items():
        orders = []
        for row in by_query.get(query_id, []):
            if not row.get("median_ms") or not row.get("default_ms"):
                continue
            median_ms, default_ms = float(row["median_ms"]), float(row["default_ms"])
            if median_ms <= 0 or default_ms <= 0:
                continue
            same = row.get("plan_equals_default", "").lower() == "true"
            reward = 0.0 if same else max(-3.0, min(3.0, math.log(default_ms / median_ms)))
            orders.append({"order": row["order"].split(), "reward": reward,
                           "plan_equals_default": same, "cost_ratio": float(row["cost_ratio"])
                           if row.get("cost_ratio") else None,
                           "median_ms": median_ms, "default_ms": default_ms})
        if not orders:
            raise RuntimeError(f"No measured orders with default time for {query_id}")
        records[query_id] = {**info, "orders": orders}
    return records


def create_model(init: str, seed: int, checkpoint_path: Path = CHECKPOINT_V2):
    random.seed(seed)
    torch.manual_seed(seed)
    model = ExplainableJoinOptimizer(14, 32)
    if init == "v2":
        payload = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        state = payload["model_state_dict"]
        if tuple(state["feature_layer.weight"].shape) != (32, 14):
            raise RuntimeError(f"v2 checkpoint must be 14-wide; found {tuple(state['feature_layer.weight'].shape)}")
        model.load_state_dict(state)
    elif init != "fresh":
        raise ValueError("init must be 'v2' or 'fresh'")
    return model


def train_records(records, *, init="v2", epochs=100, lr=1e-2, wd=0.0, ent=0.0,
                  seed=SEED, checkpoint_path=CHECKPOINT_V2):
    torch.set_num_threads(1)
    model = create_model(init, seed, checkpoint_path)
    trainer = PPOTrainer(model, lr=lr)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=wd)
    training_items = list(records.values())
    if not training_items:
        raise RuntimeError("No training records")

    for _ in range(epochs):
        optimizer.zero_grad(set_to_none=True)
        query_losses = []
        for item in training_items:
            aliases = item["aliases"]
            join_conditions = [f"{a},{b}" for a, b in item["edges"]]
            log_probs = torch.stack([
                trainer.sequence_log_prob(item["state"], aliases, order_info["order"], join_conditions)
                for order_info in item["orders"]
            ])
            probabilities = torch.exp(log_probs)
            rewards = torch.tensor([x["reward"] for x in item["orders"]], dtype=log_probs.dtype)
            entropy = -(probabilities * log_probs).sum()
            query_losses.append(-(probabilities * rewards).sum() - ent * entropy)
        loss = torch.stack(query_losses).mean()
        loss.backward()
        optimizer.step()
    model.eval()
    return model, trainer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--init", choices=("v2", "fresh"), default="v2")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--lr", type=float, default=1e-2)
    parser.add_argument("--wd", type=float, default=0.0)
    parser.add_argument("--ent", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    records = load_data()
    model, _ = train_records(records, init=args.init, epochs=args.epochs, lr=args.lr,
                             wd=args.wd, ent=args.ent, seed=args.seed)
    output = BASE_DIR / "ppo_retrained.pt"
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state_dict": model.state_dict(),
                "config": {"init": args.init, "epochs": args.epochs, "lr": args.lr,
                           "wd": args.wd, "ent": args.ent, "seed": args.seed},
                "train_count": len(records) * args.epochs}, output)
    print(f"Trained {len(records)} queries for {args.epochs} epochs; saved {output}")


if __name__ == "__main__":
    main()
