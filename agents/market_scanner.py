"""
agents/market_scanner.py — Polymarket edge detection.

Implements FR-MS-01..06. For every market in a city (read back from the
``market_snapshots`` table, FR-MS-02) it:

  * computes the model probability of the contract's bucket by summing the 1°F
    sub-bucket probabilities of the blended forecast for that market's date;
  * computes the edge (FR-MS-03): ``edge = model_prob - yes_price`` (the canonical
    Edge = model − market_implied definition). A positive edge ⇒ BUY YES, a
    negative edge ⇒ BUY NO;
  * scores confidence (FR-MS-05): ``confidence = clamp(1 - std_f/10, 0, 1)``;
  * filters (FR-MS-06): an actionable SIGNAL needs ``abs(edge) ≥ MIN_EDGE_PCT``,
    the chosen side's win probability ``≥ MIN_MODEL_PROB``, and
    ``confidence ≥ CONFIDENCE_FLOOR``; everything else is tagged SKIP and logged.

A Signal carries the raw P(YES) in ``model_prob`` and the yes price in
``market_price`` so the risk engine can apply Kelly directly (it inverts both
internally for NO bets).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import config
from data.openmeteo import prob_in_range


@dataclass
class Signal:
    city_id: str
    market_id: str
    question: str
    bucket: str
    resolution_date: str
    side: str                 # "YES" or "NO"
    model_prob: float         # raw P(YES bucket)
    side_prob: float          # win probability of the chosen side
    market_price: float       # yes price (implied P(YES))
    edge: float               # signed: model_prob - yes_price
    confidence: float
    mean_f: float
    std_f: float
    hours_to_resolution: float
    status: str = "SIGNAL"    # "SIGNAL" or "SKIP"
    skip_reason: str = ""
    extras: dict = field(default_factory=dict)


def compute_edge(model_prob: float, yes_price: float) -> tuple[float, str]:
    """Return (edge_magnitude, side) for the better side of a binary market.

    edge_yes = model_prob - yes_price ; the NO side's edge is its mirror. The
    side with positive edge wins; the magnitude is what the MIN_EDGE filter uses.
    """
    yes_edge = model_prob - yes_price
    if yes_edge >= 0:
        return round(yes_edge, 4), "YES"
    return round(-yes_edge, 4), "NO"


def _bucket_bounds(bucket: str) -> tuple[float, float] | None:
    try:
        lo, hi = bucket.split("-")
        return float(lo), float(hi)
    except (ValueError, AttributeError):
        return None


def _resolution_passed(resolution_date: str) -> bool:
    try:
        res = datetime.fromisoformat(resolution_date)
    except (ValueError, TypeError):
        return False
    if res.tzinfo is None:
        res = res.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= res


async def scan_markets(city_id: str, forecast: dict, historical: bool = False) -> list[Signal]:
    """Evaluate every current market for a city; return all signals (SIGNAL+SKIP).

    ``historical=True`` (used by the history simulator) allows scoring markets
    whose resolution time is in the past, since the simulator intentionally
    backfills past-dated markets.
    """
    from db.queries import get_markets_for_city, market_already_traded  # avoid cycle

    by_date: dict[str, dict] = forecast.get("by_date", {})
    signals: list[Signal] = []

    for market in get_markets_for_city(city_id):
        bounds = _bucket_bounds(market["bucket"])
        if not bounds:
            continue
        lo, hi = bounds

        # Never (re)trade a market we already hold a position on; outside the
        # simulator, also skip markets whose resolution time has already passed.
        if market_already_traded(market["market_id"]):
            continue
        if not historical and _resolution_passed(market["resolution_date"]):
            continue

        date_key = market["resolution_date"][:10]
        dist = by_date.get(date_key)
        if dist is None:
            continue  # no forecast for this market's resolution date

        model_prob = prob_in_range(dist["bucket_probs"], lo, hi)
        yes_price = float(market["yes_price"])
        signed_edge = round(model_prob - yes_price, 4)
        edge_mag, side = compute_edge(model_prob, yes_price)
        side_prob = model_prob if side == "YES" else round(1.0 - model_prob, 4)
        std_f = dist["std_f"]
        confidence = round(max(0.0, min(1.0, 1.0 - std_f / 10.0)), 4)

        sig = Signal(
            city_id=city_id,
            market_id=market["market_id"],
            question=market["question"],
            bucket=market["bucket"],
            resolution_date=market["resolution_date"],
            side=side,
            model_prob=round(model_prob, 4),
            side_prob=round(side_prob, 4),
            market_price=round(yes_price, 4),
            edge=signed_edge,
            confidence=confidence,
            mean_f=dist["mean_f"],
            std_f=std_f,
            hours_to_resolution=dist["hours_to_resolution"],
        )

        # FR-MS-06 filters.
        if edge_mag < config.MIN_EDGE_PCT:
            sig.status = "SKIP"
            sig.skip_reason = f"edge {edge_mag:.1%} < {config.MIN_EDGE_PCT:.0%}"
        elif side_prob < config.MIN_MODEL_PROB:
            sig.status = "SKIP"
            sig.skip_reason = f"side prob {side_prob:.1%} < {config.MIN_MODEL_PROB:.0%}"
        elif confidence < config.CONFIDENCE_FLOOR:
            sig.status = "SKIP"
            sig.skip_reason = f"confidence {confidence:.1%} < {config.CONFIDENCE_FLOOR:.0%}"
        elif std_f > 3.0:
            # BR-06: ensemble disagreement too high to trade.
            sig.status = "SKIP"
            sig.skip_reason = f"ensemble std {std_f:.1f}°F > 3°F"

        signals.append(sig)

    return signals
