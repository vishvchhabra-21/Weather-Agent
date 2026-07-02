"""Tests for the risk engine: exposure cap, circuit breaker, hedging (TR-01/03)."""
import agents.risk_engine as re
from agents.risk_engine import circuit_breaker_active, evaluate_hedge, evaluate_trade


def _patch(monkeypatch, bankroll=1000.0, exposure=0.0, daily_pnl=0.0):
    monkeypatch.setattr(re, "get_bankroll", lambda: bankroll)
    monkeypatch.setattr(re, "get_open_exposure", lambda: exposure)
    monkeypatch.setattr(re, "get_daily_pnl", lambda: daily_pnl)


def test_circuit_breaker_trips_past_threshold(monkeypatch):
    _patch(monkeypatch, bankroll=1000.0, daily_pnl=-120.0)  # -12% < -10%
    assert circuit_breaker_active() is True


def test_circuit_breaker_quiet_within_threshold(monkeypatch):
    _patch(monkeypatch, bankroll=1000.0, daily_pnl=-50.0)  # -5%
    assert circuit_breaker_active() is False


def test_evaluate_trade_halts_on_circuit_breaker(monkeypatch):
    _patch(monkeypatch, bankroll=1000.0, daily_pnl=-150.0)
    d = evaluate_trade(model_prob=0.80, market_price=0.60, side="YES")
    assert d.approved is False
    assert d.halted is True
    assert "CIRCUIT BREAKER" in d.reason


def test_exposure_cap_rejects_over_limit(monkeypatch):
    # Already 39% exposed; a new ~$50 (5%) trade would exceed the 40% cap.
    _patch(monkeypatch, bankroll=1000.0, exposure=390.0)
    d = evaluate_trade(model_prob=0.85, market_price=0.55, side="YES")
    assert d.approved is False
    assert "EXPOSURE LIMIT" in d.reason


def test_normal_trade_approved_within_limits(monkeypatch):
    _patch(monkeypatch, bankroll=1000.0, exposure=0.0)
    d = evaluate_trade(model_prob=0.80, market_price=0.60, side="YES")
    assert d.approved is True
    assert d.size_usd > 0
    # Hard cap: never more than MAX_BET_PCT (5%) of bankroll.
    assert d.size_usd <= 0.05 * 1000.0 + 1e-9


def test_size_respects_minimum(monkeypatch):
    _patch(monkeypatch, bankroll=1000.0)
    d = evaluate_trade(model_prob=0.66, market_price=0.65, side="YES")
    if d.approved:
        assert d.size_usd >= 0.50


def test_hedge_triggers_on_adverse_yes_shift():
    trade = {"side": "YES", "size_usd": 50.0, "model_prob": 0.80}
    decision = evaluate_hedge(trade, new_model_prob=0.60)  # dropped 0.20 > 0.15
    assert decision.hedge is True
    assert decision.side == "NO"
    assert decision.size_usd > 0


def test_no_hedge_on_small_shift():
    trade = {"side": "YES", "size_usd": 50.0, "model_prob": 0.80}
    decision = evaluate_hedge(trade, new_model_prob=0.74)  # only 0.06
    assert decision.hedge is False


def test_no_hedge_on_favorable_shift():
    # YES position getting MORE likely needs no hedge.
    trade = {"side": "YES", "size_usd": 50.0, "model_prob": 0.70}
    decision = evaluate_hedge(trade, new_model_prob=0.90)
    assert decision.hedge is False
