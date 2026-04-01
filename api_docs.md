# Polymarket API Documentation
## For building a historical financial prediction market dataset

---

## Overview

Polymarket exposes two public APIs for reading market data. No authentication is required for read operations.

| API | Base URL | Purpose |
|-----|----------|---------|
| Gamma API | `https://gamma-api.polymarket.com` | Market metadata, events, volumes |
| CLOB API | `https://clob.polymarket.com` | Price history, fee rates |

### Data Hierarchy

```
Event  (e.g. "FOMC rate decision March 2025")
└── Markets  (e.g. "+25bps", "+50bps", "no change") — each market = one discrete outcome
     └── Tokens  (YES token + NO token per market)
          └── token_id  → used for all CLOB lookups
```

---

## Gamma API

Base URL: `https://gamma-api.polymarket.com`

### GET /events

Returns a list of prediction market events.

**Query parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `limit` | int | Max results per page (max 100) |
| `offset` | int | Pagination offset |
| `id` | string | Fetch a specific event by its numeric ID |
| `slug` | string | Fetch a specific event by its URL slug — **most reliable lookup method** |
| `order` | string | Field to sort by (e.g. `id`) |
| `ascending` | bool | Sort direction. Default is `true` (oldest first). Use `false` for newest first. |
| `tag_slug` | string | Filter by topic tag — **unreliable, see gotchas** |
| `active` | bool | Filter by active status; use `false` to include resolved markets |

**Response fields (per event):**

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique event identifier |
| `title` | string | Human-readable event name |
| `slug` | string | URL-friendly identifier |
| `description` | string | Event description |
| `startDate` | ISO 8601 | When the event opened |
| `endDate` | ISO 8601 | When the event resolves/resolved |
| `category` | string | Top-level category |
| `subcategory` | string | Sub-category |
| `volume` | float | Cumulative lifetime trading volume (USD) |
| `openInterest` | float | Current open interest |
| `liquidity` | float | Current liquidity in the market |
| `active` | bool | Whether the event is currently active |
| `closed` | bool | Whether the event is closed |
| `archived` | bool | Whether the event is archived |

**Example requests:**
```
# Direct lookup by slug (most reliable)
GET https://gamma-api.polymarket.com/events?slug=fed-decision-in-march

# Direct lookup by ID
GET https://gamma-api.polymarket.com/events?id=15665

# Paginate newest first
GET https://gamma-api.polymarket.com/events?order=id&ascending=false&limit=100&offset=0
```

---

### GET /tags

Returns the full list of available tag slugs.

```
GET https://gamma-api.polymarket.com/tags
```

Returns an array of `{ slug, label }` objects. Financially relevant tags include:
`macro`, `macro-indicators`, `initial-jobless-claims`, `debt`, `commodity`, `strategic-bitcoin-reserve`, `altcoin`, `crypto-summit`

> Note: The documented financial tags (`fed-reserve`, `inflation`, `rates`, etc.) do not exist in the live tag list. See gotchas.

---

### GET /markets

Returns a list of individual outcome markets.

**Query parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `limit` | int | Max results per page (max 100) |
| `offset` | int | Pagination offset |
| `event_id` | string | Filter markets belonging to a specific event |
| `active` | bool | Filter by active status |
| `closed` | bool | Filter by closed status |

**Response fields (per market):**

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Unique market identifier |
| `question` | string | The specific prediction question (e.g. "Will the Fed raise rates by 25bps?") |
| `conditionId` | string | On-chain condition ID |
| `slug` | string | URL-friendly identifier |
| `startDate` | ISO 8601 | Market open date |
| `endDate` | ISO 8601 | Market expiry/resolution date |
| `fee` | float | Fee rate |
| `outcomes` | JSON string | Array of outcome labels (e.g. `["Yes", "No"]`) |
| `outcomePrices` | JSON string | Array of current prices corresponding to outcomes |
| `volume` | float | Cumulative lifetime volume (USD) |
| `liquidity` | float | Current liquidity |
| `active` | bool | Whether the market is currently active |
| `closed` | bool | Whether the market is closed |
| `closedTime` | ISO 8601 | When the market was closed (if closed) |
| `clobTokenIds` | JSON string or list | Array of CLOB token IDs — **the bridge to price history data** |

**`clobTokenIds` structure:**
Each market has two tokens: index 0 = YES token, index 1 = NO token. Each token has its own `token_id` used for CLOB API lookups.

```json
clobTokenIds: ["<yes_token_id>", "<no_token_id>"]
```

> **Note:** The field name is `clobTokenIds` (camelCase), not `clob_token_ids`. It may be returned as a JSON-encoded string — parse with `json.loads()` if needed.

**Example request:**
```
GET https://gamma-api.polymarket.com/markets?event_id=12345&limit=100
```

---

## CLOB API

Base URL: `https://clob.polymarket.com`

### GET /prices-history

Returns historical price data for a specific token (YES or NO side of a market).

**Query parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `market` | string | Yes | The `token_id` from Gamma's `clob_token_ids` |
| `interval` | string | No | Time range shorthand: `1h`, `1d`, `1w`, `max` |
| `fidelity` | int | No | Candle resolution in minutes. Use `1440` for daily |
| `startTs` | int | No | Start of range as Unix timestamp |
| `endTs` | int | No | End of range as Unix timestamp |

**Response:**
```json
{
  "history": [
    { "t": 1700000000, "p": 0.72 },
    { "t": 1700086400, "p": 0.68 }
  ]
}
```

| Field | Description |
|-------|-------------|
| `t` | Unix timestamp of the candle |
| `p` | Price as a probability between 0 and 1 (e.g. `0.72` = 72% implied probability) |

**Example request (daily, full history):**
```
GET https://clob.polymarket.com/prices-history?market=<token_id>&interval=max&fidelity=1440
```

**Example request (date range):**
```
GET https://clob.polymarket.com/prices-history?market=<token_id>&startTs=1700000000&endTs=1702678400&fidelity=1440
```

---

### GET /fee-rate

Returns the fee rate for a specific token.

**Query parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `token_id` | string | Yes | Token ID from Gamma's `clob_token_ids` |

**Response:**
```json
{ "base_fee": 0 }
```

| Field | Description |
|-------|-------------|
| `base_fee` | Fee rate as an integer. `0` = fee-free market. Value is in basis points (e.g. `200` = 2%). |

> **Note:** The live API returns `base_fee`, not `fee_rate_bps`. Handle both keys defensively.

**Example request:**
```
GET https://clob.polymarket.com/fee-rate?token_id=<token_id>
```

---

## Dataset Column Mapping

| Output Column | Source | Notes |
|---------------|--------|-------|
| `date` | CLOB `/prices-history` → `t` | Convert Unix timestamp to date |
| `time_to_expiry_days` | `market.endDate - date` | In days; floor to 0 if negative (already resolved) |
| `event_title` | Gamma `/events` → `title` | Human-readable event name |
| `event_slug` | Gamma `/events` → `slug` | URL identifier |
| `market_question` | Gamma `/markets` → `question` | Specific outcome being predicted |
| `price` | CLOB `/prices-history` → `p` | Probability 0–1 (not a dollar amount) |
| `daily_volume` | Derived | Diff of consecutive days of `market.volume` |
| `cumulative_volume` | Gamma `/markets` → `volume` | Lifetime USD volume at time of snapshot |
| `fee_rate_bps` | CLOB `/fee-rate` → `fee_rate_bps` | Basis points |
| `condition_id` | Gamma `/markets` → `conditionId` | On-chain condition ID |
| `token_id` | Gamma `/markets` → `clob_token_ids[0]` | YES token used for CLOB lookups |
| `market_active` | Gamma `/markets` → `active` | Boolean |
| `market_closed` | Gamma `/markets` → `closed` | Boolean |

---

## Known Gaps and Gotchas

### Platform Migration — Dual ID Space (Critical)

Polymarket migrated to a new backend system in March 2024, creating **two distinct ID sequences** within the same `/events` endpoint:

| Era | ID range | Coverage |
|-----|----------|----------|
| Legacy system | ~2,890 to ~903,799 | Events created up to March 2024 |
| New system | ~10,000 upward | Events created from April 2024 onwards |

Because the new IDs start at ~10,000, they are **numerically lower** than many legacy IDs. This means:
- Paginating descending by ID (`order=id&ascending=false`) returns legacy events first (from ~903,799 down), with new-system events interleaved at lower ID values
- You cannot assume that a higher ID means a more recent event
- The `/events` endpoint does not expose a creation-date sort, so **slug-based lookup is the most reliable method for known events**

**Practical guidance:** if you know the slug, use `?slug=` directly. For discovery/pagination, be aware results may mix both ID spaces.

### Non-Standard Slug Suffixes for Duplicate Month Names

When two events share the same natural slug (e.g. two different years both wanting `fed-decision-in-march`), Polymarket appends a numeric suffix to the newer one. The suffix is **not predictable** — it appears to be an internal counter.

Examples:
- March 2025: `fed-decision-in-march` (original, no suffix)
- March 2026: `fed-decision-in-march-885` (suffix added)
- June 2026: `fed-decision-in-june-825`
- July 2026: `fed-decision-in-july-181`

To find the correct slug for a specific meeting, check [polymarket.com/predictions/fomc](https://polymarket.com/predictions/fomc) or trial-and-error via the API.

### "No Change" Markets Omit "bps"

Some FOMC events include a "no change" outcome market whose question text does **not** contain the word "bps":

```
"No change in Fed interest rates after 2024 September meeting?"
```

If filtering markets by the `bps` keyword, these markets will be silently excluded. For a complete picture of all outcome markets per meeting, filter by event rather than by market keyword.



### Volume
- `/prices-history` has **no volume field**. Volume must come from Gamma's `/markets` endpoint or trade records.
- Volume from Gamma is **cumulative lifetime volume**, not daily. To get daily volume, diff consecutive days.
- Because Gamma volume is a snapshot at query time (not historical), the daily diff approach is approximate and only works if you are collecting data incrementally over time.

### Price History Resolution for Closed Markets
- `fidelity` below `720` minutes (12 hours) **does not work for closed/resolved markets**. Requests for finer granularity will return no data or an error.
- Use `fidelity=1440` (daily) for reliable results across both active and resolved markets.

### Price Semantics
- Prices are **probabilities between 0 and 1**, not dollar amounts.
- `0.72` means the market implies a 72% probability that the outcome occurs.
- YES + NO token prices sum to approximately **1.00** (small deviations due to liquidity spread).

### Token Structure
- Each market has **two tokens**: a YES token and a NO token.
- `clob_token_ids` is returned as a **JSON string** (not a parsed array) by the Gamma API — parse with `json.loads()`.
- Typically use **index 0** (YES token) for price history, as it directly represents the probability of the outcome.

### Pagination
- Gamma API uses `offset`/`limit` pagination with a **maximum of 100 results per page**.
- Must paginate until fewer than `limit` results are returned to get all data.

### Filtering for Financial Markets

The `tag_slug` and `tag` query parameters are **not reliable** — they do not consistently match events to their tags and frequently return unrelated results.

**Recommended approach:** if you know the event, use `?slug=` or `?id=` directly. For broader discovery, paginate with `order=id&ascending=false` and filter locally by keywords in the title and description. Without the sort parameter, the API defaults to ascending ID order starting from the oldest records (2021–2022).

Useful financial keywords for local filtering:
`fed`, `fomc`, `interest rate`, `rate hike`, `rate cut`, `basis point`, `inflation`, `cpi`, `pce`, `gdp`, `bitcoin`, `btc`, `ethereum`, `eth`, `crypto`, `nasdaq`, `s&p`, `stocks`, `tariff`, `treasury`, `yield`, `recession`

### Missing CLOB Data
- Markets created before Polymarket launched its order book (approximately pre-2023) have **no CLOB price history**. These markets were AMM-only and the CLOB has no record of them. For Fed rate markets specifically, this affects all 2022 meetings.
- Some markets may also have no history if they never traded on the order book.
- `clobTokenIds` may be `null` or an empty array for these markets — check before making CLOB requests.
