"""Configuration loading and validation.

The risk model is configured in ``config.yaml`` at the repository root.
This module is the single source of truth for reading and validating that
file so every scoring component uses the same weights.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config.yaml"

REQUIRED_WEIGHTS = ("loop", "reciprocity", "sync", "infra", "price")
WEIGHT_SUM_TOLERANCE = 1e-6


def validate_weights(weights: Mapping[str, Any]) -> dict[str, float]:
    """Validate the configured risk weights.

    Checks that every required weight exists, is numeric, is non-negative,
    and that the weights sum to approximately 1.0.  Summing to 1.0 keeps a
    weighted sum of [0, 1] signal components bounded in [0, 1].

    Returns the weights as plain floats.
    """
    if not isinstance(weights, Mapping):
        raise ValueError(
            f"risk_weights must be a mapping, got {type(weights).__name__}"
        )

    missing = [name for name in REQUIRED_WEIGHTS if name not in weights]
    if missing:
        raise ValueError(f"risk_weights missing required keys: {missing}")

    cleaned: dict[str, float] = {}
    for name in REQUIRED_WEIGHTS:
        value = weights[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"risk weight '{name}' must be numeric, got {value!r}")
        value = float(value)
        if value < 0:
            raise ValueError(f"risk weight '{name}' must be non-negative, got {value}")
        cleaned[name] = value

    total = sum(cleaned.values())
    if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(f"risk weights must sum to approximately 1.0, got {total}")

    return cleaned


def load_config(path: Path | str = CONFIG_PATH) -> dict[str, Any]:
    """Load and validate ``config.yaml``.

    Raises ``FileNotFoundError`` / ``ValueError`` with an explicit message
    when the file or any required field is missing or invalid.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"config file not found: {path}")

    with path.open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)

    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("config.yaml must contain a mapping at the top level")

    if "risk_weights" not in raw:
        raise ValueError("config.yaml is missing the 'risk_weights' section")
    raw["risk_weights"] = validate_weights(raw["risk_weights"])

    if "sync_window_seconds" not in raw:
        raise ValueError("config.yaml is missing 'sync_window_seconds'")
    window = raw["sync_window_seconds"]
    if isinstance(window, bool) or not isinstance(window, (int, float)) or window <= 0:
        raise ValueError(f"sync_window_seconds must be a positive number, got {window!r}")
    raw["sync_window_seconds"] = float(window)

    return raw
