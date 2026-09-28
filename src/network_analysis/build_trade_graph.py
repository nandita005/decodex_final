"""Trade graph construction and visualisation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless-safe backend

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

from src.config import PROJECT_ROOT
from src.preprocessing.clean_trades import normalize_id

DEFAULT_GRAPH_DIR = PROJECT_ROOT / "outputs" / "graphs"

MAX_VISUAL_NODES = 100  # only the densest nodes are drawn


def build_trade_graph(trades: pd.DataFrame) -> nx.DiGraph:
    """Build a directed client-to-client graph from a trade batch.

    One directed edge ``seller -> buyer`` per trade; the edge weight counts
    trades between the pair.  Rows without valid client codes are skipped.
    """
    graph = nx.DiGraph()

    if trades.empty or "Buy Client Code" not in trades.columns:
        return graph

    pairs = trades[["Buy Client Code", "Sell Client Code"]].itertuples(
        index=False, name=None
    )

    for buyer_raw, seller_raw in pairs:
        buyer = normalize_id(buyer_raw)
        seller = normalize_id(seller_raw)
        if buyer is None or seller is None:
            continue
        if graph.has_edge(seller, buyer):
            graph[seller][buyer]["weight"] += 1
        else:
            graph.add_edge(seller, buyer, weight=1)

    return graph


def build_member_client_graph(trades: pd.DataFrame) -> nx.DiGraph:
    """Build a directed member-client graph with edges ``member -> client``.

    The directed edge keeps the member/client orientation explicit, so
    downstream aggregation can attribute client scores to members without
    guessing which endpoint is which.
    """
    graph = nx.DiGraph()

    buy_member = "BUY_MEMBER_CODE"
    sell_member = "SELL_MEMBER_CODE"

    if (
        trades.empty
        or buy_member not in trades.columns
        or sell_member not in trades.columns
    ):
        return graph

    rows = trades[
        [
            buy_member,
            sell_member,
            "Buy Client Code",
            "Sell Client Code",
        ]
    ].itertuples(index=False, name=None)

    for row_member_buy, row_member_sell, buyer_raw, seller_raw in rows:
        buyer = normalize_id(buyer_raw)
        seller = normalize_id(seller_raw)
        member_buy = normalize_id(row_member_buy)
        member_sell = normalize_id(row_member_sell)

        if member_buy and buyer:
            graph.add_edge(member_buy, buyer)
        if member_sell and seller:
            graph.add_edge(member_sell, seller)

    return graph


def save_graph_visual(
    graph: nx.DiGraph,
    name: str,
    suspicious_nodes: set | None = None,
    out_dir: Path | str | None = None,
) -> Path:
    """Render a trade graph to ``<out_dir>/<name>.png`` and return the path.

    Nodes flagged in ``suspicious_nodes`` are drawn in red.  Graphs larger
    than ``MAX_VISUAL_NODES`` are reduced to the highest-degree nodes so
    layout stays fast and readable.
    """
    suspicious_nodes = suspicious_nodes or set()
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_GRAPH_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if len(graph.nodes()) > MAX_VISUAL_NODES:
        top_nodes = sorted(
            graph.degree, key=lambda item: item[1], reverse=True
        )[:MAX_VISUAL_NODES]
        visual_graph = graph.subgraph([node for node, _ in top_nodes])
    else:
        visual_graph = graph

    plt.figure(figsize=(10, 8))
    position = nx.spring_layout(visual_graph, seed=42)

    node_colors = [
        "red" if node in suspicious_nodes else "skyblue"
        for node in visual_graph.nodes()
    ]

    nx.draw_networkx_nodes(
        visual_graph, position, node_size=300, node_color=node_colors
    )
    nx.draw_networkx_edges(
        visual_graph, position, arrows=True, arrowsize=10
    )
    nx.draw_networkx_labels(visual_graph, position, font_size=7)

    plt.title(f"Trade Network - {name}")
    plt.axis("off")

    output_path = out_dir / f"{name}.png"
    plt.savefig(output_path, dpi=300)
    plt.close()

    return output_path
