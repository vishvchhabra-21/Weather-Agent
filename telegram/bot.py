"""
telegram/bot.py — Telegram alerts and command bot (bonus, FR-TG-01..05).

Implemented against the Telegram Bot HTTP API directly with httpx. This avoids a
dependency on the ``python-telegram-bot`` library, which would otherwise be
shadowed by this very package directory (``telegram``) when running from the
project root. Every function is a no-op unless both TELEGRAM_BOT_TOKEN and
TELEGRAM_CHAT_ID are configured (``config.telegram_enabled()``).

  * notify_trade       — alert when a paper trade is placed (FR-TG-01)
  * notify_resolution  — alert when a trade resolves (FR-TG-02)
  * daily_summary      — 23:00 UTC summary (FR-TG-03)
  * run_polling        — respond to /status (FR-TG-04)
  * notify_halt        — circuit-breaker HALT alert (FR-TG-05)

Run the command responder with:  python telegram/bot.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx

import config

_API = "https://api.telegram.org"


def _enabled() -> bool:
    return config.telegram_enabled()


def send_message(text: str) -> bool:
    """Send a Markdown message to the configured chat. Returns success."""
    if not _enabled():
        return False
    try:
        url = f"{_API}/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": config.TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }
        with httpx.Client(timeout=15) as client:
            r = client.post(url, json=payload)
            return r.status_code == 200
    except Exception as exc:  # noqa: BLE001 - alerts must never crash the agent
        print(f"[WARN] Telegram send failed: {exc}")
        return False


def notify_trade(city: dict, signal, trade: dict) -> None:
    """FR-TG-01: alert on trade placement."""
    send_message(
        f"🟢 *PAPER TRADE* — {city['flag']} {city['name']} ({city['station']})\n"
        f"`{signal.side}` on *{signal.bucket}°F*\n"
        f"Entry: {trade['entry_price']:.3f}  Size: ${trade['size_usd']:.2f}\n"
        f"Edge: {abs(signal.edge):.1%}  Model: {signal.side_prob:.1%}"
    )


def notify_resolution(result: dict, bankroll: float) -> None:
    """FR-TG-02: alert on trade resolution."""
    verdict = "✅ WIN" if result["won"] else "❌ LOSS"
    send_message(
        f"{verdict} — {result['city_id'].upper()} {result['side']}\n"
        f"P&L: ${result['pnl_usd']:+.2f}\n"
        f"Bankroll: ${bankroll:.2f}"
    )


def notify_halt(reason: str) -> None:
    """FR-TG-05: circuit-breaker HALT alert."""
    send_message(f"🛑 *CIRCUIT BREAKER TRIGGERED*\n{reason}")


def daily_summary() -> None:
    """FR-TG-03: 23:00 UTC daily summary."""
    from db import queries as q

    trades_today = [
        t for t in q.get_trades(limit=1000)
        if (t.get("placed_at") or "")[:10] == datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ]
    send_message(
        f"📊 *DAILY SUMMARY* {datetime.now(timezone.utc):%Y-%m-%d}\n"
        f"Trades placed today: {len(trades_today)}\n"
        f"Net P&L today: ${q.get_daily_pnl():+.2f}\n"
        f"Bankroll: ${q.get_bankroll():.2f}\n"
        f"Open positions: {len(q.get_open_trades())}"
    )


def _status_text() -> str:
    from agents.orchestrator import agent_state

    s = agent_state.to_dict()
    return (
        f"🤖 *CWT Weather Agent*\n"
        f"Running: {s['agent_running']}  Cycle: {s['cycle_number']}\n"
        f"Bankroll: ${s['bankroll']:.2f}  Equity: ${s['total_equity']:.2f}\n"
        f"Open positions: {s['open_positions_count']}\n"
        f"Next cycle: {s.get('next_cycle_at') or 'n/a'}"
    )


def run_polling() -> None:
    """FR-TG-04: long-poll getUpdates and reply to /status."""
    if not _enabled():
        print("[WARN] Telegram not configured (set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID).")
        return
    print("[INFO] Telegram command bot polling for /status …")
    offset = 0
    base = f"{_API}/bot{config.TELEGRAM_BOT_TOKEN}"
    while True:
        try:
            with httpx.Client(timeout=40) as client:
                r = client.get(f"{base}/getUpdates", params={"offset": offset, "timeout": 30})
                updates = r.json().get("result", [])
            for upd in updates:
                offset = upd["update_id"] + 1
                msg = (upd.get("message") or {}).get("text", "")
                if msg.startswith("/status"):
                    send_message(_status_text())
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] Telegram poll error: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    run_polling()
