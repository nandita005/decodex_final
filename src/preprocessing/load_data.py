import pandas as pd
import glob
import os

def read_file(path):

    ext = os.path.splitext(path)[1].lower()

    try:
        if ext == ".csv":
            return pd.read_csv(path)
        elif ext in [".xls", ".xlsx"]:
            return pd.read_excel(path)
    except Exception as e:
        print("⚠️ Bad file:", path, e)

    return None


def load_all_data():

    def load_folder(path):
        files = glob.glob(path)
        dfs = []

        for f in files:
            df = read_file(f)
            if df is not None:
                print("Loading:", f)
                dfs.append(df)

        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

    orders = load_folder("data/raw/orders/*")
    trades = load_folder("data/raw/trades/*")
    suspicious = load_folder("data/raw/suspicious_list/*")

    orders.columns = orders.columns.str.strip()
    trades.columns = trades.columns.str.strip()

    return orders, trades, suspicious