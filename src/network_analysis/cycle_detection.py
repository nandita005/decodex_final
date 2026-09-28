"""Directed cycle detection on the trade graph."""

from __future__ import annotations

import networkx as nx


def detect_cycles(graph: nx.DiGraph) -> set:
    """Return every node that lies on at least one directed cycle.

    A node belongs to a directed cycle if and only if it is part of a
    strongly connected component with more than one node, or it has a
    self-loop.  This is an exact characterisation and runs in O(V + E).
    """
    cycle_nodes: set = set()

    for component in nx.strongly_connected_components(graph):
        if len(component) > 1:
            cycle_nodes.update(component)

    cycle_nodes.update(node for node in graph.nodes() if graph.has_edge(node, node))

    return cycle_nodes


def find_cycle_examples(graph: nx.DiGraph, limit: int = 25) -> list[list]:
    """Return up to ``limit`` representative cycles as node lists.

    Used for evidence generation, e.g. ``["A", "B", "C"]`` means the cycle
    A -> B -> C -> A.  Components are visited in a deterministic order so
    repeated runs on the same graph return the same cycles.
    """
    examples: list[list] = []

    components = [
        component
        for component in nx.strongly_connected_components(graph)
        if len(component) > 1
    ]
    components.sort(key=lambda component: sorted(map(str, component)))

    for component in components:
        if len(examples) >= limit:
            break
        subgraph = graph.subgraph(sorted(component, key=str))
        try:
            edges = nx.find_cycle(subgraph)
        except nx.NetworkXNoCycle:
            continue
        examples.append([source for source, _target in edges])

    for node in sorted(graph.nodes(), key=str):
        if len(examples) >= limit:
            break
        if graph.has_edge(node, node):
            examples.append([node])

    return examples
