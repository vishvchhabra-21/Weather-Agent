"""
db/schema.py — SQLite table definitions, connection management, migrations.

The system uses a single shared SQLite connection opened with
``check_same_thread=False`` (PROMPT_CYCLE Detail 7) because FastAPI serves
requests on a thread pool while the agent loop runs on its own thread. All
*writes* are serialized through ``DB_LOCK`` so concurrent threads never corrupt
a transaction (NFR-REL-04).

Five business tables are defined per SRS FR-DB-01, plus a small
``nws_gridpoints`` cache table required by FR-NWS-02 (grid-point URLs are cached
to avoid repeated NWS resolution calls).
"""
from __future__ import annotations

import sqlite3
import threading

import config

# Re-entrant lock guarding every write transaction.
DB_LOCK = threading.RLock()

_CONN: sqlite3.Connection | None = None

SCHEMA_SQL = """
-- Weather forecast snapshots ------------------------------------------------
CREATE TABLE IF NOT EXISTS weather_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    fetched_at TEXT NOT NULL,            -- ISO 8601 UTC timestamp
    forecast_for TEXT NOT NULL,          -- ISO 8601 date (YYYY-MM-DD)
    model TEXT NOT NULL,                 -- "gfs_ensemble" | "ecmwf" | "nws" | "apify_blend"
    temp_mean_f REAL NOT NULL,
    temp_std_f REAL NOT NULL,            -- ensemble standard deviation
    bucket_probabilities TEXT NOT NULL   -- JSON: {"72-73": 0.04, "73-74": 0.18, ...}
);
CREATE INDEX IF NOT EXISTS idx_weather_city_time
    ON weather_snapshots (city_id, fetched_at DESC);

-- Polymarket market snapshots ------------------------------------------------
CREATE TABLE IF NOT EXISTS market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    market_id TEXT NOT NULL,             -- Polymarket condition_id
    question TEXT NOT NULL,
    bucket TEXT NOT NULL,                -- e.g. "74-75"
    resolution_date TEXT NOT NULL,       -- ISO 8601
    fetched_at TEXT NOT NULL,
    yes_price REAL NOT NULL,
    no_price REAL NOT NULL,
    best_bid REAL,
    best_ask REAL,
    liquidity_usd REAL,
    volume_24h_usd REAL
);
CREATE INDEX IF NOT EXISTS idx_market_city_time
    ON market_snapshots (city_id, fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_market_id_time
    ON market_snapshots (market_id, fetched_at DESC);

-- Trade records --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id TEXT NOT NULL,
    market_id TEXT NOT NULL,
    question TEXT NOT NULL,
    bucket TEXT NOT NULL,
    side TEXT NOT NULL,                  -- "YES" or "NO"
    entry_price REAL NOT NULL,
    size_usd REAL NOT NULL,
    kelly_fraction REAL NOT NULL,
    model_prob REAL NOT NULL,
    market_price REAL NOT NULL,
    edge REAL NOT NULL,
    resolution_date TEXT,                -- ISO 8601 market resolution time
    placed_at TEXT NOT NULL,
    llm_reasoning TEXT,
    status TEXT NOT NULL DEFAULT 'open', -- 'open' | 'resolved' | 'hedged' | 'expired'
    exit_price REAL,
    resolved_at TEXT,
    pnl_usd REAL,
    outcome INTEGER,                     -- 1 = WIN, 0 = LOSS, NULL = unresolved
    brier_contribution REAL,            -- (model_prob - outcome)^2
    confidence REAL,
    hours_to_resolution REAL,
    hedge_of INTEGER                     -- trade id this trade hedges, if any
);
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades (status);
CREATE INDEX IF NOT EXISTS idx_trades_city ON trades (city_id);

-- Agent cycle log ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agent_cycles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_number INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    cities_scanned INTEGER DEFAULT 0,
    markets_checked INTEGER DEFAULT 0,
    signals_found INTEGER DEFAULT 0,
    trades_placed INTEGER DEFAULT 0,
    error TEXT
);

-- Bankroll snapshots (for P&L charting) --------------------------------------
CREATE TABLE IF NOT EXISTS bankroll_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    bankroll REAL NOT NULL,
    open_positions_value REAL NOT NULL,
    total_equity REAL NOT NULL,
    cycle_id INTEGER REFERENCES agent_cycles(id)
);
CREATE INDEX IF NOT EXISTS idx_bankroll_time ON bankroll_snapshots (recorded_at ASC);

-- NWS grid-point cache (FR-NWS-02) -------------------------------------------
CREATE TABLE IF NOT EXISTS nws_gridpoints (
    city_id TEXT PRIMARY KEY,
    forecast_url TEXT NOT NULL,
    forecast_hourly_url TEXT NOT NULL,
    cached_at TEXT NOT NULL
);
"""


def get_connection() -> sqlite3.Connection:
    """Return the process-wide SQLite connection, creating it on first use."""
    global _CONN
    if _CONN is None:
        _CONN = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _CONN.row_factory = sqlite3.Row
        # WAL gives better concurrent read/write behaviour for the API + agent.
        _CONN.execute("PRAGMA journal_mode=WAL")
        _CONN.execute("PRAGMA busy_timeout=5000")
    return _CONN


def init_db() -> sqlite3.Connection:
    """Create all tables if they do not already exist. Idempotent."""
    conn = get_connection()
    with DB_LOCK:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return conn


if __name__ == "__main__":
    init_db()
    print(f"Initialized SQLite schema at {config.DB_PATH} (5 business tables + nws cache).")
