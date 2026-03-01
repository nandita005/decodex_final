from src.preprocessing.load_data import load_all_data
from src.preprocessing.build_scrip_date_batches import build_batches

from src.network_analysis.build_trade_graph import (
    build_trade_graph,
    build_member_client_graph,
    save_graph_visual   # ⭐ IMPORTANT (missing before)
)

from src.network_analysis.centrality_metrics import compute_centrality
from src.network_analysis.cycle_detection import detect_cycles
from src.microstructure.price_volume import price_volume_features
from src.reasoning_engine.signal_fusion import fuse_signals

from src.risk_scoring.client_risk import (
    compute_client_risk,
    compute_member_risk
)

from src.classification.mechanism_classifier import classify_clients
from src.explainability.evidence_generator import generate_evidence


def run_pipeline():

    # ==================================================
    # LOAD DATA
    # ==================================================
    orders, trades, suspicious = load_all_data()

    print("\n===== DATA SUMMARY =====")
    print("Orders:", len(orders))
    print("Trades:", len(trades))
    print("Suspicious entries:", len(suspicious))

    # ==================================================
    # BUILD BATCHES
    # ==================================================
    batches = build_batches(orders, trades)
    print("Total batches:", len(batches))

    all_results = []

    # ==================================================
    # PROCESS EACH BATCH
    # ==================================================
    for key, (o_df, t_df) in batches.items():

        print(f"\n===== BATCH {key} =====")

        # ---------- BUILD GRAPH ----------
        G = build_trade_graph(t_df)

        print("Nodes:", len(G.nodes()))
        print("Edges:", len(G.edges()))

        # ---------- CYCLE DETECTION ----------
        cycle_nodes = detect_cycles(G)
        print("Cycle nodes detected:", len(cycle_nodes))

        # ---------- SAVE GRAPH (RED NODES) ----------
        if 10 < len(G.nodes()) < 1200:   # avoid freezing huge graphs
            scrip, date = key
            graph_name = f"{scrip}_{date}"

            save_graph_visual(
                G,
                graph_name,
                suspicious_nodes=cycle_nodes   # 🔴 RED nodes
            )

        # ---------- CENTRALITY ----------
        centrality = compute_centrality(G)

        reciprocity = centrality.get("reciprocity", 0)
        if reciprocity is None:
            reciprocity = 0

        print("Reciprocity:", round(reciprocity, 4))

        # ---------- MICROSTRUCTURE ----------
        micro = price_volume_features(t_df)

        # ---------- SIGNAL FUSION ----------
        signals = fuse_signals(centrality, micro)

        # ---------- RISK ----------
        risk = compute_client_risk(signals)

        # ---------- CLASSIFICATION ----------
        labels = classify_clients(
            risk,
            cycle_nodes,
            sync_scores=micro.get("sync_scores", {})
        )

        # ---------- EVIDENCE ----------
        evidence = generate_evidence(signals, labels)

        all_results.append(evidence)

    # ==================================================
    # FINAL SUMMARY
    # ==================================================
    print("\n===== PIPELINE COMPLETE =====")

    G_member = build_member_client_graph(trades)
    member_risk = compute_member_risk(G_member, risk)

    print("Member-Client links:", len(G_member.edges()))

    print("Top Member Risk:")
    print(
        sorted(
            member_risk.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]
    )


if __name__ == "__main__":
    run_pipeline()