"""Stage 3: final (composite) risk score from integrated evidence."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from src.config import CONFIG_PATH

DEFAULT_OUTPUT_DIR = Path(CONFIG_PATH).parent / "outputs"


def compute_composite_risk(
    combined: Mapping[str, Mapping], out_dir: Path | str | None = None
) -> dict[str, float]:
    """Compute the final per-client risk score.

    The final score is the mean of the client's per-batch risk scores.
    Per-batch scores are themselves the config-weighted sum of the signal
    components (see ``config.yaml``), so the final score stays bounded in
    [0, 1].  Cross-batch ``stability`` (from ``integrate_evidence``) is
    reported alongside the score rather than mixed into it.

    Scores are written to ``final_risk.json``.
    """
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR

    risk: dict[str, float] = {}

    for client, record in combined.items():
        scores = [float(value) for value in record.get("batch_scores", [])]
        if not scores:
            scores = [float(record.get("stage2_score", 0.0))]
        final_score = sum(scores) / len(scores)
        if final_score != final_score:  # NaN guard
            final_score = 0.0
        risk[client] = round(min(max(final_score, 0.0), 1.0), 4)

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "final_risk.json").open("w", encoding="utf-8") as handle:
        json.dump(risk, handle, sort_keys=True, separators=(",", ":"))

    return risk
