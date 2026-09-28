from __future__ import annotations

import networkx as nx
import pytest

from src.classification.mechanism_classifier import classify_clients
from src.reasoning_engine.signal_fusion import fuse_signals
from src.risk_scoring.client_risk import compute_client_risk, compute_member_risk


def _centrality() -> dict:
    return {
        "degree": {"A": 0.5, "B": 0.25},
        "betweenness": {"A": 0.1, "B": 0.0},
        "reciprocity": 0.8,
        "node_reciprocity": {"A": 1.0, "B": 0.0},
    }


def _micro() -> dict:
    return {
        "avg_price": 100.0,
        "volume": 1000.0,
        "sync_scores": {"A": 0.5, "B": 0.0},
        "infra_scores": {"A": 0.25, "B": 0.0},
        "price_deviation": {"A": 0.4, "B": 0.0},
    }


def test_fuse_signals_components_present_and_bounded():
    signals = fuse_signals(_centrality(), _micro(), cycle_nodes={"A"})
    assert set(signals) == {"A", "B"}
    for record in signals.values():
        assert set(record["components"]) == {
            "loop",
            "reciprocity",
            "sync",
            "infra",
            "price",
        }
        for value in record["components"].values():
            assert 0.0 <= value <= 1.0
    assert signals["A"]["components"]["loop"] == 1.0
    assert signals["B"]["components"]["loop"] == 0.0


def test_compute_client_risk_weighted_sum(default_weights):
    signals = fuse_signals(_centrality(), _micro(), cycle_nodes={"A"})
    risk = compute_client_risk(signals, default_weights)

    expected_a = (
        0.25 * 1.0  # loop
        + 0.20 * 1.0  # reciprocity
        + 0.20 * 0.5  # sync
        + 0.20 * 0.25  # infra
        + 0.15 * 0.4  # price
    )
    assert risk["A"] == pytest.approx(expected_a)
    for score in risk.values():
        assert 0.0 <= score <= 1.0


def test_compute_client_risk_validates_weights(default_weights):
    signals = fuse_signals(_centrality(), _micro())
    bad = dict(default_weights, loop=-0.1, price=0.35)
    with pytest.raises(ValueError):
        compute_client_risk(signals, bad)


def test_compute_client_risk_empty_signals(default_weights):
    assert compute_client_risk({}, default_weights) == {}


def test_compute_client_risk_ignores_missing_components(default_weights):
    risk = compute_client_risk({"A": {"components": {}}}, default_weights)
    assert risk["A"] == 0.0


def test_compute_member_risk_sums_linked_clients():
    member_graph = nx.DiGraph()
    member_graph.add_edge("M1", "A")
    member_graph.add_edge("M1", "B")
    member_graph.add_edge("M2", "B")
    scores = {"A": 0.5, "B": 0.3}
    member_risk = compute_member_risk(member_graph, scores)
    assert member_risk["M1"] == pytest.approx(0.8)
    assert member_risk["M2"] == pytest.approx(0.3)


def test_compute_member_risk_skips_unscored_clients():
    member_graph = nx.DiGraph()
    member_graph.add_edge("M1", "A")
    member_graph.add_edge("M1", "UNKNOWN")
    assert compute_member_risk(member_graph, {"A": 0.4}) == {"M1": 0.4}


def test_classify_circular_requires_cycle_and_threshold():
    risk = {"A": 0.6, "B": 0.6}
    labels = classify_clients(risk, cycle_nodes={"A"})
    assert labels["A"] == "Potential Circular Trading"
    assert labels["B"] == "Insufficient Evidence"  # 0.6 <= 0.65


def test_classify_coordinated_when_no_cycle():
    labels = classify_clients({"A": 0.7}, cycle_nodes=set())
    assert labels["A"] == "Coordinated Trading Indicators"


def test_classify_pump_dump_requires_price_signal():
    signals_no_price = {
        "A": {"components": {"price": 0.1}},
        "B": {"components": {"price": 0.8}},
    }
    risk = {"A": 0.7, "B": 0.7}
    labels = classify_clients(risk, cycle_nodes=set(), signals=signals_no_price)
    assert labels["A"] == "Coordinated Trading Indicators"
    assert labels["B"] == "Potential Pump and Dump"


def test_classify_low_score_insufficient():
    labels = classify_clients({"A": 0.05, "B": 0.3}, cycle_nodes=set())
    assert labels == {"A": "Insufficient Evidence", "B": "Insufficient Evidence"}
