from __future__ import annotations

import pandas as pd
import pytest

from src.preprocessing.build_scrip_date_batches import build_batches
from src.preprocessing.clean_orders import clean_orders
from src.preprocessing.clean_trades import clean_trades, normalize_id
from src.preprocessing.load_data import canonicalize_columns, load_folder, read_file


def test_normalize_id_variants():
    assert normalize_id("ABC123") == "ABC123"
    assert normalize_id(5600.0) == "5600"
    assert normalize_id(42) == "42"
    assert normalize_id(None) is None
    assert normalize_id(float("nan")) is None
    assert normalize_id("   ") is None


def test_read_file_csv(tmp_path):
    path = tmp_path / "trades.csv"
    path.write_text("Buy Client Code,Sell Client Code,TRADE_RATE\nA,B,100\n", "utf-8")
    df = read_file(path)
    assert list(df.columns) == ["Buy Client Code", "Sell Client Code", "TRADE_RATE"]
    assert len(df) == 1


def test_canonicalize_columns_fixes_aliases():
    df = pd.DataFrame(columns=["Buy Timestamp", "Sell Client code", "TRADE_RATE"])
    result = canonicalize_columns(df)
    assert "BUY_TIMESTAMP" in result.columns
    assert "Sell Client Code" in result.columns
    assert "TRADE_RATE" in result.columns


def test_read_file_unsupported_extension(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("hello", "utf-8")
    with pytest.raises(ValueError, match="unsupported file type"):
        read_file(path)


def test_load_folder_skips_unreadable_files(tmp_path):
    (tmp_path / "good.csv").write_text("A,B\n1,2\n", "utf-8")
    (tmp_path / "bad.xls").write_bytes(b"this is not an excel file")
    frame, skipped = load_folder(tmp_path / "*")
    assert len(frame) == 1
    assert len(skipped) == 1
    assert "bad.xls" in skipped[0]


def test_clean_trades_drops_unusable_rows():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", None, "C"],
            "Sell Client Code": ["B", "B", None],
            "TRADE_QUANTITY": [10, 20, 30],
            "TRADE_RATE": [100.0, 101.0, 102.0],
        }
    )
    cleaned = clean_trades(trades)
    assert len(cleaned) == 1
    assert cleaned.iloc[0]["Buy Client Code"] == "A"


def test_clean_trades_normalises_and_coerces():
    trades = pd.DataFrame(
        {
            "Buy Client Code": [5600.0],
            "Sell Client Code": ["56D10"],
            "TRADE_QUANTITY": ["25"],
            "TRADE_RATE": ["100.5"],
        }
    )
    cleaned = clean_trades(trades)
    assert cleaned.iloc[0]["Buy Client Code"] == "5600"
    assert cleaned.iloc[0]["TRADE_QUANTITY"] == 25
    assert cleaned.iloc[0]["TRADE_RATE"] == 100.5


def test_clean_orders_drops_missing_client():
    orders = pd.DataFrame(
        {
            "Client Code": ["A", None],
            "Member Code": ["1", "2"],
            "Scrip Code": [554412, 554412],
        }
    )
    cleaned = clean_orders(orders)
    assert len(cleaned) == 1


def test_build_batches(sample_orders, sample_trades):
    batches = build_batches(sample_orders, sample_trades)
    assert len(batches) == 1
    key = next(iter(batches))
    orders_batch, trades_batch = batches[key]
    assert key == (554412, "17-Jul-2007")
    assert len(trades_batch) == 4
    assert len(orders_batch) == 2  # only the matching scrip/date


def test_build_batches_empty_trades(sample_orders):
    empty = pd.DataFrame(columns=sample_trades_columns())
    assert build_batches(sample_orders, empty) == {}


def sample_trades_columns() -> list[str]:
    return ["SCRIP_CODE", "TRADE_DATE"]
