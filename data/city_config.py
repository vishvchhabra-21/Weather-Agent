"""
data/city_config.py — Airport-station mapping and city constants.

RULE 4: every weather fetch uses the *airport station* coordinates below, never
city-center coordinates. City-center bias introduces 3–8°F systematic error on
1–2°F bucket markets (BR-03).

Each city dict carries the SRS FR-CONFIG-03 required fields
(id, name, station, lat, lon, country, timezone, note) plus two helpers used by
the UI and the Polymarket matcher:
  * ``flag``    — emoji shown in the dashboard
  * ``aliases`` — lower-case strings matched against market question text
"""
from __future__ import annotations

# The first 8 entries are the SRS FR-CONFIG-04 required cities (minimum 5).
# The remaining 5 are the PROMPT_CYCLE bonus cities (10+ cities target).
CITIES: list[dict] = [
    {
        "id": "nyc", "name": "New York", "station": "KLGA",
        "lat": 40.7769, "lon": -73.8740, "country": "US",
        "timezone": "America/New_York", "flag": "🇺🇸",
        "aliases": ["nyc", "new york city", "new york", "klga", "laguardia", "la guardia"],
        "note": "LaGuardia runs 3-5°F cooler than Midtown in summer sea-breeze events",
    },
    {
        "id": "chi", "name": "Chicago", "station": "KORD",
        "lat": 41.9742, "lon": -87.9073, "country": "US",
        "timezone": "America/Chicago", "flag": "🇺🇸",
        "aliases": ["chi", "chicago", "kord", "o'hare", "ohare"],
        "note": "O'Hare, lake-effect variance; watch for cold-air pooling near lake",
    },
    {
        "id": "mia", "name": "Miami", "station": "KMIA",
        "lat": 25.7959, "lon": -80.2870, "country": "US",
        "timezone": "America/New_York", "flag": "🇺🇸",
        "aliases": ["mia", "miami", "kmia"],
        "note": "Sea-breeze dynamics; afternoon convective storms common",
    },
    {
        "id": "hkg", "name": "Hong Kong", "station": "VHHH",
        "lat": 22.3080, "lon": 113.9185, "country": "HK",
        "timezone": "Asia/Hong_Kong", "flag": "🇭🇰",
        "aliases": ["hkg", "hong kong", "vhhh"],
        "note": "Reclaimed land offshore; runs slightly cooler than Kowloon in stagnant heat",
    },
    {
        "id": "lon", "name": "London", "station": "EGLL",
        "lat": 51.4775, "lon": -0.4614, "country": "GB",
        "timezone": "Europe/London", "flag": "🇬🇧",
        "aliases": ["lon", "london", "egll", "heathrow"],
        "note": "Heathrow; typical UHI gap from city center",
    },
    {
        "id": "par", "name": "Paris", "station": "LFPB",
        "lat": 48.9694, "lon": 2.4414, "country": "FR",
        "timezone": "Europe/Paris", "flag": "🇫🇷",
        "aliases": ["par", "paris", "lfpb", "le bourget"],
        "note": "Le Bourget; 2-3°C cooler than Paris urban core in anticyclonic conditions",
    },
    {
        "id": "lax", "name": "Los Angeles", "station": "KLAX",
        "lat": 33.9425, "lon": -118.408, "country": "US",
        "timezone": "America/Los_Angeles", "flag": "🇺🇸",
        "aliases": ["lax", "los angeles", "klax"],
        "note": "Coastal LAX cooler than inland KBUR when marine layer suppressed offshore",
    },
    {
        "id": "tok", "name": "Tokyo", "station": "RJTT",
        "lat": 35.5533, "lon": 139.7811, "country": "JP",
        "timezone": "Asia/Tokyo", "flag": "🇯🇵",
        "aliases": ["tok", "tokyo", "rjtt", "haneda"],
        "note": "Haneda Airport; compare against Narita for model spread",
    },
    # ── Bonus cities (PROMPT_CYCLE 10+ cities target) ────────────────────────
    {
        "id": "dal", "name": "Dallas", "station": "KDFW",
        "lat": 32.8998, "lon": -97.0403, "country": "US",
        "timezone": "America/Chicago", "flag": "🇺🇸",
        "aliases": ["dallas", "kdfw", "dfw", "fort worth", "dallas-fort worth"],
        "note": "DFW International; inland continental, large diurnal swing in summer",
    },
    {
        "id": "bue", "name": "Buenos Aires", "station": "SAEZ",
        "lat": -34.8222, "lon": -58.5358, "country": "AR",
        "timezone": "America/Argentina/Buenos_Aires", "flag": "🇦🇷",
        "aliases": ["buenos aires", "saez", "ezeiza"],
        "note": "Ezeiza; Southern Hemisphere — winter when NH is in summer",
    },
    {
        "id": "syd", "name": "Sydney", "station": "YSSY",
        "lat": -33.9461, "lon": 151.1772, "country": "AU",
        "timezone": "Australia/Sydney", "flag": "🇦🇺",
        "aliases": ["sydney", "yssy", "kingsford smith"],
        "note": "Kingsford Smith; coastal, southerly buster can drop temps sharply",
    },
    {
        "id": "cpt", "name": "Cape Town", "station": "FACT",
        "lat": -33.9648, "lon": 18.6017, "country": "ZA",
        "timezone": "Africa/Johannesburg", "flag": "🇿🇦",
        "aliases": ["cape town", "fact", "cape town international"],
        "note": "Cape Town Intl; Cape Doctor SE wind moderates summer highs",
    },
    {
        "id": "atl", "name": "Atlanta", "station": "KATL",
        "lat": 33.6407, "lon": -84.4277, "country": "US",
        "timezone": "America/New_York", "flag": "🇺🇸",
        "aliases": ["atlanta", "katl", "hartsfield", "hartsfield-jackson"],
        "note": "Hartsfield-Jackson; afternoon convection common in summer",
    },
]

# Fast lookup by id.
CITIES_BY_ID: dict[str, dict] = {c["id"]: c for c in CITIES}

# Fields every city entry must define (validated by tests/test_city_config.py).
REQUIRED_FIELDS: tuple[str, ...] = (
    "id", "name", "station", "lat", "lon", "country", "timezone", "note",
)


def get_city(city_id: str) -> dict | None:
    """Return the city config dict for ``city_id`` or None if unknown."""
    return CITIES_BY_ID.get(city_id)


def us_cities() -> list[dict]:
    """Cities served by NOAA NWS (country == 'US')."""
    return [c for c in CITIES if c["country"] == "US"]


def non_us_cities() -> list[dict]:
    """Cities served by Open-Meteo + Apify only (country != 'US')."""
    return [c for c in CITIES if c["country"] != "US"]
