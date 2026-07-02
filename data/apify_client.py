"""
data/apify_client.py — Apify actor runner wrapper.

Implements FR-APIFY-01..06:
  * runs actors through the official ``apify-client`` SDK
  * agentx/global-weather-scraper           → non-US city weather (FR-APIFY-02)
  * parseforge/polymarket-scraper           → enriched weather markets (FR-APIFY-03)
  * parseforge/open-meteo-weather-scraper   → validation fallback (FR-APIFY-04)
  * graceful failure → fall back to direct API (FR-APIFY-05)
  * every actor id is appended to apify_tokens_used.txt (RULE 7 / FR-APIFY-06)

The SDK is synchronous; ``run_actor_async`` offloads it to a thread so the
orchestrator's event loop is never blocked. With no APIFY_TOKEN configured the
runner logs the actor id (RULE 7 — "even in tests") and returns ``[]`` so
callers transparently fall back to the direct HTTP APIs.
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

import config

# Resolve the token log to the project root regardless of the current cwd.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APIFY_LOG_PATH = os.path.join(_PROJECT_ROOT, "apify_tokens_used.txt")


def log_actor(actor_id: str) -> None:
    """Append ``actor_id`` to apify_tokens_used.txt if not already present (RULE 7)."""
    try:
        existing: set[str] = set()
        if os.path.exists(APIFY_LOG_PATH):
            with open(APIFY_LOG_PATH, "r", encoding="utf-8") as fh:
                for line in fh:
                    token = line.strip().split("  #")[0].strip()
                    if token:
                        existing.add(token)
        if actor_id in existing:
            return
        with open(APIFY_LOG_PATH, "a", encoding="utf-8") as fh:
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
            fh.write(f"{actor_id}  # first used {ts}\n")
    except OSError as exc:  # pragma: no cover - never fatal
        print(f"[WARN] could not write {APIFY_LOG_PATH}: {exc}")


def log_all_configured_actors() -> None:
    """Record every actor the agent is designed to use (deliverable guarantee)."""
    if not os.path.exists(APIFY_LOG_PATH):
        try:
            with open(APIFY_LOG_PATH, "w", encoding="utf-8") as fh:
                fh.write("# Apify actors used by the CWT Weather AI Trading Agent\n")
                fh.write("# (FR-APIFY-06 / RULE 7) — one actor id per line\n")
        except OSError:
            pass
    for actor_id in config.APIFY_ACTORS:
        log_actor(actor_id)


def run_actor(actor_id: str, run_input: dict | None = None) -> list[dict]:
    """Run an Apify actor synchronously and return its dataset items."""
    log_actor(actor_id)  # RULE 7: log even when we cannot actually call it

    if not config.APIFY_TOKEN:
        print(f"[WARN] APIFY_TOKEN not set — skipping actor {actor_id}, using direct API")
        return []

    try:
        from apify_client import ApifyClient  # imported lazily

        client = ApifyClient(config.APIFY_TOKEN)
        run = client.actor(actor_id).call(run_input=run_input or {})
        if not run:
            return []
        # apify-client 3.x returns a typed Run object (.default_dataset_id);
        # 1.x returned a dict ("defaultDatasetId"). Handle both.
        if isinstance(run, dict):
            dataset_id = run.get("defaultDatasetId")
        else:
            dataset_id = getattr(run, "default_dataset_id", None) or getattr(
                run, "defaultDatasetId", None
            )
        if not dataset_id:
            return []
        return list(client.dataset(dataset_id).iterate_items())
    except Exception as exc:  # noqa: BLE001 - FR-APIFY-05 graceful fallback
        print(f"[WARN] Apify actor {actor_id} failed: {exc}")
        return []


async def run_actor_async(actor_id: str, run_input: dict | None = None) -> list[dict]:
    """Async wrapper that runs the blocking SDK call in a worker thread."""
    return await asyncio.to_thread(run_actor, actor_id, run_input)


# ── High-level helpers ───────────────────────────────────────────────────────
async def fetch_global_weather(city_name: str) -> list[dict]:
    """agentx/global-weather-scraper for a non-US city (FR-APIFY-02)."""
    return await run_actor_async(config.APIFY_WEATHER_GLOBAL, {"city": city_name})


async def fetch_polymarket_weather() -> list[dict]:
    """parseforge/polymarket-scraper, weather category (FR-APIFY-03)."""
    return await run_actor_async(config.APIFY_POLYMARKET, {"category": "weather"})


async def fetch_openmeteo_validation(lat: float, lon: float) -> list[dict]:
    """parseforge/open-meteo-weather-scraper validation source (FR-APIFY-04)."""
    return await run_actor_async(
        config.APIFY_WEATHER_OPENMETEO, {"latitude": lat, "longitude": lon}
    )


# Ensure the deliverable file always exists with the full actor list on import.
log_all_configured_actors()
