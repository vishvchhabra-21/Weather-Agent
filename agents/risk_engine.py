"""
agents/risk_engine.py — Kelly sizing, exposure limits, circuit breaker, hedging.

Implements FR-RE-01..07. The Kelly formula is the exact binary-market form
(RULE 5 — no approximation):

    b = (1 - price) / price        # net odds on a YES bet
    f* = (b·p − q) / b             # full Kelly, clamped at 0

Sizing applies fractional Kelly, the per-trade cap, a $0.50 floor, a gross
exposure cap, and a daily-drawdown circuit breaker before approving a trade.
Hedging (DESIGN §2.5) opens an opposite-side paper trade when the model
probability for an open position shifts adversely by more than the trigger.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import config
from db.queries import get_bankroll, get_daily_pnl, get_open_exposure


@dataclass
class RiskDecision:
    approved: bool
    size_usd: float
    kelly_fraction: float
    full_kelly: float
    reason: str
    halted: bool = False
    hedge_trades: list = field(default_factory=list)


def kelly_fraction(p: float, price: float) -> float:
    """Full Kelly fraction for a binary prediction market (RULE 5 / FR-RE-01)."""
    if price <= 0.0 or price >= 1.0:
        return 0.0
    b = (1.0 - price) / price  # net odds
    q = 1.0 - p
    f = (b * p - q) / b
    return max(0.0, f)


def circuit_breaker_active() -> bool:
    """True if today's realized drawdown breached the circuit breaker (BR-05)."""
    bankroll = get_bankroll()
    if bankroll <= 0:
        return False
    return (get_daily_pnl() / bankroll) < -config.CIRCUIT_BREAKER_PCT


def evaluate_trade(model_prob: float, market_price: float, side: str) -> RiskDecision:
    """Approve/size a trade. ``model_prob``=P(YES bucket), ``market_price``=yes price."""
    bankroll = get_bankroll()
    current_exposure = get_open_exposure()
    daily_pnl = get_daily_pnl()

    # Circuit breaker (FR-RE-05 / BR-05).
    if bankroll > 0 and (daily_pnl / bankroll) < -config.CIRCUIT_BREAKER_PCT:
        return RiskDecision(
            approved=False, size_usd=0.0, kelly_fraction=0.0, full_kelly=0.0,
            halted=True,
            reason=(f"CIRCUIT BREAKER: daily P&L ${daily_pnl:.2f} exceeds "
                    f"-{config.CIRCUIT_BREAKER_PCT*100:.0f}% of ${bankroll:.2f}"),
        )

    # Full Kelly (NO side inverts both probability and price).
    if side == "YES":
        fk = kelly_fraction(model_prob, market_price)
    else:
        fk = kelly_fraction(1.0 - model_prob, 1.0 - market_price)

    fractional_kelly = fk * config.KELLY_FRACTION
    raw_size = fractional_kelly * bankroll

    # Hard caps (FR-RE-03).
    capped_size = min(raw_size, config.MAX_BET_PCT * bankroll)
    final_size = max(capped_size, 0.50)

    # Gross exposure cap (FR-RE-04).
    if bankroll > 0 and (current_exposure + final_size) / bankroll > config.MAX_GROSS_EXPOSURE_PCT:
        projected = (current_exposure + final_size) / bankroll * 100
        return RiskDecision(
            approved=False, size_usd=0.0, kelly_fraction=round(fractional_kelly, 4),
            full_kelly=round(fk, 4),
            reason=(f"EXPOSURE LIMIT: adding ${final_size:.2f} → {projected:.1f}% "
                    f"> {config.MAX_GROSS_EXPOSURE_PCT*100:.0f}%"),
        )

    if fk <= 0:
        return RiskDecision(
            approved=False, size_usd=0.0, kelly_fraction=0.0, full_kelly=0.0,
            reason="Kelly fraction is zero — no positive expected value",
        )

    return RiskDecision(
        approved=True,
        size_usd=round(final_size, 2),
        kelly_fraction=round(fractional_kelly, 4),
        full_kelly=round(fk, 4),
        reason=(f"Kelly={fk:.3f}, fractional={fractional_kelly:.3f}, "
                f"size=${final_size:.2f}"),
    )


@dataclass
class HedgeDecision:
    hedge: bool
    side: str = ""
    size_usd: float = 0.0
    price: float = 0.0
    reason: str = ""


def evaluate_hedge(
    open_trade: dict, new_model_prob: float, threshold: float | None = None
) -> HedgeDecision:
    """Decide whether an open position needs an opposite-side hedge (FR-RE-06)."""
    threshold = config.HEDGE_TRIGGER_DELTA if threshold is None else threshold
    entry_prob = open_trade["model_prob"]
    delta = abs(new_model_prob - entry_prob)
    if delta < threshold:
        return HedgeDecision(hedge=False)

    side = open_trade["side"]
    size = open_trade["size_usd"]

    # Only hedge adverse moves.
    if side == "YES" and new_model_prob < entry_prob:
        return HedgeDecision(
            hedge=True, side="NO", price=round(1.0 - new_model_prob, 4),
            size_usd=round(delta * size, 2),
            reason=f"YES position weakened: model {entry_prob:.2f}→{new_model_prob:.2f}",
        )
    if side == "NO" and new_model_prob > entry_prob:
        return HedgeDecision(
            hedge=True, side="YES", price=round(new_model_prob, 4),
            size_usd=round(delta * size, 2),
            reason=f"NO position weakened: model {entry_prob:.2f}→{new_model_prob:.2f}",
        )
    return HedgeDecision(hedge=False)
