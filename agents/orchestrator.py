"""
agents/orchestrator.py — top-level agent loop (Hermes orchestration pattern).

The orchestrator is the Hermes Agent at the top of the architecture. The
NousResearch Hermes Agent SDK is not installable on this Python build, so per
PROMPT_CYCLE Detail 5 and SRS FR-ORC-02 the *exact same* subagent fan-out is
implemented with ``asyncio.gather``: one weather subagent per city runs in
parallel, results are aggregated, scored, risk-checked, and traded. Swapping in
the real SDK only means replacing the gather call — every other stage is
unchanged.

Cycle sequence (FR-ORC-03):
  1. open an agent_cycles row
  2. refresh the Polymarket catalog
  3. fan out per-city weather subagents in parallel
  4. scan → risk-check → place paper trades (+ LLM rationale, FR-ORC-04)
  5. hedge open positions on adverse model shifts
  6. resolve any due markets
  7. close the cycle row, write a bankroll snapshot, fire Telegram alerts

This module also owns the shared log buffer (FR-ORC-06 / NFR-OBS-03) and the
``agent_state`` singleton consumed by the FastAPI ``/status`` endpoint.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import traceback
from datetime import datetime, timedelta, timezone

# Allow ``python agents/orchestrator.py`` (NFR-SETUP-01) by putting the project
# root on the path so the top-level packages (config, data, db, agents) import.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The Windows console defaults to cp1252; force UTF-8 so log glyphs (→, —, °, ✓)
# never crash the agent.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001
        pass

import httpx

import config
from agents.market_scanner import Signal, compute_edge, scan_markets
from agents.paper_trader import check_resolutions, place_paper_trade
from agents.risk_engine import RiskDecision, circuit_breaker_active, evaluate_hedge, evaluate_trade
from agents.weather_fetcher import _forecast_for_date, fetch_city_weather
from data import openmeteo, polymarket
from data.apify_client import log_all_configured_actors
from data.city_config import CITIES
from db import queries as q

# ─────────────────────────────────────────────────────────────────────────────
# Logging (shared buffer consumed by the API /log endpoint)
# ─────────────────────────────────────────────────────────────────────────────
LOG_BUFFER: list[dict] = []
_LOG_LOCK = threading.Lock()
_VALID_LEVELS = {"INFO", "DATA", "EDGE", "RISK", "TRADE", "LLM", "WARN", "ERROR"}


def log(level: str, msg: str) -> None:
    """Append a structured log line and echo it (FR-ORC-06 format)."""
    level = level if level in _VALID_LEVELS else "INFO"
    now = datetime.now(timezone.utc)
    entry = {
        "time": now.strftime("%H:%M:%S"),
        "level": level,
        "msg": msg,
        "ts": now.isoformat(),
    }
    with _LOG_LOCK:
        LOG_BUFFER.append(entry)
        if len(LOG_BUFFER) > 1000:  # NFR-OBS-03
            del LOG_BUFFER[0 : len(LOG_BUFFER) - 1000]
    line = f"[{entry['time']}] [{level}] {msg}"
    try:
        print(line)
    except UnicodeEncodeError:  # defensive on consoles that reject reconfigure
        print(line.encode("ascii", "replace").decode("ascii"))


# ─────────────────────────────────────────────────────────────────────────────
# Agent state singleton (consumed by /status)
# ─────────────────────────────────────────────────────────────────────────────
class AgentState:
    def __init__(self) -> None:
        self.agent_running: bool = False
        self.cycle_number: int = q.get_cycle_count()
        self.last_cycle_at: str | None = None
        self.next_cycle_at: str | None = None
        self.last_llm_reasoning: str | None = None

    def to_dict(self) -> dict:
        bankroll = q.get_bankroll()
        open_pnl = q.get_open_pnl()
        return {
            "agent_running": self.agent_running,
            "cycle_number": self.cycle_number,
            "last_cycle_at": self.last_cycle_at,
            "next_cycle_at": self.next_cycle_at,
            "bankroll": bankroll,
            "starting_bankroll": config.STARTING_BANKROLL,
            "open_positions_count": len(q.get_open_trades()),
            "open_pnl": open_pnl,
            "total_equity": round(bankroll + open_pnl, 2),
            "exposure_usd": round(q.get_open_exposure(), 2),
            "exposure_pct": round(q.get_open_exposure() / bankroll, 4) if bankroll else 0.0,
            "circuit_breaker_active": circuit_breaker_active(),
            "daily_pnl": q.get_daily_pnl(),
            "cities_monitored": len(CITIES),
            "interval_minutes": config.AGENT_INTERVAL_MINUTES,
            "last_llm_reasoning": self.last_llm_reasoning,
        }


agent_state = AgentState()


# ─────────────────────────────────────────────────────────────────────────────
# LLM reasoning (OpenRouter, with fallback model — FR-ORC-04/05, BR-07)
# ─────────────────────────────────────────────────────────────────────────────
def _fallback_reasoning(ctx: dict) -> str:
    """Deterministic 2-sentence rationale when the LLM is unavailable (BR-07)."""
    direction = "above" if ctx["side"] == "YES" else "outside"
    return (
        f"{ctx['city']} ({ctx['station']}) ensemble centres on {ctx['mean_f']:.0f}°F "
        f"with a tight ±{ctx['std_f']:.1f}°F spread, placing the {ctx['bucket']}°F "
        f"bucket {direction} fair value at a model probability of {ctx['model_prob']:.0%} "
        f"versus a {ctx['market_price']:.0%} market price. "
        f"Note: {ctx['city_note']} — supporting a {ctx['edge']:+.1%} edge on the {ctx['side']} side."
    )


async def llm_reason(ctx: dict) -> tuple[str, str]:
    """Return (reasoning_text, provider). Falls back across models then template."""
    messages = [
        {
            "role": "system",
            "content": (
                "You are a quantitative weather market analyst. Provide a 2-sentence "
                "meteorological rationale for why this trade is likely to be profitable."
            ),
        },
        {
            "role": "user",
            "content": (
                f"City: {ctx['city']}. Airport station: {ctx['station']}. "
                f"Trade: {ctx['side']} on {ctx['bucket']}. "
                f"Model probability: {ctx['model_prob']:.1%}. "
                f"Market price: {ctx['market_price']:.1%}. Edge: {ctx['edge']:.1%}. "
                f"Forecast: mean={ctx['mean_f']}°F, std={ctx['std_f']}°F. "
                f"Key note: {ctx['city_note']}. Explain the edge."
            ),
        },
    ]

    if not config.OPENROUTER_API_KEY:
        return _fallback_reasoning(ctx), "fallback (no OPENROUTER_API_KEY)"

    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://crowdwisdomtrading.com",
        "X-Title": "CWT Weather AI Trading Agent",
    }
    for model in (config.LLM_MODEL, config.LLM_FALLBACK_MODEL):
        try:
            payload = {
                "model": model,
                "messages": messages,
                "max_tokens": config.LLM_MAX_TOKENS,
                "temperature": config.LLM_TEMPERATURE,
            }
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(
                    f"{config.OPENROUTER_BASE_URL}/chat/completions",
                    headers=headers, json=payload,
                )
                if r.status_code == 429:
                    await asyncio.sleep(3)  # rate-limit backoff
                    continue
                r.raise_for_status()
                data = r.json()
            text = data["choices"][0]["message"]["content"].strip()
            if text:
                return text, f"OpenRouter:{model}"
        except Exception as exc:  # noqa: BLE001 - NFR-REL-03: continue without LLM
            log("WARN", f"LLM model {model} failed: {exc}")
            continue

    return _fallback_reasoning(ctx), "fallback (LLM unavailable)"


def _llm_context(city: dict, sig: Signal) -> dict:
    return {
        "city": city["name"], "station": city["station"], "side": sig.side,
        "bucket": f"{sig.bucket}°F", "model_prob": sig.side_prob,
        "market_price": sig.market_price if sig.side == "YES" else 1 - sig.market_price,
        "edge": abs(sig.edge), "mean_f": sig.mean_f, "std_f": sig.std_f,
        "city_note": city["note"],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Hedging (FR-RE-06, DESIGN §2.5)
# ─────────────────────────────────────────────────────────────────────────────
async def _run_hedges(forecasts_by_city: dict[str, dict], cycle_id: int) -> int:
    placed = 0
    for trade in q.get_open_trades():
        if trade.get("hedge_of"):
            continue  # don't hedge a hedge
        fc = forecasts_by_city.get(trade["city_id"])
        if not fc:
            continue
        date_key = (trade.get("resolution_date") or "")[:10] or fc.get("primary_date")
        dist = fc.get("by_date", {}).get(date_key)
        if not dist:
            continue
        lo, hi = (float(x) for x in trade["bucket"].split("-"))
        new_prob = openmeteo.prob_in_range(dist["bucket_probs"], lo, hi)
        decision = evaluate_hedge(trade, new_prob)
        if not decision.hedge:
            continue

        snap = q.get_latest_market_snapshot(trade["market_id"])
        yes_price = float(snap["yes_price"]) if snap else trade["market_price"]
        hedge_sig = Signal(
            city_id=trade["city_id"], market_id=trade["market_id"],
            question=trade["question"], bucket=trade["bucket"],
            resolution_date=trade.get("resolution_date", ""), side=decision.side,
            model_prob=new_prob, side_prob=new_prob, market_price=yes_price,
            edge=round(new_prob - yes_price, 4), confidence=dist.get("std_f", 0) and 0.7,
            mean_f=dist["mean_f"], std_f=dist["std_f"],
            hours_to_resolution=dist["hours_to_resolution"],
        )
        hedge_dec = RiskDecision(
            approved=True, size_usd=max(0.5, decision.size_usd),
            kelly_fraction=0.0, full_kelly=0.0, reason=decision.reason,
        )
        await place_paper_trade(
            trade["city_id"], hedge_sig, hedge_dec, cycle_id=cycle_id, hedge_of=trade["id"]
        )
        placed += 1
        log("RISK", f"HEDGE {trade['city_id']} {trade['bucket']}: {decision.reason} "
                    f"→ {decision.side} ${decision.size_usd:.2f}")
    return placed


# ─────────────────────────────────────────────────────────────────────────────
# One cycle
# ─────────────────────────────────────────────────────────────────────────────
async def run_cycle(cycle_number: int) -> dict:
    """Run a single orchestration cycle across all cities (never raises)."""
    results = {"cycle": cycle_number, "trades": [], "signals": 0, "errors": []}
    cycle_id = q.insert_agent_cycle(cycle_number)
    log("INFO", f"Cycle {cycle_number} started — scanning {len(CITIES)} cities")
    log_all_configured_actors()  # RULE 7: record actor list every cycle

    markets_checked = 0
    signals_found = 0
    trades_placed = 0

    try:
        # Step 2: live Polymarket catalog (real markets, if any are listed).
        # Gamma API first; optionally the Apify scraper (FR-APIFY-03) when enabled.
        live_markets = await polymarket.fetch_live_catalog()
        source = "Gamma"
        if not live_markets and config.USE_APIFY_MARKETS:
            live_markets = await polymarket.fetch_apify_catalog()
            source = "Apify scraper"
        polymarket.insert_markets(live_markets)
        live_city_ids = {m["city_id"] for m in live_markets}
        log("DATA", f"Polymarket {source} → {len(live_markets)} live weather markets")

        # Step 3: fan out per-city weather subagents in parallel (Hermes pattern).
        # Each forecast is fetched exactly once and reused for both market pricing
        # and edge scoring, so synthetic markets are always perfectly aligned with
        # the distribution they're scored against (no cross-pass drift).
        forecasts = await asyncio.gather(
            *(fetch_city_weather(city) for city in CITIES), return_exceptions=True
        )
        forecasts_by_city: dict[str, dict] = {}
        for city, fc in zip(CITIES, forecasts):
            if isinstance(fc, Exception):
                results["errors"].append({"city": city["id"], "error": str(fc)})
                log("ERROR", f"{city['id']} weather subagent failed: {fc}")
                continue
            if fc:
                forecasts_by_city[city["id"]] = fc
        log("DATA", f"Weather subagents returned forecasts for "
                    f"{len(forecasts_by_city)}/{len(CITIES)} cities")

        # Step 3b: for cities with no live markets, synthesize markets priced
        # against this cycle's posterior forecast (offline / coverage fallback).
        synth_cities = 0
        for city in CITIES:
            if city["id"] in live_city_ids:
                continue
            fc = forecasts_by_city.get(city["id"])
            if not fc:
                continue
            date = fc["primary_date"]
            polymarket.synthesize_city_markets(city, fc["by_date"][date], date)
            synth_cities += 1
        if synth_cities:
            log("DATA", f"Synthesized forecast-aligned markets for {synth_cities} cities")

        # Step 4: scan → risk → trade, per city.
        for city in CITIES:
            fc = forecasts_by_city.get(city["id"])
            if not fc:
                continue
            try:
                signals = await scan_markets(city["id"], fc)
            except Exception as exc:  # noqa: BLE001 - isolate per city
                log("ERROR", f"{city['id']} scan failed: {exc}")
                continue

            markets_checked += len(signals)
            for sig in signals:
                if sig.status != "SIGNAL":
                    log("EDGE", f"{city['id'].upper()} {sig.bucket}°F: model={sig.model_prob:.1%} "
                                f"mkt={sig.market_price:.1%} → SKIP ({sig.skip_reason})")
                    continue

                signals_found += 1
                log("EDGE", f"{city['id'].upper()} {sig.bucket}°F: model={sig.side_prob:.1%} "
                            f"mkt={sig.market_price:.1%} edge={sig.edge:+.1%} → SIGNAL BUY {sig.side}")

                decision = evaluate_trade(sig.model_prob, sig.market_price, sig.side)
                if not decision.approved:
                    log("RISK", f"{city['id'].upper()} {sig.bucket}°F rejected: {decision.reason}")
                    if decision.halted:
                        _notify_halt(decision.reason)
                    continue

                trade = await place_paper_trade(city["id"], sig, decision, cycle_id=cycle_id)
                if not trade:
                    continue
                trades_placed += 1
                entry = trade["entry_price"]
                log("TRADE", f"Paper trade: {city['id'].upper()} {sig.side} ${trade['size_usd']:.2f} "
                             f"@ {entry:.3f} — FILLED")

                # FR-ORC-04: LLM rationale for the trade.
                reasoning, provider = await llm_reason(_llm_context(city, sig))
                q.update_trade_reasoning(trade["id"], reasoning)
                agent_state.last_llm_reasoning = reasoning
                log("LLM", f"{provider}: {reasoning[:140]}")
                _notify_trade(city, sig, trade)
                results["trades"].append(trade)

        # Step 5: hedging.
        hedges = await _run_hedges(forecasts_by_city, cycle_id)
        trades_placed += hedges

        # Step 6: resolutions.
        resolved = await check_resolutions(cycle_id)
        for r in resolved:
            verdict = "WIN" if r["won"] else "LOSS"
            log("TRADE", f"RESOLVED {r['city_id'].upper()} {r['side']} → {verdict} "
                         f"P&L ${r['pnl_usd']:+.2f}")
            _notify_resolution(r)

        results["signals"] = signals_found
    except Exception as exc:  # noqa: BLE001 - the orchestrator must never crash (RULE 3)
        err = f"{exc}\n{traceback.format_exc()}"
        results["errors"].append({"cycle": cycle_number, "error": str(exc)})
        log("ERROR", f"Cycle {cycle_number} error: {exc}")
        q.complete_agent_cycle(cycle_id, len(CITIES), markets_checked, signals_found,
                               trades_placed, error=err)
        q.insert_bankroll_snapshot(cycle_id)
        return results

    # Step 7: close out.
    q.complete_agent_cycle(cycle_id, len(CITIES), markets_checked, signals_found, trades_placed)
    q.insert_bankroll_snapshot(cycle_id)
    agent_state.cycle_number = cycle_number
    agent_state.last_cycle_at = datetime.now(timezone.utc).isoformat()
    agent_state.next_cycle_at = (
        datetime.now(timezone.utc) + timedelta(minutes=config.AGENT_INTERVAL_MINUTES)
    ).isoformat()
    log("INFO", f"Cycle {cycle_number} complete — {trades_placed} trades, "
                f"bankroll ${q.get_bankroll():.2f}, equity ${agent_state.to_dict()['total_equity']:.2f}")
    return results


# ─────────────────────────────────────────────────────────────────────────────
# Telegram notifications (bonus, lazy + guarded)
# ─────────────────────────────────────────────────────────────────────────────
def _telegram():
    if not config.telegram_enabled():
        return None
    try:
        import telegram.bot as bot
        return bot
    except Exception:  # noqa: BLE001
        return None


def _notify_trade(city: dict, sig: Signal, trade: dict) -> None:
    bot = _telegram()
    if bot:
        bot.notify_trade(city, sig, trade)


def _notify_resolution(r: dict) -> None:
    bot = _telegram()
    if bot:
        bot.notify_resolution(r, q.get_bankroll())


def _notify_halt(reason: str) -> None:
    bot = _telegram()
    if bot:
        bot.notify_halt(reason)


# ─────────────────────────────────────────────────────────────────────────────
# Loop control
# ─────────────────────────────────────────────────────────────────────────────
async def agent_loop() -> None:
    agent_state.agent_running = True
    log("INFO", "Hermes orchestrator started")
    while agent_state.agent_running:
        agent_state.cycle_number += 1
        await run_cycle(agent_state.cycle_number)
        for _ in range(config.AGENT_INTERVAL_MINUTES * 60):
            if not agent_state.agent_running:
                break
            await asyncio.sleep(1)
    log("INFO", "Hermes orchestrator stopped")


_loop_thread: threading.Thread | None = None


def start_agent_thread() -> bool:
    """Start the agent loop on a background thread (used by the API)."""
    global _loop_thread
    if agent_state.agent_running:
        return False
    agent_state.agent_running = True  # set synchronously so /status is immediately correct
    _loop_thread = threading.Thread(target=lambda: asyncio.run(agent_loop()), daemon=True)
    _loop_thread.start()
    return True


def stop_agent() -> None:
    agent_state.agent_running = False


# ─────────────────────────────────────────────────────────────────────────────
# History simulation + statistical results (PRIORITY 24, DESIGN §8)
# ─────────────────────────────────────────────────────────────────────────────
async def simulate_history(days: int = 7) -> None:
    """Backfill a realistic resolved track record over the past ``days`` days."""
    log("INFO", f"Simulating {days}-day paper-trading history for statistical results")
    now = datetime.now(timezone.utc)
    for d in range(days, 0, -1):
        day = now - timedelta(days=d)
        date_str = day.strftime("%Y-%m-%d")
        resolution_iso = day.replace(hour=23, minute=0, second=0, microsecond=0).isoformat()
        placed_at = day.replace(hour=9, minute=0, second=0, microsecond=0).isoformat()

        # Fetch every city's forecast for the day in parallel (the slow part).
        dists = await asyncio.gather(*(_forecast_for_date(c, date_str) for c in CITIES))
        for city, dist in zip(CITIES, dists):
            if not dist:
                continue
            markets = polymarket.price_city_markets(
                city, date_str, resolution_iso, dist["bucket_probs"], dist["mean_f"]
            )
            for m in markets:
                q.insert_market_snapshot(m)
            fc = {"by_date": {date_str: dist}, "primary_date": date_str}
            signals = await scan_markets(city["id"], fc, historical=True)
            for sig in signals:
                if sig.status != "SIGNAL":
                    continue
                decision = evaluate_trade(sig.model_prob, sig.market_price, sig.side)
                if not decision.approved:
                    continue
                trade = await place_paper_trade(city["id"], sig, decision, placed_at=placed_at)
                if trade:
                    ctx = _llm_context(city, sig)
                    q.update_trade_reasoning(trade["id"], _fallback_reasoning(ctx))
        # Resolve the day's markets before moving on (keeps exposure realistic).
        await check_resolutions()
    log("INFO", "History simulation complete")


def write_statistical_results(path: str = "results/statistical_results.json") -> dict:
    """Generate results/statistical_results.json in the DESIGN §8 schema."""
    stats = q.compute_stats()
    overall = stats["overall"]
    resolved = q.get_resolved_trades()
    sizes = [t["size_usd"] for t in resolved]
    bankroll = q.get_bankroll()

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period": {
            "start": (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d"),
            "end": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        },
        "overall": {
            "starting_bankroll": round(config.STARTING_BANKROLL, 2),
            "ending_bankroll": round(bankroll, 2),
            "total_roi_pct": round(overall["roi"] * 100, 2),
            "total_trades": q.count_all_trades(),
            "resolved_trades": overall["total_trades"],
            "wins": overall["wins"],
            "losses": overall["losses"],
            "win_rate_pct": round(overall["win_rate"] * 100, 2),
            "avg_edge_pct": round(overall["avg_edge"] * 100, 2),
            "avg_position_size_usd": round(sum(sizes) / len(sizes), 2) if sizes else 0.0,
            "total_volume_usd": round(sum(sizes), 2),
            "sharpe_ratio": overall["sharpe_ratio"],
            "max_drawdown_pct": round(overall["max_drawdown_pct"] * 100, 2),
            "avg_brier_score": overall["avg_brier_score"],
            "circuit_breaker_triggers": 0,
        },
        "by_city": {
            cid: {
                "trades": c["total_trades"], "win_rate": c["win_rate"],
                "roi": c["roi"], "brier": c["avg_brier_score"], "avg_edge": c["avg_edge"],
            }
            for cid, c in stats["by_city"].items()
        },
    }
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    log("INFO", f"Wrote {path} ({out['overall']['resolved_trades']} resolved trades, "
                f"ROI {out['overall']['total_roi_pct']}%)")
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────
def _print_missing_keys() -> None:
    missing = config.missing_keys()
    if missing:
        log("WARN", f"Missing API keys {missing} — running with live-fallback data "
                    f"(synthetic forecasts/markets). Fill .env for live sources.")


async def _main() -> None:
    import sys

    _print_missing_keys()
    if "--simulate" in sys.argv:
        days = 7
        for arg in sys.argv:
            if arg.startswith("--days="):
                days = int(arg.split("=")[1])
        await simulate_history(days)
        write_statistical_results()
        return
    if "--once" in sys.argv:
        agent_state.cycle_number += 1
        await run_cycle(agent_state.cycle_number)
        return
    await agent_loop()


if __name__ == "__main__":
    asyncio.run(_main())
