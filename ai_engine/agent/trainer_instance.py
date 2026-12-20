"""Activate a signed serving policy before accepting optimizer requests."""
import io
import torch

from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
from agent.project_checkpoint_14_to_12 import FEATURE_NAMES as JOB_FEATURES, KEEP
from agent.runtime_config import training_enabled
from security.releases import activate
from vectorizer.schema_vectorizer import FEATURE_NAMES


def decode_policy(verified_bytes):
    checkpoint = torch.load(io.BytesIO(verified_bytes), weights_only=True, map_location="cpu")
    weights = checkpoint["model_state_dict"]
    width = weights["feature_layer.weight"].shape[1]
    if width == len(JOB_FEATURES):
        if training_enabled():
            raise ValueError("JOB inference checkpoints require JOINSENSE_TRAINING=off")
        if (checkpoint.get("feature_schema") != JOB_FEATURES
                or [FEATURE_NAMES[i] for i in KEEP] != JOB_FEATURES):
            raise ValueError("Incompatible JOB feature schema")
        model = ExplainableJoinOptimizer(width, 32)
        model.load_state_dict(weights, strict=True)
        model.eval()
        return PPOTrainer(model, lr=1e-3)
    if width != len(FEATURE_NAMES) or checkpoint.get("feature_schema", FEATURE_NAMES) != FEATURE_NAMES:
        raise ValueError("Incompatible legacy feature schema")
    legacy = PPOTrainer(ExplainableJoinOptimizer(width, 32), lr=1e-3)
    if not legacy.restore_checkpoint(checkpoint):
        raise ValueError("Incompatible legacy optimizer")
    return legacy


def serving_policy():
    candidate = None

    def load(artifact):
        nonlocal candidate
        candidate = decode_policy(artifact)

    status = activate("optimizer", load)
    if status["verified"]:
        status["input_dim"] = candidate.model.feature_layer.in_features
        return candidate, status
    # Preserve the analytics interface. The unverified path never proposes hints.
    return PPOTrainer(ExplainableJoinOptimizer(len(FEATURE_NAMES), 32), lr=1e-3), status


trainer, release_status = serving_policy()
