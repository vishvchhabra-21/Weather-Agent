"""
api/main.py — FastAPI application exposing agent state to the dashboard.

Implements FR-API-01..04: a CORS-enabled REST API on localhost:8000 serving
JSON with ISO-8601 UTC timestamps. All aggregation happens here / in the query
layer (NFR-PERF-04) so the UI stays thin. The shared log buffer, agent state and
loop controls live in ``agents.orchestrator``; this module is a read/serve layer
plus the start/stop controls.

Run:  uvicorn api.main:app --reload --port 8000
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

# Make the top-level packages importable when launched via uvicorn from anywhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

import config
from agents.orchestrator import (
    LOG_BUFFER,
    agent_state,
    start_agent_thread,
    stop_agent,
)
from data.apify_client import APIFY_LOG_PATH
from data.city_config import CITIES, get_city
from data.openmeteo import prob_in_range
from db import queries as q

app = FastAPI(title="CWT Weather Agent API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://localhost:3000", "http://localhost:8080",
        "http://127.0.0.1:5173", "http://127.0.0.1:3000",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _hours_to_resolution(resolution_date: str | None) -> float | None:
    if not resolution_date:
        return None
    try:
        res = datetime.fromisoformat(resolution_date)
    except ValueError:
        return None
    if res.tzinfo is None:
        res = res.replace(tzinfo=timezone.utc)
    return round((res - datetime.now(timezone.utc)).total_seconds() / 3600.0, 1)


# ─────────────────────────────────────────────────────────────────────────────
@app.get("/")
def root() -> dict:
    return {"service": "CWT Weather AI Trading Agent", "status": "ok", "version": "1.0.0"}


@app.get("/status")
def get_status() -> dict:
    """Agent running status, bankroll, cycle timing (FR-API §/status)."""
    return agent_state.to_dict()


@app.get("/positions")
def get_positions() -> list[dict]:
    """Open paper positions with current price + unrealized P&L."""
    out = []
    for p in q.get_positions_with_pnl():
        out.append({
            "id": p["id"],
            "city_id": p["city_id"],
            "city_name": p["city_name"],
            "flag": p["flag"],
            "market_id": p["market_id"],
            "question": p["question"],
            "bucket": p["bucket"],
            "side": p["side"],
            "entry_price": round(p["entry_price"], 3),
            "current_price": p["current_price"],
            "size_usd": round(p["size_usd"], 2),
            "kelly_fraction": p["kelly_fraction"],
            "model_prob": round(p["model_prob"], 3),
            "edge_at_entry": p["edge_at_entry"],
            "unrealized_pnl": p["unrealized_pnl"],
            "hours_to_resolution": _hours_to_resolution(p.get("resolution_date")),
            "placed_at": p["placed_at"],
            "is_hedge": p.get("hedge_of") is not None,
            "llm_reasoning": p.get("llm_reasoning"),
        })
    return out


@app.get("/trades")
def get_trades(
    city: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(100, le=1000),
) -> list[dict]:
    """Full trade history with optional filters (FR-API §/trades)."""
    trades = q.get_trades(city=city, status=status, limit=limit)
    for t in trades:
        city_cfg = get_city(t["city_id"]) or {}
        t["city_name"] = city_cfg.get("name", t["city_id"])
        t["flag"] = city_cfg.get("flag", "")
        t["is_hedge"] = t.get("hedge_of") is not None
        # Display badge: HEDGED > RESOLVED > FILLED.
        if t["is_hedge"]:
            t["badge"] = "HEDGED"
        elif t["status"] == "resolved":
            t["badge"] = "RESOLVED"
        elif t["status"] == "expired":
            t["badge"] = "EXPIRED"
        else:
            t["badge"] = "FILLED"
    return trades


@app.get("/cities")
def get_cities() -> list[dict]:
    """Current signal, model prob, market price, edge for every city."""
    out = []
    for city in CITIES:
        fc = q.get_latest_blended(city["id"])
        markets = q.get_markets_for_city(city["id"])
        entry = {
            "city_id": city["id"],
            "city_name": city["name"],
            "station": city["station"],
            "flag": city["flag"],
            "country": city["country"],
            "note": city["note"],
            "forecast_temp_f": fc["temp_mean_f"] if fc else None,
            "temp_std_f": fc["temp_std_f"] if fc else None,
            "model_prob_best_bucket": None,
            "best_bucket": None,
            "market_price": None,
            "edge": None,
            "signal": "NO DATA",
            "status": "idle",
            "last_updated": fc["fetched_at"] if fc else None,
        }

        if fc and markets:
            probs = fc["bucket_probabilities"]
            std_f = fc["temp_std_f"]
            confidence = max(0.0, min(1.0, 1.0 - std_f / 10.0))
            best = None  # (abs_edge, market, model_prob, signed_edge, side)
            for m in markets:
                # Only consider current/future markets (ignore stale past ones).
                hrs = _hours_to_resolution(m.get("resolution_date"))
                if hrs is None or hrs <= 0:
                    continue
                try:
                    lo, hi = (float(x) for x in m["bucket"].split("-"))
                except ValueError:
                    continue
                model_prob = prob_in_range(probs, lo, hi)
                signed = round(model_prob - m["yes_price"], 4)
                side = "YES" if signed >= 0 else "NO"
                if best is None or abs(signed) > best[0]:
                    best = (abs(signed), m, model_prob, signed, side)

            if best:
                _, m, model_prob, signed, side = best
                side_prob = model_prob if side == "YES" else round(1 - model_prob, 4)
                actionable = (
                    abs(signed) >= config.MIN_EDGE_PCT
                    and side_prob >= config.MIN_MODEL_PROB
                    and confidence >= config.CONFIDENCE_FLOOR
                    and std_f <= 3.0
                )
                entry.update({
                    "model_prob_best_bucket": round(model_prob, 3),
                    "best_bucket": m["bucket"],
                    "market_price": round(m["yes_price"], 3),
                    "edge": signed,
                    "signal": (f"BUY {side}" if actionable else "SKIP"),
                    "status": ("active" if actionable
                               else "watch" if abs(signed) >= config.MIN_EDGE_PCT / 2
                               else "idle"),
                })
        out.append(entry)
    return out


@app.get("/stats")
def get_stats() -> dict:
    """Win rate, ROI, Sharpe, Brier — overall and per-city (FR-API §/stats)."""
    stats = q.compute_stats()
    o = stats["overall"]
    return {
        "overall": {
            "total_trades": o["total_trades"],
            "win_rate": o["win_rate"],
            "total_roi": o["roi"],
            "sharpe_ratio": o["sharpe_ratio"],
            "avg_brier_score": o["avg_brier_score"],
            "max_drawdown_pct": o["max_drawdown_pct"],
            "avg_edge": o["avg_edge"],
            "bankroll": o["bankroll"],
            "wins": o["wins"],
            "losses": o["losses"],
        },
        "by_city": {
            cid: {
                "win_rate": c["win_rate"], "total_trades": c["total_trades"],
                "roi": c["roi"], "brier": c["avg_brier_score"], "avg_edge": c["avg_edge"],
            }
            for cid, c in stats["by_city"].items()
        },
    }


@app.get("/bankroll")
def get_bankroll(days: int = Query(30, le=365)) -> list[dict]:
    """Bankroll/equity snapshots for charting (FR-API §/bankroll)."""
    return q.get_bankroll_snapshots(days=days)


@app.get("/log")
def get_log(n: int = Query(100, le=1000)) -> list[dict]:
    """Last N agent log lines (FR-API §/log)."""
    return LOG_BUFFER[-n:]


@app.get("/apify-actors")
def get_apify_actors() -> dict:
    """Apify actors recorded in apify_tokens_used.txt (deliverable surface)."""
    actors = []
    if os.path.exists(APIFY_LOG_PATH):
        with open(APIFY_LOG_PATH, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    actors.append(line.split("  #")[0].strip())
    return {"actors": actors, "count": len(actors)}


@app.post("/agent/start")
def agent_start() -> dict:
    """Start the agent loop (FR-API §/agent/start)."""
    started = start_agent_thread()
    return {"started": started, "agent_running": agent_state.agent_running}


@app.post("/agent/stop")
def agent_stop() -> dict:
    """Stop the agent loop (FR-API §/agent/stop)."""
    stop_agent()
    return {"stopped": True, "agent_running": agent_state.agent_running}
