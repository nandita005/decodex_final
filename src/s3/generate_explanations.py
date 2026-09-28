"""Stage 3: explainable review notes for escalated clients."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from src.config import CONFIG_PATH, load_config
from src.reasoning_engine.signal_fusion import SIGNAL_NAMES

DEFAULT_OUTPUT_DIR = Path(CONFIG_PATH).parent / "outputs"

HIGH_SCORE_BAND = 0.75
MEDIUM_SCORE_BAND = 0.5


def generate_explanations(
    escalated: list[tuple[str, float]],
    combined: Mapping[str, Mapping] | None = None,
    out_dir: Path | str | None = None,
) -> dict[str, dict]:
    """Build an explainable review report for escalated clients.

    For each client the report contains:

    - ``classification`` - High / Medium / Low review priority (score band)
    - ``evidence_type``  - the signals contributing most to the score
    - ``reason``         - plain-language reason based on those signals
    - ``confidence``     - HIGH when the score is stable across batches
    - ``stability``      - score spread across batches (0 = consistent)
    - ``final_score``    - aggregated score used for ranking

    The report is written to ``reports/escalation_report.json``.  Output is
    for analyst triage; it is not a regulatory or legal determination.
    """
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    reports_dir = out_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    combined = combined or {}
    weights = load_config()["risk_weights"]

    report: dict[str, dict] = {}

    for client, score in escalated:
        record = combined.get(client, {})
        components = record.get("components", {}) or {}
        stability = float(record.get("stability", 0.0) or 0.0)
        label = record.get("label", "Insufficient Evidence")

        ranked_signals = sorted(
            SIGNAL_NAMES,
            key=lambda name: weights.get(name, 0.0) * float(components.get(name, 0.0) or 0.0),
            reverse=True,
        )
        evidence_types = [
            name
            for name in ranked_signals
            if weights.get(name, 0.0) * float(components.get(name, 0.0) or 0.0) > 0
        ]

        if score > HIGH_SCORE_BAND:
            priority = "High"
            reason = (
                "Highest-ranked review candidate: the weighted signal score is "
                "high and the contributing signals are listed above."
            )
        elif score > MEDIUM_SCORE_BAND:
            priority = "Medium"
            reason = (
                "Moderate weighted signal score; contributing signals are "
                "listed above."
            )
        else:
            priority = "Low"
            reason = (
                "Lower weighted signal score; retained for completeness of the "
                "review queue."
            )

        confidence = "HIGH" if stability <= 0.05 else (
            "MEDIUM" if stability <= 0.15 else "LOW"
        )

        report[client] = {
            "classification": f"{priority} review priority",
            "signal_label": label,
            "evidence_type": evidence_types,
            "reason": reason,
            "confidence": confidence,
            "stability": round(stability, 4),
            "final_score": round(float(score), 4),
            "review_note": (
                "Flagged for analyst review based on computed signals; this is "
                "not a finding of market abuse or a regulatory determination."
            ),
        }

    with (reports_dir / "escalation_report.json").open(
        "w", encoding="utf-8"
    ) as handle:
        json.dump(report, handle, indent=2, sort_keys=True)

    return report
