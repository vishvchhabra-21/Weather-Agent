"""
config.py — Central configuration loaded from environment variables.

Every module in the system imports its settings from this file. Secrets are
*never* hardcoded anywhere else (RULE 1 / FR-CONFIG-01 / NFR-CODE-03). The
``.env`` file is loaded exactly once, here, at import time (PROMPT_CYCLE Detail
8); no other module calls ``load_dotenv()``.

Secrets are read with ``os.getenv`` and default to empty strings so the whole
system remains *importable and testable without credentials*. Live API calls
that genuinely require a key fail safely (RULE 3 — every external call is
wrapped in try/except) rather than crashing the process at import time.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name, "")
    try:
        return float(raw) if raw != "" else default
    except ValueError:
        return default


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name, "")
    try:
        return int(raw) if raw != "" else default
    except ValueError:
        return default


# ─── API Keys ────────────────────────────────────────────────────────────────
APIFY_TOKEN: str = os.getenv("APIFY_TOKEN", "")
OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "")
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ─── API URLs ─────────────────────────────────────────────────────────────────
POLYMARKET_GAMMA_URL: str = os.getenv("POLYMARKET_GAMMA_URL", "https://gamma-api.polymarket.com")
POLYMARKET_CLOB_URL: str = os.getenv("POLYMARKET_CLOB_URL", "https://clob.polymarket.com")
OPENROUTER_BASE_URL: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENMETEO_URL: str = os.getenv("OPENMETEO_URL", "https://api.open-meteo.com/v1/forecast")
OPENMETEO_ENSEMBLE_URL: str = os.getenv(
    "OPENMETEO_ENSEMBLE_URL", "https://ensemble-api.open-meteo.com/v1/ensemble"
)
OPENMETEO_ARCHIVE_URL: str = os.getenv(
    "OPENMETEO_ARCHIVE_URL", "https://archive-api.open-meteo.com/v1/archive"
)
NOAA_NWS_URL: str = os.getenv("NOAA_NWS_URL", "https://api.weather.gov")

# ─── LLM ─────────────────────────────────────────────────────────────────────
# OpenRouter's free model lineup changes frequently; the SRS-named
# deepseek-r1:free / llama-4-maverick:free slugs have since been retired (404).
# These are currently-valid free models — Nous Hermes is on-theme for this
# Hermes-pattern agent. The free pool is heavily rate-limited (429); the agent
# falls back to a templated rationale when the LLM is unavailable (NFR-REL-03).
LLM_MODEL: str = os.getenv("LLM_MODEL", "nousresearch/hermes-3-llama-3.1-405b:free")
LLM_FALLBACK_MODEL: str = os.getenv("LLM_FALLBACK_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
LLM_MAX_TOKENS: int = _get_int("LLM_MAX_TOKENS", 256)
LLM_TEMPERATURE: float = _get_float("LLM_TEMPERATURE", 0.3)

# ─── Trading Parameters ───────────────────────────────────────────────────────
STARTING_BANKROLL: float = _get_float("STARTING_BANKROLL", 1000.0)
KELLY_FRACTION: float = _get_float("KELLY_FRACTION", 0.20)
MAX_BET_PCT: float = _get_float("MAX_BET_PCT", 0.05)
MAX_GROSS_EXPOSURE_PCT: float = _get_float("MAX_GROSS_EXPOSURE_PCT", 0.40)
MIN_EDGE_PCT: float = _get_float("MIN_EDGE_PCT", 0.10)
CIRCUIT_BREAKER_PCT: float = _get_float("CIRCUIT_BREAKER_PCT", 0.10)
MAX_HORIZON_HOURS: int = _get_int("MAX_HORIZON_HOURS", 72)
MIN_LIQUIDITY_USD: float = _get_float("MIN_LIQUIDITY_USD", 200.0)
MIN_MODEL_PROB: float = _get_float("MIN_MODEL_PROB", 0.65)
CONFIDENCE_FLOOR: float = _get_float("CONFIDENCE_FLOOR", 0.60)
HEDGE_TRIGGER_DELTA: float = _get_float("HEDGE_TRIGGER_DELTA", 0.15)
POLYMARKET_FEE: float = _get_float("POLYMARKET_FEE", 0.02)  # 2% fee on winning trades

# ─── Agent Parameters ─────────────────────────────────────────────────────────
AGENT_INTERVAL_MINUTES: int = _get_int("AGENT_INTERVAL_MINUTES", 30)

# Use the Apify Polymarket scraper as a live market source (in addition to the
# Gamma API). Opt-in because the actor is PAY_PER_EVENT — leaving it on would
# spend Apify credit every cycle. Set USE_APIFY_MARKETS=1 to enable.
USE_APIFY_MARKETS: bool = os.getenv("USE_APIFY_MARKETS", "").strip().lower() in {"1", "true", "yes", "on"}

# ─── Model Blend Weights (FR-WF-03) ──────────────────────────────────────────
WEIGHT_GFS: float = _get_float("WEIGHT_GFS", 0.45)
WEIGHT_ECMWF: float = _get_float("WEIGHT_ECMWF", 0.35)
WEIGHT_LOCAL: float = _get_float("WEIGHT_LOCAL", 0.20)

# ─── Database ─────────────────────────────────────────────────────────────────
DB_PATH: str = os.getenv("DB_PATH", "cwt_agent.db")

# ─── Apify Actor IDs ─────────────────────────────────────────────────────────
# The SRS-named actors (agentx/global-weather-scraper, parseforge/*) do not
# exist on the Apify store ("Actor not found"). These are real, published actors
# resolved from the live store; calls still fall back to direct APIs if an actor
# run fails (FR-APIFY-05). Override via env if you prefer different actors.
APIFY_WEATHER_GLOBAL: str = os.getenv("APIFY_WEATHER_GLOBAL", "filip_cicvarek/weather-data-scraper")
APIFY_WEATHER_OPENMETEO: str = os.getenv("APIFY_WEATHER_OPENMETEO", "cloud9_ai/open-meteo-scraper")
APIFY_POLYMARKET: str = os.getenv("APIFY_POLYMARKET", "congism/polymarket-markets-scraper")
APIFY_WEATHER_WUNDERGROUND: str = os.getenv("APIFY_WEATHER_WUNDERGROUND", "ryanclinton/weather-forecast-search")

# Convenience list of every actor the system may call — logged to
# apify_tokens_used.txt (RULE 7 / FR-APIFY-06).
APIFY_ACTORS: list[str] = [
    APIFY_WEATHER_GLOBAL,
    APIFY_WEATHER_OPENMETEO,
    APIFY_POLYMARKET,
    APIFY_WEATHER_WUNDERGROUND,
]


def missing_keys() -> list[str]:
    """Return the names of required secrets that are not configured."""
    missing = []
    if not APIFY_TOKEN:
        missing.append("APIFY_TOKEN")
    if not OPENROUTER_API_KEY:
        missing.append("OPENROUTER_API_KEY")
    return missing


def telegram_enabled() -> bool:
    """True only when both the bot token and chat id are configured."""
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)
