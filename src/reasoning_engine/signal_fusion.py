"""Fuse network and microstructure signals into per-client components.

Each client receives five components in [0, 1], one per configured risk
weight: ``loop``, ``reciprocity``, ``sync``, ``infra`` and ``price``.
The weighted sum of these components (see ``config.yaml``) is the risk
score computed in :mod:`src.risk_scoring.client_risk`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

SIGNAL_NAMES = ("loop", "reciprocity", "sync", "infra", "price")


def _clip(value: object) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    if number != number:  # NaN guard
        return 0.0
    return min(max(number, 0.0), 1.0)


def fuse_signals(
    centrality: Mapping,
    micro: Mapping,
    cycle_nodes: Iterable | None = None,
) -> dict[str, dict]:
    """Build per-client signal records from centrality and microstructure data."""
    cycle_nodes = set(cycle_nodes or ())

    degree = centrality.get("degree", {})
    node_reciprocity = centrality.get("node_reciprocity", {})
    sync_scores = micro.get("sync_scores", {})
    infra_scores = micro.get("infra_scores", {})
    price_deviation = micro.get("price_deviation", {})
    volume = micro.get("volume", 0.0)

    signals: dict[str, dict] = {}

    for client, degree_score in degree.items():
        components = {
            "loop": 1.0 if client in cycle_nodes else 0.0,
            "reciprocity": _clip(node_reciprocity.get(client, 0.0)),
            "sync": _clip(sync_scores.get(client, 0.0)),
            "infra": _clip(infra_scores.get(client, 0.0)),
            "price": _clip(price_deviation.get(client, 0.0)),
        }
        signals[client] = {
            "network_score": _clip(degree_score),
            "volume": volume,
            "components": components,
        }

    return signals
