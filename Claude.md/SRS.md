# Software Requirements Specification (SRS)
## CWT Weather AI Trading Agent
**Project:** Polymarket Weather Market Prediction & Paper Trading System
**Author:** Vishv Chhabra
**Version:** 1.0
**Date:** 2026-06-29
**References:** BRD.md, DESIGN.md

---

## 1. Introduction

### 1.1 Purpose
This document specifies every functional and non-functional requirement for the CWT Weather AI Trading Agent. It is written for Claude Code (or any capable coding AI) to implement without ambiguity. Every requirement is atomic, testable, and traceable to a business objective in the BRD.

### 1.2 System Overview

The system is a Python backend agent system with a web dashboard frontend. The top-level orchestrator is a Hermes Agent that runs on a configurable polling interval (default: 30 minutes). It spawns city-level subagents in parallel, each of which fetches weather forecast data, discovers matching Polymarket contracts, calculates trading edge, applies Kelly Criterion sizing, and places paper trades. Results are persisted to SQLite and exposed via a FastAPI REST API consumed by a React dashboard.

### 1.3 Definitions

| Term | Definition |
|---|---|
| NWP | Numerical Weather Prediction — computer models that simulate the atmosphere |
| GFS | Global Forecast System — NOAA's 31-member ensemble weather model |
| ECMWF | European Centre for Medium-Range Weather Forecasts |
| Edge | `model_probability − market_implied_probability` |
| Kelly Fraction | `f* = (b·p − q) / b` where p = win prob, q = 1-p, b = net odds |
| CLOB | Central Limit Order Book — Polymarket's on-chain order book |
| Bucket | A specific temperature range in a Polymarket contract (e.g., "74–75°F") |
| Paper Trade | A simulated trade that records entry/exit without real fund movement |
| Brier Score | `(probability_estimate − outcome)²` — measures calibration quality |
| Circuit Breaker | Daily drawdown threshold that halts new position opening |
| Airport Station | The specific ICAO weather station Polymarket uses for contract resolution |

---

## 2. System Architecture Requirements

### 2.1 Folder Structure
The repository must be organized as follows:

```
cwt-weather-agent/
├── agents/
│   ├── orchestrator.py        # Hermes Agent main loop
│   ├── weather_fetcher.py     # Per-city weather data subagent
│   ├── market_scanner.py      # Polymarket market discovery and edge calc
│   ├── risk_engine.py         # Kelly sizing, exposure limits, circuit breaker
│   └── paper_trader.py        # Virtual trade execution and P&L tracking
├── data/
│   ├── apify_client.py        # Apify actor runner wrapper
│   ├── openmeteo.py           # Open-Meteo GFS ensemble fetcher
│   ├── noaa_nws.py            # NOAA National Weather Service fetcher
│   ├── polymarket.py          # Polymarket Gamma + CLOB API client
│   └── city_config.py         # Airport station mapping and city constants
├── db/
│   ├── schema.py              # SQLite table definitions and migrations
│   └── queries.py             # All database read/write operations
├── api/
│   └── main.py                # FastAPI application with all REST endpoints
├── ui/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   └── ...
│   └── package.json
├── telegram/
│   └── bot.py                 # Telegram bot for alerts (bonus)
├── config.py                  # All environment variable loading
├── requirements.txt
├── .env.example
└── README.md
```

### 2.2 Technology Stack

| Component | Technology | Version Constraint |
|---|---|---|
| Agent Framework | NousResearch Hermes Agent | Latest stable |
| Language | Python | ≥3.11 |
| LLM Provider | OpenRouter API | Free-tier model |
| LLM Model | `deepseek/deepseek-r1:free` (primary) | OpenRouter :free suffix |
| LLM Fallback | `meta-llama/llama-4-maverick:free` | OpenRouter :free suffix |
| Weather Source 1 | Open-Meteo API | No auth required |
| Weather Source 2 | NOAA NWS API (api.weather.gov) | No auth required |
| Data Scraping | Apify (Python SDK) | Free tier ($5 credit) |
| Market Data | Polymarket Gamma API + CLOB API | No auth for reads |
| Database | SQLite via Python `sqlite3` | stdlib |
| API Backend | FastAPI + Uvicorn | ≥0.104 |
| Frontend Framework | React 18 + TypeScript | Latest stable |
| Frontend Styling | Tailwind CSS | 3.x |
| Charts | Recharts or Plotly.js | Latest stable |
| Scheduler | Python `schedule` or Hermes cron | Built-in |
| Telegram Bot | `python-telegram-bot` | ≥22.0 (bonus) |

---

## 3. Functional Requirements

### 3.1 Configuration (config.py)

**FR-CONFIG-01:** All secrets and configurable parameters must be loaded from environment variables via a `.env` file.

**FR-CONFIG-02:** The following environment variables must be supported:
```
APIFY_TOKEN=...
OPENROUTER_API_KEY=...
TELEGRAM_BOT_TOKEN=...          # Optional
TELEGRAM_CHAT_ID=...            # Optional
POLYMARKET_GAMMA_URL=https://gamma-api.polymarket.com
POLYMARKET_CLOB_URL=https://clob.polymarket.com
OPENROUTER_BASE_URL=https://openrouter.api/api/v1
LLM_MODEL=deepseek/deepseek-r1:free
LLM_FALLBACK_MODEL=meta-llama/llama-4-maverick:free
STARTING_BANKROLL=1000.0
KELLY_FRACTION=0.20
MAX_BET_PCT=0.05
MAX_GROSS_EXPOSURE_PCT=0.40
MIN_EDGE_PCT=0.10
CIRCUIT_BREAKER_PCT=0.10
MAX_HORIZON_HOURS=72
MIN_LIQUIDITY_USD=200
MIN_MODEL_PROB=0.65
AGENT_INTERVAL_MINUTES=30
```

**FR-CONFIG-03:** `city_config.py` must define a `CITIES` list where each entry contains:
- `id`: short string key (e.g., `"nyc"`)
- `name`: human-readable name (e.g., `"New York"`)
- `station`: ICAO airport station code (e.g., `"KLGA"`)
- `lat`: float — airport latitude
- `lon`: float — airport longitude
- `country`: ISO-2 country code
- `timezone`: IANA timezone string
- `note`: string explaining any known airport-vs-city correction

**FR-CONFIG-04:** The following 8 cities must be pre-configured (minimum 5 required, 8 for bonus):
```python
CITIES = [
  {"id":"nyc",  "name":"New York",    "station":"KLGA", "lat":40.7769, "lon":-73.8740, "country":"US", "timezone":"America/New_York", "note":"LaGuardia runs 3-5°F cooler than Midtown in summer sea-breeze events"},
  {"id":"chi",  "name":"Chicago",     "station":"KORD", "lat":41.9742, "lon":-87.9073, "country":"US", "timezone":"America/Chicago",   "note":"O'Hare, lake-effect variance; watch for cold-air pooling near lake"},
  {"id":"mia",  "name":"Miami",       "station":"KMIA", "lat":25.7959, "lon":-80.2870, "country":"US", "timezone":"America/New_York",  "note":"Sea-breeze dynamics; afternoon convective storms common"},
  {"id":"hkg",  "name":"Hong Kong",   "station":"VHHH", "lat":22.3080, "lon":113.9185, "country":"HK", "timezone":"Asia/Hong_Kong",    "note":"Reclaimed land offshore; runs slightly cooler than Kowloon in stagnant heat"},
  {"id":"lon",  "name":"London",      "station":"EGLL", "lat":51.4775, "lon":-0.4614,  "country":"GB", "timezone":"Europe/London",     "note":"Heathrow; typical UHI gap from city center"},
  {"id":"par",  "name":"Paris",       "station":"LFPB", "lat":48.9694, "lon":2.4414,   "country":"FR", "timezone":"Europe/Paris",      "note":"Le Bourget; 2-3°C cooler than Paris urban core in anticyclonic conditions"},
  {"id":"lax",  "name":"Los Angeles", "station":"KLAX", "lat":33.9425, "lon":-118.408, "country":"US", "timezone":"America/Los_Angeles","note":"Coastal LAX cooler than inland KBUR when marine layer suppressed offshore"},
  {"id":"tok",  "name":"Tokyo",       "station":"RJTT", "lat":35.5533, "lon":139.7811, "country":"JP", "timezone":"Asia/Tokyo",         "note":"Haneda Airport; compare against Narita for model spread"},
]
```

---

### 3.2 Database Schema (db/schema.py)

**FR-DB-01:** The system must create the following SQLite tables on first run if they do not exist:

```sql
-- Weather forecast snapshots
CREATE TABLE IF NOT EXISTS weather_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    fetched_at TEXT NOT NULL,           -- ISO 8601 UTC timestamp
    forecast_for TEXT NOT NULL,         -- ISO 8601 date (YYYY-MM-DD)
    model TEXT NOT NULL,                -- "gfs_ensemble", "ecmwf", "nws", "apify_blend"
    temp_mean_f REAL NOT NULL,
    temp_std_f REAL NOT NULL,           -- ensemble standard deviation
    bucket_probabilities TEXT NOT NULL  -- JSON: {"72-73": 0.04, "73-74": 0.18, ...}
);

-- Polymarket market snapshots
CREATE TABLE IF NOT EXISTS market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    market_id TEXT NOT NULL,            -- Polymarket condition_id
    question TEXT NOT NULL,
    bucket TEXT NOT NULL,               -- e.g. "74-75"
    resolution_date TEXT NOT NULL,      -- ISO 8601
    fetched_at TEXT NOT NULL,
    yes_price REAL NOT NULL,
    no_price REAL NOT NULL,
    best_bid REAL,
    best_ask REAL,
    liquidity_usd REAL,
    volume_24h_usd REAL
);

-- Trade records
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    market_id TEXT NOT NULL,
    question TEXT NOT NULL,
    bucket TEXT NOT NULL,
    side TEXT NOT NULL,                 -- "YES" or "NO"
    entry_price REAL NOT NULL,
    size_usd REAL NOT NULL,
    kelly_fraction REAL NOT NULL,
    model_prob REAL NOT NULL,
    market_price REAL NOT NULL,
    edge REAL NOT NULL,
    placed_at TEXT NOT NULL,
    llm_reasoning TEXT,
    status TEXT NOT NULL DEFAULT 'open', -- 'open', 'resolved', 'hedged', 'expired'
    exit_price REAL,
    resolved_at TEXT,
    pnl_usd REAL,
    outcome INTEGER,                    -- 1 = WIN, 0 = LOSS, NULL = unresolved
    brier_contribution REAL             -- (model_prob - outcome)^2
);

-- Agent cycle log
CREATE TABLE IF NOT EXISTS agent_cycles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_number INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    cities_scanned INTEGER DEFAULT 0,
    markets_checked INTEGER DEFAULT 0,
    signals_found INTEGER DEFAULT 0,
    trades_placed INTEGER DEFAULT 0,
    error TEXT
);

-- Bankroll snapshots (for P&L charting)
CREATE TABLE IF NOT EXISTS bankroll_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    bankroll REAL NOT NULL,
    open_positions_value REAL NOT NULL,
    total_equity REAL NOT NULL,
    cycle_id INTEGER REFERENCES agent_cycles(id)
);
```

---

### 3.3 Data Layer

#### 3.3.1 Open-Meteo Fetcher (data/openmeteo.py)

**FR-OM-01:** Must fetch 16-day hourly temperature forecast from `https://api.open-meteo.com/v1/forecast` using the airport station's exact latitude/longitude.

**FR-OM-02:** Must request the `temperature_2m` variable from the GFS ensemble model by setting `models=gfs_seamless` and requesting `ensemble=true` to get all 31 ensemble members.

**FR-OM-03:** Must compute, for each target date, the probability that the daily high temperature falls within each 1°F bucket by:
1. Computing `daily_max` per ensemble member
2. Counting the fraction of members where `daily_max ∈ [bucket_low, bucket_high)`
3. Applying a Gaussian smoothing with `sigma = max(0.8, 0.4 * hours_to_resolution)` capped at 5.5°F

**FR-OM-04:** Must return a dict: `{"mean_f": float, "std_f": float, "bucket_probs": {bucket_str: float}}` for each city/date.

**FR-OM-05:** Must convert Celsius to Fahrenheit for non-metric markets.

#### 3.3.2 NOAA NWS Fetcher (data/noaa_nws.py)

**FR-NWS-01:** Must query `https://api.weather.gov/points/{lat},{lon}` to resolve each US city to its NWS grid point.

**FR-NWS-02:** Must cache the grid point URL per city in SQLite to avoid repeated resolution API calls.

**FR-NWS-03:** Must fetch `{gridpoint_url}/forecast/hourly` and extract the hourly temperature forecasts.

**FR-NWS-04:** Must be used only for US cities (country == "US"). Non-US cities must use Open-Meteo and Apify.

**FR-NWS-05:** For US cities, NWS data must be used as a third model input blended with GFS ensemble and ECMWF.

#### 3.3.3 Apify Client (data/apify_client.py)

**FR-APIFY-01:** Must use the Apify Python SDK (`apify-client`) to call actors.

**FR-APIFY-02:** Must call `agentx/global-weather-scraper` for non-US cities (HKG, LON, PAR, TOK) with the city name as input.

**FR-APIFY-03:** Must call `parseforge/polymarket-scraper` with `category=weather` to get enriched market data including CLOB orderbook depth.

**FR-APIFY-04:** Must call `parseforge/open-meteo-weather-scraper` as a fallback/validation source when Open-Meteo direct API returns stale data.

**FR-APIFY-05:** Must handle Apify API errors gracefully — if an actor run fails, fall back to direct API calls and log the failure.

**FR-APIFY-06:** All Apify actor IDs used must be logged to a text file `apify_tokens_used.txt` in the project root for submission.

#### 3.3.4 Polymarket Client (data/polymarket.py)

**FR-POLY-01:** Must query `https://gamma-api.polymarket.com/markets?tag_slug=weather&active=true&limit=500` to discover open weather markets.

**FR-POLY-02:** Must parse each market's `question` field to extract: city name, target date, temperature range (low°F, high°F) using regex.

**FR-POLY-03:** Must match markets to the city config using fuzzy string matching on city name and ICAO station code.

**FR-POLY-04:** Must fetch real-time `yes_price` and `no_price` (between 0.0 and 1.0) representing implied probabilities.

**FR-POLY-05:** Must fetch CLOB orderbook depth from `https://clob.polymarket.com/order-books` and extract `best_bid`, `best_ask`, and total dollar depth to assess liquidity.

**FR-POLY-06:** Must filter out markets where: `liquidity_usd < MIN_LIQUIDITY_USD` or `resolution_date > now() + MAX_HORIZON_HOURS`.

---

### 3.4 Agent Layer

#### 3.4.1 Weather Fetcher Subagent (agents/weather_fetcher.py)

**FR-WF-01:** Must be a Hermes subagent that accepts a single city config dict as input and returns blended forecast probabilities.

**FR-WF-02:** Must fetch data from at least two independent sources per city. For US cities: Open-Meteo GFS + NOAA NWS + Apify. For non-US cities: Open-Meteo GFS + Apify weather scraper.

**FR-WF-03:** Must blend model probabilities using weighted averaging:
- GFS ensemble: weight 0.45
- ECMWF (via Open-Meteo): weight 0.35
- NWS/local source: weight 0.20

**FR-WF-04:** Must apply a Bayesian adjustment using 10-year historical base rates from NOAA NCEI climatology data (or a reasonable approximation using Open-Meteo historical mode).

**FR-WF-05:** Must return `None` for a city if all data sources fail and log the failure. Must not crash the orchestrator.

**FR-WF-06:** Must store all fetched forecasts to the `weather_snapshots` table.

#### 3.4.2 Market Scanner Agent (agents/market_scanner.py)

**FR-MS-01:** Must accept city_id and blended forecast probabilities as inputs.

**FR-MS-02:** Must retrieve open Polymarket markets for the city from the `market_snapshots` table (populated on each cycle by `polymarket.py`).

**FR-MS-03:** For each market bucket, must compute:
```python
edge = model_prob[bucket] - yes_price       # positive = YES edge
no_edge = (1 - model_prob[bucket]) - no_price  # positive = NO edge
```

**FR-MS-04:** Must return a list of `Signal` objects with fields: `city_id`, `market_id`, `bucket`, `side`, `model_prob`, `market_price`, `edge`, `confidence`.

**FR-MS-05:** `confidence` must be computed as `1 - std_f / 10.0` clamped to `[0, 1]`. Higher ensemble agreement = higher confidence.

**FR-MS-06:** Must filter signals where `abs(edge) < MIN_EDGE_PCT` or `model_prob < MIN_MODEL_PROB` or `confidence < 0.60`. These must be logged as `SKIP` signals.

#### 3.4.3 Risk Engine (agents/risk_engine.py)

**FR-RE-01:** Must implement the Kelly Criterion formula:
```python
def kelly_fraction(p: float, price: float) -> float:
    b = (1.0 - price) / price  # net odds on a YES bet
    q = 1.0 - p
    return max(0.0, (b * p - q) / b)
```

**FR-RE-02:** Must apply fractional Kelly: `position_size = kelly_fraction * KELLY_FRACTION * current_bankroll`.

**FR-RE-03:** Must apply hard caps:
- `position_size = min(position_size, MAX_BET_PCT * current_bankroll)`
- `position_size = max(position_size, 0.50)` (minimum $0.50 trade)

**FR-RE-04:** Must check gross exposure before approving a trade:
- `current_exposure = sum(size_usd for all open trades)`
- If `(current_exposure + position_size) / bankroll > MAX_GROSS_EXPOSURE_PCT`, reject the trade and log reason.

**FR-RE-05:** Must check the circuit breaker before approving a trade:
- Compute `daily_pnl = sum(pnl_usd for trades resolved today)`
- If `daily_pnl / starting_bankroll_today < -CIRCUIT_BREAKER_PCT`, halt and return `HALTED` status.

**FR-RE-06:** Must implement hedging trigger:
- On each cycle, for each open position, re-evaluate the model probability for the same bucket.
- If `|new_model_prob - entry_model_prob| > 0.15` (15 percentage point shift), compute a hedge.
- Hedge size = `(delta_probability * original_position_size_usd)`.
- Place the hedge as a new paper trade on the opposite side.

**FR-RE-07:** Must return a `RiskDecision` object with fields: `approved: bool`, `size_usd: float`, `kelly_fraction: float`, `reason: str`, `hedge_trades: list`.

#### 3.4.4 Paper Trader (agents/paper_trader.py)

**FR-PT-01:** Must maintain a virtual bankroll starting at `STARTING_BANKROLL` (default $1,000.00).

**FR-PT-02:** On trade placement:
- Deduct `size_usd * market_price` from bankroll (cost of buying YES shares)
- Insert a new row into `trades` table with status `open`

**FR-PT-03:** On market resolution (detected by querying Polymarket for resolved markets):
- Fetch the actual outcome (`1` for YES wins, `0` for NO wins)
- Compute `pnl_usd = size_usd * (1.0 - entry_price)` if WIN else `pnl_usd = -size_usd * entry_price`
- Apply the 2% Polymarket fee: `pnl_usd -= size_usd * 0.02` on winning trades
- Update the trade row with `status='resolved'`, `pnl_usd`, `outcome`, `brier_contribution`
- Add `pnl_usd` back to the bankroll

**FR-PT-04:** Must compute and store statistical results on demand:
```python
def compute_stats() -> dict:
    # win_rate, total_roi, sharpe_ratio, avg_brier_score, max_drawdown
    # Per-city breakdown of same metrics
```

**FR-PT-05:** Must write a `bankroll_snapshots` row after every trade placement and resolution.

#### 3.4.5 Orchestrator (agents/orchestrator.py)

**FR-ORC-01:** Must implement the main Hermes Agent loop that runs every `AGENT_INTERVAL_MINUTES`.

**FR-ORC-02:** Must spawn weather fetcher subagents for all cities in parallel using Hermes subagent spawning or Python `asyncio.gather`.

**FR-ORC-03:** Must run the following sequence on each cycle:
```
1. Insert new agent_cycles row with started_at = now()
2. Refresh Polymarket market catalog (call polymarket.py)
3. Spawn per-city weather fetcher subagents in parallel
4. For each city that returns forecasts:
   a. Run market scanner to identify signals
   b. For each approved signal, run risk engine
   c. For approved risk decisions, call paper trader
5. Check open positions for hedging triggers
6. Call OpenRouter LLM for reasoning summary on any new trades
7. Update agent_cycles row with completed_at and counts
8. Write bankroll_snapshots row
9. Send Telegram alerts if bot is enabled
10. Sleep until next interval
```

**FR-ORC-04:** Must call OpenRouter with the following prompt structure for each trade placed:
```python
messages = [
    {"role": "system", "content": "You are a quantitative weather market analyst. Provide a 2-sentence meteorological rationale for why this trade is likely to be profitable."},
    {"role": "user", "content": f"City: {city}. Airport station: {station}. Trade: {side} on {bucket}. Model probability: {model_prob:.1%}. Market price: {market_price:.1%}. Edge: {edge:.1%}. Forecast: mean={mean_f}°F, std={std_f}°F. Key note: {city_note}. Explain the edge."}
]
```

**FR-ORC-05:** If the primary LLM model returns an error or rate limit, must retry once with the fallback model before skipping the LLM step.

**FR-ORC-06:** Must log every step to console with format: `[HH:MM:SS] [LEVEL] message` where LEVEL is one of: INFO, DATA, EDGE, RISK, TRADE, LLM, WARN, ERROR.

---

### 3.5 API Layer (api/main.py)

**FR-API-01:** Must implement a FastAPI application running on `http://localhost:8000`.

**FR-API-02:** Must expose the following endpoints:

| Method | Path | Description |
|---|---|---|
| GET | `/status` | Agent running status, current bankroll, last cycle time, next cycle time |
| GET | `/positions` | All open paper positions with current unrealized P&L |
| GET | `/trades` | Full trade history with filters: `?city=nyc&status=resolved&limit=100` |
| GET | `/cities` | Current signals, model probs, market prices, edge for all cities |
| GET | `/stats` | win_rate, ROI, Sharpe, Brier scores (overall and per-city) |
| GET | `/bankroll` | Bankroll snapshots for charting `?days=30` |
| GET | `/log` | Last N agent log lines `?n=100` |
| POST | `/agent/start` | Start the agent loop |
| POST | `/agent/stop` | Stop the agent loop |

**FR-API-03:** All responses must be JSON. All timestamps must be ISO 8601 UTC strings.

**FR-API-04:** Must enable CORS for `http://localhost:5173` (React dev server) and `http://localhost:3000`.

---

### 3.6 Frontend (ui/)

**FR-UI-01:** The dashboard must have 4 navigation tabs: Overview, Positions, Cities, Agent Log.

**FR-UI-02 — Overview Tab** must show:
- 6 KPI cards: Bankroll, Open P&L, Exposure %, Win Rate, Brier Score, Sharpe Ratio
- Cumulative P&L chart (area chart, 30-day rolling)
- 3 gauge widgets: Exposure vs limit, Win Rate, Average Edge
- Agent system status (all data sources + LLM + Telegram)
- City signal strip (all cities with model prob, market price, edge, signal)

**FR-UI-03 — Positions Tab** must show:
- Open positions table: city, bucket, side, entry price, current price, model prob, Kelly size, position $, unrealized P&L, hours to resolution
- Trade history table with status badges (FILLED, RESOLVED, HEDGED, SKIP)

**FR-UI-04 — Cities Tab** must show:
- One card per city with: flag, station, forecast temperature, model prob bar, market price, edge, signal badge, status badge

**FR-UI-05 — Agent Log Tab** must show:
- Live scrolling log stream (polling `/log` every 5 seconds)
- Color-coded by log level (TRADE=green, EDGE=yellow, RISK=orange, LLM=purple, DATA=blue, INFO=gray)
- LLM provider status card, weather model status card, Apify actors used card

**FR-UI-06:** The dashboard must auto-refresh data every 30 seconds by polling the FastAPI backend.

**FR-UI-07:** The dashboard must use a dark terminal aesthetic: near-black background (`#050d08`), neon green primary accent (`#22c55e`), monospace font throughout, minimal border-radius (≤4px).

---

### 3.7 Telegram Bot (telegram/bot.py) — Bonus

**FR-TG-01:** Must send an alert message when a paper trade is placed, containing: city, bucket, side, entry price, position size, edge %.

**FR-TG-02:** Must send an alert when a trade resolves, containing: outcome (WIN/LOSS), P&L amount, running bankroll.

**FR-TG-03:** Must send a daily summary at 23:00 UTC containing: trades placed today, net P&L today, bankroll, open positions count.

**FR-TG-04:** Must respond to `/status` command with current bankroll, open positions count, and next agent cycle time.

**FR-TG-05:** Must send a HALT alert when the circuit breaker triggers.

---

## 4. Non-Functional Requirements

### 4.1 Performance

**NFR-PERF-01:** Each full agent cycle (all cities) must complete within 5 minutes.

**NFR-PERF-02:** City weather fetchers must run in parallel, not sequentially. Total fetch time per cycle must be ≤ 2 minutes.

**NFR-PERF-03:** FastAPI endpoints must respond within 500ms for all requests (SQLite-backed, no heavy computation on request path).

**NFR-PERF-04:** The UI must not perform heavy data processing client-side. All aggregations must happen on the backend.

### 4.2 Reliability

**NFR-REL-01:** The orchestrator must not crash on partial failures. If one city's weather fetch fails, the other cities must continue.

**NFR-REL-02:** All external API calls must have a timeout of 30 seconds and at least one retry with exponential backoff.

**NFR-REL-03:** If the OpenRouter LLM is unavailable, the agent must continue placing trades without the reasoning summary (log a warning).

**NFR-REL-04:** SQLite writes must use transactions. On write failure, the agent must log the error and continue.

### 4.3 Observability

**NFR-OBS-01:** Every agent cycle must produce a structured log line for each: city scanned, signal found, trade placed, trade rejected, hedge triggered.

**NFR-OBS-02:** All errors must include the full exception traceback in the log.

**NFR-OBS-03:** The `/log` endpoint must buffer the last 1,000 log lines in memory for UI consumption.

### 4.4 Code Quality

**NFR-CODE-01:** All Python files must include module-level docstrings explaining their role.

**NFR-CODE-02:** All public functions must have type annotations.

**NFR-CODE-03:** No hardcoded secrets. All credentials must come from environment variables.

**NFR-CODE-04:** `requirements.txt` must pin exact versions (use `pip freeze` output format).

**NFR-CODE-05:** A `.env.example` file must list all required variables with placeholder values and comments.

### 4.5 Setup

**NFR-SETUP-01:** The entire system must be startable with 3 commands after filling `.env`:
```bash
pip install -r requirements.txt
python agents/orchestrator.py &       # Start agent
uvicorn api.main:app --reload &       # Start API
cd ui && npm run dev                  # Start UI (or python -m streamlit run ui/app.py)
```

**NFR-SETUP-02:** The README must include a "Quick Start" section that a non-developer can follow in under 10 minutes.

---

## 5. Data Flow Diagram

```
[Open-Meteo GFS API] ──┐
[NOAA NWS API]         ├──► [weather_fetcher.py subagent (per city)]
[Apify weather actor]  ┘           │
                                   ▼
[Polymarket Gamma API] ──┐   [Blended P(bucket)]
[Polymarket CLOB API]    ├──► [market_scanner.py]
[Apify Polymarket scraper]┘         │
                              [Signal list: edge, model_prob, market_price]
                                   │
                                   ▼
                            [risk_engine.py]
                            [Kelly sizing, exposure check, circuit breaker]
                                   │
                              [RiskDecision: approved, size_usd]
                                   │
                                   ▼
                            [paper_trader.py]
                            [Virtual trade execution, SQLite write]
                                   │
                                   ▼
                            [OpenRouter LLM] → [reasoning_text]
                                   │
                                   ▼
                            [SQLite Database]
                                   │
                                   ▼
                            [FastAPI /api/*]
                                   │
                                   ▼
                            [React Dashboard]
                                   │
                            [Telegram Bot alerts]
```

---

## 6. Error Handling Strategy

| Scenario | Handling |
|---|---|
| Open-Meteo API timeout | Retry once after 10s; skip city if still failing |
| NOAA NWS 503 | Fall back to Open-Meteo only; log warning |
| Apify actor failure | Fall back to direct API; log failure to `apify_tokens_used.txt` |
| Polymarket API rate limit | Exponential backoff: 5s, 10s, 20s then skip cycle |
| OpenRouter rate limit (429) | Retry with fallback model; skip LLM step if both fail |
| SQLite write failure | Log error with traceback; continue without write |
| City returns no markets | Log `NO_MARKETS` for city; continue with others |
| Circuit breaker triggered | Set `agent_running = False`; send Telegram alert; log prominently |

---

## 7. Testing Requirements

**TR-01:** A `tests/` folder must exist with at minimum:
- `test_kelly.py` — Unit tests for Kelly formula with known inputs/outputs
- `test_edge_calc.py` — Unit tests for edge calculation
- `test_city_config.py` — Verify all 8 cities have required fields
- `test_risk_engine.py` — Test gross exposure cap and circuit breaker logic

**TR-02:** All tests must be runnable with `pytest tests/`.

**TR-03:** Paper trader P&L calculation must be tested against at least 3 manually verified scenarios (WIN, LOSS, HEDGE).

---

*End of SRS*
