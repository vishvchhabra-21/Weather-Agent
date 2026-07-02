"""
data/noaa_nws.py — NOAA National Weather Service fetcher (US cities only).

Implements FR-NWS-01..05:
  * resolve each US city to its NWS grid point via /points/{lat},{lon}
  * cache the resolved hourly-forecast URL per city in SQLite (FR-NWS-02)
  * fetch the gridpoint hourly forecast and extract temperatures
  * used only for ``country == "US"`` cities; returns None otherwise

NWS provides a single deterministic point forecast, so the daily high is wrapped
in a moderate Gaussian to produce a bucket distribution comparable to the GFS /
ECMWF inputs. The api.weather.gov service *requires* a descriptive User-Agent.
On any failure this returns ``None`` — the weather blend tolerates a missing
third source (FR-WF-05) and only a total failure of every source skips a city.
"""
from __future__ import annotations

import httpx
import numpy as np

import config
from data.openmeteo import build_distribution
from db.queries import get_nws_gridpoint, set_nws_gridpoint

_HEADERS = {
    "User-Agent": "CWT-Weather-Agent/1.0 (gilad@crowdwisdomtrading.com)",
    "Accept": "application/geo+json",
}


async def _get_json(url: str, params: dict | None = None) -> dict | None:
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=30, headers=_HEADERS) as client:
                r = await client.get(url, params=params or {})
                r.raise_for_status()
                return r.json()
        except Exception as exc:  # noqa: BLE001 - fail-safe (RULE 3)
            if attempt == 1:
                print(f"[WARN] NWS request failed ({url}): {exc}")
                return None
    return None


async def _resolve_gridpoint(city: dict) -> str | None:
    """Return the hourly-forecast URL for a city, using the SQLite cache."""
    cached = get_nws_gridpoint(city["id"])
    if cached:
        return cached["forecast_hourly_url"]

    url = f"{config.NOAA_NWS_URL}/points/{city['lat']},{city['lon']}"
    data = await _get_json(url)
    if not data:
        return None
    props = data.get("properties", {})
    forecast_url = props.get("forecast")
    hourly_url = props.get("forecastHourly")
    if not hourly_url:
        return None
    set_nws_gridpoint(city["id"], forecast_url or hourly_url, hourly_url)
    return hourly_url


async def fetch_nws_forecast(
    lat: float, lon: float, target_date: str, city: dict, hours_to_resolution: float = 24.0
) -> dict | None:
    """NWS hourly forecast → bucket distribution for the daily high (US only)."""
    if city.get("country") != "US":
        return None  # FR-NWS-04

    hourly_url = await _resolve_gridpoint(city)
    if not hourly_url:
        return None

    data = await _get_json(hourly_url)
    if not data:
        return None

    periods = data.get("properties", {}).get("periods", [])
    temps_f: list[float] = []
    for p in periods:
        start = p.get("startTime", "")
        if not start.startswith(target_date):
            continue
        temp = p.get("temperature")
        unit = p.get("temperatureUnit", "F")
        if temp is None:
            continue
        temps_f.append(float(temp) if unit == "F" else float(temp) * 9 / 5 + 32)

    if not temps_f:
        return None

    point_max = max(temps_f)
    # Wrap the deterministic high in a Gaussian sample cloud for blending.
    sigma = 1.8
    samples = [point_max + d for d in np.linspace(-2 * sigma, 2 * sigma, 21)]
    dist = build_distribution(samples, hours_to_resolution, source="nws")
    dist["mean_f"] = round(point_max, 2)
    return dist
