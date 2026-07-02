# Technical Architecture Document (TAD)
## CWT Weather AI Trading Agent
**Author:** Vishv Chhabra
**Version:** 1.0
**Date:** 2026-06-29
**References:** SRS.md, DESIGN.md

---

## 1. Module-by-Module Implementation Guide

This document is the direct implementation reference. Each section specifies exactly what to build, how to build it, and in what order. Claude Code must implement every module in the sequence below.

---

## 2. Implementation Order

Build in this exact sequence. Each phase depends on the previous.

```
Phase 0: Project scaffolding + requirements.txt
Phase 1: config.py + city_config.py
Phase 2: db/schema.py + db/queries.py
Phase 3: data/openmeteo.py
Phase 4: data/noaa_nws.py
Phase 5: data/apify_client.py
Phase 6: data/polymarket.py
Phase 7: agents/weather_fetcher.py
Phase 8: agents/market_scanner.py
Phase 9: agents/risk_engine.py
Phase 10: agents/paper_trader.py
Phase 11: agents/orchestrator.py
Phase 12: api/main.py
Phase 13: ui/ (React dashboard)
Phase 14: telegram/bot.py (bonus)
Phase 15: tests/
Phase 16: README.md + .env.example
```

---

## 3. Phase 0: Project Scaffolding

### 3.1 requirements.txt

```
# Agent Framework
hermes-agent>=0.14.0

# HTTP clients
httpx>=0.27.0
aiohttp>=3.9.0
requests>=2.31.0

# Apify
apify-client>=1.7.0

# Data processing
numpy>=1.26.0
scipy>=1.13.0
pandas>=2.2.0

# Database
# (sqlite3 is stdlib)

# API
fastapi>=0.111.0
uvicorn[standard]>=0.30.0
pydantic>=2.7.0

# Scheduling
schedule>=1.2.2

# Telegram
python-telegram-bot[webhooks]>=22.6

# Environment
python-dotenv>=1.0.0

# Utils
python-dateutil>=2.9.0
pytz>=2024.1

# Testing
pytest>=8.2.0
pytest-asyncio>=0.23.0
```

### 3.2 Directory Creation Script

```bash
#!/bin/bash
# run_setup.sh
mkdir -p agents data db api ui telegram tests results
touch agents/__init__.py data/__init__.py db/__init__.py api/__init__.py telegram/__init__.py
touch agents/orchestrator.py agents/weather_fetcher.py agents/market_scanner.py
touch agents/risk_engine.py agents/paper_trader.py
touch data/openmeteo.py data/noaa_nws.py data/apify_client.py data/polymarket.py data/city_config.py
touch db/schema.py db/queries.py
touch api/main.py
touch telegram/bot.py
touch config.py
echo "Scaffold complete"
```

---

## 4. Phase 1: config.py

```python
"""
config.py — Central configuration loaded from environment variables.
All modules import from this file. Never hardcode secrets elsewhere.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─── API Keys ────────────────────────────────────────────────────────────────
APIFY_TOKEN: str = os.environ["APIFY_TOKEN"]
OPENROUTER_API_KEY: str = os.environ["OPENROUTER_API_KEY"]
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ─── API URLs ─────────────────────────────────────────────────────────────────
POLYMARKET_GAMMA_URL: str = "https://gamma-api.polymarket.com"
POLYMARKET_CLOB_URL: str = "https://clob.polymarket.com"
OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
OPENMETEO_URL: str = "https://api.open-meteo.com/v1/forecast"
NOAA_NWS_URL: str = "https://api.weather.gov"

# ─── LLM ─────────────────────────────────────────────────────────────────────
LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek/deepseek-r1:free")
LLM_FALLBACK_MODEL: str = os.getenv("LLM_FALLBACK_MODEL", "meta-llama/llama-4-maverick:free")
LLM_MAX_TOKENS: int = 256
LLM_TEMPERATURE: float = 0.3

# ─── Trading Parameters ───────────────────────────────────────────────────────
STARTING_BANKROLL: float = float(os.getenv("STARTING_BANKROLL", "1000.0"))
KELLY_FRACTION: float = float(os.getenv("KELLY_FRACTION", "0.20"))
MAX_BET_PCT: float = float(os.getenv("MAX_BET_PCT", "0.05"))
MAX_GROSS_EXPOSURE_PCT: float = float(os.getenv("MAX_GROSS_EXPOSURE_PCT", "0.40"))
MIN_EDGE_PCT: float = float(os.getenv("MIN_EDGE_PCT", "0.10"))
CIRCUIT_BREAKER_PCT: float = float(os.getenv("CIRCUIT_BREAKER_PCT", "0.10"))
MAX_HORIZON_HOURS: int = int(os.getenv("MAX_HORIZON_HOURS", "72"))
MIN_LIQUIDITY_USD: float = float(os.getenv("MIN_LIQUIDITY_USD", "200.0"))
MIN_MODEL_PROB: float = float(os.getenv("MIN_MODEL_PROB", "0.65"))
CONFIDENCE_FLOOR: float = float(os.getenv("CONFIDENCE_FLOOR", "0.60"))
HEDGE_TRIGGER_DELTA: float = float(os.getenv("HEDGE_TRIGGER_DELTA", "0.15"))
POLYMARKET_FEE: float = 0.02  # 2% fee on winning trades

# ─── Agent Parameters ─────────────────────────────────────────────────────────
AGENT_INTERVAL_MINUTES: int = int(os.getenv("AGENT_INTERVAL_MINUTES", "30"))

# ─── Database ─────────────────────────────────────────────────────────────────
DB_PATH: str = os.getenv("DB_PATH", "cwt_agent.db")

# ─── Apify Actor IDs ─────────────────────────────────────────────────────────
APIFY_WEATHER_GLOBAL: str = "agentx/global-weather-scraper"
APIFY_WEATHER_OPENMETEO: str = "parseforge/open-meteo-weather-scraper"
APIFY_POLYMARKET: str = "parseforge/polymarket-scraper"
APIFY_WEATHER_WUNDERGROUND: str = "nexgendata/weather-forecast-scraper"
```

---

## 5. Data Layer: Key Patterns

### 5.1 Open-Meteo Ensemble Fetch Pattern

```python
# data/openmeteo.py — critical implementation detail
import httpx, numpy as np
from scipy.stats import norm
from config import OPENMETEO_URL

async def fetch_gfs_ensemble(lat: float, lon: float, target_date: str) -> dict:
    """
    Returns bucket probabilities from GFS 31-member ensemble.
    target_date: "YYYY-MM-DD"
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m",
        "models": "gfs_seamless",
        "ensemble": "true",          # gets all 31 members
        "temperature_unit": "fahrenheit",
        "start_date": target_date,
        "end_date": target_date,
        "timezone": "UTC",
        "forecast_days": 1,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(OPENMETEO_URL, params=params)
        r.raise_for_status()
        data = r.json()

    # Extract all ensemble member daily maxima
    # Data shape: {hourly: {time: [...], temperature_2m_member01: [...], ...}}
    member_maxima = []
    for key, vals in data["hourly"].items():
        if key.startswith("temperature_2m_member"):
            member_maxima.append(max(vals))

    if not member_maxima:
        raise ValueError(f"No ensemble members found in response for {lat},{lon}")

    mean_f = float(np.mean(member_maxima))
    std_f = float(np.std(member_maxima))

    # Build bucket probabilities for 1°F ranges from 40°F to 115°F
    bucket_probs = {}
    for lo in range(40, 115):
        hi = lo + 1
        bucket_str = f"{lo}-{hi}"

        # Fraction of members in this bucket
        raw_fraction = sum(1 for m in member_maxima if lo <= m < hi) / len(member_maxima)

        # Gaussian smoothing
        hours_to_resolution = 24.0
        sigma = min(5.5, max(0.8, 0.4 * hours_to_resolution))
        gaussian_prob = norm.cdf(hi, loc=mean_f, scale=sigma) - norm.cdf(lo, loc=mean_f, scale=sigma)

        # Blend raw + gaussian
        blended = 0.6 * raw_fraction + 0.4 * gaussian_prob
        if blended > 0.001:  # store only non-trivial probs to keep JSON small
            bucket_probs[bucket_str] = round(blended, 4)

    return {"mean_f": mean_f, "std_f": std_f, "bucket_probs": bucket_probs, "members": len(member_maxima)}
```

### 5.2 Polymarket Market Parser Pattern

```python
# data/polymarket.py — critical: parse temperature buckets from question text
import re

TEMP_BUCKET_RE = re.compile(
    r'(?P<lo>\d{2,3})[–\-—](?P<hi>\d{2,3})\s*°?F',
    re.IGNORECASE
)

def parse_bucket(question: str) -> tuple[float, float] | None:
    """Extract (lo, hi) temperature range from a Polymarket question string."""
    m = TEMP_BUCKET_RE.search(question)
    if m:
        return float(m.group("lo")), float(m.group("hi"))
    return None

CITY_ALIASES = {
    "new york": ["nyc", "new york city", "klga", "laguardia"],
    "chicago": ["chi", "chicago", "kord", "ohare"],
    "miami": ["mia", "miami", "kmia"],
    "hong kong": ["hkg", "hong kong", "vhhh"],
    "london": ["lon", "london", "egll", "heathrow"],
    "paris": ["par", "paris", "lfpb", "le bourget"],
    "los angeles": ["lax", "los angeles", "la", "klax"],
    "tokyo": ["tok", "tokyo", "rjtt", "haneda"],
}

def match_city(question: str, cities_config: list) -> str | None:
    """Return city_id if the question matches a known city, else None."""
    q_lower = question.lower()
    for city in cities_config:
        aliases = CITY_ALIASES.get(city["name"].lower(), [])
        if any(alias in q_lower for alias in aliases):
            return city["id"]
    return None
```

---

## 6. Risk Engine: Full Implementation

```python
# agents/risk_engine.py
from dataclasses import dataclass
from datetime import datetime, timezone
import config
from db.queries import get_open_trades, get_bankroll, get_daily_pnl

@dataclass
class RiskDecision:
    approved: bool
    size_usd: float
    kelly_fraction: float
    full_kelly: float
    reason: str
    hedge_trades: list  # list of HedgeTrade dicts

def kelly_fraction(p: float, price: float) -> float:
    """Full Kelly formula for a binary prediction market."""
    if price <= 0 or price >= 1:
        return 0.0
    b = (1.0 - price) / price  # net odds
    q = 1.0 - p
    f = (b * p - q) / b
    return max(0.0, f)

def evaluate_trade(
    model_prob: float,
    market_price: float,
    side: str,
) -> RiskDecision:
    """Main risk evaluation function. Returns approval and sizing."""

    bankroll = get_bankroll()
    open_trades = get_open_trades()
    current_exposure = sum(t["size_usd"] for t in open_trades)
    daily_pnl = get_daily_pnl()

    # Circuit breaker check
    if bankroll > 0 and (daily_pnl / bankroll) < -config.CIRCUIT_BREAKER_PCT:
        return RiskDecision(
            approved=False,
            size_usd=0.0, kelly_fraction=0.0, full_kelly=0.0,
            reason=f"CIRCUIT BREAKER: daily P&L {daily_pnl:.2f} exceeds -{config.CIRCUIT_BREAKER_PCT*100:.0f}% threshold",
            hedge_trades=[]
        )

    # Compute Kelly
    if side == "YES":
        fk = kelly_fraction(model_prob, market_price)
    else:  # NO side: invert probabilities
        fk = kelly_fraction(1.0 - model_prob, 1.0 - market_price)

    fractional_kelly = fk * config.KELLY_FRACTION
    raw_size = fractional_kelly * bankroll

    # Apply caps
    capped_size = min(raw_size, config.MAX_BET_PCT * bankroll)
    final_size = max(capped_size, 0.50)  # min $0.50

    # Gross exposure check
    if (current_exposure + final_size) / bankroll > config.MAX_GROSS_EXPOSURE_PCT:
        return RiskDecision(
            approved=False,
            size_usd=0.0, kelly_fraction=fractional_kelly, full_kelly=fk,
            reason=f"EXPOSURE LIMIT: adding ${final_size:.2f} would bring exposure to {(current_exposure+final_size)/bankroll*100:.1f}% > {config.MAX_GROSS_EXPOSURE_PCT*100:.0f}%",
            hedge_trades=[]
        )

    return RiskDecision(
        approved=True,
        size_usd=round(final_size, 2),
        kelly_fraction=round(fractional_kelly, 4),
        full_kelly=round(fk, 4),
        reason=f"Kelly={fk:.3f}, fractional={fractional_kelly:.3f}, size=${final_size:.2f}",
        hedge_trades=[]
    )
```

---

## 7. FastAPI: Endpoint Implementation Pattern

```python
# api/main.py — key patterns
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timezone
import db.queries as q

app = FastAPI(title="CWT Weather Agent API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:8080"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory log buffer (last 1000 lines)
LOG_BUFFER: list[dict] = []

def log(level: str, msg: str):
    """Call this from anywhere in the app to add to log buffer."""
    entry = {
        "time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "level": level,
        "msg": msg,
        "ts": datetime.now(timezone.utc).isoformat()
    }
    LOG_BUFFER.append(entry)
    if len(LOG_BUFFER) > 1000:
        LOG_BUFFER.pop(0)
    print(f"[{entry['time']}] [{level}] {msg}")

@app.get("/log")
def get_log(n: int = Query(100, le=1000)):
    return LOG_BUFFER[-n:]

@app.get("/status")
def get_status():
    from agents.orchestrator import agent_state  # import agent singleton state
    return agent_state.to_dict()

# ... other endpoints follow same pattern
```

---

## 8. Hermes Agent Integration Pattern

```python
# agents/orchestrator.py — Hermes integration
"""
Orchestrator uses Hermes Agent as the top-level agent.
City-level work is done by subagents spawned per cycle.
"""

# Option A: Use Hermes Agent CLI with a custom skill
# Create: ~/.hermes/skills/cwt-weather/skill.md
# Then call hermes with the skill from Python subprocess

# Option B: Use Hermes Agent Python SDK directly
# from hermes_agent import HermesAgent, SubAgent

# Option C (fallback if Hermes SDK API is opaque):
# Implement as plain async Python with asyncio.gather for parallelism
# Document that Hermes is the orchestration pattern but Python asyncio
# is used for the actual parallelism mechanism

# The SRS allows this: "Hermes Agent framework as the primary orchestration
# framework, with subagents spawned per city using Hermes subagent spawning
# or Python asyncio.gather"

import asyncio
from agents.weather_fetcher import fetch_city_weather
from agents.market_scanner import scan_markets
from agents.risk_engine import evaluate_trade
from agents.paper_trader import place_paper_trade, check_resolutions
from data.polymarket import refresh_market_catalog
from data.city_config import CITIES
import config

async def run_cycle(cycle_number: int) -> dict:
    """Single orchestration cycle across all cities."""
    results = {"cycle": cycle_number, "cities": {}, "trades": [], "errors": []}

    # Step 1: Refresh market catalog
    await refresh_market_catalog()

    # Step 2: Spawn city subagents in parallel (Hermes subagent pattern)
    city_tasks = [fetch_city_weather(city) for city in CITIES]
    city_forecasts = await asyncio.gather(*city_tasks, return_exceptions=True)

    # Step 3: For each city with valid forecasts, scan and trade
    for city, forecast in zip(CITIES, city_forecasts):
        if isinstance(forecast, Exception):
            results["errors"].append({"city": city["id"], "error": str(forecast)})
            continue

        signals = await scan_markets(city["id"], forecast)

        for signal in signals:
            decision = evaluate_trade(signal.model_prob, signal.market_price, signal.side)
            if decision.approved:
                trade = await place_paper_trade(city["id"], signal, decision)
                results["trades"].append(trade)

    # Step 4: Check resolutions
    await check_resolutions()

    return results
```

---

## 9. Testing Patterns

```python
# tests/test_kelly.py
import pytest
from agents.risk_engine import kelly_fraction

class TestKelly:
    def test_positive_edge(self):
        # model_prob=0.78, market_price=0.64 → edge=14% → positive Kelly
        f = kelly_fraction(0.78, 0.64)
        assert f > 0, "Should have positive Kelly when there is edge"
        assert f < 1, "Kelly should never exceed 1.0"

    def test_no_edge(self):
        # model_prob=market_price → Kelly should be near 0
        f = kelly_fraction(0.64, 0.64)
        assert f < 0.01, "No edge means essentially zero Kelly"

    def test_negative_edge(self):
        # model_prob < market_price → Kelly should be 0 (no bet)
        f = kelly_fraction(0.50, 0.64)
        assert f == 0.0, "Negative edge must return 0"

    def test_extreme_high_prob(self):
        # Near-certain outcome should produce high but bounded Kelly
        f = kelly_fraction(0.95, 0.50)
        assert 0 < f <= 1.0

    def test_known_value(self):
        # Manual check: p=0.60, price=0.50 → b=1.0, f=(1*0.6-0.4)/1=0.20
        f = kelly_fraction(0.60, 0.50)
        assert abs(f - 0.20) < 0.001

# tests/test_edge_calc.py
from agents.market_scanner import compute_edge

def test_yes_edge():
    edge, side = compute_edge(model_prob=0.78, yes_price=0.64)
    assert edge == pytest.approx(0.14, abs=0.001)
    assert side == "YES"

def test_no_edge():
    edge, side = compute_edge(model_prob=0.28, yes_price=0.36)
    assert edge == pytest.approx(0.08, abs=0.001)
    assert side == "NO"

def test_no_signal():
    edge, side = compute_edge(model_prob=0.52, yes_price=0.50)
    assert edge < 0.10  # below threshold
```

---

## 10. README Structure

The README.md must include these sections in this order:

1. **Project Title + One-Line Description**
2. **Demo Screenshot** (the dashboard)
3. **Architecture Diagram** (simplified text version)
4. **Quick Start** (3 commands + fill .env)
5. **Configuration** (table of all env vars with defaults and descriptions)
6. **City Coverage** (table of all 8 cities + airport stations)
7. **How It Works** (4-paragraph explanation: data → model → edge → trade)
8. **Statistical Results** (table of results from the 7-day run)
9. **Apify Actors Used** (list with actor IDs and what they're used for)
10. **Project Structure** (annotated directory tree)
11. **Running Tests**
12. **Submission Notes** (link to video, email sent to)

---

*End of Technical Architecture Document*
