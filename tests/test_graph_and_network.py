from __future__ import annotations

import networkx as nx
import pandas as pd

from src.network_analysis.build_trade_graph import (
    build_member_client_graph,
    build_trade_graph,
    save_graph_visual,
)
from src.network_analysis.centrality_metrics import compute_centrality
from src.network_analysis.cycle_detection import detect_cycles, find_cycle_examples


def test_build_trade_graph_counts_edges():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", "B", "A"],
            "Sell Client Code": ["B", "C", "B"],
        }
    )
    graph = build_trade_graph(trades)
    assert set(graph.nodes()) == {"A", "B", "C"}
    assert graph["B"]["A"]["weight"] == 2  # B->A twice
    assert graph["C"]["B"]["weight"] == 1


def test_build_trade_graph_skips_missing_clients():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", None],
            "Sell Client Code": [None, "B"],
        }
    )
    graph = build_trade_graph(trades)
    assert graph.number_of_edges() == 0


def test_build_trade_graph_empty():
    assert build_trade_graph(pd.DataFrame()).number_of_edges() == 0


def test_build_member_client_graph_orientation(sample_trades):
    graph = build_member_client_graph(sample_trades)
    assert graph.number_of_edges() > 0
    # every edge is stored member-first
    for member, client in graph.edges():
        assert member in {"1", "2"}


def test_build_member_client_graph_missing_columns():
    trades = pd.DataFrame({"Buy Client Code": ["A"], "Sell Client Code": ["B"]})
    assert build_member_client_graph(trades).number_of_edges() == 0


def test_save_graph_visual_writes_png(tmp_path, sample_trades):
    graph = build_trade_graph(sample_trades)
    path = save_graph_visual(graph, "test_batch", suspicious_nodes={"A"}, out_dir=tmp_path)
    assert path.exists()
    assert path.suffix == ".png"
    assert path.stat().st_size > 0


def test_detect_cycles_triangle():
    graph = nx.DiGraph([("A", "B"), ("B", "C"), ("C", "A")])
    assert detect_cycles(graph) == {"A", "B", "C"}


def test_detect_cycles_acyclic_chain():
    graph = nx.DiGraph([("A", "B"), ("B", "C")])
    assert detect_cycles(graph) == set()


def test_detect_cycles_mutual_pair_and_self_loop():
    graph = nx.DiGraph([("A", "B"), ("B", "A"), ("C", "C")])
    assert detect_cycles(graph) == {"A", "B", "C"}


def test_find_cycle_examples_deterministic():
    graph = nx.DiGraph([("A", "B"), ("B", "C"), ("C", "A"), ("C", "D")])
    first = find_cycle_examples(graph)
    second = find_cycle_examples(graph)
    assert first == second
    assert first[0] == ["A", "B", "C"]


def test_find_cycle_examples_limit():
    graph = nx.DiGraph([("A", "B"), ("B", "C"), ("C", "A")])
    assert len(find_cycle_examples(graph, limit=1)) == 1


def test_centrality_keys_and_bounds():
    graph = nx.DiGraph([("A", "B"), ("B", "A"), ("B", "C")])
    centrality = compute_centrality(graph)
    assert set(centrality) == {"degree", "betweenness", "reciprocity", "node_reciprocity"}
    for value in centrality["degree"].values():
        # networkx degree centrality for digraphs counts in+out degree
        assert 0.0 <= value <= 2.0
    assert 0.0 <= centrality["reciprocity"] <= 1.0
    for value in centrality["node_reciprocity"].values():
        assert 0.0 <= value <= 1.0


def test_centrality_is_deterministic():
    graph = nx.DiGraph([("A", "B"), ("B", "C"), ("C", "A"), ("A", "C")])
    first = compute_centrality(graph)
    second = compute_centrality(graph)
    assert first == second


def test_centrality_empty_graph():
    centrality = compute_centrality(nx.DiGraph())
    assert centrality["degree"] == {}
    assert centrality["reciprocity"] == 0.0


def test_centrality_no_edges():
    graph = nx.DiGraph()
    graph.add_node("A")
    centrality = compute_centrality(graph)
    assert centrality["reciprocity"] == 0.0
    assert list(centrality["degree"]) == ["A"]
    assert centrality["node_reciprocity"] == {}
