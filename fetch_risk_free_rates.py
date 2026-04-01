"""
fetch_risk_free_rates.py

Fetches US Treasury yield curve data from FRED and saves it to treasury_yields.csv.
The date range is determined automatically by reading fed_rates_history.csv.

Also provides importable interpolation utilities for downstream use:

    from fetch_risk_free_rates import add_risk_free_rates, interpolate_risk_free_rate

    yield_df  = pd.read_csv("treasury_yields.csv", parse_dates=["date"])
    market_df = pd.read_csv("fed_rates_history.csv", parse_dates=["date"])
    enriched  = add_risk_free_rates(market_df, yield_df)

Yields are annualised percentages (e.g. 5.25 = 5.25% p.a.).
No API key required — uses FRED public CSV endpoint.
"""

import io
import time
import numpy as np
import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FRED_BASE   = "https://fred.stlouisfed.org/graph/fredgraph.csv"
INPUT_FILE  = "fed_rates_history.csv"
OUTPUT_FILE = "treasury_yields.csv"
SLEEP_SEC   = 0.3  # Polite pause between FRED requests

# FRED series → (output column name, maturity in days)
FRED_SERIES = {
    "DGS1MO": ("yield_1mo",  30),
    "DGS3MO": ("yield_3mo",  91),
    "DGS6MO": ("yield_6mo", 182),
    "DGS1":   ("yield_1yr", 365),
    "DGS2":   ("yield_2yr", 730),
}

# Ordered maturity breakpoints (days) and their column names — used for interpolation
MATURITY_DAYS = [30, 91, 182, 365, 730]
MATURITY_COLS = ["yield_1mo", "yield_3mo", "yield_6mo", "yield_1yr", "yield_2yr"]


# ---------------------------------------------------------------------------
# 1. Fetch a single FRED series
# ---------------------------------------------------------------------------

def fetch_fred_series(series_id: str, start_date: str, end_date: str) -> pd.Series:
    """
    Download a FRED data series and return it as a float Series indexed by date,
    filtered to [start_date, end_date]. FRED marks missing days as "." which are
    converted to NaN.

    Args:
        series_id:  FRED series ID (e.g. "DGS3MO")
        start_date: "YYYY-MM-DD"
        end_date:   "YYYY-MM-DD"

    Returns:
        pd.Series of float, index = pd.DatetimeIndex, name = series_id
    """
    print(f"  Fetching {series_id} from FRED...")
    resp = requests.get(FRED_BASE, params={"id": series_id}, timeout=30)
    resp.raise_for_status()

    df = pd.read_csv(
        io.StringIO(resp.text),
        names=["date", "value"],
        skiprows=1,
        parse_dates=["date"],
    )

    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.set_index("date")["value"]
    df = df.loc[start_date:end_date]
    df.name = series_id
    return df


# ---------------------------------------------------------------------------
# 2. Build the full yield curve DataFrame
# ---------------------------------------------------------------------------

def build_yield_curve(start_date: str, end_date: str) -> pd.DataFrame:
    """
    Fetch all five FRED series, merge into one DataFrame with one row per
    calendar day, and forward-fill weekends / holidays from the last
    available business day.

    Args:
        start_date: "YYYY-MM-DD"
        end_date:   "YYYY-MM-DD"

    Returns:
        pd.DataFrame with columns [date, yield_1mo, yield_3mo, yield_6mo, yield_1yr, yield_2yr]
    """
    series_frames = {}
    for series_id, (col_name, _) in FRED_SERIES.items():
        s = fetch_fred_series(series_id, start_date, end_date)
        series_frames[col_name] = s
        time.sleep(SLEEP_SEC)

    df = pd.DataFrame(series_frames)

    # Reindex to every calendar day in the range so weekends/holidays get a row
    full_index = pd.date_range(start=start_date, end=end_date, freq="D")
    df = df.reindex(full_index)

    # Forward-fill: carry last business day's yield through weekends and holidays
    df = df.ffill()

    df.index.name = "date"
    df = df.reset_index()
    return df


# ---------------------------------------------------------------------------
# 3. Save yield curve
# ---------------------------------------------------------------------------

def save_yield_curve(df: pd.DataFrame, path: str = OUTPUT_FILE) -> None:
    df.to_csv(path, index=False, date_format="%Y-%m-%d")
    print(f"Saved {len(df):,} rows → {path}")


# ---------------------------------------------------------------------------
# 4. Interpolate risk-free rate for a single (date, tte_days) pair
# ---------------------------------------------------------------------------

def interpolate_risk_free_rate(
    date,
    tte_days: int,
    yield_df: pd.DataFrame,
) -> float:
    """
    Return the interpolated annualised treasury yield (%) for a given date
    and time-to-expiry in days.

    Interpolation is linear between the two adjacent maturity breakpoints.

    Args:
        date:      date-like (datetime, date, or "YYYY-MM-DD" string)
        tte_days:  int, days until market resolution
        yield_df:  DataFrame from treasury_yields.csv, with 'date' column

    Returns:
        float: annualised yield in percent (e.g. 5.25), or NaN if not available
    """
    if tte_days == 0:
        return np.nan

    date = pd.Timestamp(date).normalize()

    # Look up the yield curve row for this date
    row = yield_df.loc[yield_df["date"] == date]
    if row.empty:
        return np.nan
    row = row.iloc[0]

    # Cap at longest maturity
    if tte_days >= MATURITY_DAYS[-1]:
        return row[MATURITY_COLS[-1]]

    # Use shortest maturity as floor
    if tte_days <= MATURITY_DAYS[0]:
        return row[MATURITY_COLS[0]]

    # Find surrounding breakpoints and interpolate linearly
    for i in range(len(MATURITY_DAYS) - 1):
        lo_days, hi_days = MATURITY_DAYS[i], MATURITY_DAYS[i + 1]
        if lo_days <= tte_days <= hi_days:
            lo_yield = row[MATURITY_COLS[i]]
            hi_yield = row[MATURITY_COLS[i + 1]]
            if pd.isna(lo_yield) or pd.isna(hi_yield):
                return np.nan
            weight = (tte_days - lo_days) / (hi_days - lo_days)
            return lo_yield + weight * (hi_yield - lo_yield)

    return np.nan  # Should not reach here


# ---------------------------------------------------------------------------
# 5. Add risk-free rates to a market DataFrame (vectorised)
# ---------------------------------------------------------------------------

def add_risk_free_rates(market_df: pd.DataFrame, yield_df: pd.DataFrame) -> pd.DataFrame:
    """
    Add a `risk_free_rate` column to a copy of market_df by interpolating
    the treasury yield for each row's (date, time_to_expiry_days).

    Args:
        market_df: DataFrame with at least 'date' and 'time_to_expiry_days' columns
        yield_df:  DataFrame from treasury_yields.csv (output of build_yield_curve)

    Returns:
        Copy of market_df with an additional 'risk_free_rate' column (annualised %)
    """
    # Index yield_df by date for fast lookup
    yield_indexed = yield_df.copy()
    yield_indexed["date"] = pd.to_datetime(yield_indexed["date"]).dt.normalize()
    yield_indexed = yield_indexed.set_index("date")

    def _interp_row(row):
        date = pd.Timestamp(row["date"]).normalize()
        tte  = int(row["time_to_expiry_days"])

        if tte == 0:
            return np.nan

        if date not in yield_indexed.index:
            return np.nan

        r = yield_indexed.loc[date]

        if tte >= MATURITY_DAYS[-1]:
            return r[MATURITY_COLS[-1]]
        if tte <= MATURITY_DAYS[0]:
            return r[MATURITY_COLS[0]]

        for i in range(len(MATURITY_DAYS) - 1):
            lo_days, hi_days = MATURITY_DAYS[i], MATURITY_DAYS[i + 1]
            if lo_days <= tte <= hi_days:
                lo_yield = r[MATURITY_COLS[i]]
                hi_yield = r[MATURITY_COLS[i + 1]]
                if pd.isna(lo_yield) or pd.isna(hi_yield):
                    return np.nan
                weight = (tte - lo_days) / (hi_days - lo_days)
                return lo_yield + weight * (hi_yield - lo_yield)

        return np.nan

    out = market_df.copy()
    out["risk_free_rate"] = out.apply(_interp_row, axis=1)
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("Treasury yield curve fetcher")
    print("=" * 60)

    # Determine date range from the Polymarket data
    print(f"\nReading {INPUT_FILE} to determine date range...")
    market_df = pd.read_csv(INPUT_FILE, parse_dates=["date"])
    start_date = market_df["date"].min().strftime("%Y-%m-%d")
    end_date   = market_df["date"].max().strftime("%Y-%m-%d")
    tte_min    = int(market_df["time_to_expiry_days"].min())
    tte_max    = int(market_df["time_to_expiry_days"].max())

    print(f"  Date range:  {start_date} to {end_date}")
    print(f"  TTE range:   {tte_min} to {tte_max} days")
    print(f"  Maturities:  {MATURITY_DAYS} days → {MATURITY_COLS}")

    # Fetch yield curve
    print("\nFetching FRED series...")
    yield_df = build_yield_curve(start_date, end_date)

    # Save
    print()
    save_yield_curve(yield_df)

    # Verify
    nan_counts = yield_df[MATURITY_COLS].isna().sum()
    print(f"\nNaN counts per column after forward-fill:\n{nan_counts.to_string()}")

    # Demo: add risk-free rates to the Polymarket dataset
    print("\nDemo: adding risk_free_rate to fed_rates_history...")
    enriched = add_risk_free_rates(market_df, yield_df)
    print(f"Shape: {enriched.shape}")
    print(f"\nFirst 5 rows:")
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_colwidth", 40)
    print(enriched[["date", "event_title", "market_question", "time_to_expiry_days", "price", "risk_free_rate"]].head())
