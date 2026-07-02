"""
agents/weather_fetcher.py — per-city weather subagent.

This is a Hermes-style subagent (FR-WF-01): it takes one city config dict and
returns blended forecast probabilities. The orchestrator fans these out across
all cities in parallel (asyncio.gather — the documented Hermes subagent pattern,
PROMPT_CYCLE Detail 5).

Pipeline per target date:
  1. Fetch ≥2 independent sources (FR-WF-02)
       US     : GFS ensemble + ECMWF + NOAA NWS + Apify weather scraper
       non-US : GFS ensemble + ECMWF + Apify global-weather-scraper
  2. Weighted blend (FR-WF-03): GFS 0.45 / ECMWF 0.35 / local 0.20, with weights
     renormalised over whichever sources actually returned.
  3. Bayesian shrinkage (FR-WF-04): posterior = 0.85*model + 0.15*climatology.
  4. Persist a weather_snapshots row per source/date (FR-WF-06).

Returns ``None`` only if *every* source fails for the city (FR-WF-05); a single
source failing never stops the others, and never crashes the orchestrator.
"""
from __future__ import annotations

import asyncio
import traceback
from datetime import datetime, timedelta, timezone

import config
from data import apify_client, noaa_nws, openmeteo
from db.queries import get_markets_for_city, insert_weather_snapshot

_BAYES_MODEL_WEIGHT = 0.85
_BAYES_PRIOR_WEIGHT = 0.15


def _hours_to(date_str: str) -> float:
    """Hours from now until 23:00 UTC on date_str (clamped to ≥ 1)."""
    try:
        d = datetime.fromisoformat(date_str)
    except ValueError:
        d = datetime.strptime(date_str, "%Y-%m-%d")
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    resolution = d.replace(hour=23, minute=0, second=0, microsecond=0)
    delta = (resolution - datetime.now(timezone.utc)).total_seconds() / 3600.0
    return max(1.0, delta)


def _target_dates(city_id: str) -> list[str]:
    """Distinct *future* market resolution dates within horizon (default tomorrow).

    Past-dated markets (e.g. left over from a history simulation, or from earlier
    cycles) are excluded so the agent never forecasts or trades stale markets.
    """
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    horizon = (now + timedelta(hours=config.MAX_HORIZON_HOURS)).strftime("%Y-%m-%d")
    dates: set[str] = set()
    for m in get_markets_for_city(city_id):
        d = m["resolution_date"][:10]
        if today <= d <= horizon:
            dates.add(d)
    if not dates:
        dates.add((now + timedelta(days=1)).strftime("%Y-%m-%d"))
    return sorted(dates)


def _apify_distribution(items: list[dict], hours: float) -> dict | None:
    """Best-effort temperature distribution from arbitrary Apify scraper output."""
    if not items:
        return None
    for item in items:
        for key in ("high", "temp_high", "temperatureHigh", "maxTemp", "temp_max", "temperature"):
            val = item.get(key) if isinstance(item, dict) else None
            if val is None:
                continue
            try:
                high_f = float(val)
            except (TypeError, ValueError):
                continue
            probs = openmeteo.gaussian_bucket_probs(high_f, sigma=2.5)
            return {"mean_f": high_f, "std_f": 2.5, "bucket_probs": probs, "source": "apify_weather"}
    return None


def _blend(sources: list[tuple[dict, float]]) -> dict[str, float]:
    """Weighted average of bucket distributions, weights renormalised."""
    total_w = sum(w for _, w in sources)
    if total_w <= 0:
        return {}
    blended: dict[str, float] = {}
    for dist, w in sources:
        for bucket, p in dist["bucket_probs"].items():
            blended[bucket] = blended.get(bucket, 0.0) + (w / total_w) * p
    return blended


def _bayesian(blended: dict[str, float], prior: dict[str, float]) -> dict[str, float]:
    keys = set(blended) | set(prior)
    post = {
        b: _BAYES_MODEL_WEIGHT * blended.get(b, 0.0) + _BAYES_PRIOR_WEIGHT * prior.get(b, 0.0)
        for b in keys
    }
    s = sum(post.values())
    if s > 0:  # renormalise to a clean probability distribution
        post = {b: round(p / s, 4) for b, p in post.items() if p / s > 0.001}
    return post


async def _forecast_for_date(city: dict, date_str: str) -> dict | None:
    """Blend all available sources into one posterior distribution for a date."""
    lat, lon = city["lat"], city["lon"]
    hours = _hours_to(date_str)

    gfs = await openmeteo.fetch_gfs_ensemble(lat, lon, date_str, hours)
    ecmwf = await openmeteo.fetch_ecmwf(lat, lon, date_str, hours)

    local: dict | None = None
    if city["country"] == "US":
        local = await noaa_nws.fetch_nws_forecast(lat, lon, date_str, city, hours)
    else:
        items = await apify_client.fetch_global_weather(city["name"])
        local = _apify_distribution(items, hours)

    sources: list[tuple[dict, float]] = []
    if gfs:
        sources.append((gfs, config.WEIGHT_GFS))
    if ecmwf:
        sources.append((ecmwf, config.WEIGHT_ECMWF))
    if local:
        sources.append((local, config.WEIGHT_LOCAL))

    if not sources:
        return None  # FR-WF-05: every source failed for this date

    blended = _blend(sources)
    prior = openmeteo.climatology_prior(lat, lon, date_str)
    posterior = _bayesian(blended, prior)

    # Carry the genuine GFS ensemble spread as the headline std (drives the
    # confidence score and the BR-06 std confidence floor).
    std_f = gfs["std_f"] if gfs else 2.5
    weighted_mean = sum(d["mean_f"] * w for d, w in sources) / sum(w for _, w in sources)

    # Persist a snapshot per contributing source (FR-WF-06).
    for dist, _w in sources:
        insert_weather_snapshot(
            city["id"], date_str, dist["source"], dist["mean_f"], dist["std_f"],
            dist["bucket_probs"],
        )
    insert_weather_snapshot(
        city["id"], date_str, "blended_posterior", round(weighted_mean, 2), std_f, posterior
    )

    return {
        "mean_f": round(weighted_mean, 2),
        "std_f": round(std_f, 2),
        "bucket_probs": posterior,
        "sources": [d["source"] for d, _ in sources],
        "hours_to_resolution": round(hours, 2),
    }


async def fetch_city_weather(city: dict) -> dict | None:
    """Return blended forecasts for every upcoming market date of a city."""
    try:
        by_date: dict[str, dict] = {}
        for date_str in _target_dates(city["id"]):
            dist = await _forecast_for_date(city, date_str)
            if dist:
                by_date[date_str] = dist

        if not by_date:
            print(f"[WARN] {city['id']}: all weather sources failed — skipping city")
            return None

        primary = min(by_date.keys())
        return {
            "city_id": city["id"],
            "city": city,
            "by_date": by_date,
            "primary_date": primary,
            "mean_f": by_date[primary]["mean_f"],
            "std_f": by_date[primary]["std_f"],
            "sources": by_date[primary]["sources"],
        }
    except Exception as exc:  # noqa: BLE001 - isolate city failures (RULE 3 / NFR-REL-01)
        print(f"[ERROR] weather fetch crashed for {city.get('id')}: {exc}")
        traceback.print_exc()
        return None
