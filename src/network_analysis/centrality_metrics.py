"""Centrality and reciprocity metrics for the trade graph."""

from __future__ import annotations

import networkx as nx

BETWEENNESS_SAMPLE = 50
RANDOM_SEED = 42


def compute_centrality(graph: nx.DiGraph) -> dict:
    """Compute network metrics used by signal fusion.

    Returns:
        - ``degree``: degree centrality per node (in [0, 1])
        - ``betweenness``: betweenness centrality per node, seeded sampling
          for reproducibility
        - ``reciprocity``: graph-level reciprocity (share of edges with a
          return edge)
        - ``node_reciprocity``: per-node share of incident edges that are
          reciprocal
    """
    if graph.number_of_nodes() == 0:
        return {
            "degree": {},
            "betweenness": {},
            "reciprocity": 0.0,
            "node_reciprocity": {},
        }

    degree = nx.degree_centrality(graph)

    if graph.number_of_edges() == 0:
        return {
            "degree": degree,
            "betweenness": {node: 0.0 for node in graph.nodes()},
            "reciprocity": 0.0,
            "node_reciprocity": {},
        }

    reciprocity = float(nx.reciprocity(graph))
    node_reciprocity = {
        node: float(value)
        for node, value in nx.reciprocity(graph, list(graph.nodes())).items()
    }

    sample_k = min(BETWEENNESS_SAMPLE, graph.number_of_nodes())
    betweenness = nx.betweenness_centrality(graph, k=sample_k, seed=RANDOM_SEED)

    return {
        "degree": degree,
        "betweenness": betweenness,
        "reciprocity": reciprocity,
        "node_reciprocity": node_reciprocity,
    }
