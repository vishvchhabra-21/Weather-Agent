"""
db/queries.py — every database read/write operation in one place.

Accounting model (paper trading)
--------------------------------
The headline ``bankroll`` is *derived*, never a mutable counter, so it can never
drift out of sync with the trade ledger:

    bankroll (realized equity) = STARTING_BANKROLL + sum(pnl_usd of resolved trades)

P&L per resolved trade (FR-PT-03):
    WIN  : pnl =  size_usd * (1 - entry_price) - size_usd * FEE
    LOSS : pnl = -size_usd * entry_price

Gross exposure (FR-RE-04) is the notional ``size_usd`` of all open trades.
Unrealized P&L marks open trades against the latest market snapshot.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import config
from db.schema import DB_LOCK, get_connection, init_db

# Make sure the schema exists the moment anyone imports the query layer.
init_db()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _rows(cursor: sqlite3.Cursor) -> list[dict]:
    return [dict(r) for r in cursor.fetchall()]


def _read(query: str, params: tuple = ()) -> list[dict]:
    """Run a read query and return a list of dicts. Never raises to the caller."""
    try:
        conn = get_connection()
        cur = conn.execute(query, params)
        return _rows(cur)
    except sqlite3.Error as exc:  # pragma: no cover - defensive
        print(f"[ERROR] DB read failed: {exc}")
        return []


def _write(query: str, params: tuple = ()) -> int | None:
    """Run a write query inside the lock+transaction. Returns lastrowid or None."""
    try:
        conn = get_connection()
        with DB_LOCK:
            cur = conn.execute(query, params)
            conn.commit()
            return cur.lastrowid
    except sqlite3.Error as exc:  # NFR-REL-04: log + continue, never crash
        print(f"[ERROR] DB write failed: {exc}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Weather snapshots
# ─────────────────────────────────────────────────────────────────────────────
def insert_weather_snapshot(
    city_id: str,
    forecast_for: str,
    model: str,
    temp_mean_f: float,
    temp_std_f: float,
    bucket_probabilities: dict,
) -> int | None:
    return _write(
        """INSERT INTO weather_snapshots
           (city_id, fetched_at, forecast_for, model, temp_mean_f, temp_std_f, bucket_probabilities)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (city_id, _now_iso(), forecast_for, model, float(temp_mean_f),
         float(temp_std_f), json.dumps(bucket_probabilities)),
    )


def get_latest_weather(city_id: str) -> dict | None:
    rows = _read(
        """SELECT * FROM weather_snapshots
           WHERE city_id = ? ORDER BY fetched_at DESC LIMIT 1""",
        (city_id,),
    )
    if not rows:
        return None
    row = rows[0]
    row["bucket_probabilities"] = json.loads(row["bucket_probabilities"])
    return row


def get_latest_blended(city_id: str) -> dict | None:
    """Most recent blended posterior snapshot for a city (any date)."""
    rows = _read(
        """SELECT * FROM weather_snapshots
           WHERE city_id = ? AND model = 'blended_posterior'
           ORDER BY fetched_at DESC LIMIT 1""",
        (city_id,),
    )
    if not rows:
        return None
    row = rows[0]
    row["bucket_probabilities"] = json.loads(row["bucket_probabilities"])
    return row


def get_blended_forecast(city_id: str, forecast_for: str) -> dict | None:
    """Latest blended posterior forecast for a city + date (used at resolution)."""
    rows = _read(
        """SELECT * FROM weather_snapshots
           WHERE city_id = ? AND forecast_for = ? AND model = 'blended_posterior'
           ORDER BY fetched_at DESC LIMIT 1""",
        (city_id, forecast_for),
    )
    if not rows:
        return None
    row = rows[0]
    row["bucket_probabilities"] = json.loads(row["bucket_probabilities"])
    return row


# ─────────────────────────────────────────────────────────────────────────────
# Market snapshots
# ─────────────────────────────────────────────────────────────────────────────
def insert_market_snapshot(m: dict) -> int | None:
    return _write(
        """INSERT INTO market_snapshots
           (city_id, market_id, question, bucket, resolution_date, fetched_at,
            yes_price, no_price, best_bid, best_ask, liquidity_usd, volume_24h_usd)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            m["city_id"], m["market_id"], m["question"], m["bucket"],
            m["resolution_date"], _now_iso(),
            float(m["yes_price"]), float(m["no_price"]),
            m.get("best_bid"), m.get("best_ask"),
            m.get("liquidity_usd"), m.get("volume_24h_usd"),
        ),
    )


def get_latest_market_snapshot(market_id: str) -> dict | None:
    rows = _read(
        """SELECT * FROM market_snapshots
           WHERE market_id = ? ORDER BY fetched_at DESC LIMIT 1""",
        (market_id,),
    )
    return rows[0] if rows else None


def get_markets_for_city(city_id: str) -> list[dict]:
    """Latest snapshot for each distinct market in a city."""
    return _read(
        """SELECT ms.* FROM market_snapshots ms
           JOIN (SELECT market_id, MAX(fetched_at) AS mx
                 FROM market_snapshots WHERE city_id = ? GROUP BY market_id) latest
             ON ms.market_id = latest.market_id AND ms.fetched_at = latest.mx
           WHERE ms.city_id = ?""",
        (city_id, city_id),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Trades
# ─────────────────────────────────────────────────────────────────────────────
def insert_trade(t: dict) -> int | None:
    return _write(
        """INSERT INTO trades
           (city_id, market_id, question, bucket, side, entry_price, size_usd,
            kelly_fraction, model_prob, market_price, edge, resolution_date, placed_at,
            llm_reasoning, status, confidence, hours_to_resolution, hedge_of)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            t["city_id"], t["market_id"], t["question"], t["bucket"], t["side"],
            float(t["entry_price"]), float(t["size_usd"]), float(t["kelly_fraction"]),
            float(t["model_prob"]), float(t["market_price"]), float(t["edge"]),
            t.get("resolution_date"), t.get("placed_at", _now_iso()), t.get("llm_reasoning"),
            t.get("status", "open"), t.get("confidence"),
            t.get("hours_to_resolution"), t.get("hedge_of"),
        ),
    )


def update_trade_reasoning(trade_id: int, reasoning: str) -> None:
    _write("UPDATE trades SET llm_reasoning = ? WHERE id = ?", (reasoning, trade_id))


def resolve_trade(
    trade_id: int,
    outcome: int,
    pnl_usd: float,
    brier_contribution: float,
    exit_price: float,
    status: str = "resolved",
    resolved_at: str | None = None,
) -> None:
    _write(
        """UPDATE trades
           SET status = ?, outcome = ?, pnl_usd = ?, brier_contribution = ?,
               exit_price = ?, resolved_at = ?
           WHERE id = ?""",
        (status, outcome, float(pnl_usd), float(brier_contribution),
         float(exit_price), resolved_at or _now_iso(), trade_id),
    )


def mark_trade_status(trade_id: int, status: str) -> None:
    _write("UPDATE trades SET status = ? WHERE id = ?", (status, trade_id))


def get_open_trades() -> list[dict]:
    return _read("SELECT * FROM trades WHERE status = 'open' ORDER BY placed_at DESC")


def get_resolved_trades() -> list[dict]:
    return _read(
        "SELECT * FROM trades WHERE status = 'resolved' ORDER BY resolved_at ASC"
    )


def get_trades(
    city: str | None = None, status: str | None = None, limit: int = 100
) -> list[dict]:
    clauses, params = [], []
    if city:
        clauses.append("city_id = ?")
        params.append(city)
    if status:
        clauses.append("status = ?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    return _read(
        f"SELECT * FROM trades{where} ORDER BY placed_at DESC LIMIT ?", tuple(params)
    )


def count_all_trades() -> int:
    rows = _read("SELECT COUNT(*) AS c FROM trades")
    return int(rows[0]["c"]) if rows else 0


def has_open_trade_for_market(market_id: str, side: str) -> bool:
    rows = _read(
        "SELECT id FROM trades WHERE market_id = ? AND side = ? AND status = 'open' LIMIT 1",
        (market_id, side),
    )
    return bool(rows)


def market_already_traded(market_id: str) -> bool:
    """True if any trade (open or resolved) already exists for this market."""
    rows = _read("SELECT id FROM trades WHERE market_id = ? LIMIT 1", (market_id,))
    return bool(rows)


# ─────────────────────────────────────────────────────────────────────────────
# Bankroll / exposure (derived from the trade ledger)
# ─────────────────────────────────────────────────────────────────────────────
def get_realized_pnl() -> float:
    rows = _read("SELECT COALESCE(SUM(pnl_usd), 0.0) AS p FROM trades WHERE status = 'resolved'")
    return float(rows[0]["p"]) if rows else 0.0


def get_bankroll() -> float:
    """Realized equity = starting bankroll + realized P&L (FR-PT-01)."""
    return round(config.STARTING_BANKROLL + get_realized_pnl(), 2)


def get_open_exposure() -> float:
    """Sum of notional size_usd across open trades (FR-RE-04)."""
    rows = _read("SELECT COALESCE(SUM(size_usd), 0.0) AS e FROM trades WHERE status = 'open'")
    return float(rows[0]["e"]) if rows else 0.0


def get_daily_pnl() -> float:
    """Realized P&L for trades resolved today (UTC) — circuit breaker input."""
    rows = _read(
        """SELECT COALESCE(SUM(pnl_usd), 0.0) AS p FROM trades
           WHERE status = 'resolved' AND substr(resolved_at, 1, 10) = ?""",
        (_today_utc(),),
    )
    return float(rows[0]["p"]) if rows else 0.0


def _unrealized_pnl(trade: dict, current_yes_price: float) -> float:
    """Mark an open trade to the latest market price."""
    size = trade["size_usd"]
    entry = trade["entry_price"]
    if trade["side"] == "YES":
        return size * (current_yes_price - entry)
    # NO side: our entry was on (1 - yes_price); current value tracks (1 - yes).
    return size * ((1.0 - current_yes_price) - entry)


def get_positions_with_pnl() -> list[dict]:
    """Open positions enriched with current price + unrealized P&L (DESIGN 3.2)."""
    from data.city_config import get_city  # local import avoids a cycle

    positions = []
    for t in get_open_trades():
        snap = get_latest_market_snapshot(t["market_id"])
        current_price = float(snap["yes_price"]) if snap else t["entry_price"]
        unreal = _unrealized_pnl(t, current_price)
        city = get_city(t["city_id"]) or {}
        positions.append({
            **t,
            "city_name": city.get("name", t["city_id"]),
            "flag": city.get("flag", ""),
            "current_price": round(current_price, 3),
            "unrealized_pnl": round(unreal, 2),
            "edge_at_entry": round(t["edge"], 3),
        })
    return positions


def get_open_positions_value() -> float:
    """Mark-to-market value of open positions (cost basis + unrealized)."""
    total = 0.0
    for p in get_positions_with_pnl():
        cost = p["size_usd"] * p["entry_price"]
        total += cost + p["unrealized_pnl"]
    return round(total, 2)


def get_open_pnl() -> float:
    return round(sum(p["unrealized_pnl"] for p in get_positions_with_pnl()), 2)


# ─────────────────────────────────────────────────────────────────────────────
# Agent cycles
# ─────────────────────────────────────────────────────────────────────────────
def insert_agent_cycle(cycle_number: int) -> int | None:
    return _write(
        "INSERT INTO agent_cycles (cycle_number, started_at) VALUES (?, ?)",
        (cycle_number, _now_iso()),
    )


def complete_agent_cycle(
    cycle_id: int,
    cities_scanned: int,
    markets_checked: int,
    signals_found: int,
    trades_placed: int,
    error: str | None = None,
) -> None:
    _write(
        """UPDATE agent_cycles
           SET completed_at = ?, cities_scanned = ?, markets_checked = ?,
               signals_found = ?, trades_placed = ?, error = ?
           WHERE id = ?""",
        (_now_iso(), cities_scanned, markets_checked, signals_found,
         trades_placed, error, cycle_id),
    )


def get_last_cycle() -> dict | None:
    rows = _read("SELECT * FROM agent_cycles ORDER BY id DESC LIMIT 1")
    return rows[0] if rows else None


def get_cycle_count() -> int:
    rows = _read("SELECT COUNT(*) AS c FROM agent_cycles")
    return int(rows[0]["c"]) if rows else 0


# ─────────────────────────────────────────────────────────────────────────────
# Bankroll snapshots
# ─────────────────────────────────────────────────────────────────────────────
def insert_bankroll_snapshot(cycle_id: int | None = None) -> int | None:
    bankroll = get_bankroll()
    open_val = get_open_positions_value()
    total_equity = round(bankroll + get_open_pnl(), 2)
    return _write(
        """INSERT INTO bankroll_snapshots
           (recorded_at, bankroll, open_positions_value, total_equity, cycle_id)
           VALUES (?, ?, ?, ?, ?)""",
        (_now_iso(), bankroll, open_val, total_equity, cycle_id),
    )


def get_bankroll_snapshots(days: int = 30) -> list[dict]:
    return _read(
        """SELECT recorded_at, bankroll, open_positions_value, total_equity
           FROM bankroll_snapshots
           WHERE recorded_at >= datetime('now', ?)
           ORDER BY recorded_at ASC""",
        (f"-{int(days)} days",),
    )


# ─────────────────────────────────────────────────────────────────────────────
# NWS grid-point cache (FR-NWS-02)
# ─────────────────────────────────────────────────────────────────────────────
def get_nws_gridpoint(city_id: str) -> dict | None:
    rows = _read("SELECT * FROM nws_gridpoints WHERE city_id = ?", (city_id,))
    return rows[0] if rows else None


def set_nws_gridpoint(city_id: str, forecast_url: str, forecast_hourly_url: str) -> None:
    _write(
        """INSERT INTO nws_gridpoints (city_id, forecast_url, forecast_hourly_url, cached_at)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(city_id) DO UPDATE SET
             forecast_url = excluded.forecast_url,
             forecast_hourly_url = excluded.forecast_hourly_url,
             cached_at = excluded.cached_at""",
        (city_id, forecast_url, forecast_hourly_url, _now_iso()),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Statistics (FR-PT-04)
# ─────────────────────────────────────────────────────────────────────────────
def _sharpe(returns: list[float]) -> float:
    """Sharpe-style ratio of per-trade returns (mean / std). 0 if undefined."""
    n = len(returns)
    if n < 2:
        return 0.0
    mean = sum(returns) / n
    var = sum((r - mean) ** 2 for r in returns) / (n - 1)
    std = var ** 0.5
    if std == 0:
        return 0.0
    return round(mean / std, 3)


def _max_drawdown(equity_curve: list[float]) -> float:
    """Largest peak-to-trough drop as a fraction of the peak."""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for v in equity_curve:
        peak = max(peak, v)
        if peak > 0:
            dd = (peak - v) / peak
            max_dd = max(max_dd, dd)
    return round(max_dd, 4)


def compute_stats() -> dict:
    """Overall + per-city win rate, ROI, Sharpe, Brier, drawdown (FR-PT-04)."""
    resolved = get_resolved_trades()
    starting = config.STARTING_BANKROLL

    def _agg(trades: list[dict]) -> dict:
        n = len(trades)
        wins = sum(1 for t in trades if t["outcome"] == 1)
        pnl = sum(t["pnl_usd"] or 0.0 for t in trades)
        returns = [
            (t["pnl_usd"] or 0.0) / t["size_usd"] for t in trades if t["size_usd"]
        ]
        briers = [t["brier_contribution"] for t in trades if t["brier_contribution"] is not None]
        edges = [abs(t["edge"]) for t in trades]
        equity, running = [], starting
        for t in trades:
            running += t["pnl_usd"] or 0.0
            equity.append(running)
        return {
            "total_trades": n,
            "wins": wins,
            "losses": n - wins,
            "win_rate": round(wins / n, 4) if n else 0.0,
            "roi": round(pnl / starting, 4) if starting else 0.0,
            "pnl_usd": round(pnl, 2),
            "sharpe_ratio": _sharpe(returns),
            "avg_brier_score": round(sum(briers) / len(briers), 4) if briers else 0.0,
            "avg_edge": round(sum(edges) / len(edges), 4) if edges else 0.0,
            "max_drawdown_pct": _max_drawdown(equity),
        }

    overall = _agg(resolved)
    overall["bankroll"] = get_bankroll()
    overall["starting_bankroll"] = starting

    by_city: dict[str, dict] = {}
    cities = sorted({t["city_id"] for t in resolved})
    for cid in cities:
        by_city[cid] = _agg([t for t in resolved if t["city_id"] == cid])

    return {"overall": overall, "by_city": by_city}
