"""Cleaning of raw trade records before batching and graph construction."""

from __future__ import annotations

import pandas as pd

ID_COLUMNS = (
    "Buy Client Code",
    "Sell Client Code",
    "BUY_MEMBER_CODE",
    "SELL_MEMBER_CODE",
)

NUMERIC_COLUMNS = ("TRADE_QUANTITY", "TRADE_RATE", "TRADE_VALUE")

REQUIRED_COLUMNS = (
    "Buy Client Code",
    "Sell Client Code",
    "TRADE_QUANTITY",
    "TRADE_RATE",
)


def normalize_id(value: object) -> str | None:
    """Normalise an identifier read from a spreadsheet cell.

    Client/member codes arrive as strings, ints or floats depending on the
    source file.  Floats that are whole numbers are converted to ints first
    so ``5600.0`` and ``5600`` map to the same identifier.  Missing values
    become ``None``.
    """
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return text


def clean_trades(trades: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy of a trade frame.

    - strips header whitespace
    - normalises client/member identifiers
    - coerces quantity/rate/value to numeric
    - drops rows without client codes, quantity or rate, and rows with
      non-positive quantity (not executable trades)
    """
    if trades.empty:
        return trades.copy()

    df = trades.copy()
    df.columns = [str(column).strip() for column in df.columns]

    for column in ID_COLUMNS:
        if column in df.columns:
            df[column] = df[column].map(normalize_id)

    for column in NUMERIC_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    required = [column for column in REQUIRED_COLUMNS if column in df.columns]
    if required:
        df = df.dropna(subset=required)
    if "TRADE_QUANTITY" in df.columns:
        df = df[df["TRADE_QUANTITY"] > 0]

    return df.reset_index(drop=True)
