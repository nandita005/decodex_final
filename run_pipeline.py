"""End-to-end entry point for the surveillance pipeline.

Run from anywhere::

    python run_pipeline.py

Stages:
    load data -> clean -> (scrip, date) batches -> trade graph ->
    cycle detection -> centrality -> microstructure features ->
    signal fusion -> risk scoring -> classification -> evidence ->
    member aggregation -> escalation / explanations -> reports
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pandas as pd

from src.classification.mechanism_classifier import classify_clients
from src.config import PROJECT_ROOT, load_config
from src.explainability.evidence_generator import generate_evidence
from src.microstructure.price_volume import price_volume_features
from src.network_analysis.build_trade_graph import (
    build_member_client_graph,
    build_trade_graph,
    save_graph_visual,
)
from src.network_analysis.centrality_metrics import compute_centrality
from src.network_analysis.cycle_detection import detect_cycles, find_cycle_examples
from src.preprocessing.build_scrip_date_batches import build_batches
from src.preprocessing.load_data import load_all_data
from src.reasoning_engine.signal_fusion import SIGNAL_NAMES, fuse_signals
from src.risk_scoring.client_risk import compute_client_risk, compute_member_risk
from src.s3.compute_composite_risk import compute_composite_risk
from src.s3.generate_explanations import generate_explanations
from src.s3.integrate_evidence import integrate_evidence
from src.s3.select_escalation import select_escalation

MIN_GRAPH_NODES = 10  # below this, graph visualisation is skipped
MAX_GRAPH_NODES = 1200  # above this, graph visualisation is skipped

DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs"


def _configure_console() -> None:
    """Make console output safe for non-UTF-8 Windows terminals."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001 - never fail over logging setup
                pass


def _safe_name(value: object) -> str:
    """Filesystem-safe representation of a batch key part."""
    text = str(value).strip().replace(" ", "_").replace(":", "-")
    return text or "unknown"


def _percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, int(fraction * len(sorted_values))))
    return sorted_values[index]


def run_pipeline(output_root: Path | None = None) -> dict:
    """Run the full pipeline and return the metrics summary."""
    _configure_console()
    output_root = Path(output_root) if output_root is not None else DEFAULT_OUTPUT_ROOT

    tables_dir = output_root / "tables"
    reports_dir = output_root / "reports"
    metrics_dir = output_root / "metrics"
    graphs_dir = output_root / "graphs"
    evidence_dir = output_root / "evidence_logs"
    for directory in (tables_dir, reports_dir, metrics_dir, graphs_dir, evidence_dir):
        directory.mkdir(parents=True, exist_ok=True)

    config = load_config()
    weights = config["risk_weights"]
    sync_window = config["sync_window_seconds"]

    # ==================================================
    # LOAD + CLEAN DATA
    # ==================================================
    orders, trades, suspicious = load_all_data()

    print("\n===== DATA SUMMARY =====")
    print("Orders:", len(orders))
    print("Trades:", len(trades))
    print("Suspicious entries:", len(suspicious))
    print("Risk weights:", weights)
    print("Sync window (seconds):", sync_window)

    # ==================================================
    # BUILD BATCHES
    # ==================================================
    batches = build_batches(orders, trades)
    print("Total batches:", len(batches))

    client_scores: dict[str, list[float]] = {}
    client_worst: dict[str, dict] = {}
    cycle_entities: set = set()
    batch_rows: list[dict] = []
    graphs_generated = 0
    cycles_found: list[dict] = []

    # ==================================================
    # PROCESS EACH BATCH
    # ==================================================
    for key, (orders_batch, trades_batch) in batches.items():
        scrip, date = key
        tag = f"{_safe_name(scrip)}_{_safe_name(date)}"

        print(f"\n===== BATCH {tag} =====")

        graph = build_trade_graph(trades_batch)
        print("Nodes:", graph.number_of_nodes())
        print("Edges:", graph.number_of_edges())

        cycle_nodes = detect_cycles(graph)
        print("Cycle nodes detected:", len(cycle_nodes))
        cycle_entities.update(cycle_nodes)

        cycle_examples = find_cycle_examples(graph)
        for example in cycle_examples:
            cycles_found.append({"batch": tag, "cycle": example})

        graph_file = ""
        if MIN_GRAPH_NODES < graph.number_of_nodes() < MAX_GRAPH_NODES:
            path = save_graph_visual(
                graph, tag, suspicious_nodes=cycle_nodes, out_dir=graphs_dir
            )
            graph_file = path.name
            graphs_generated += 1

        centrality = compute_centrality(graph)
        reciprocity = centrality.get("reciprocity", 0) or 0
        print("Reciprocity:", round(float(reciprocity), 4))

        micro = price_volume_features(trades_batch, sync_window_seconds=sync_window)
        signals = fuse_signals(centrality, micro, cycle_nodes)
        risk = compute_client_risk(signals, weights)

        for client, score in risk.items():
            client_scores.setdefault(client, []).append(score)
            previous = client_worst.get(client)
            if previous is None or score > previous["score"]:
                client_worst[client] = {
                    "score": score,
                    "signals": signals[client],
                }

        batch_rows.append(
            {
                "batch": tag,
                "scrip_code": str(scrip),
                "trade_date": str(date),
                "orders_in_batch": len(orders_batch),
                "trades_in_batch": len(trades_batch),
                "graph_nodes": graph.number_of_nodes(),
                "graph_edges": graph.number_of_edges(),
                "cycle_nodes": len(cycle_nodes),
                "graph_reciprocity": round(float(reciprocity), 4),
                "graph_file": graph_file,
                "max_client_risk": round(max(risk.values()), 4) if risk else 0.0,
            }
        )

    # ==================================================
    # AGGREGATE + CLASSIFY
    # ==================================================
    aggregated_signals: dict[str, dict] = {}
    worst_risk: dict[str, float] = {}

    for client, record in client_worst.items():
        aggregated_signals[client] = record["signals"]
        worst_risk[client] = record["score"]

    # loop component reflects cycle participation in ANY batch
    for client in aggregated_signals:
        if client in cycle_entities:
            aggregated_signals[client]["components"]["loop"] = 1.0

    labels = classify_clients(worst_risk, cycle_entities, aggregated_signals)

    evidence = generate_evidence(
        aggregated_signals,
        labels,
        worst_risk,
        scores=client_scores,
        stage_name="final",
        out_dir=evidence_dir,
        weights=weights,
    )

    # ==================================================
    # MEMBER RISK
    # ==================================================
    member_graph = build_member_client_graph(trades)
    member_risk = compute_member_risk(member_graph, worst_risk)

    member_clients: dict[str, set] = {}
    for member, client in member_graph.edges():
        member_clients.setdefault(member, set()).add(client)

    print("\nMember-Client links:", member_graph.number_of_edges())
    print(
        "Top member risk:",
        sorted(member_risk.items(), key=lambda item: (-item[1], str(item[0])))[:5],
    )

    # ==================================================
    # STAGE 3: INTEGRATION, SCORING, ESCALATION
    # ==================================================
    combined = integrate_evidence(evidence, out_dir=output_root)
    final_risk = compute_composite_risk(combined, out_dir=output_root)
    escalated = select_escalation(final_risk, out_dir=output_root)
    explanation_report = generate_explanations(escalated, combined, out_dir=output_root)

    # ==================================================
    # OUTPUT TABLES
    # ==================================================
    final_rows = []
    for client, record in combined.items():
        components = record.get("components", {}) or {}
        final_rows.append(
            {
                "client_id": client,
                "final_score": final_risk.get(client, 0.0),
                "worst_batch_score": record["stage1_score"],
                "mean_batch_score": record["stage2_score"],
                "stability": record["stability"],
                "batches_observed": record["batches_observed"],
                "in_cycle": client in cycle_entities,
                "label": record["label"],
                **{
                    f"signal_{name}": components.get(name, 0.0)
                    for name in SIGNAL_NAMES
                },
            }
        )
    final_rows.sort(key=lambda row: (-row["final_score"], row["client_id"]))
    final_table = pd.DataFrame(final_rows)
    final_table_path = tables_dir / "final_risk_results.csv"
    final_table.to_csv(final_table_path, index=False)

    member_rows = []
    for member, score in member_risk.items():
        linked = member_clients.get(member, set())
        scored = [client for client in linked if client in worst_risk]
        member_rows.append(
            {
                "member_code": member,
                "risk_score_sum": round(score, 4),
                "mean_client_score": round(score / len(scored), 4) if scored else 0.0,
                "linked_clients": len(linked),
                "scored_clients": len(scored),
            }
        )
    member_rows.sort(key=lambda row: (-row["risk_score_sum"], row["member_code"]))
    pd.DataFrame(member_rows).to_csv(
        tables_dir / "member_risk_results.csv", index=False
    )

    evidence_rows = []
    for client, record in evidence.items():
        ranked = sorted(
            record["weighted_contributions"].items(),
            key=lambda item: (-item[1], item[0]),
        )
        top_signals = [name for name, value in ranked if value > 0][:3]
        evidence_rows.append(
            {
                "client_id": client,
                "label": record["label"],
                "risk_score": record["risk_score"],
                "final_score": final_risk.get(client, 0.0),
                "evidence_strength": record["evidence_strength"],
                "batches_observed": record["batches_observed"],
                "in_cycle": record["in_cycle"],
                "top_signals": ";".join(top_signals),
                "reason": record["reason"],
            }
        )
    evidence_rows.sort(
        key=lambda row: (-row["risk_score"], row["client_id"])
    )
    pd.DataFrame(evidence_rows).to_csv(
        tables_dir / "evidence_report.csv", index=False
    )

    batch_table = pd.DataFrame(batch_rows)
    batch_table.to_csv(tables_dir / "batch_results.csv", index=False)

    cycles_rows = [
        {"batch": entry["batch"], "cycle": " -> ".join(map(str, entry["cycle"]))}
        for entry in cycles_found
    ]
    pd.DataFrame(cycles_rows).to_csv(tables_dir / "detected_cycles.csv", index=False)

    # ==================================================
    # METRICS + SUMMARY REPORT
    # ==================================================
    scores_sorted = sorted(final_risk.values())
    label_distribution: dict[str, int] = {}
    for label in labels.values():
        label_distribution[label] = label_distribution.get(label, 0) + 1

    classified_count = sum(
        count
        for label, count in label_distribution.items()
        if label != "Insufficient Evidence"
    )

    if scores_sorted:
        risk_stats = {
            "min": round(scores_sorted[0], 4),
            "mean": round(sum(scores_sorted) / len(scores_sorted), 4),
            "median": round(statistics.median(scores_sorted), 4),
            "p95": round(_percentile(scores_sorted, 0.95), 4),
            "max": round(scores_sorted[-1], 4),
        }
    else:
        risk_stats = {"min": 0.0, "mean": 0.0, "median": 0.0, "p95": 0.0, "max": 0.0}

    output_files = [
        "outputs/tables/final_risk_results.csv",
        "outputs/tables/member_risk_results.csv",
        "outputs/tables/evidence_report.csv",
        "outputs/tables/batch_results.csv",
        "outputs/tables/detected_cycles.csv",
        "outputs/metrics/metrics.json",
        "outputs/reports/summary_report.md",
        "outputs/reports/escalation_report.json",
        "outputs/evidence_logs/evidence.json",
        "outputs/final_risk.json",
        "outputs/stage3_combined.json",
        "outputs/escalated.json",
        "outputs/borderline.json",
    ]

    metrics = {
        "counts": {
            "orders": len(orders),
            "trades": len(trades),
            "suspicious_records": len(suspicious),
            "batches": len(batches),
            "graphs_generated": graphs_generated,
            "cycle_related_entities": len(cycle_entities),
            "clients_scored": len(final_risk),
            "classified_entities": classified_count,
            "evidence_records": len(evidence),
            "members_with_client_links": len(member_clients),
            "members_with_risk_score": len(member_risk),
            "escalated": len(escalated),
            "detected_cycles_listed": len(cycles_found),
        },
        "risk_statistics": risk_stats,
        "label_distribution": dict(sorted(label_distribution.items())),
        "risk_weights": weights,
        "sync_window_seconds": sync_window,
        "output_files": output_files,
    }

    metrics_path = metrics_dir / "metrics.json"
    with metrics_path.open("w", encoding="utf-8") as handle:
        json.dump(metrics, handle, indent=2, sort_keys=True)

    summary_lines = [
        "# Pipeline Summary Report",
        "",
        "Analytical surveillance run over the bundled order/trade data. Scores are",
        "prioritisation aids for review, not regulatory or legal determinations.",
        "",
        "## Data",
        "",
        f"- Orders loaded: **{len(orders)}**",
        f"- Trades loaded: **{len(trades)}**",
        f"- Suspicious/watchlist records: **{len(suspicious)}**",
        f"- Batches (scrip x date): **{len(batches)}**",
        "",
        "## Network analysis",
        "",
        f"- Graphs generated: **{graphs_generated}** "
        f"(nodes outside {MIN_GRAPH_NODES}-{MAX_GRAPH_NODES} skipped for layout)",
        f"- Cycle-related entities (any batch): **{len(cycle_entities)}**",
        f"- Representative cycles listed: **{len(cycles_found)}**",
        "",
        "## Risk scoring",
        "",
        f"- Configured weights: `{weights}`",
        f"- Sync window: {sync_window} seconds",
        f"- Clients scored: **{len(final_risk)}**",
        "- Final score statistics: "
        + ", ".join(f"{key}={value}" for key, value in risk_stats.items()),
        "",
        "## Classification",
        "",
    ]
    for label, count in sorted(label_distribution.items()):
        summary_lines.append(f"- {label}: **{count}**")
    summary_lines += [
        f"- Classified for review (non-'Insufficient Evidence'): **{classified_count}**",
        "",
        "## Evidence and escalation",
        "",
        f"- Evidence records: **{len(evidence)}**",
        f"- Escalated for review: **{len(escalated)}**",
        "",
        "## Output locations",
        "",
    ]
    summary_lines += [f"- `{path}`" for path in output_files]
    summary_lines += [
        "- `outputs/graphs/*.png` (per-batch trade networks)",
        "",
        "## Interpretation notes",
        "",
        "- The risk score is a configurable weighted sum of five computed signals",
        "  (loop, reciprocity, sync, infra, price) and is bounded in [0, 1].",
        "- Labels describe observable patterns for triage; they are not findings",
        "  of market abuse and carry no legal or regulatory standing.",
    ]

    summary_path = reports_dir / "summary_report.md"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    # ==================================================
    # FINAL CONSOLE SUMMARY
    # ==================================================
    print("\n===== PIPELINE COMPLETE =====")
    print("Orders:", len(orders))
    print("Trades:", len(trades))
    print("Suspicious records:", len(suspicious))
    print("Batches processed:", len(batches))
    print("Graphs generated:", graphs_generated)
    print("Cycle-related entities:", len(cycle_entities))
    print("Clients scored:", len(final_risk))
    print("Classified for review:", classified_count)
    print("Evidence records:", len(evidence))
    print("Members with risk score:", len(member_risk))
    print("Escalated:", len(escalated))
    print("Risk statistics:", risk_stats)
    print("Label distribution:", dict(sorted(label_distribution.items())))
    print("Outputs written under:", output_root)

    return metrics


if __name__ == "__main__":
    run_pipeline()
