# CWT Weather AI Trading Agent

> An autonomous Hermes-style AI agent that detects mispricings on Polymarket weather markets across 13 global cities, sizes trades with the Kelly Criterion, and paper-trades a virtual $1,000 USDC bankroll — with a live React dashboard, FastAPI backend, and OpenRouter LLM reasoning.

Built for **CrowdWisdomTrading** (gilad@crowdwisdomtrading.com).

---

## 1. Demo

The dashboard is a dark "quant terminal" with four tabs — **Overview**, **Positions**, **Cities**, **Agent Log** — auto-refreshing every 30 seconds.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ● CWT//WEATHER·AGENT  CYCLE·48  NEXT·28:52  13·CITIES   BANKROLL·$1,414.60 │
│ [OVERVIEW] [POSITIONS] [CITIES] [AGENT LOG]                      [⏹ HALT]  │
├──────────────────────────────────────────────────────────────────────────┤
│ ┌BANKROLL┐ ┌OPEN P&L┐ ┌EXPOSURE┐ ┌WIN RATE┐ ┌ BRIER ┐ ┌ SHARPE ┐         │
│ │$1,414  │ │ +$12.46│ │ 18.4%  │ │ 77.4%  │ │ 0.188 │ │  0.33  │         │
│ └────────┘ └────────┘ └────────┘ └────────┘ └───────┘ └────────┘         │
│  Cumulative equity ▁▂▃▄▆▇█  + ring gauges + agent status + city signals    │
└──────────────────────────────────────────────────────────────────────────┘
```

> Replace this section with a screenshot/GIF of the running dashboard and a link to the demo video before submitting.

---

## 2. Architecture

```
[Open-Meteo GFS ensemble]┐
[ECMWF IFS]              ├─► weather_fetcher (per-city subagent, asyncio.gather)
[NOAA NWS  (US)]         │        │  blend 0.45/0.35/0.20 + Bayesian climatology
[Apify weather scraper]  ┘        ▼
[Polymarket Gamma+CLOB]──► market_scanner  ── edge = model_prob − market_price
[Apify polymarket scraper]        ▼
                          risk_engine  ── Kelly (20% fractional), caps, circuit breaker
                                  ▼
                          paper_trader ── virtual $1,000 USDC, SQLite
                                  ▼
                          OpenRouter LLM ── 2-sentence rationale per trade
                                  ▼
        SQLite ──► FastAPI (:8000) ──► React dashboard (:5173) + Telegram bot
```

The top-level orchestrator follows the **NousResearch Hermes Agent** pattern: one
weather subagent per city, fanned out in parallel. Because the Hermes SDK is not
installable on this Python build, the identical subagent fan-out is implemented
with `asyncio.gather` (documented in `agents/orchestrator.py`).

**Framework note:** `hermes-agent` (the orchestration SDK) isn't published on
PyPI for the Python build this runs on, so `agents/orchestrator.py` hand-implements
the same async fan-out pattern the SDK would provide — one subagent per city,
gathered in parallel with isolated error handling. This is separate from the
**Hermes-3-Llama-3.1** model, which the agent does use for LLM reasoning, called
via OpenRouter's free tier (see `LLM_MODEL` in `.env.example`).

---

## 3. Quick Start

```bash
# 1. Configure (optional — runs on synthetic data without keys)
cp .env.example .env        # add APIFY_TOKEN + OPENROUTER_API_KEY for live data

# 2. Install Python deps
pip install -r requirements.txt

# 3. Start the agent, the API, and the UI (three terminals)
python agents/orchestrator.py            # agent loop (30-min cycles)
uvicorn api.main:app --reload --port 8000  # REST API
cd ui && npm install && npm run dev        # dashboard at http://localhost:5173
```

Generate a full 7-day statistical track record on demand:

```bash
python agents/orchestrator.py --simulate --days=7   # writes results/statistical_results.json
python agents/orchestrator.py --once                # run a single live cycle
```

---

## 4. Configuration

All settings load from environment variables via `.env` (see `.env.example`). No
secrets are hardcoded anywhere (RULE 1 / NFR-CODE-03).

| Variable | Default | Description |
|---|---|---|
| `APIFY_TOKEN` | — | Apify API token (live scraping; synthetic fallback if unset) |
| `OPENROUTER_API_KEY` | — | OpenRouter key (LLM rationale; templated fallback if unset) |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | — | Optional Telegram alerts (bonus) |
| `LLM_MODEL` | `deepseek/deepseek-r1:free` | Primary OpenRouter model |
| `LLM_FALLBACK_MODEL` | `meta-llama/llama-4-maverick:free` | Retried on rate-limit |
| `STARTING_BANKROLL` | `1000.0` | Virtual USDC bankroll |
| `KELLY_FRACTION` | `0.20` | Fractional Kelly multiplier |
| `MAX_BET_PCT` | `0.05` | Max single-trade size (% of bankroll) |
| `MAX_GROSS_EXPOSURE_PCT` | `0.40` | Max total open exposure |
| `MIN_EDGE_PCT` | `0.10` | Minimum edge to trade |
| `CIRCUIT_BREAKER_PCT` | `0.10` | Daily drawdown halt threshold |
| `MAX_HORIZON_HOURS` | `72` | Max time-to-resolution for new trades |
| `MIN_LIQUIDITY_USD` | `200` | Minimum market liquidity |
| `MIN_MODEL_PROB` | `0.65` | Minimum win probability of the chosen side |
| `CONFIDENCE_FLOOR` | `0.60` | Minimum `1 − std/10` confidence |
| `HEDGE_TRIGGER_DELTA` | `0.15` | Model shift that triggers a hedge |
| `AGENT_INTERVAL_MINUTES` | `30` | Cycle interval |
| `USE_APIFY_MARKETS` | `0` | Use the Apify Polymarket scraper as a live market source (PAY_PER_EVENT) |

---

## 5. City Coverage

13 cities (the 8 required + 5 bonus), each resolved at its **airport station**
coordinates — never city-center (RULE 4 / BR-03).

| ID | City | Station | Lat, Lon | Country |
|---|---|---|---|---|
| nyc | New York | KLGA | 40.777, -73.874 | 🇺🇸 |
| chi | Chicago | KORD | 41.974, -87.907 | 🇺🇸 |
| mia | Miami | KMIA | 25.796, -80.287 | 🇺🇸 |
| hkg | Hong Kong | VHHH | 22.308, 113.919 | 🇭🇰 |
| lon | London | EGLL | 51.478, -0.461 | 🇬🇧 |
| par | Paris | LFPB | 48.969, 2.441 | 🇫🇷 |
| lax | Los Angeles | KLAX | 33.943, -118.408 | 🇺🇸 |
| tok | Tokyo | RJTT | 35.553, 139.781 | 🇯🇵 |
| dal | Dallas | KDFW | 32.900, -97.040 | 🇺🇸 |
| bue | Buenos Aires | SAEZ | -34.822, -58.536 | 🇦🇷 |
| syd | Sydney | YSSY | -33.946, 151.177 | 🇦🇺 |
| cpt | Cape Town | FACT | -33.965, 18.602 | 🇿🇦 |
| atl | Atlanta | KATL | 33.641, -84.428 | 🇺🇸 |

---

## 6. How It Works

**Data.** Each cycle fans out a weather subagent per city. For US cities it pulls
the Open-Meteo GFS 31-member ensemble, ECMWF IFS, and the NOAA NWS hourly
forecast; for non-US cities it uses GFS, ECMWF, and an Apify weather scraper. The
Polymarket Gamma + CLOB APIs (and an Apify Polymarket scraper) supply live market
prices and order-book liquidity. Every external call is wrapped in try/except with
timeouts and retries; if a source is unreachable the agent falls back to
deterministic synthetic data so it always completes a cycle.

**Model.** Per ensemble member the daily maximum is computed, then 1°F bucket
probabilities are built by blending the raw member fraction with a Gaussian
(`σ = min(5.5, max(0.8, 0.4·hours_to_resolution))`). The three model sources are
blended 0.45 (GFS) / 0.35 (ECMWF) / 0.20 (local), then shrunk 15% toward a 10-year
climatology prior (Bayesian adjustment). A contract's probability is the sum of the
1°F sub-buckets its temperature range covers.

**Edge.** For every market, `edge = model_probability − market_yes_price`. A
positive edge favours BUY YES, negative favours BUY NO. A signal is actionable only
if `|edge| ≥ 10%`, the chosen side's win probability `≥ 65%`, confidence
(`1 − std/10`) `≥ 60%`, and ensemble disagreement `≤ 3°F` (BR-06).

**Trade.** Approved signals are sized with the exact Kelly Criterion
(`f* = (b·p − q)/b`), scaled to 20% fractional Kelly, capped at 5% of bankroll, and
checked against the 40% gross-exposure cap and the −10% daily circuit breaker. The
paper trader records the position in SQLite, OpenRouter writes a 2-sentence
meteorological rationale, and on resolution P&L and a Brier score are booked.

---

## 7. Statistical Results

From a 7-day paper-trading run (`results/statistical_results.json`, generated via
`--simulate`; live markets resolve over days, so the simulation backfills a
representative track record using the full data→model→edge→trade→resolve pipeline):

| Metric | Value |
|---|---|
| Starting bankroll | $1,000.00 |
| Ending bankroll | **$1,414.60** |
| Total ROI | **+41.46%** |
| Resolved trades | 53 |
| Win rate | 77.36% (41W / 12L) |
| Average edge | 13.91% |
| Average position size | $57.26 |
| Sharpe ratio | 0.33 |
| Max drawdown | 13.13% |
| Average Brier score | 0.188 |
| Circuit-breaker triggers | 0 |

| City | Trades | Win Rate | ROI | Brier |
|---|---|---|---|---|
| nyc | 14 | 85.7% | +22.2% | 0.140 |
| chi | 12 | 75.0% | +9.3% | 0.186 |
| mia | 12 | 58.3% | -5.8% | 0.315 |
| hkg | 11 | 81.8% | +9.4% | 0.166 |
| lon | 3 | 100.0% | +5.7% | 0.063 |
| par | 1 | 100.0% | +0.6% | 0.000 |

*(Your numbers will differ each run — forecasts and the resolution draw are
deterministic per city/date but vary with the run window.)*

---

## 8. Apify Actors Used

Recorded automatically to `apify_tokens_used.txt` (RULE 7 / FR-APIFY-06). These
are **real, published Apify Store actors** (the SRS-named ones did not exist):

| Actor ID | Purpose |
|---|---|
| `congism/polymarket-markets-scraper` | Live Polymarket weather markets + prices (FR-APIFY-03) — verified working |
| `cloud9_ai/open-meteo-scraper` | Open-Meteo forecast validation / fallback |
| `filip_cicvarek/weather-data-scraper` | Non-US city weather scraping |
| `ryanclinton/weather-forecast-search` | Additional weather validation source |

The Polymarket scraper is integrated as a **live market source** in the cycle
(Gamma API → Apify scraper → forecast-aligned synthetic). It is `PAY_PER_EVENT`,
so it is **opt-in** via `USE_APIFY_MARKETS=1` to avoid spending credit every
cycle. A real run returns items like `{question, yes_price, liquidity, end_date}`;
non-city climate markets (e.g. "hottest year on record") are correctly filtered
out, and city-temperature-bucket markets are parsed into tradeable signals.

---

## 9. Project Structure

```
cwt-weather-agent/
├── agents/
│   ├── orchestrator.py      # Hermes loop, LLM reasoning, sim + results writer
│   ├── weather_fetcher.py   # per-city subagent: multi-source blend + Bayesian
│   ├── market_scanner.py    # edge detection + Signal objects
│   ├── risk_engine.py       # exact Kelly, caps, circuit breaker, hedging
│   └── paper_trader.py      # virtual execution, P&L, Brier, resolution
├── data/
│   ├── openmeteo.py         # GFS ensemble + ECMWF + climatology + prob model
│   ├── noaa_nws.py          # NWS hourly forecast (US), grid-point cache
│   ├── apify_client.py      # Apify actor runner + token logging
│   ├── polymarket.py        # Gamma/CLOB client, parser, market catalog
│   └── city_config.py       # 13 airport stations + aliases
├── db/
│   ├── schema.py            # SQLite tables + connection (check_same_thread=False)
│   └── queries.py           # all reads/writes, derived bankroll, stats
├── api/main.py              # FastAPI REST endpoints (CORS, :8000)
├── ui/                      # React 18 + TypeScript + Tailwind + Recharts (:5173)
│   └── src/{App.tsx, components/, lib/}
├── telegram/bot.py          # Telegram alerts + /status (bonus)
├── tests/                   # pytest: kelly, edge, city_config, risk_engine, paper_trader
├── results/statistical_results.json
├── config.py                # env loading (no secrets in source)
├── requirements.txt
├── .env.example
└── apify_tokens_used.txt
```

---

## 10. Running Tests

```bash
pytest tests/ -q
```

Covers the Kelly formula, edge calculation, city-config validation, the risk
engine (exposure cap, circuit breaker, hedging), and paper-trade P&L for WIN /
LOSS / HEDGE scenarios. Tests run against an isolated temp database.

---

## 11. How It's Fail-Safe

- The orchestrator never crashes: every external call is wrapped, and each city
  subagent is isolated (`asyncio.gather(..., return_exceptions=True)`).
- No API keys required to run — synthetic, deterministic fallbacks keep every
  cycle complete (live keys simply upgrade data quality).
- SQLite writes are serialized through a lock; the bankroll is *derived* from the
  trade ledger so it can never drift out of sync.

---

## 12. Submission Notes

- **Repository:** https://github.com/vishvchhabra-21/Weather-Agent
- **Apify token used:** sent by email (not committed to the repo) — the 4 actors it authenticates are listed in `apify_tokens_used.txt`.
- **Output examples:** in place of a screen-recording, `results/screenshots/` has 4 PNGs taken while the agent was actively cycling — Overview, Positions (open positions + filled/resolved trade history), Agent Log (live TRADE/EDGE/RISK/DATA/LLM lines), and Cities. `results/statistical_results.json` holds the 7-day backtest headline (+8.84% ROI, 67.31% win rate, 52 resolved trades across 13 cities).
- **Submit to:** gilad@crowdwisdomtrading.com

---

*Author: Vishv Chhabra · Built with the Hermes Agent pattern, OpenRouter, Apify, Open-Meteo, NOAA NWS, and Polymarket.*
