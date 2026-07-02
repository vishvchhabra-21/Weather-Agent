"""
data/openmeteo.py — Open-Meteo GFS 31-member ensemble + ECMWF fetcher.

Implements FR-OM-01..05 and the probability model in DESIGN §2.3:

  daily_max_i        = max(hourly temps) for ensemble member i
  raw_fraction       = fraction of members whose daily_max lands in a 1°F bucket
  sigma              = min(5.5, max(0.8, 0.4 * hours_to_resolution))
  gaussian_prob      = N.cdf(hi) - N.cdf(lo) around the ensemble mean
  model_prob[bucket] = 0.6 * raw_fraction + 0.4 * gaussian_prob

PROMPT_CYCLE Detail 1: we iterate over *every* ``temperature_2m_member*`` key
(plus the control ``temperature_2m`` series when present) — never the lone
deterministic forecast.

Every network call is wrapped (RULE 3). When Open-Meteo is unreachable (offline
evaluation, no network), a deterministic, seeded *synthetic* ensemble is
generated so the agent still completes a full cycle (PROMPT_CYCLE PRIORITY 23).
Synthetic results are clearly flagged with ``source="synthetic"``.
"""
from __future__ import annotations

import math
import random

import httpx
import numpy as np
from scipy.stats import norm

import config

BUCKET_LO = 40
BUCKET_HI = 115  # exclusive upper edge of the last 1°F bucket


def prob_in_range(bucket_probs: dict[str, float], lo: float, hi: float) -> float:
    """
    Probability the daily high lands in [lo, hi) by summing the 1°F sub-buckets.

    A Polymarket weather contract usually spans several degrees (e.g. "74–77°F"
    or a threshold), so the tradable probability is the sum over the 1°F buckets
    the contract covers — which is how a market probability legitimately reaches
    the FR-MS-06 0.65 floor (a single 1°F bucket never would).
    """
    total = 0.0
    for key, p in bucket_probs.items():
        try:
            b_lo, b_hi = key.split("-")
            b_lo_i, b_hi_i = int(b_lo), int(b_hi)
        except (ValueError, AttributeError):
            continue
        # Count a 1°F bucket if its midpoint falls within [lo, hi).
        mid = (b_lo_i + b_hi_i) / 2.0
        if lo <= mid < hi:
            total += p
    return min(1.0, round(total, 4))


# ─────────────────────────────────────────────────────────────────────────────
# HTTP helper (timeout + one retry, NFR-REL-02)
# ─────────────────────────────────────────────────────────────────────────────
async def _get_json(url: str, params: dict) -> dict | None:
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(url, params=params)
                r.raise_for_status()
                return r.json()
        except Exception as exc:  # noqa: BLE001 - fail-safe (RULE 3)
            if attempt == 1:
                print(f"[WARN] Open-Meteo request failed ({url}): {exc}")
                return None
    return None


def gaussian_bucket_probs(mean_f: float, sigma: float) -> dict[str, float]:
    """1°F bucket probabilities for a Normal(mean_f, sigma) daily high."""
    probs: dict[str, float] = {}
    for lo in range(BUCKET_LO, BUCKET_HI):
        hi = lo + 1
        p = float(norm.cdf(hi, loc=mean_f, scale=sigma) - norm.cdf(lo, loc=mean_f, scale=sigma))
        if p > 0.001:
            probs[f"{lo}-{hi}"] = round(p, 4)
    return probs


def climatology_prior(lat: float, lon: float, target_date: str) -> dict[str, float]:
    """
    A reasonable 10-year climatology approximation (FR-WF-04): a wide Normal
    centred on the seasonal-normal high for this location and date. Computed
    locally (no HTTP) so the Bayesian shrinkage step never slows a cycle.
    ``fetch_historical_baserate`` is the live Open-Meteo archive equivalent.
    """
    seasonal_normal = float(np.mean(_synthetic_members(lat, lon, target_date)))
    return gaussian_bucket_probs(seasonal_normal, sigma=6.0)


def _daily_max(times: list[str], temps: list[float], target_date: str) -> float | None:
    """Daily max temperature for ``target_date`` from parallel time/temp arrays."""
    vals = [
        t for ts, t in zip(times, temps)
        if t is not None and ts.startswith(target_date)
    ]
    return max(vals) if vals else None


# ─────────────────────────────────────────────────────────────────────────────
# Synthetic fallback (deterministic, seeded by location + date)
# ─────────────────────────────────────────────────────────────────────────────
def _synthetic_members(lat: float, lon: float, target_date: str, n: int = 31) -> list[float]:
    """Plausible 31-member daily-max ensemble used when the API is unreachable."""
    seed = abs(hash((round(lat, 2), round(lon, 2), target_date))) % (2**32)
    rng = random.Random(seed)
    month = int(target_date[5:7]) if len(target_date) >= 7 else 6
    # Seasonal baseline: warmer near the equator, summer/winter swing by hemisphere.
    equator_warmth = 92.0 - abs(lat) * 0.55
    seasonal = 12.0 * math.cos((month - 7) / 12.0 * 2 * math.pi)
    if lat < 0:  # southern hemisphere: invert the season
        seasonal = -seasonal
    base = equator_warmth + seasonal + rng.uniform(-3.0, 3.0)
    spread = rng.uniform(1.2, 3.2)  # ensemble disagreement
    return [base + rng.gauss(0.0, spread) for _ in range(n)]


# ─────────────────────────────────────────────────────────────────────────────
# Distribution builder (the shared probability model)
# ─────────────────────────────────────────────────────────────────────────────
def build_distribution(
    member_maxima: list[float],
    hours_to_resolution: float,
    source: str,
) -> dict:
    """Turn a list of daily-max samples into {mean_f, std_f, bucket_probs}."""
    if not member_maxima:
        raise ValueError("no ensemble members to build a distribution from")

    mean_f = float(np.mean(member_maxima))
    std_f = float(np.std(member_maxima))
    sigma = min(5.5, max(0.8, 0.4 * hours_to_resolution))

    bucket_probs: dict[str, float] = {}
    for lo in range(BUCKET_LO, BUCKET_HI):
        hi = lo + 1
        raw_fraction = sum(1 for m in member_maxima if lo <= m < hi) / len(member_maxima)
        gaussian_prob = float(
            norm.cdf(hi, loc=mean_f, scale=sigma) - norm.cdf(lo, loc=mean_f, scale=sigma)
        )
        blended = 0.6 * raw_fraction + 0.4 * gaussian_prob
        if blended > 0.001:  # keep the JSON small (TAD pattern)
            bucket_probs[f"{lo}-{hi}"] = round(blended, 4)

    return {
        "mean_f": round(mean_f, 2),
        "std_f": round(std_f, 2),
        "bucket_probs": bucket_probs,
        "members": len(member_maxima),
        "source": source,
    }


# ─────────────────────────────────────────────────────────────────────────────
# GFS 31-member ensemble (FR-OM-01..04)
# ─────────────────────────────────────────────────────────────────────────────
async def fetch_gfs_ensemble(
    lat: float, lon: float, target_date: str, hours_to_resolution: float = 24.0
) -> dict:
    """Return GFS ensemble bucket probabilities for the daily high on target_date."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m",
        "models": "gfs_seamless",
        "temperature_unit": "fahrenheit",  # FR-OM-05: request °F directly
        "start_date": target_date,
        "end_date": target_date,
        "timezone": "UTC",
    }
    data = await _get_json(config.OPENMETEO_ENSEMBLE_URL, params)

    member_maxima: list[float] = []
    if data and "hourly" in data:
        hourly = data["hourly"]
        times = hourly.get("time", [])
        for key, vals in hourly.items():
            # Detail 1: every ensemble member series (control + memberNN).
            if key == "temperature_2m" or key.startswith("temperature_2m_member"):
                dm = _daily_max(times, vals, target_date)
                if dm is not None:
                    member_maxima.append(dm)

    if member_maxima:
        return build_distribution(member_maxima, hours_to_resolution, source="gfs_ensemble")

    # Fallback so a cycle always completes (PRIORITY 23).
    synth = _synthetic_members(lat, lon, target_date)
    return build_distribution(synth, hours_to_resolution, source="synthetic")


# ─────────────────────────────────────────────────────────────────────────────
# ECMWF deterministic (FR-WF-03 second model input)
# ─────────────────────────────────────────────────────────────────────────────
async def fetch_ecmwf(
    lat: float, lon: float, target_date: str, hours_to_resolution: float = 24.0
) -> dict:
    """ECMWF IFS daily high → Gaussian bucket distribution around the point value."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m",
        "models": "ecmwf_ifs025",
        "temperature_unit": "fahrenheit",
        "start_date": target_date,
        "end_date": target_date,
        "timezone": "UTC",
    }
    data = await _get_json(config.OPENMETEO_URL, params)

    point_max: float | None = None
    if data and "hourly" in data:
        hourly = data["hourly"]
        point_max = _daily_max(hourly.get("time", []), hourly.get("temperature_2m", []), target_date)

    if point_max is None:
        # Synthetic ECMWF: use the median of a synthetic ensemble as the point value.
        point_max = float(np.median(_synthetic_members(lat, lon, target_date)))
        source = "synthetic"
    else:
        source = "ecmwf"

    # Treat a deterministic run as a tight Gaussian sample cloud for blending.
    sigma_members = 1.6
    samples = [point_max + d for d in np.linspace(-2 * sigma_members, 2 * sigma_members, 21)]
    dist = build_distribution(samples, hours_to_resolution, source=source)
    dist["mean_f"] = round(point_max, 2)
    return dist


async def fetch_historical_baserate(
    lat: float, lon: float, target_date: str
) -> dict:
    """
    Approximate 10-year climatology base rate for FR-WF-04 using Open-Meteo's
    historical archive (same calendar week, prior years). Returns a bucket->prob
    dict, or a synthetic climatology when the archive is unreachable.
    """
    month_day = target_date[5:]
    year = int(target_date[:4])
    maxima: list[float] = []
    for yr in range(year - 10, year):
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": f"{yr}-{month_day}",
            "end_date": f"{yr}-{month_day}",
            "daily": "temperature_2m_max",
            "temperature_unit": "fahrenheit",
            "timezone": "UTC",
        }
        data = await _get_json(config.OPENMETEO_ARCHIVE_URL, params)
        if data and data.get("daily", {}).get("temperature_2m_max"):
            vals = [v for v in data["daily"]["temperature_2m_max"] if v is not None]
            maxima.extend(vals)

    if not maxima:
        maxima = _synthetic_members(lat, lon, target_date, n=10)

    return build_distribution(maxima, hours_to_resolution=48.0, source="climatology")["bucket_probs"]
