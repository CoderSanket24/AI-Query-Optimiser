"""Runtime switches for inference policy and online training."""

import os


def policy_mode() -> str:
    value = os.getenv("JOINSENSE_POLICY_MODE", "sample").strip().lower()
    if value not in {"greedy", "sample"}:
        raise ValueError("JOINSENSE_POLICY_MODE must be 'greedy' or 'sample'")
    return value


def training_enabled() -> bool:
    value = os.getenv("JOINSENSE_TRAINING", "on").strip().lower()
    if value not in {"on", "off"}:
        raise ValueError("JOINSENSE_TRAINING must be 'on' or 'off'")
    return value == "on"
