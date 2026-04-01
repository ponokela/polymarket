"""
test.py

Exploratory analysis of the Polymarket Fed rate decision dataset.

Data files expected in the same directory:
    fed_rates_history.csv  — Polymarket implied probabilities (from fetch_fed_rates.py)
    treasury_yields.csv    — US Treasury yield curve  (from fetch_risk_free_rates.py)
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from fetch_risk_free_rates import add_risk_free_rates

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MARKET_FILE = "fed_rates_history.csv"
YIELD_FILE  = "treasury_yields.csv"


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """
    Load and merge the Polymarket dataset with treasury yields.

    Returns a DataFrame with all fed_rates_history columns plus
    a `risk_free_rate` column (annualised %).
    """
    market_df = pd.read_csv(MARKET_FILE, parse_dates=["date"])
    yield_df  = pd.read_csv(YIELD_FILE,  parse_dates=["date"])

    df = add_risk_free_rates(market_df, yield_df)
    return df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    df = load_data()
    # print(df.head())
    print(f"\nShape: {df.shape}")
    print(f"Columns: {list(df.columns)}")

    # total_prices = df.groupby(["event_title", "date", "time_to_expiry_days"])["price"].sum().reset_index()
    # alt_prices = df.groupby(["event_title", "date", "time_to_expiry_days"])["price"].sum().reset_index()
    
    # print(total_prices.head())
    # print(alt_prices.head())

    # print(df[(df["event_id"] == "10098") & (df["date"] == "2024-04-04")][["market_question", "price"]])

    df[(df["event_id"] == "10098") & (df["date"] == "2024-04-04")][["market_question", "price"]]

    print(df[["market_question", "time_to_expiry_days", "price"]].sort_values("time_to_expiry_days").head(20).to_string())

if __name__ == "__main__":
    main()
