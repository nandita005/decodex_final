from __future__ import annotations

import json

import pytest

from src.explainability.evidence_generator import generate_evidence
from src.s3.compute_composite_risk import compute_composite_risk
from src.s3.generate_explanations import generate_explanations
from src.s3.integrate_evidence import integrate_evidence
from src.s3.select_escalation import select_escalation


WEIGHTS = {
    "loop": 0.25,
    "reciprocity": 0.20,
    "sync": 0.20,
    "infra": 0.20,
    "price": 0.15,
}

SIGNALS = {
    "A": {
        "network_score": 0.5,
        "volume": 100.0,
        "components": {
            "loop": 1.0,
            "reciprocity": 0.8,
            "sync": 0.4,
            "infra": 0.0,
            "price": 0.2,
        },
    },
    "B": {
        "network_score": 0.0,
        "volume": 50.0,
        "components": {
            "loop": 0.0,
            "reciprocity": 0.0,
            "sync": 0.0,
            "infra": 0.0,
            "price": 0.0,
        },
    },
}


def test_generate_evidence_writes_records(tmp_path, default_weights):
    labels = {"A": "Potential Circular Trading", "B": "Insufficient Evidence"}
    risks = {"A": 0.57, "B": 0.0}
    evidence = generate_evidence(
        SIGNALS,
        labels,
        risks,
        scores={"A": [0.5, 0.7], "B": [0.0]},
        stage_name="final",
        out_dir=tmp_path,
        weights=default_weights,
    )

    path = tmp_path / "evidence.json"
    assert path.is_file()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert set(on_disk) == {"A", "B"}

    record = evidence["A"]
    assert record["label"] == "Potential Circular Trading"
    assert record["risk_score"] == 0.57
    assert record["batch_scores"] == [0.5, 0.7]
    assert record["in_cycle"] is True
    assert "Flagged for review" in record["reason"]
    assert sum(record["weighted_contributions"].values()) == pytest.approx(
        0.25 * 1.0
        + 0.20 * 0.8
        + 0.20 * 0.4
        + 0.20 * 0.0
        + 0.15 * 0.2,
        abs=1e-4,
    )


def test_generate_evidence_is_deterministic(tmp_path, default_weights):
    labels = {"A": "Potential Circular Trading"}
    risks = {"A": 0.57}
    kwargs = dict(
        stage_name="final",
        out_dir=tmp_path,
        weights=default_weights,
    )
    first = generate_evidence(SIGNALS, labels, risks, scores={"A": [0.5]}, **kwargs)
    second = generate_evidence(SIGNALS, labels, risks, scores={"A": [0.5]}, **kwargs)
    assert first == second
    assert (tmp_path / "evidence.json").read_text(encoding="utf-8").startswith('{"A":')


def test_generate_evidence_rejects_bad_weights(tmp_path):
    with pytest.raises(ValueError):
        generate_evidence(
            SIGNALS,
            {"A": "x"},
            {"A": 0.1},
            stage_name="final",
            out_dir=tmp_path,
            weights={"loop": 1.0},
        )


def test_integrate_evidence_max_mean_stability(tmp_path):
    evidence = {
        "A": {
            "label": "Potential Circular Trading",
            "risk_score": 0.7,
            "batch_scores": [0.5, 0.7],
            "components": {"loop": 1.0, "reciprocity": 0.4},
        }
    }
    combined = integrate_evidence(evidence, out_dir=tmp_path)
    record = combined["A"]
    assert record["stage1_score"] == 0.7
    assert record["stage2_score"] == pytest.approx(0.6)
    assert record["stability"] == pytest.approx(0.1)
    assert record["components"]["loop"] == 1.0
    assert (tmp_path / "stage3_combined.json").is_file()


def test_integrate_evidence_reads_existing_file(tmp_path):
    evidence_dir = tmp_path / "evidence_logs"
    evidence_dir.mkdir()
    (evidence_dir / "evidence.json").write_text(
        json.dumps({"A": {"risk_score": 0.4, "batch_scores": [0.4]}}),
        encoding="utf-8",
    )
    combined = integrate_evidence(out_dir=tmp_path)
    assert combined["A"]["stage1_score"] == 0.4


def test_compute_composite_risk_is_mean_of_batch_scores(tmp_path):
    combined = {
        "A": {"batch_scores": [0.5, 0.7]},
        "B": {"batch_scores": [0.2]},
    }
    risk = compute_composite_risk(combined, out_dir=tmp_path)
    assert risk["A"] == pytest.approx(0.6)
    assert risk["B"] == pytest.approx(0.2)
    assert (tmp_path / "final_risk.json").is_file()


def test_select_escalation_orders_and_files(tmp_path):
    risk = {f"C{i}": i / 100 for i in range(25)}
    escalated = select_escalation(risk, out_dir=tmp_path, max_escalation=12)
    assert len(escalated) == 12
    scores = [score for _, score in escalated]
    assert scores == sorted(scores, reverse=True)
    assert escalated[0][0] == "C24"

    escalated_disk = json.loads((tmp_path / "escalated.json").read_text("utf-8"))
    borderline = json.loads((tmp_path / "borderline.json").read_text("utf-8"))
    assert len(escalated_disk) == 12
    assert len(borderline) == 8


def test_generate_explanations_report(tmp_path, default_weights):
    combined = {
        "A": {
            "label": "Potential Circular Trading",
            "stability": 0.01,
            "components": {"loop": 1.0, "reciprocity": 0.5},
        },
        "B": {
            "label": "Coordinated Trading Indicators",
            "stability": 0.3,
            "components": {"sync": 1.0},
        },
    }
    report = generate_explanations(
        [("A", 0.8), ("B", 0.6)], combined, out_dir=tmp_path
    )
    assert report["A"]["confidence"] == "HIGH"
    assert report["B"]["confidence"] == "LOW"
    assert report["A"]["classification"] == "High review priority"
    assert report["B"]["classification"] == "Medium review priority"
    assert report["A"]["evidence_type"] == ["loop", "reciprocity"]
    assert "not a finding of market abuse" in report["A"]["review_note"]
    assert (tmp_path / "reports" / "escalation_report.json").is_file()
