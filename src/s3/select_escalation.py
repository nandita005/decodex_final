"""Stage 3: select entities for analyst review."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from src.config import CONFIG_PATH

DEFAULT_OUTPUT_DIR = Path(CONFIG_PATH).parent / "outputs"

MAX_ESCALATION = 12
BORDERLINE_COUNT = 8


def select_escalation(
    risk: Mapping[str, float],
    out_dir: Path | str | None = None,
    max_escalation: int = MAX_ESCALATION,
    borderline_count: int = BORDERLINE_COUNT,
) -> list[tuple[str, float]]:
    """Select the highest-scoring clients for analyst review.

    Returns the top ``max_escalation`` clients (score descending, client id
    as deterministic tie-break) and writes ``escalated.json`` plus
    ``borderline.json`` (the next ``borderline_count`` clients).
    """
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    sorted_clients = sorted(
        risk.items(), key=lambda item: (-item[1], str(item[0]))
    )

    escalated = sorted_clients[:max_escalation]
    borderline = sorted_clients[max_escalation : max_escalation + borderline_count]

    with (out_dir / "escalated.json").open("w", encoding="utf-8") as handle:
        json.dump(escalated, handle, indent=2)
    with (out_dir / "borderline.json").open("w", encoding="utf-8") as handle:
        json.dump(borderline, handle, indent=2)

    return escalated
