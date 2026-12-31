"""NeuralEase adapter stub.

RECONSTRUCTED file. NeuralEase is off by default. No behavior is invented
for it: when enabled, calls still raise NotImplementedError until a real
adapter is wired.
"""

from __future__ import annotations

import os


class NeuralEaseDisabled(RuntimeError):
    """Raised when NeuralEase is called while disabled."""


def is_enabled() -> bool:
    return os.environ.get("NEURAL_EASE_ENABLED") == "1"


def status() -> dict:
    enabled = is_enabled()
    return {
        "enabled": enabled,
        "reason": "enabled by NEURAL_EASE_ENABLED=1" if enabled else "disabled by default",
        "implemented": False,
    }


def complete(prompt: str) -> str:
    if not is_enabled():
        raise NeuralEaseDisabled(
            "NeuralEase is disabled. Set NEURAL_EASE_ENABLED=1 to enable it."
        )
    raise NotImplementedError(
        "No NeuralEase backend is wired in this fork."
    )
