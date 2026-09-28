"""Price/volume microstructure signals for one (scrip, date) trade batch.

All per-client signals are fractions or scaled deviations in [0, 1]:

- ``sync_scores``  - share of a client's trades that were rapidly repeated
  with the same counterparty inside ``sync_window_seconds``
  (config ``sync_window_seconds``), i.e. synchronised two-sided activity.
- ``infra_scores`` - share of a client's trades booked on both sides to the
  same member code (self-cross / shared-desk indicator).
- ``price_deviation`` - |client median rate - batch median rate| relative
  deviation, scaled so the largest observed deviation in the batch equals 1.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_SYNC_WINDOW_SECONDS = 5.0


def _seconds_past_midnight(series: pd.Series) -> pd.Series:
    """Parse ``TRADE_TIME`` values (``HH:MM:SS[.ffffff]``) to seconds."""
    parsed = pd.to_datetime(series, format="mixed", errors="coerce")
    if parsed.isna().all():
        parsed = pd.to_datetime(series, errors="coerce")
    seconds = (
        parsed.dt.hour * 3600
        + parsed.dt.minute * 60
        + parsed.dt.second
        + parsed.dt.nanosecond / 1e9
    )
    return seconds


def _rapid_repeat_flags(times: np.ndarray, window: float) -> np.ndarray:
    """Flag entries that have another entry of the same group within ±window."""
    if times.size < 2:
        return np.zeros(times.size, dtype=bool)

    order = np.argsort(times, kind="stable")
    sorted_times = times[order]

    left = np.searchsorted(sorted_times, sorted_times - window, side="right")
    right = np.searchsorted(sorted_times, sorted_times + window, side="left")
    count = right - left  # includes the entry itself

    flags_sorted = count > 1
    flags = np.empty(times.size, dtype=bool)
    flags[order] = flags_sorted
    return flags


def _fraction_by_client(frame: pd.DataFrame, flag_column: str) -> dict[str, float]:
    """Mean of ``flag_column`` per client, pooling buy-side and sell-side rows."""
    buy_side = frame[["Buy Client Code", flag_column]].rename(
        columns={"Buy Client Code": "_client"}
    )
    sell_side = frame[["Sell Client Code", flag_column]].rename(
        columns={"Sell Client Code": "_client"}
    )
    pooled = pd.concat([buy_side, sell_side], ignore_index=True)
    pooled = pooled.dropna(subset=["_client"])
    fractions = pooled.groupby("_client")[flag_column].mean()
    return {str(client): float(value) for client, value in fractions.items()}


def synchronization_score(
    trades: pd.DataFrame, sync_window_seconds: float = DEFAULT_SYNC_WINDOW_SECONDS
) -> dict[str, float]:
    """Per-client share of trades rapidly repeated with the same counterparty.

    Trades are grouped by the unordered client pair; a trade counts as
    synchronised when another trade with the same pair occurred within
    ``+/- sync_window_seconds``.
    """
    required = ("Buy Client Code", "Sell Client Code", "TRADE_TIME")
    if trades.empty or any(column not in trades.columns for column in required):
        return {}

    frame = trades.dropna(
        subset=["Buy Client Code", "Sell Client Code", "TRADE_TIME"]
    ).copy()
    if frame.empty:
        return {}

    frame["_seconds"] = _seconds_past_midnight(frame["TRADE_TIME"])
    frame = frame.dropna(subset=["_seconds"])
    if frame.empty:
        return {}

    frame["_pair"] = [
        tuple(sorted((buyer, seller)))
        for buyer, seller in zip(
            frame["Buy Client Code"], frame["Sell Client Code"], strict=True
        )
    ]

    rapid = np.zeros(len(frame), dtype=bool)
    for indices in frame.groupby("_pair", sort=False).indices.values():
        times = frame["_seconds"].to_numpy()[indices]
        rapid[indices] = _rapid_repeat_flags(times, float(sync_window_seconds))

    frame["_rapid"] = rapid
    return _fraction_by_client(frame, "_rapid")


def infrastructure_score(trades: pd.DataFrame) -> dict[str, float]:
    """Per-client share of trades where both sides report the same member code."""
    required = ("BUY_MEMBER_CODE", "SELL_MEMBER_CODE")
    if trades.empty or any(column not in trades.columns for column in required):
        return {}

    frame = trades.dropna(
        subset=[
            "Buy Client Code",
            "Sell Client Code",
            "BUY_MEMBER_CODE",
            "SELL_MEMBER_CODE",
        ]
    ).copy()
    if frame.empty:
        return {}

    frame["_same_member"] = (
        frame["BUY_MEMBER_CODE"].astype(str) == frame["SELL_MEMBER_CODE"].astype(str)
    )
    return _fraction_by_client(frame, "_same_member")


def price_deviation_score(trades: pd.DataFrame) -> dict[str, float]:
    """Per-client relative price deviation from the batch median, scaled to [0, 1]."""
    if trades.empty or "TRADE_RATE" not in trades.columns:
        return {}

    frame = trades.dropna(subset=["TRADE_RATE", "Buy Client Code", "Sell Client Code"])
    if frame.empty:
        return {}

    batch_median = float(frame["TRADE_RATE"].median())
    if not batch_median or np.isnan(batch_median):
        return {}

    pooled = pd.concat(
        [
            frame[["Buy Client Code", "TRADE_RATE"]].rename(
                columns={"Buy Client Code": "_client"}
            ),
            frame[["Sell Client Code", "TRADE_RATE"]].rename(
                columns={"Sell Client Code": "_client"}
            ),
        ],
        ignore_index=True,
    ).dropna(subset=["_client"])

    client_median = pooled.groupby("_client")["TRADE_RATE"].median()
    deviation = ((client_median - batch_median) / batch_median).abs()

    max_deviation = float(deviation.max()) if len(deviation) else 0.0
    if max_deviation <= 0:
        return {str(client): 0.0 for client in deviation.index}

    scaled = (deviation / max_deviation).clip(lower=0.0, upper=1.0)
    return {str(client): float(value) for client, value in scaled.items()}


def price_volume_features(
    trades: pd.DataFrame, sync_window_seconds: float = DEFAULT_SYNC_WINDOW_SECONDS
) -> dict:
    """Compute batch-level and per-client microstructure features."""
    sync = synchronization_score(trades, sync_window_seconds)
    infra = infrastructure_score(trades)
    price = price_deviation_score(trades)

    avg_price = float(trades["TRADE_RATE"].mean()) if "TRADE_RATE" in trades else 0.0
    volume = (
        float(trades["TRADE_QUANTITY"].sum())
        if "TRADE_QUANTITY" in trades
        else 0.0
    )

    if np.isnan(avg_price):
        avg_price = 0.0

    return {
        "avg_price": avg_price,
        "volume": volume,
        "sync_scores": sync,
        "infra_scores": infra,
        "price_deviation": price,
        "sync_window_seconds": float(sync_window_seconds),
    }
