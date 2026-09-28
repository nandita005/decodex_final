"""Cleaning of raw order records."""

from __future__ import annotations

import pandas as pd

from src.preprocessing.clean_trades import normalize_id

ID_COLUMNS = ("Client Code", "Member Code")
NUMERIC_COLUMNS = ("Scrip Code", "Order Qunatity", "value")


def clean_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy of an order frame.

    - strips header whitespace
    - normalises client/member identifiers
    - coerces scrip/quantity/value columns to numeric
    - drops rows without a client code
    """
    if orders.empty:
        return orders.copy()

    df = orders.copy()
    df.columns = [str(column).strip() for column in df.columns]

    for column in ID_COLUMNS:
        if column in df.columns:
            df[column] = df[column].map(normalize_id)

    for column in NUMERIC_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    if "Client Code" in df.columns:
        df = df.dropna(subset=["Client Code"])

    return df.reset_index(drop=True)
