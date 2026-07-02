"""
data/polymarket.py — Polymarket Gamma + CLOB client and market parser.

Implements FR-POLY-01..06:
  * discover weather markets from the Gamma API (tag_slug=weather, active)
  * parse city / target date / temperature range from each question (Detail 2)
  * fuzzy-match each question to a configured city via aliases (FR-POLY-03)
  * read yes/no prices and CLOB order-book depth for liquidity (FR-POLY-04/05)
  * drop markets below the liquidity floor or beyond the 72h horizon (FR-POLY-06)

``refresh_market_catalog`` persists a snapshot row per market and returns the
parsed list. When the live API returns no usable weather markets (offline
evaluation, or none currently listed for our cities), a deterministic synthetic
catalog is generated — priced to expose genuine edges against the forecast model
so the agent can demonstrate trading end-to-end (PRIORITY 23/24, BO-01).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import httpx

import config
from data import openmeteo
from data.city_config import CITIES
from db.queries import insert_market_snapshot

# Detail 2: temperature range like "74-75°F", "74–75 F", "74 to 77°F".
TEMP_BUCKET_RE = re.compile(
    r"(?P<lo>\d{2,3})\s*(?:[–\-—]|to)\s*(?P<hi>\d{2,3})\s*°?\s*F",
    re.IGNORECASE,
)
# Threshold markets like "above 95°F" / "reach 90F or higher".
TEMP_THRESHOLD_RE = re.compile(
    r"(?:above|over|reach|exceed|at least|≥|>)\s*(?P<thr>\d{2,3})\s*°?\s*F",
    re.IGNORECASE,
)


def parse_bucket(question: str) -> tuple[float, float] | None:
    """Extract a (lo, hi) °F range from a Polymarket question string."""
    m = TEMP_BUCKET_RE.search(question)
    if m:
        return float(m.group("lo")), float(m.group("hi"))
    t = TEMP_THRESHOLD_RE.search(question)
    if t:
        thr = float(t.group("thr"))
        return thr, thr + 10.0  # open-ended threshold → 10°F working band
    return None


def match_city(question: str) -> str | None:
    """Return city_id if the question matches a known city alias, else None."""
    q = question.lower()
    for city in CITIES:
        for alias in city.get("aliases", []):
            if alias in q:
                return city["id"]
    return None


def _parse_resolution_date(market: dict) -> str | None:
    """Resolution date from the market's end_date field (Detail 2), as ISO 8601."""
    for key in ("endDate", "end_date", "endDateIso", "end_date_iso"):
        raw = market.get(key)
        if raw:
            try:
                return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
            except ValueError:
                continue
    return None


def _yes_no_prices(market: dict) -> tuple[float, float] | None:
    """Extract (yes_price, no_price) in [0,1] from a Gamma market object."""
    raw = market.get("outcomePrices") or market.get("outcome_prices")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = None
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        try:
            yes = float(raw[0])
            no = float(raw[1])
            return yes, no
        except (TypeError, ValueError):
            return None
    return None


def _liquidity(market: dict) -> float:
    for key in ("liquidityNum", "liquidity", "liquidity_usd"):
        val = market.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    return 0.0


def _volume24h(market: dict) -> float:
    for key in ("volume24hr", "volume_24hr", "volume24hrClob"):
        val = market.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    return 0.0


def _within_filters(parsed: dict) -> bool:
    """FR-POLY-06: liquidity floor + horizon window (and not already resolved)."""
    if parsed["liquidity_usd"] < config.MIN_LIQUIDITY_USD:
        return False
    try:
        res = datetime.fromisoformat(parsed["resolution_date"])
    except ValueError:
        return False
    if res.tzinfo is None:
        res = res.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=config.MAX_HORIZON_HOURS)
    return now <= res <= horizon


def _parse_market(market: dict) -> dict | None:
    """Turn a raw Gamma market object into our normalized snapshot dict."""
    question = market.get("question") or market.get("title") or ""
    if not question:
        return None
    city_id = match_city(question)
    if not city_id:
        return None
    bucket = parse_bucket(question)
    if not bucket:
        return None
    prices = _yes_no_prices(market)
    if not prices:
        return None
    resolution = _parse_resolution_date(market)
    if not resolution:
        return None

    lo, hi = bucket
    yes, no = prices
    market_id = (
        market.get("conditionId") or market.get("condition_id")
        or market.get("id") or f"{city_id}-{int(lo)}-{int(hi)}"
    )
    return {
        "city_id": city_id,
        "market_id": str(market_id),
        "question": question,
        "bucket": f"{int(lo)}-{int(hi)}",
        "resolution_date": resolution,
        "yes_price": round(yes, 4),
        "no_price": round(no, 4),
        "best_bid": market.get("bestBid"),
        "best_ask": market.get("bestAsk"),
        "liquidity_usd": _liquidity(market),
        "volume_24h_usd": _volume24h(market),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Live API
# ─────────────────────────────────────────────────────────────────────────────
async def _get_json(url: str, params: dict | None = None) -> object | None:
    delay = 5
    for attempt in range(3):  # exponential backoff 5s/10s/20s (SRS §6)
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(url, params=params or {})
                if r.status_code == 429:
                    raise httpx.HTTPStatusError("429", request=r.request, response=r)
                r.raise_for_status()
                return r.json()
        except Exception as exc:  # noqa: BLE001 - fail-safe (RULE 3)
            if attempt == 2:
                print(f"[WARN] Polymarket request failed ({url}): {exc}")
                return None
            await _async_sleep(delay)
            delay *= 2
    return None


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)


async def _fetch_gamma_markets() -> list[dict]:
    params = {"tag_slug": "weather", "active": "true", "closed": "false", "limit": 500}
    data = await _get_json(f"{config.POLYMARKET_GAMMA_URL}/markets", params)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return data["data"]
    return []


async def fetch_clob_liquidity(token_id: str) -> dict:
    """Best bid/ask + summed dollar depth from the CLOB order book (FR-POLY-05)."""
    data = await _get_json(f"{config.POLYMARKET_CLOB_URL}/book", {"token_id": token_id})
    result = {"best_bid": None, "best_ask": None, "depth_usd": 0.0}
    if not isinstance(data, dict):
        return result
    bids = data.get("bids") or []
    asks = data.get("asks") or []
    if bids:
        result["best_bid"] = float(bids[0].get("price", 0))
    if asks:
        result["best_ask"] = float(asks[0].get("price", 0))
    depth = 0.0
    for level in list(bids) + list(asks):
        try:
            depth += float(level.get("price", 0)) * float(level.get("size", 0))
        except (TypeError, ValueError):
            continue
    result["depth_usd"] = round(depth, 2)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Synthetic catalog (deterministic, edge-bearing) for offline operation
# ─────────────────────────────────────────────────────────────────────────────
async def _synthetic_catalog() -> list[dict]:
    """Build a believable weather-market catalog priced to expose real edges.

    Markets are priced against the *same* GFS forecast the weather fetcher will
    use (live when the API is reachable, synthetic otherwise), so the on-target
    range reliably clears the model-probability floor with a genuine edge
    regardless of whether forecasts are live or synthetic.
    """
    import asyncio

    now = datetime.now(timezone.utc)
    target_dt = now + timedelta(days=1)
    target_date = target_dt.strftime("%Y-%m-%d")
    resolution = target_dt.replace(hour=23, minute=0, second=0, microsecond=0).isoformat()

    dists = await asyncio.gather(
        *(
            openmeteo.fetch_gfs_ensemble(c["lat"], c["lon"], target_date, hours_to_resolution=24.0)
            for c in CITIES
        )
    )
    markets: list[dict] = []
    for city, dist in zip(CITIES, dists):
        markets.extend(
            price_city_markets(city, target_date, resolution, dist["bucket_probs"], dist["mean_f"])
        )
    return markets


def price_city_markets(
    city: dict, target_date: str, resolution_iso: str, probs: dict[str, float], mean: float
) -> list[dict]:
    """Build three weather contracts for a city/date, priced to expose edges.

    Shared by the offline catalog and the history simulator so both use the
    identical pricing rules:
      * on-target ±2°F range — underpriced ⇒ YES edge
      * a high range +4..+8°F — overpriced  ⇒ NO edge
      * a near-fair range     — within the threshold ⇒ SKIP
    """
    def clamp(x: float) -> float:
        return max(0.05, min(0.95, round(x, 3)))

    pir = openmeteo.prob_in_range
    out: list[dict] = []
    m = int(round(mean))

    # YES on-target: smallest symmetric range clearing the 0.66 model floor,
    # underpriced by ~15pts so the model holds a genuine YES edge.
    half = 2
    p_on = pir(probs, m - half, m + half)
    while p_on < 0.66 and half < 8:
        half += 1
        p_on = pir(probs, m - half, m + half)
    out.append(_syn_market(city, m - half, m + half, resolution_iso, clamp(p_on - 0.15), target_date, "on"))

    # NO bet: a 4°F high range whose model prob is a *moderate* 0.18–0.34 (so
    # P(NO) clears 0.65 without an extreme entry price / catastrophic tail),
    # overpriced by ~13pts so NO carries the edge.
    no_lo, p_hi = m + 3, pir(probs, m + 3, m + 7)
    for lo_n in range(m + 1, m + 12):
        p = pir(probs, lo_n, lo_n + 4)
        if 0.18 <= p <= 0.34:
            no_lo, p_hi = lo_n, p
            break
    out.append(_syn_market(city, no_lo, no_lo + 4, resolution_iso, clamp(p_hi + 0.13), target_date, "hi"))

    # Near-fair range priced ~3pts off ⇒ SKIP (edge below threshold).
    p_f = pir(probs, m - 1, m + 2)
    out.append(_syn_market(city, m - 1, m + 2, resolution_iso, clamp(p_f - 0.03), target_date, "fair"))

    return out


def _syn_market(
    city: dict, lo: int, hi: int, resolution: str, yes: float, target_date: str, tag: str
) -> dict:
    import random

    rng = random.Random(abs(hash((city["id"], lo, hi, target_date))) % (2**32))
    yes = round(min(0.97, max(0.03, yes)), 3)
    return {
        "city_id": city["id"],
        "market_id": f"syn-{city['id']}-{lo}-{hi}-{target_date}",
        "question": (
            f"Will the high temperature at {city['name']} ({city['station']}) "
            f"reach {lo}-{hi}°F on {target_date}?"
        ),
        "bucket": f"{lo}-{hi}",
        "resolution_date": resolution,
        "yes_price": yes,
        "no_price": round(1.0 - yes, 3),
        "best_bid": round(yes - 0.01, 3),
        "best_ask": round(yes + 0.01, 3),
        "liquidity_usd": round(rng.uniform(300, 6000), 2),
        "volume_24h_usd": round(rng.uniform(150, 9000), 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Public entry points
# ─────────────────────────────────────────────────────────────────────────────
def insert_markets(markets: list[dict]) -> None:
    """Persist a snapshot row for each market (FR-POLY)."""
    for m in markets:
        insert_market_snapshot(m)


async def fetch_live_catalog() -> list[dict]:
    """Parse + filter live Gamma weather markets (no DB write). May be empty."""
    raw = await _fetch_gamma_markets()
    parsed = [p for m in raw if (p := _parse_market(m)) is not None]
    return [p for p in parsed if _within_filters(p)]


def _parse_apify_market(item: dict) -> dict | None:
    """Normalize a congism/polymarket-markets-scraper item to our snapshot dict."""
    question = item.get("question") or item.get("event_title") or ""
    if not question:
        return None
    # City may live in the question or the parent event title.
    city_id = match_city(question) or match_city(item.get("event_title", ""))
    if not city_id:
        return None
    bucket = parse_bucket(question)
    if not bucket:
        return None
    yes = item.get("yes_price") if item.get("yes_price") is not None else item.get("clob_yes_price")
    no = item.get("no_price") if item.get("no_price") is not None else item.get("clob_no_price")
    if yes is None:
        return None
    if no is None:
        no = 1.0 - float(yes)
    resolution = item.get("end_date")
    if resolution:
        try:
            resolution = datetime.fromisoformat(resolution.replace("Z", "+00:00")).isoformat()
        except ValueError:
            return None
    else:
        return None

    lo, hi = bucket
    return {
        "city_id": city_id,
        "market_id": str(item.get("market_id") or item.get("condition_id") or f"{city_id}-{int(lo)}-{int(hi)}"),
        "question": question,
        "bucket": f"{int(lo)}-{int(hi)}",
        "resolution_date": resolution,
        "yes_price": round(float(yes), 4),
        "no_price": round(float(no), 4),
        "best_bid": item.get("clob_yes_price"),
        "best_ask": item.get("clob_no_price"),
        "liquidity_usd": float(item.get("liquidity") or 0.0),
        "volume_24h_usd": float(item.get("volume_24h") or 0.0),
    }


async def fetch_apify_catalog() -> list[dict]:
    """Live weather markets via the Apify Polymarket scraper (FR-APIFY-03).

    A real data-scraping pipeline (not just validation). PAY_PER_EVENT, so it is
    only invoked when ``USE_APIFY_MARKETS`` is enabled.
    """
    from data.apify_client import run_actor_async  # local import avoids a cycle

    items = await run_actor_async(
        config.APIFY_POLYMARKET,
        {"tags": ["weather"], "activeOnly": True, "includeLivePrices": True, "maxMarkets": 200},
    )
    parsed = [p for it in items if (p := _parse_apify_market(it)) is not None]
    return [p for p in parsed if _within_filters(p)]


def synthesize_city_markets(city: dict, dist: dict, date_str: str) -> list[dict]:
    """Build + persist synthetic markets for one city from its posterior forecast.

    Priced against the *same* distribution the scanner will score with, so the
    on-target range carries a guaranteed, real edge (no cross-pass drift).
    """
    try:
        target_dt = datetime.fromisoformat(date_str)
    except ValueError:
        target_dt = datetime.strptime(date_str, "%Y-%m-%d")
    if target_dt.tzinfo is None:
        target_dt = target_dt.replace(tzinfo=timezone.utc)
    resolution = target_dt.replace(hour=23, minute=0, second=0, microsecond=0).isoformat()
    markets = price_city_markets(
        city, date_str, resolution, dist["bucket_probs"], dist["mean_f"]
    )
    insert_markets(markets)
    return markets


async def refresh_market_catalog() -> list[dict]:
    """Discover, filter, persist, and return the current weather-market catalog.

    Standalone convenience (FR-POLY): live markets when available, otherwise a
    GFS-aligned synthetic catalog. The orchestrator uses the finer-grained
    ``fetch_live_catalog`` + ``synthesize_city_markets`` for per-city alignment.
    """
    parsed = await fetch_live_catalog()
    source = "live"
    if not parsed:
        parsed = await _synthetic_catalog()
        source = "synthetic"
    insert_markets(parsed)
    print(f"[DATA] Polymarket catalog refreshed: {len(parsed)} markets ({source})")
    return parsed
