from __future__ import annotations

import pandas as pd
import pytest


@pytest.fixture
def sample_trades() -> pd.DataFrame:
    """Small deterministic trade batch with a 3-client cycle."""
    return pd.DataFrame(
        {
            "Buy Client Code": ["A", "B", "C", "A"],
            "Sell Client Code": ["B", "C", "A", "C"],
            "BUY_MEMBER_CODE": ["1", "1", "2", "1"],
            "SELL_MEMBER_CODE": ["1", "2", "1", "2"],
            "TRADE_TIME": [
                "10:00:00",
                "10:00:01",
                "10:00:02",
                "10:05:00",
            ],
            "TRADE_RATE": [100.0, 101.0, 102.0, 100.0],
            "TRADE_QUANTITY": [10, 20, 30, 40],
            "TRADE_DATE": ["17-Jul-2007"] * 4,
            "SCRIP_CODE": [554412] * 4,
        }
    )


@pytest.fixture
def sample_orders() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Scrip Code": [554412, 554412, 555835],
            "ORDER_DATE": ["17-Jul-2007", "17-Jul-2007", "17-Jul-2007"],
            "Client Code": ["A", "B", "Z"],
            "Member Code": ["1", "1", "9"],
        }
    )


@pytest.fixture
def default_weights() -> dict[str, float]:
    return {
        "loop": 0.25,
        "reciprocity": 0.20,
        "sync": 0.20,
        "infra": 0.20,
        "price": 0.15,
    }
