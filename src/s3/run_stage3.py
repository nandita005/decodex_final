"""Stage 3 standalone entry point.

Re-runs evidence integration, composite scoring, escalation selection and
explanation generation from an existing ``outputs/evidence_logs/evidence.json``.

Usage (from the repository root)::

    python -m src.s3.run_stage3
"""

from __future__ import annotations

import json
from pathlib import Path

from src.config import CONFIG_PATH
from src.s3.compute_composite_risk import compute_composite_risk
from src.s3.generate_explanations import generate_explanations
from src.s3.integrate_evidence import integrate_evidence
from src.s3.select_escalation import select_escalation

DEFAULT_OUTPUT_DIR = Path(CONFIG_PATH).parent / "outputs"


def main(out_dir: Path | str | None = None) -> dict:
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    evidence_path = out_dir / "evidence_logs" / "evidence.json"

    if not evidence_path.is_file():
        raise FileNotFoundError(
            f"{evidence_path} not found - run `python run_pipeline.py` first"
        )

    print("Stage 3 started...")
    with evidence_path.open(encoding="utf-8") as handle:
        evidence = json.load(handle)

    combined = integrate_evidence(evidence, out_dir=out_dir)
    risk = compute_composite_risk(combined, out_dir=out_dir)
    escalated = select_escalation(risk, out_dir=out_dir)
    report = generate_explanations(escalated, combined, out_dir=out_dir)

    print(
        f"Stage 3 complete: {len(combined)} clients integrated, "
        f"{len(escalated)} escalated, {len(report)} review notes written."
    )
    return report


if __name__ == "__main__":
    main()
