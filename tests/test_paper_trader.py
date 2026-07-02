"""Paper-trader P&L scenarios — WIN, LOSS, HEDGE (TR-03, ≥3 verified cases)."""
import pytest

import config
from agents.paper_trader import _pnl, resolve_open_trade
from db import queries as q

FEE = config.POLYMARKET_FEE  # 0.02


# ── Pure P&L formula (FR-PT-03) ──────────────────────────────────────────────
def test_pnl_win():
    # YES @ 0.64, $50: 50*(1-0.64) - 50*0.02 = 18 - 1 = 17.0
    assert _pnl(True, 50.0, 0.64) == pytest.approx(17.0)


def test_pnl_loss():
    # YES @ 0.64, $50 loses: -50 * 0.64 = -32.0
    assert _pnl(False, 50.0, 0.64) == pytest.approx(-32.0)


def test_fee_only_on_winners():
    win = _pnl(True, 100.0, 0.50)
    loss = _pnl(False, 100.0, 0.50)
    assert win == pytest.approx(100 * 0.5 - 100 * FEE)
    assert loss == pytest.approx(-50.0)  # no fee on a loss


# ── DB-integration: resolution updates bankroll + Brier ──────────────────────
def _insert_open_trade(side, entry_price, size, model_prob, bucket="74-77"):
    tid = q.insert_trade({
        "city_id": "nyc", "market_id": f"test-{side}-{entry_price}", "question": "test?",
        "bucket": bucket, "side": side, "entry_price": entry_price, "size_usd": size,
        "kelly_fraction": 0.04, "model_prob": model_prob, "market_price": 0.64,
        "edge": 0.14, "resolution_date": "2026-06-29T23:00:00+00:00", "status": "open",
    })
    return next(t for t in q.get_open_trades() if t["id"] == tid)


def test_win_increases_bankroll_and_scores_brier():
    b0 = q.get_bankroll()
    trade = _insert_open_trade("YES", 0.64, 50.0, model_prob=0.78)
    res = resolve_open_trade(trade, yes_event=1)  # bucket hit → YES wins
    assert res["won"] is True
    assert res["pnl_usd"] == pytest.approx(17.0)
    # Brier on the YES event vs raw model prob: (0.78 - 1)^2 = 0.0484
    assert res["brier"] == pytest.approx(0.0484, abs=1e-4)
    assert q.get_bankroll() == pytest.approx(b0 + 17.0)


def test_loss_decreases_bankroll():
    b0 = q.get_bankroll()
    trade = _insert_open_trade("YES", 0.64, 50.0, model_prob=0.78)
    res = resolve_open_trade(trade, yes_event=0)  # bucket missed → YES loses
    assert res["won"] is False
    assert res["pnl_usd"] == pytest.approx(-32.0)
    assert q.get_bankroll() == pytest.approx(b0 - 32.0)


def test_hedge_no_side_wins_when_bucket_misses():
    # A NO hedge: entry = 1 - yes. Bucket misses (yes_event=0) → NO wins.
    b0 = q.get_bankroll()
    trade = _insert_open_trade("NO", 0.40, 20.0, model_prob=0.60)
    res = resolve_open_trade(trade, yes_event=0)
    assert res["won"] is True
    # 20*(1-0.40) - 20*0.02 = 12 - 0.4 = 11.6
    assert res["pnl_usd"] == pytest.approx(11.6)
    # Brier uses the YES event: (0.60 - 0)^2 = 0.36
    assert res["brier"] == pytest.approx(0.36, abs=1e-4)
    assert q.get_bankroll() == pytest.approx(b0 + 11.6)
