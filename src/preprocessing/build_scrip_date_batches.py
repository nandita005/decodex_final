"""Group trades into one batch per (scrip, trade date)."""

from __future__ import annotations

import pandas as pd


def build_batches(
    orders: pd.DataFrame, trades: pd.DataFrame
) -> dict[tuple, tuple[pd.DataFrame, pd.DataFrame]]:
    """Build ``{(scrip, date): (orders_for_batch, trades_for_batch)}``.

    The key ordering follows ``pandas.groupby`` (sorted), so batch
    processing is deterministic across runs.
    """
    batches: dict[tuple, tuple[pd.DataFrame, pd.DataFrame]] = {}

    if trades.empty:
        return batches

    grouped = trades.groupby(["SCRIP_CODE", "TRADE_DATE"])

    for key, trades_for_batch in grouped:
        if "Scrip Code" in orders.columns and "ORDER_DATE" in orders.columns:
            orders_for_batch = orders[
                (orders["Scrip Code"] == key[0]) & (orders["ORDER_DATE"] == key[1])
            ]
        else:
            orders_for_batch = orders.iloc[0:0]
        batches[key] = (orders_for_batch, trades_for_batch)

    return batches
