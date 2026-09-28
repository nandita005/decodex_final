"""Mechanism classification backed by observable signals.

Labels are review triage categories produced from computed signals; they
are not determinations of wrongdoing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

CYCLE_THRESHOLD = 0.5
HIGH_SCORE_THRESHOLD = 0.65
PRICE_ANOMALY_THRESHOLD = 0.5

LABEL_CIRCULAR = "Potential Circular Trading"
LABEL_PUMP_DUMP = "Potential Pump and Dump"
LABEL_COORDINATED = "Coordinated Trading Indicators"
LABEL_INSUFFICIENT = "Insufficient Evidence"


def classify_clients(
    risk: Mapping[str, float],
    cycle_nodes: Iterable,
    signals: Mapping[str, Mapping] | None = None,
) -> dict[str, str]:
    """Assign a review label to every client based on its risk score.

    Rules (thresholds are module constants documented in the README):

    - client participates in a detected trade cycle and score > 0.5
      -> "Potential Circular Trading"
    - score > 0.65 with an elevated price-deviation component (>= 0.5)
      -> "Potential Pump and Dump"
    - score > 0.65 otherwise
      -> "Coordinated Trading Indicators"
    - everything else
      -> "Insufficient Evidence"
    """
    cycle_nodes = set(cycle_nodes)
    signals = signals or {}

    labels: dict[str, str] = {}

    for client, score in sorted(risk.items()):
        components = signals.get(client, {}).get("components", {})
        price_component = float(components.get("price", 0.0) or 0.0)

        if client in cycle_nodes and score > CYCLE_THRESHOLD:
            labels[client] = LABEL_CIRCULAR
        elif score > HIGH_SCORE_THRESHOLD and price_component >= PRICE_ANOMALY_THRESHOLD:
            labels[client] = LABEL_PUMP_DUMP
        elif score > HIGH_SCORE_THRESHOLD:
            labels[client] = LABEL_COORDINATED
        else:
            labels[client] = LABEL_INSUFFICIENT

    return labels
