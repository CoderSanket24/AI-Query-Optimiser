"""
trainer_instance.py
-------------------
Module-level singleton: one model + one trainer shared across all requests.

On import, automatically tries to resume from the latest checkpoint.
If no checkpoint exists, starts with fresh random weights.
"""

from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
from vectorizer.schema_vectorizer import FEATURE_NAMES

_model  = ExplainableJoinOptimizer(input_dim=len(FEATURE_NAMES), hidden_dim=32)
trainer = PPOTrainer(model=_model, lr=1e-3)

# Resume learning from last session if a checkpoint exists
from security.releases import activate
release_status = activate("optimizer", trainer.load_checkpoint)
