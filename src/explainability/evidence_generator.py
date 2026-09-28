"""Evidence generation: per-client records explaining why a client is flagged."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from src.config import CONFIG_PATH, load_config
from src.reasoning_engine.signal_fusion import SIGNAL_NAMES

DEFAULT_EVIDENCE_DIR = Path(CONFIG_PATH).parent / "outputs" / "evidence_logs"


def _build_reason(
    label: str, components: Mapping[str, float], weights: Mapping[str, float]
) -> str:
    """Compose a human-readable reason from weighted signal contributions."""
    contributions = sorted(
        ((name, weights.get(name, 0.0) * components.get(name, 0.0)) for name in SIGNAL_NAMES),
        key=lambda item: item[1],
        reverse=True,
    )
    top = [name for name, value in contributions if value > 0][:3]

    if label == "Insufficient Evidence" or not top:
        return (
            "No individual signal exceeded review thresholds; "
            "combined weighted contribution is limited."
        )

    detail = ", ".join(
        f"{name} (weighted contribution {value:.3f})"
        for name, value in contributions
        if value > 0
    )
    return f"Flagged for review due to elevated signals: {detail}."


def generate_evidence(
    signals: Mapping[str, Mapping],
    labels: Mapping[str, str],
    risks: Mapping[str, float],
    scores: Mapping[str, Iterable[float]] | None = None,
    stage_name: str = "final",
    out_dir: Path | str | None = None,
    weights: Mapping[str, float] | None = None,
) -> dict[str, dict]:
    """Build evidence records and write them to ``evidence_<stage_name>.json``.

    Each record contains the label, risk score, signal components, weighted
    contributions, the scores observed in each batch the client appeared in,
    and a plain-language reason listing the observable signals behind the
    flag.
    """
    if weights is None:
        weights = load_config()["risk_weights"]
    else:
        from src.config import validate_weights

        weights = validate_weights(weights)

    scores = scores or {}
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_EVIDENCE_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    evidence: dict[str, dict] = {}

    for client in sorted(signals, key=str):
        record = signals[client]
        components = {
            name: round(float(record.get("components", {}).get(name, 0.0)), 4)
            for name in SIGNAL_NAMES
        }
        contributions = {
            name: round(weights[name] * components[name], 4) for name in SIGNAL_NAMES
        }
        label = labels.get(client, "Insufficient Evidence")
        score = float(risks.get(client, 0.0))
        batch_scores = [round(float(value), 4) for value in scores.get(client, [])]
        if not batch_scores:
            batch_scores = [round(score, 4)]

        evidence[client] = {
            "label": label,
            "risk_score": round(score, 4),
            "evidence_strength": round(score, 4),
            "components": components,
            "weighted_contributions": contributions,
            "in_cycle": components["loop"] > 0.0,
            "batches_observed": len(batch_scores),
            "batch_scores": batch_scores,
            "reason": _build_reason(label, components, weights),
        }

    output_path = out_dir / (
        "evidence.json" if stage_name in (None, "final") else f"evidence_{stage_name}.json"
    )
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(evidence, handle, sort_keys=True, separators=(",", ":"))

    return evidence
