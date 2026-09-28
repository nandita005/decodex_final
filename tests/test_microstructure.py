from __future__ import annotations

import pandas as pd

from src.microstructure.price_volume import (
    infrastructure_score,
    price_deviation_score,
    price_volume_features,
    synchronization_score,
)


def test_synchronization_detects_rapid_repeat():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", "A"],
            "Sell Client Code": ["B", "B"],
            "TRADE_TIME": ["10:00:00", "10:00:03"],
        }
    )
    scores = synchronization_score(trades, sync_window_seconds=5)
    assert scores == {"A": 1.0, "B": 1.0}


def test_synchronization_ignores_wide_gaps():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", "A"],
            "Sell Client Code": ["B", "B"],
            "TRADE_TIME": ["10:00:00", "10:01:00"],
        }
    )
    scores = synchronization_score(trades, sync_window_seconds=5)
    assert scores == {"A": 0.0, "B": 0.0}


def test_synchronization_empty_and_missing_columns():
    assert synchronization_score(pd.DataFrame()) == {}
    no_time = pd.DataFrame(
        {"Buy Client Code": ["A"], "Sell Client Code": ["B"]}
    )
    assert synchronization_score(no_time) == {}


def test_infrastructure_score_same_member():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", "A"],
            "Sell Client Code": ["B", "B"],
            "BUY_MEMBER_CODE": ["1", "1"],
            "SELL_MEMBER_CODE": ["1", "2"],
        }
    )
    scores = infrastructure_score(trades)
    assert scores["A"] == 0.5  # one of two A trades had a shared member
    assert scores["B"] == 0.5


def test_price_deviation_scaled_to_batch_max():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A", "A", "B"],
            "Sell Client Code": ["C", "C", "C"],
            "TRADE_RATE": [100.0, 120.0, 120.0],
        }
    )
    scores = price_deviation_score(trades)
    # batch median rate = 120; client A median = 110 -> largest deviation
    assert scores["A"] == 1.0
    assert scores["B"] == 0.0
    assert scores["C"] == 0.0


def test_price_volume_features_keys_and_values():
    trades = pd.DataFrame(
        {
            "Buy Client Code": ["A"],
            "Sell Client Code": ["B"],
            "TRADE_TIME": ["10:00:00"],
            "TRADE_RATE": [100.0],
            "TRADE_QUANTITY": [42],
            "BUY_MEMBER_CODE": ["1"],
            "SELL_MEMBER_CODE": ["1"],
        }
    )
    features = price_volume_features(trades, sync_window_seconds=5)
    assert features["avg_price"] == 100.0
    assert features["volume"] == 42.0
    assert features["sync_window_seconds"] == 5.0
    assert set(features) == {
        "avg_price",
        "volume",
        "sync_scores",
        "infra_scores",
        "price_deviation",
        "sync_window_seconds",
    }
    assert features["infra_scores"]["A"] == 1.0


def test_price_volume_features_empty_frame():
    features = price_volume_features(pd.DataFrame())
    assert features["volume"] == 0.0
    assert features["sync_scores"] == {}
