"""Risk scoring: weighted signal fusion and member-level aggregation."""

from __future__ import annotations

from collections.abc import Mapping

import networkx as nx

from src.config import load_config, validate_weights
from src.reasoning_engine.signal_fusion import SIGNAL_NAMES


def compute_client_risk(
    signals: Mapping[str, Mapping], weights: Mapping | None = None
) -> dict[str, float]:
    """Compute the weighted risk score for every client.

    ``score = sum(weight_i * component_i)`` over the configured signals.
    Weights are validated (present, numeric, non-negative, summing to ~1.0)
    and every component is in [0, 1], so the resulting score is bounded in
    [0, 1] and can be read as an interpretable share of maximum possible
    signal contribution.

    This is an analytical prioritisation score for triage - not a regulatory
    or legal determination.
    """
    if weights is None:
        weights = load_config()["risk_weights"]
    else:
        weights = validate_weights(weights)

    risk: dict[str, float] = {}
    for client, record in signals.items():
        components = record.get("components", {})
        score = 0.0
        for name in SIGNAL_NAMES:
            value = components.get(name, 0.0)
            try:
                value = float(value)
            except (TypeError, ValueError):
                value = 0.0
            score += weights[name] * value
        if score != score:  # NaN guard
            score = 0.0
        risk[client] = float(min(max(score, 0.0), 1.0))

    return risk


def compute_member_risk(
    member_client_graph: nx.DiGraph, client_risk: Mapping[str, float]
) -> dict[str, float]:
    """Aggregate client risk scores to the member (broker) level.

    Edges in the member-client graph are directed ``member -> client``, so
    each linked client's score is added to its member.  Members only receive
    scores for clients that have a risk score.
    """
    member_risk: dict[str, float] = {}

    for member, client in member_client_graph.edges():
        score = client_risk.get(client)
        if score is None:
            continue
        member_risk[member] = member_risk.get(member, 0.0) + float(score)

    return member_risk
