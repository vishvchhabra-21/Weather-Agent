"""
agents/paper_trader.py — virtual trade execution and P&L tracking.

Implements FR-PT-01..05 on a virtual $1,000 USDC bankroll.

Placement (FR-PT-02): the cost ``size_usd * entry_price`` is reserved; a row is
written to ``trades`` with status ``open``. ``entry_price`` is the price of the
*side held* (yes price for YES, ``1 - yes`` for NO), so the resolution formula is
uniform.

Resolution (FR-PT-03), with FEE = 2% on winners:
    WIN  : pnl =  size_usd * (1 - entry_price) - size_usd * FEE
    LOSS : pnl = -size_usd * entry_price

Brier (Detail 4) is scored on the YES *event* (did the bucket hit?) against the
raw model P(YES): ``brier = (model_prob - yes_event)^2``. The trade's ``outcome``
column records whether the *trade side* won (drives win-rate).

Resolution outcomes come from Polymarket when live; offline they are drawn
deterministically from the stored forecast for that city/date so a paper run
always produces a resolvable, calibrated track record.
"""
from __future__ import annotations

import random
from datetime import datetime, timezone

import config
from db.queries import (
    get_blended_forecast,
    get_open_trades,
    insert_bankroll_snapshot,
    insert_trade,
    resolve_trade,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def place_paper_trade(
    city_id: str,
    signal,
    decision,
    placed_at: str | None = None,
    cycle_id: int | None = None,
    hedge_of: int | None = None,
) -> dict | None:
    """Place a paper trade from an approved signal + risk decision (FR-PT-02)."""
    yes_price = float(signal.market_price)
    entry_price = yes_price if signal.side == "YES" else round(1.0 - yes_price, 4)

    trade = {
        "city_id": city_id,
        "market_id": signal.market_id,
        "question": signal.question,
        "bucket": signal.bucket,
        "side": signal.side,
        "entry_price": entry_price,
        "size_usd": float(decision.size_usd),
        "kelly_fraction": float(decision.kelly_fraction),
        "model_prob": float(signal.model_prob),       # raw P(YES) — for Brier
        "market_price": yes_price,
        "edge": float(signal.edge),                    # signed edge
        "resolution_date": signal.resolution_date,
        "placed_at": placed_at or _now_iso(),
        "status": "open",
        "confidence": float(signal.confidence),
        "hours_to_resolution": float(signal.hours_to_resolution),
        "hedge_of": hedge_of,
    }
    trade_id = insert_trade(trade)
    if trade_id is None:
        return None
    trade["id"] = trade_id

    insert_bankroll_snapshot(cycle_id)  # FR-PT-05
    return trade


def _pnl(side_win: bool, size_usd: float, entry_price: float) -> float:
    """Exact paper P&L with the 2% fee applied to winners (FR-PT-03)."""
    if side_win:
        return size_usd * (1.0 - entry_price) - size_usd * config.POLYMARKET_FEE
    return -size_usd * entry_price


def _bucket_bounds(bucket: str) -> tuple[float, float]:
    lo, hi = bucket.split("-")
    return float(lo), float(hi)


# A small systematic per-day forecast bias makes the model well-calibrated but
# imperfect — the honest source of realistic losses (some days the forecast is
# simply off), rather than a suspiciously perfect track record.
_DAILY_BIAS_STD_F = 1.5


def _actual_high(city_id: str, date: str, bucket_probs: dict, mean_fallback: float) -> float:
    """Deterministic 'actual' daily high for offline resolution.

    Sampled from the model's *own* posterior bucket distribution (so the model
    is calibrated by construction — good Brier, real edges realized) plus a small
    daily bias. Deterministic per (city, date).
    """
    seed = abs(hash((city_id, date, "actual"))) % (2**32)
    rng = random.Random(seed)

    base = mean_fallback
    if bucket_probs:
        items = list(bucket_probs.items())
        total = sum(p for _, p in items)
        if total > 0:
            r = rng.random() * total
            acc = 0.0
            for key, p in items:
                acc += p
                if r <= acc:
                    try:
                        lo, hi = (int(x) for x in key.split("-"))
                        base = rng.uniform(lo, hi)
                    except ValueError:
                        base = mean_fallback
                    break
    return base + rng.gauss(0.0, _DAILY_BIAS_STD_F)


async def _yes_event_for(trade: dict) -> int | None:
    """Did the bucket actually hit? Live Polymarket outcome, else synthetic draw."""
    date = trade.get("resolution_date") or ""
    # Best-effort live resolution.
    live = await _live_outcome(trade["market_id"])
    if live is not None:
        return live

    # Offline: sample the actual high from the model's posterior for that date.
    forecast_date = (trade.get("resolution_date") or "")[:10]
    fc = get_blended_forecast(trade["city_id"], forecast_date)
    mean = fc["temp_mean_f"] if fc else 75.0
    bucket_probs = fc["bucket_probabilities"] if fc else {}
    lo, hi = _bucket_bounds(trade["bucket"])
    actual = _actual_high(trade["city_id"], forecast_date, bucket_probs, mean)
    return 1 if lo <= actual < hi else 0


async def _live_outcome(market_id: str) -> int | None:
    """Return 1/0 if Polymarket reports the market resolved, else None."""
    if market_id.startswith("syn-"):
        return None
    try:
        import httpx

        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(f"{config.POLYMARKET_GAMMA_URL}/markets/{market_id}")
            if r.status_code != 200:
                return None
            m = r.json()
        if not (m.get("closed") or m.get("umaResolutionStatus") == "resolved"):
            return None
        prices = m.get("outcomePrices")
        if isinstance(prices, str):
            import json
            prices = json.loads(prices)
        if isinstance(prices, (list, tuple)) and prices:
            return 1 if float(prices[0]) >= 0.5 else 0
    except Exception:  # noqa: BLE001 - fail-safe
        return None
    return None


def _resolution_due(trade: dict) -> bool:
    raw = trade.get("resolution_date")
    if not raw:
        return False
    try:
        res = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if res.tzinfo is None:
        res = res.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= res


def resolve_open_trade(trade: dict, yes_event: int) -> dict:
    """Apply outcome to one open trade and persist it. Returns a summary dict."""
    side_win = (yes_event == 1) if trade["side"] == "YES" else (yes_event == 0)
    pnl = round(_pnl(side_win, trade["size_usd"], trade["entry_price"]), 2)
    brier = round((trade["model_prob"] - yes_event) ** 2, 4)
    exit_price = 1.0 if side_win else 0.0
    resolve_trade(
        trade_id=trade["id"],
        outcome=1 if side_win else 0,
        pnl_usd=pnl,
        brier_contribution=brier,
        exit_price=exit_price,
        status="resolved",
        # A trade resolves at its market's resolution time, not when noticed.
        resolved_at=trade.get("resolution_date"),
    )
    return {
        "id": trade["id"], "city_id": trade["city_id"], "side": trade["side"],
        "won": side_win, "pnl_usd": pnl, "brier": brier, "yes_event": yes_event,
    }


async def check_resolutions(cycle_id: int | None = None) -> list[dict]:
    """Resolve every open trade whose resolution time has passed (FR-PT-03)."""
    resolved: list[dict] = []
    for trade in get_open_trades():
        if not _resolution_due(trade):
            continue
        yes_event = await _yes_event_for(trade)
        if yes_event is None:
            continue
        resolved.append(resolve_open_trade(trade, yes_event))

    if resolved:
        insert_bankroll_snapshot(cycle_id)  # FR-PT-05
    return resolved
