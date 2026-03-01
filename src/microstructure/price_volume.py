def synchronization_score(df):

    if "Buy Client Code" not in df.columns:
        return {}

    counts = df["Buy Client Code"].value_counts()

    return counts.to_dict()


def price_volume_features(trades):

    sync = synchronization_score(trades)

    return {
        "avg_price": trades["TRADE_RATE"].mean(),
        "volume": trades["TRADE_QUANTITY"].sum(),
        "sync_scores": sync
    }