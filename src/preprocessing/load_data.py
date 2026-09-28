"""Loading of raw market data (orders, trades, exchange watchlists).

Notes on the raw files:

- Vendor ``.xls`` exports are legacy BIFF workbooks.  A few files declare a
  BIFF4 workbook (16 384 row limit) while actually containing more rows;
  ``xlrd`` refuses them with an assertion error.  ``_apply_xlrd_row_limit_shim``
  lifts that internal row limit before reading - the files are otherwise
  structurally sound and parse correctly afterwards.
- A handful of exports use slightly different header spellings
  (e.g. ``Buy Timestamp`` vs ``BUY_TIMESTAMP``).  ``canonicalize_columns``
  renames headers case-insensitively so a single ``pd.concat`` produces one
  consistent schema instead of silently splitting columns.
- Unreadable files are skipped and reported, never silently ignored.
"""

from __future__ import annotations

import glob
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT
from src.preprocessing.clean_orders import clean_orders
from src.preprocessing.clean_trades import clean_trades

RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"

# Canonical headers used across the order and trade exports.
_TRADE_HEADERS = (
    "Row #",
    "TRADE_NUMBER",
    "TRADE_TIME",
    "TRADE_DATE",
    "SCRIP_CODE",
    "BUY_MEMBER_CODE",
    "SELL_MEMBER_CODE",
    "Buy Client Code",
    "Sell Client Code",
    "BUY_CLIENT_TYPE",
    "SELL_CLIENT_TYPE",
    "BUY_ORDER_TYPE",
    "SELL_ORDER_TYPE",
    "SCRIP_GROUP_CODE",
    "BUY_ORDER_NUMBER",
    "SELL_ORDER_NUMBER",
    "BUY_TRADER_ID",
    "SELL_TRADER_ID",
    "TRADE_QUANTITY",
    "TRADE_RATE",
    "TRADE_VALUE",
    "TRADING_SESSION",
    "ORD_TRD_SEG",
    "BUY_LOCATION_ID",
    "SELL_LOCATION_ID",
    "BUY_TIMESTAMP",
    "SELL_TIMESTAMP",
    "BUY_UMS_FLAG",
    "SELL_UMS_FLAG",
)

_ORDER_HEADERS = (
    "Scrip Code",
    "ORDER_NUMBER",
    "ORDER_DATE",
    "Order Time",
    "Member Code",
    "Client Code",
    "Order Qunatity",
    "value",
    "Order Type",
    "Terminal No",
    "Buy/Sell Flag",
    "Location Id",
)

def _header_key(text: str) -> str:
    """Lower-cased header used for case-insensitive matching."""
    return text.strip().lower()


_CANONICAL_BY_KEY = {
    _header_key(header): header for header in _TRADE_HEADERS + _ORDER_HEADERS
}

# Some vendor exports spell headers with spaces instead of underscores
# (e.g. "Buy Timestamp" vs "BUY_TIMESTAMP").  Aliases are explicit so that
# order columns ("Scrip Code") and trade columns ("SCRIP_CODE") - which are
# different names for different frames - never collide.
_HEADER_ALIASES = {
    "buy timestamp": "BUY_TIMESTAMP",
    "sell timestamp": "SELL_TIMESTAMP",
}
_CANONICAL_BY_KEY.update(_HEADER_ALIASES)

_SHIM_APPLIED = False


def _apply_xlrd_row_limit_shim() -> None:
    """Allow ``xlrd`` to read BIFF4 sheets that exceed the 16 384 row limit.

    Some vendor exports contain more rows than the BIFF version declared in
    their BOF record allows; xlrd then fails an internal assertion.  Raising
    the row limit only relaxes that guard and does not change how cell data
    is decoded.
    """
    global _SHIM_APPLIED
    if _SHIM_APPLIED:
        return

    import xlrd.sheet

    original_init = xlrd.sheet.Sheet.__init__

    def patched_init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        original_init(self, *args, **kwargs)
        self.utter_max_rows = 1_048_576

    xlrd.sheet.Sheet.__init__ = patched_init  # type: ignore[method-assign]
    _SHIM_APPLIED = True


def canonicalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Strip header whitespace and fix known header spelling variants."""
    renamed = {}
    for column in df.columns:
        stripped = str(column).strip()
        canonical = _CANONICAL_BY_KEY.get(_header_key(stripped), stripped)
        if column != canonical:
            renamed[column] = canonical
    df = df.rename(columns=renamed)
    df.columns = [str(column).strip() for column in df.columns]
    return df


def read_file(path: Path | str) -> pd.DataFrame:
    """Read a single CSV/Excel file into a DataFrame (raises on failure)."""
    path = Path(path)
    extension = path.suffix.lower()

    if extension == ".csv":
        df = pd.read_csv(path)
    elif extension in (".xls", ".xlsx"):
        _apply_xlrd_row_limit_shim()
        df = pd.read_excel(path)
    else:
        raise ValueError(f"unsupported file type: {path.suffix}")

    return canonicalize_columns(df)


def load_folder(pattern: Path | str) -> tuple[pd.DataFrame, list[str]]:
    """Load every file matching ``pattern``.

    Returns the concatenated frame plus a list of ``"<path>: <error>"``
    strings for files that could not be read.
    """
    files = sorted(glob.glob(str(pattern)))
    frames: list[pd.DataFrame] = []
    skipped: list[str] = []

    for file_path in files:
        try:
            frames.append(read_file(file_path))
        except Exception as exc:  # noqa: BLE001 - reported to the caller, not swallowed
            skipped.append(f"{file_path}: {type(exc).__name__}: {exc}")

    if not frames:
        return pd.DataFrame(), skipped
    return pd.concat(frames, ignore_index=True, sort=False), skipped


def load_all_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load, clean and return ``(orders, trades, suspicious)`` frames.

    All paths are resolved relative to the repository root, so the pipeline
    can be launched from any working directory.
    """
    orders, skipped = load_folder(RAW_DATA_DIR / "orders" / "*")
    trades, more_skipped = load_folder(RAW_DATA_DIR / "trades" / "*")
    skipped += more_skipped
    suspicious, more_skipped = load_folder(RAW_DATA_DIR / "suspicious_list" / "*")
    skipped += more_skipped

    if skipped:
        print(f"WARNING: skipped {len(skipped)} unreadable file(s):")
        for entry in skipped:
            print(f"  - {entry}")

    orders_before = len(orders)
    trades_before = len(trades)
    orders = clean_orders(orders)
    trades = clean_trades(trades)
    print(
        "[clean] orders: dropped "
        f"{orders_before - len(orders)}/{orders_before} unusable rows"
    )
    print(
        "[clean] trades: dropped "
        f"{trades_before - len(trades)}/{trades_before} unusable rows"
    )

    if not suspicious.empty:
        suspicious = suspicious.dropna(how="all")

    return orders, trades, suspicious
