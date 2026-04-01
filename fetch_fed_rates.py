"""
fetch_fed_rates.py

Pulls all historical daily price data for Polymarket's Federal Reserve
per-meeting rate decision events and saves to a single CSV.

Only includes events with specific bps outcome markets
(e.g. "Will the Fed increase interest rates by 25 bps after its May meeting?").
Broader yes/no events ("Will the Fed cut rates in 2023?") are excluded.

Events covered (Jul 2022 → present):
  --- 2022 (no CLOB price history — pre-order-book era) ---
  901489 — Fed Interest Rates July 2022
  901490 — Fed Interest Rates September 2022
  901491 — Fed Interest Rates November 2022
  901492 — Fed Interest Rates December 2022
  --- 2023 ---
  901493 — Fed Interest Rates February 2023
  901498 — Fed Interest Rates March 2023
  901497 — Fed Interest Rates: May 2023
  901796 — Fed Interest Rates: June 2023
  902049 — Fed Interest Rates: July 2023
  902233 — Fed Interest Rates: September 2023
  902512 — Fed Interest Rates: November 2023
  902721 — Fed Interest Rates: December 2023
  --- 2024 ---
  903022 — Fed Interest Rates: January 2024
  903377 — Fed Interest Rates: March 2024
   10098 — Fed Interest Rates: May 2024
   10535 — Fed Interest Rates: June 2024
   11074 — Fed Interest Rates: July 2024
   11696 — Fed Interest Rates: September 2024
   11827 — Fed Interest Rates: November 2024
   11878 — Fed decision in December 2024
  --- 2025 ---
   14220 — Fed decision in January 2025
   15665 — Fed decision in March 2025
   17140 — Fed decision in May 2025
   17792 — Fed decision in June 2025
   21255 — Fed decision in July 2025
   24087 — Fed decision in September 2025
   27824 — Fed decision in October 2025
   35090 — Fed decision in December 2025
  --- 2026 ---
   45883 — Fed decision in January 2026
   67284 — Fed decision in March 2026  (slug: fed-decision-in-march-885)
   75478 — Fed decision in April 2026  (active/open)
  101772 — Fed Decision in June 2026   (active/open)
  287395 — Fed Decision in July 2026   (active/open)
"""

import json
import time
import requests
import pandas as pd
from datetime import datetime, timezone

GAMMA_BASE  = "https://gamma-api.polymarket.com"
CLOB_BASE   = "https://clob.polymarket.com"
OUTPUT_FILE = "fed_rates_history.csv"
SLEEP_SEC   = 0.2

EVENT_IDS = [
    # 2022 — no CLOB price history (pre-order-book), included for completeness
    "901489",  # Fed Interest Rates July 2022
    "901490",  # Fed Interest Rates September 2022
    "901491",  # Fed Interest Rates November 2022
    "901492",  # Fed Interest Rates December 2022
    # 2023
    "901493",  # Fed Interest Rates February 2023
    "901498",  # Fed Interest Rates March 2023
    "901497",  # Fed Interest Rates: May 2023
    "901796",  # Fed Interest Rates: June 2023
    "902049",  # Fed Interest Rates: July 2023
    "902233",  # Fed Interest Rates: September 2023
    "902512",  # Fed Interest Rates: November 2023
    "902721",  # Fed Interest Rates: December 2023
    # 2024
    "903022",  # Fed Interest Rates: January 2024
    "903377",  # Fed Interest Rates: March 2024
    "10098",   # Fed Interest Rates: May 2024
    "10535",   # Fed Interest Rates: June 2024
    "11074",   # Fed Interest Rates: July 2024
    "11696",   # Fed Interest Rates: September 2024
    "11827",   # Fed Interest Rates: November 2024
    "11878",   # Fed decision in December 2024
    # 2025
    "14220",   # Fed decision in January 2025
    "15665",   # Fed decision in March 2025
    "17140",   # Fed decision in May 2025
    "17792",   # Fed decision in June 2025
    "21255",   # Fed decision in July 2025
    "24087",   # Fed decision in September 2025
    "27824",   # Fed decision in October 2025
    "35090",   # Fed decision in December 2025
    # 2026
    "45883",   # Fed decision in January 2026
    "67284",   # Fed decision in March 2026  (slug: fed-decision-in-march-885)
    "75478",   # Fed decision in April 2026  (active/open)
    "101772",  # Fed Decision in June 2026   (active/open)
    "287395",  # Fed Decision in July 2026   (active/open)
]


# ---------------------------------------------------------------------------
# Fetch helpers
# ---------------------------------------------------------------------------

def get_event(event_id: str) -> dict:
    resp = requests.get(f"{GAMMA_BASE}/events", params={"id": event_id}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data[0] if data else {}


def get_price_history(token_id: str) -> list[dict]:
    """Returns [{t: unix_timestamp, p: probability}, ...] or [] on failure."""
    try:
        resp = requests.get(
            f"{CLOB_BASE}/prices-history",
            params={"market": token_id, "interval": "max", "fidelity": 1440},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json().get("history", [])
    except Exception as e:
        print(f"    [warn] no price history for token {token_id[:16]}...: {e}")
        return []


def parse_token_ids(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return []
    return [str(t) for t in raw] if isinstance(raw, list) else []


def parse_date(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Build dataset
# ---------------------------------------------------------------------------

def build_dataset() -> pd.DataFrame:
    rows = []

    for event_id in EVENT_IDS:
        event = get_event(event_id)
        if not event:
            print(f"[skip] event {event_id} not found")
            continue

        title  = event.get("title", "")
        markets = event.get("markets", [])
        print(f"\nEvent {event_id}: {title!r} ({len(markets)} markets)")

        # Only keep markets with specific bps outcome questions
        markets = [m for m in markets if
                   "bps"       in m.get("question", "").lower() or
                   "no change" in m.get("question", "").lower()]

        for mkt in markets:
            question   = mkt.get("question", "")
            end_dt     = parse_date(mkt.get("endDate"))
            token_ids  = parse_token_ids(mkt.get("clobTokenIds"))

            if not token_ids:
                print(f"  [skip] no token IDs: {question}")
                continue

            yes_token = token_ids[0]
            history   = get_price_history(yes_token)
            time.sleep(SLEEP_SEC)

            if not history:
                print(f"  [skip] no price history: {question}")
                continue

            print(f"  {question} → {len(history)} days")

            for entry in history:
                ts    = entry.get("t")
                price = entry.get("p")
                if ts is None or price is None:
                    continue

                row_date = datetime.fromtimestamp(ts, tz=timezone.utc).date()
                tte = max((end_dt.date() - row_date).days, 0) if end_dt else None

                rows.append({
                    "date":                row_date,
                    "event_id":            event_id,
                    "event_title":         title,
                    "market_question":     question,
                    "price":               float(price),
                    "time_to_expiry_days": tte,
                    "token_id":            yes_token,
                    "market_closed":       bool(mkt.get("closed", False)),
                })

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["event_id", "market_question", "date"]).reset_index(drop=True)
    df = df.drop_duplicates(subset=["event_id", "date", "market_question"]).reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Fetching Fed rate history from Polymarket...")
    df = build_dataset()

    if df.empty:
        print("No data collected.")
    else:
        df.to_csv(OUTPUT_FILE, index=False)
        print(f"\nSaved {len(df):,} rows → {OUTPUT_FILE}")
        print(f"Shape: {df.shape}")
        print(f"Date range: {df['date'].min().date()} to {df['date'].max().date()}")
        print(f"Events: {df['event_id'].nunique()} | Markets: {df['token_id'].nunique()}")
        print()
        pd.set_option("display.max_columns", None)
        pd.set_option("display.width", 200)
        pd.set_option("display.max_colwidth", 45)
        print(df.head(10))
