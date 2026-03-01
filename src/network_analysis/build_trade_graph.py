import networkx as nx
import matplotlib.pyplot as plt
import os


# =====================================================
# BUILD CLIENT ↔ CLIENT TRADE GRAPH
# =====================================================
def build_trade_graph(trades):

    G = nx.DiGraph()

    for _, row in trades.iterrows():

        buyer = row.get("Buy Client Code")
        seller = row.get("Sell Client Code")

        # skip bad rows
        if buyer is None or seller is None:
            continue

        if G.has_edge(seller, buyer):
            G[seller][buyer]["weight"] += 1
        else:
            G.add_edge(seller, buyer, weight=1)

    return G


# =====================================================
# BUILD MEMBER ↔ CLIENT GRAPH
# =====================================================
def build_member_client_graph(trades):

    Gm = nx.Graph()

    buy_member = "BUY_MEMBER_CODE"
    sell_member = "SELL_MEMBER_CODE"

    # if member fields missing → return empty graph safely
    if buy_member not in trades.columns or sell_member not in trades.columns:
        return Gm

    for _, row in trades.iterrows():

        b_member = row.get(buy_member)
        s_member = row.get(sell_member)
        b_client = row.get("Buy Client Code")
        s_client = row.get("Sell Client Code")

        if b_member and b_client:
            Gm.add_edge(b_member, b_client)

        if s_member and s_client:
            Gm.add_edge(s_member, s_client)

    return Gm


# =====================================================
# SAVE GRAPH VISUAL (RED = suspicious)
# =====================================================
def save_graph_visual(G, name, suspicious_nodes=None):

    suspicious_nodes = suspicious_nodes or []

    os.makedirs("outputs/graphs", exist_ok=True)

    MAX_NODES = 100

    # visualization cap
    if len(G.nodes()) > MAX_NODES:
        top_nodes = sorted(
            G.degree,
            key=lambda x: x[1],
            reverse=True
        )[:MAX_NODES]

        top_nodes = [n for n, _ in top_nodes]
        G_vis = G.subgraph(top_nodes)
    else:
        G_vis = G

    plt.figure(figsize=(10, 8))
    pos = nx.spring_layout(G_vis, seed=42)

    # 🔴 suspicious coloring
    node_colors = [
        "red" if n in suspicious_nodes else "skyblue"
        for n in G_vis.nodes()
    ]

    nx.draw_networkx_nodes(
        G_vis,
        pos,
        node_size=300,
        node_color=node_colors
    )

    nx.draw_networkx_edges(
        G_vis,
        pos,
        arrows=True,
        arrowsize=10
    )

    nx.draw_networkx_labels(
        G_vis,
        pos,
        font_size=7
    )

    plt.title(f"Trade Network - {name}")
    plt.axis("off")

    plt.savefig(f"outputs/graphs/{name}.png", dpi=300)
    plt.close()