# Design Document
## CWT Weather AI Trading Agent
**Project:** Polymarket Weather Market Prediction & Paper Trading System
**Author:** Vishv Chhabra
**Version:** 1.0
**Date:** 2026-06-29
**References:** BRD.md, SRS.md, WIREFRAME.md

---

## 1. System Design Philosophy

### 1.1 Core Principles

**Edge-First, Not Weather-First.** The system is not a weather forecasting tool. It is a market mispricing detection system that uses weather forecasts as its signal source. Every design decision must serve the question: "Does this improve edge detection or position management?"

**Fail-Safe Isolation.** Any city can fail completely without affecting others. Any data source can be unavailable without stopping the agent. The paper trader never crashes because an API is down.

**Transparency Over Black Box.** Every trade must be explainable. The LLM reasoning, the model probability, the market price, the edge — all stored and displayed. The evaluator must understand every decision.

**Zero-Cost to Run.** All data sources free. All APIs free tier. No cloud services required beyond what's already in scope.

---

## 2. Architecture Design

### 2.1 Top-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    HERMES AGENT ORCHESTRATOR                │
│                    (agents/orchestrator.py)                 │
│                                                             │
│  Loop every 30 min:                                         │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │ city:nyc │  │ city:chi │  │ city:hkg │  │ city:... │   │
│  │subagent  │  │subagent  │  │subagent  │  │subagent  │   │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘   │
│       └──────────────┴─────────────┴──────────────┘         │
│                           │                                  │
│              ┌────────────▼─────────────┐                   │
│              │     Signal Aggregator     │                   │
│              └────────────┬─────────────┘                   │
│                           │                                  │
│              ┌────────────▼─────────────┐                   │
│              │    Risk Engine + Kelly    │                   │
│              └────────────┬─────────────┘                   │
│                           │                                  │
│              ┌────────────▼─────────────┐                   │
│              │    Paper Trader           │                   │
│              └────────────┬─────────────┘                   │
│                           │                                  │
│              ┌────────────▼─────────────┐                   │
│              │  OpenRouter LLM Reasoning │                   │
│              └────────────┬─────────────┘                   │
└──────────────────────────┬──────────────────────────────────┘
                           │
                    ┌──────▼──────┐
                    │   SQLite DB  │
                    └──────┬──────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
     ┌──────▼──────┐ ┌────▼────┐  ┌──────▼──────┐
     │  FastAPI    │ │Telegram │  │   React UI  │
     │  /api/*     │ │  Bot    │  │  Dashboard  │
     └─────────────┘ └─────────┘  └─────────────┘
```

### 2.2 Per-City Subagent Design

Each city subagent is a self-contained pipeline that runs in parallel:

```
City Subagent (e.g., NYC)
│
├── Step 1: Fetch weather data
│   ├── Open-Meteo GFS 31-member ensemble → P(bucket) per member
│   ├── NOAA NWS hourly forecast (US only) → point forecast
│   └── Apify weather scraper → additional validation
│
├── Step 2: Blend forecasts
│   ├── Apply Gaussian CDF over each 1°F bucket
│   ├── Weight models: GFS(0.45) + ECMWF(0.35) + NWS(0.20)
│   └── Apply airport-vs-city correction factor
│
├── Step 3: Fetch matching Polymarket markets
│   ├── Filter by city name match + date
│   ├── Filter by liquidity > $200 and horizon < 72h
│   └── Extract yes_price per bucket from CLOB
│
├── Step 4: Compute edge per bucket
│   ├── edge_yes = model_prob[bucket] - yes_price
│   ├── edge_no  = (1 - model_prob[bucket]) - no_price
│   └── Filter: abs(edge) >= 0.10 and model_prob >= 0.65
│
└── Step 5: Return signals list
    └── [Signal(bucket="74-75", side="YES", edge=0.14, model_prob=0.78, ...)]
```

### 2.3 Probability Model Design

The temperature bucket probability is computed as follows:

```python
# For each ensemble member i (GFS has 31 members):
daily_max_i = max(hourly_temp_array_i)

# Fraction of members above bucket threshold:
gfs_prob_bucket = sum(1 for m in members if bucket_low <= daily_max_m < bucket_high) / len(members)

# Gaussian smoothing (accounts for microclimate uncertainty):
sigma = min(5.5, max(0.8, 0.4 * hours_to_resolution))
gaussian_prob = norm.cdf(bucket_high, loc=mean_forecast, scale=sigma) \
              - norm.cdf(bucket_low,  loc=mean_forecast, scale=sigma)

# Blend raw ensemble fraction with Gaussian:
model_prob = 0.6 * gfs_prob_bucket + 0.4 * gaussian_prob

# Bayesian adjustment with 10-year climatology base rate:
prior = climatology_prob[city][month][bucket]  # from NCEI or estimated
posterior = (model_prob * 0.85) + (prior * 0.15)
```

### 2.4 Kelly Criterion Implementation

```python
def compute_kelly(p: float, price: float, kelly_fraction: float = 0.20,
                  bankroll: float = 1000.0, max_bet_pct: float = 0.05) -> float:
    """
    p           : model probability of YES outcome
    price       : current YES market price (= implied probability)
    kelly_fraction: fractional Kelly to use (0.20 = 20% of full Kelly)
    """
    # Net odds: if you bet $1 at price p, you win (1-p)/p dollars net
    b = (1.0 - price) / price

    # Full Kelly fraction
    q = 1.0 - p
    f_star = max(0.0, (b * p - q) / b)

    # Fractional Kelly
    f_fractional = f_star * kelly_fraction

    # Position size in dollars
    size_usd = f_fractional * bankroll

    # Hard cap at max_bet_pct of bankroll
    size_usd = min(size_usd, max_bet_pct * bankroll)

    # Minimum meaningful trade
    size_usd = max(size_usd, 0.50)

    return size_usd
```

### 2.5 Hedging Logic Design

```python
def should_hedge(open_trade: Trade, new_model_prob: float, threshold: float = 0.15) -> HedgeDecision:
    delta = abs(new_model_prob - open_trade.model_prob)
    if delta < threshold:
        return HedgeDecision(hedge=False)

    # Model has shifted materially — hedge the open position
    if open_trade.side == "YES" and new_model_prob < open_trade.model_prob:
        # Our YES trade looks less likely now — buy NO as hedge
        hedge_side = "NO"
        hedge_price = 1.0 - new_model_prob
        hedge_size = delta * open_trade.size_usd  # proportional to shift
    elif open_trade.side == "NO" and new_model_prob > open_trade.model_prob:
        # Our NO trade looks less likely now — buy YES as hedge
        hedge_side = "YES"
        hedge_price = new_model_prob
        hedge_size = delta * open_trade.size_usd

    return HedgeDecision(hedge=True, side=hedge_side, size_usd=hedge_size, price=hedge_price)
```

---

## 3. Database Design

### 3.1 Entity Relationship

```
agent_cycles ──< bankroll_snapshots
     │
     └──< trades >── market_snapshots >── weather_snapshots
                              │
                          [city_id FK → CITIES config list]
```

### 3.2 Key Queries

```sql
-- Current open positions with unrealized P&L
SELECT t.*, ms.yes_price AS current_price,
  CASE t.side
    WHEN 'YES' THEN t.size_usd * (ms.yes_price - t.entry_price)
    WHEN 'NO'  THEN t.size_usd * ((1 - ms.yes_price) - t.entry_price)
  END AS unrealized_pnl
FROM trades t
JOIN market_snapshots ms ON t.market_id = ms.market_id
WHERE t.status = 'open'
  AND ms.fetched_at = (SELECT MAX(fetched_at) FROM market_snapshots WHERE market_id = t.market_id);

-- Win rate per city
SELECT city_id,
  COUNT(*) FILTER (WHERE outcome = 1) AS wins,
  COUNT(*) AS total,
  CAST(COUNT(*) FILTER (WHERE outcome = 1) AS REAL) / COUNT(*) AS win_rate,
  AVG(brier_contribution) AS avg_brier
FROM trades WHERE status = 'resolved'
GROUP BY city_id;

-- Bankroll for P&L chart
SELECT recorded_at, total_equity FROM bankroll_snapshots
WHERE recorded_at >= datetime('now', '-30 days')
ORDER BY recorded_at ASC;
```

---

## 4. API Design

### 4.1 Response Schemas

```python
# GET /status
{
  "agent_running": true,
  "cycle_number": 48,
  "last_cycle_at": "2026-06-29T14:33:10Z",
  "next_cycle_at": "2026-06-29T15:03:10Z",
  "bankroll": 1169.46,
  "open_positions_count": 5,
  "open_pnl": 12.46,
  "circuit_breaker_active": false,
  "daily_pnl": 24.33
}

# GET /positions
[{
  "id": 1,
  "city_id": "nyc",
  "city_name": "New York",
  "market_id": "0xabc...",
  "question": "Highest temperature in NYC on Jun 30?",
  "bucket": "74-75",
  "side": "YES",
  "entry_price": 0.640,
  "current_price": 0.710,
  "size_usd": 47.30,
  "kelly_fraction": 0.047,
  "model_prob": 0.780,
  "edge_at_entry": 0.140,
  "unrealized_pnl": 6.82,
  "hours_to_resolution": 9.2,
  "placed_at": "2026-06-29T14:33:08Z",
  "llm_reasoning": "NYC sea-breeze pattern confirmed..."
}]

# GET /cities
[{
  "city_id": "nyc",
  "city_name": "New York",
  "station": "KLGA",
  "flag": "🇺🇸",
  "forecast_temp_f": 76.2,
  "temp_std_f": 1.8,
  "model_prob_best_bucket": 0.78,
  "best_bucket": "74-75",
  "market_price": 0.64,
  "edge": 0.142,
  "signal": "BUY YES",
  "status": "active",
  "last_updated": "2026-06-29T14:33:06Z"
}]

# GET /stats
{
  "overall": {
    "total_trades": 38,
    "win_rate": 0.734,
    "total_roi": 0.169,
    "sharpe_ratio": 2.31,
    "avg_brier_score": 0.142,
    "max_drawdown_pct": 0.018
  },
  "by_city": {
    "nyc": {"win_rate": 0.80, "total_trades": 10, "roi": 0.22, "brier": 0.12},
    "chi": {"win_rate": 0.71, "total_trades": 7,  "roi": 0.15, "brier": 0.15}
  }
}
```

---

## 5. Frontend Design

### 5.1 Design Language

**Aesthetic:** Quantitative terminal. Not a consumer product. The evaluator is a sophisticated trader who wants information density over visual flair.

**Color Palette:**
```
Background:   #050d08   (near-black with green tint)
Surface:      #0a1510   (card backgrounds)
Surface-2:    #111e16   (hover states)
Border:       #1a2e20   (subtle dividers)
Primary:      #22c55e   (neon green — profit, active, YES)
Accent-dim:   rgba(34,197,94,0.08)
Warning:      #f59e0b   (amber — caution, exposure near limit)
Danger:       #ef4444   (red — losses, NO signal, circuit breaker)
Muted:        #6b8a74   (labels, secondary text)
Text:         #e2f0e8   (primary text)
```

**Typography:**
```
Primary font: 'JetBrains Mono', 'SF Mono', 'Fira Code', monospace
All text is monospace — this reinforces the terminal/quant aesthetic
Font sizes: 9px (labels), 11px (body), 13px (values), 18px (KPIs)
```

**Spacing:** 4px base unit. Padding multiples: 8, 12, 16, 24. No rounded corners > 4px.

**Component Rules:**
- Tables have no rounded corners
- Buttons are rectangular with border-only style (no fill unless active)
- Status indicators are `●` (filled dot) with pulse animation when active
- Log lines use `[LEVEL]` prefix in fixed-width column
- All percentages display with 1 decimal place
- All prices display with 3 decimal places
- All dollar amounts display with 2 decimal places

### 5.2 Component Inventory

| Component | Location | Purpose |
|---|---|---|
| `KPICard` | Overview | Single metric with label, value, sub-label |
| `PnLChart` | Overview | SVG area chart, 30-day bankroll curve |
| `Gauge` | Overview | SVG ring gauge for risk metrics |
| `CitySignalStrip` | Overview | 8-city horizontal grid |
| `PositionsTable` | Positions | Sortable trade table |
| `TradeHistoryTable` | Positions | Historical trades with status badges |
| `CityCard` | Cities | Per-city detail card with sparkline |
| `AgentLogStream` | Log | Auto-scrolling color-coded log |
| `SystemStatusCard` | Log | Data source health indicators |
| `Sparkline` | CityCard | Mini SVG line chart |

### 5.3 State Management

The React app polls the FastAPI backend every 30 seconds using `setInterval` + `fetch`. No WebSocket needed — polling is sufficient given the 30-minute agent cycle.

```typescript
// Polling pattern used for all panels
useEffect(() => {
  const fetchData = async () => {
    const res = await fetch(`http://localhost:8000${endpoint}`)
    const data = await res.json()
    setState(data)
  }
  fetchData()
  const interval = setInterval(fetchData, 30_000)
  return () => clearInterval(interval)
}, [endpoint])
```

---

## 6. Sequence Diagrams

### 6.1 Single Agent Cycle

```
Orchestrator          WeatherFetcher        MarketScanner         RiskEngine           PaperTrader
     │                      │                     │                    │                    │
     │──spawn_subagents()──►│                     │                    │                    │
     │                      │──fetch(openmeteo)   │                    │                    │
     │                      │──fetch(nws)         │                    │                    │
     │                      │──fetch(apify)       │                    │                    │
     │                      │──blend_forecasts()  │                    │                    │
     │◄──{blended_probs}────│                     │                    │                    │
     │──scan(city, probs)──────────────────────►  │                    │                    │
     │                                            │──fetch(gamma_api)  │                    │
     │                                            │──fetch(clob_api)   │                    │
     │                                            │──calc_edge()       │                    │
     │◄──{signals}─────────────────────────────── │                    │                    │
     │──evaluate(signal)──────────────────────────────────────────►   │                    │
     │                                                                  │──check_exposure()  │
     │                                                                  │──kelly_size()      │
     │                                                                  │──check_breaker()   │
     │◄──{RiskDecision}────────────────────────────────────────────────│                    │
     │──place_trade(decision)─────────────────────────────────────────────────────────────► │
     │                                                                                       │──sqlite_write()
     │◄──{trade_record}──────────────────────────────────────────────────────────────────── │
     │──llm_reason(trade)──[OpenRouter API]                                                  │
     │◄──{reasoning_text}                                                                    │
     │──log_cycle()                                                                          │
     │──telegram_alert()                                                                     │
```

---

## 7. Deployment Design

### 7.1 Local Development (Required)

```bash
# Terminal 1: Agent
python agents/orchestrator.py

# Terminal 2: API
uvicorn api.main:app --reload --port 8000

# Terminal 3: UI
cd ui && npm run dev  # or: python -m streamlit run ui/app.py
```

### 7.2 Environment Files

`.env.example`:
```
# Required
APIFY_TOKEN=your_apify_api_token_here
OPENROUTER_API_KEY=your_openrouter_key_here

# Optional (Telegram bot)
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Agent configuration (defaults shown)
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
LLM_MODEL=deepseek/deepseek-r1:free
LLM_FALLBACK_MODEL=meta-llama/llama-4-maverick:free
```

---

## 8. Statistical Results Design

The system must be able to generate the following output file (`results/statistical_results.json`) on demand:

```json
{
  "generated_at": "2026-07-06T23:00:00Z",
  "period": {"start": "2026-06-29", "end": "2026-07-06"},
  "overall": {
    "starting_bankroll": 1000.00,
    "ending_bankroll": 1169.46,
    "total_roi_pct": 16.95,
    "total_trades": 42,
    "resolved_trades": 38,
    "wins": 28,
    "losses": 10,
    "win_rate_pct": 73.68,
    "avg_edge_pct": 14.2,
    "avg_position_size_usd": 38.40,
    "total_volume_usd": 1612.80,
    "sharpe_ratio": 2.31,
    "max_drawdown_pct": 1.84,
    "avg_brier_score": 0.142,
    "circuit_breaker_triggers": 0
  },
  "by_city": {
    "nyc":  {"trades": 10, "win_rate": 0.80, "roi": 0.22, "brier": 0.12, "avg_edge": 0.152},
    "chi":  {"trades": 7,  "win_rate": 0.71, "roi": 0.15, "brier": 0.15, "avg_edge": 0.118},
    "mia":  {"trades": 6,  "win_rate": 0.83, "roi": 0.28, "brier": 0.10, "avg_edge": 0.167},
    "hkg":  {"trades": 5,  "win_rate": 0.60, "roi": 0.08, "brier": 0.18, "avg_edge": 0.094},
    "lon":  {"trades": 4,  "win_rate": 0.75, "roi": 0.12, "brier": 0.13, "avg_edge": 0.098},
    "par":  {"trades": 3,  "win_rate": 0.67, "roi": 0.09, "brier": 0.16, "avg_edge": 0.083},
    "lax":  {"trades": 2,  "win_rate": 1.00, "roi": 0.31, "brier": 0.08, "avg_edge": 0.178},
    "tok":  {"trades": 1,  "win_rate": 1.00, "roi": 0.18, "brier": 0.09, "avg_edge": 0.125}
  }
}
```

---

*End of Design Document*
