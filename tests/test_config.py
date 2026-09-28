from __future__ import annotations

import pytest
import yaml

from src.config import CONFIG_PATH, load_config, validate_weights


def test_repository_config_is_valid():
    config = load_config()
    weights = config["risk_weights"]
    assert set(weights) == {"loop", "reciprocity", "sync", "infra", "price"}
    assert abs(sum(weights.values()) - 1.0) < 1e-6
    assert config["sync_window_seconds"] > 0


def test_validate_weights_returns_floats(default_weights):
    result = validate_weights(default_weights)
    assert all(isinstance(value, float) for value in result.values())
    assert abs(sum(result.values()) - 1.0) < 1e-6


def test_validate_weights_missing_key(default_weights):
    del default_weights["sync"]
    with pytest.raises(ValueError, match="missing required keys"):
        validate_weights(default_weights)


def test_validate_weights_negative(default_weights):
    default_weights["price"] = -0.1
    with pytest.raises(ValueError, match="non-negative"):
        validate_weights(default_weights)


def test_validate_weights_non_numeric(default_weights):
    default_weights["infra"] = "high"
    with pytest.raises(ValueError, match="must be numeric"):
        validate_weights(default_weights)


def test_validate_weights_bad_sum(default_weights):
    default_weights["price"] = 0.5
    with pytest.raises(ValueError, match="sum"):
        validate_weights(default_weights)


def test_validate_weights_not_mapping():
    with pytest.raises(ValueError, match="mapping"):
        validate_weights([0.25, 0.25, 0.25, 0.15, 0.10])


def test_load_config_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "nope.yaml")


def test_load_config_missing_weights_section(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("sync_window_seconds: 5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="risk_weights"):
        load_config(path)


def test_load_config_bad_window(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "risk_weights": {
                    "loop": 0.25,
                    "reciprocity": 0.2,
                    "sync": 0.2,
                    "infra": 0.2,
                    "price": 0.15,
                },
                "sync_window_seconds": -1,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sync_window_seconds"):
        load_config(path)


def test_config_path_exists():
    assert CONFIG_PATH.is_file()
