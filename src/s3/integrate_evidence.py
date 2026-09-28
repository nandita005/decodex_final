"""Stage 3: integrate per-batch evidence into per-client combined records."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from src.config import CONFIG_PATH

DEFAULT_OUTPUT_DIR = Path(CONFIG_PATH).parent / "outputs"


def integrate_evidence(
    evidence: Mapping[str, Mapping] | None = None,
    out_dir: Path | str | None = None,
) -> dict[str, dict]:
    """Combine batch-level evidence records into one record per client.

    For each client:

    - ``stage1_score`` - highest score observed in any batch (worst case)
    - ``stage2_score`` - mean score across batches
    - ``stability``    - ``|stage1 - stage2|``: small values mean the score
      is consistent across batches, large values mean a single batch drives
      the score
    - ``components``   - mean signal components across batches

    When ``evidence`` is not given, ``outputs/evidence_logs/evidence.json``
    is read.  The combined record is written to ``stage3_combined.json``.
    """
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR

    if evidence is None:
        evidence_path = out_dir / "evidence_logs" / "evidence.json"
        with evidence_path.open(encoding="utf-8") as handle:
            evidence = json.load(handle)

    combined: dict[str, dict] = {}

    for client, record in evidence.items():
        scores = [float(value) for value in record.get("batch_scores", [])]
        if not scores:
            scores = [float(record.get("risk_score", 0.0))]

        stage1 = max(scores)
        stage2 = sum(scores) / len(scores)

        components = {
            name: round(float(value), 4)
            for name, value in (record.get("components") or {}).items()
        }

        combined[client] = {
            "stage1_score": round(stage1, 4),
            "stage2_score": round(stage2, 4),
            "label": record.get("label", "Insufficient Evidence"),
            "stability": round(abs(stage1 - stage2), 4),
            "components": components,
            "batch_scores": [round(score, 4) for score in scores],
            "batches_observed": len(scores),
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "stage3_combined.json").open("w", encoding="utf-8") as handle:
        json.dump(combined, handle, sort_keys=True, separators=(",", ":"))

    return combined
