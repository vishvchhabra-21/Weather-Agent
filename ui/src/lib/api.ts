import { useCallback, useEffect, useRef, useState } from "react";

// FastAPI backend base URL (FR-API-01).
export const API_BASE = "http://localhost:8000";

// ── Response types ───────────────────────────────────────────────────────────
export interface Status {
  agent_running: boolean;
  cycle_number: number;
  last_cycle_at: string | null;
  next_cycle_at: string | null;
  bankroll: number;
  starting_bankroll: number;
  open_positions_count: number;
  open_pnl: number;
  total_equity: number;
  exposure_usd: number;
  exposure_pct: number;
  circuit_breaker_active: boolean;
  daily_pnl: number;
  cities_monitored: number;
  interval_minutes: number;
  last_llm_reasoning: string | null;
}

export interface Position {
  id: number;
  city_id: string;
  city_name: string;
  flag: string;
  question: string;
  bucket: string;
  side: string;
  entry_price: number;
  current_price: number;
  size_usd: number;
  kelly_fraction: number;
  model_prob: number;
  edge_at_entry: number;
  unrealized_pnl: number;
  hours_to_resolution: number | null;
  placed_at: string;
  is_hedge: boolean;
  llm_reasoning: string | null;
}

export interface Trade {
  id: number;
  city_id: string;
  city_name: string;
  flag: string;
  bucket: string;
  side: string;
  size_usd: number;
  edge: number;
  status: string;
  badge: string;
  pnl_usd: number | null;
  placed_at: string;
  entry_price: number;
  is_hedge: boolean;
}

export interface City {
  city_id: string;
  city_name: string;
  station: string;
  flag: string;
  country: string;
  note: string;
  forecast_temp_f: number | null;
  temp_std_f: number | null;
  model_prob_best_bucket: number | null;
  best_bucket: string | null;
  market_price: number | null;
  edge: number | null;
  signal: string;
  status: string;
  last_updated: string | null;
}

export interface Stats {
  overall: {
    total_trades: number;
    win_rate: number;
    total_roi: number;
    sharpe_ratio: number;
    avg_brier_score: number;
    max_drawdown_pct: number;
    avg_edge: number;
    bankroll: number;
    wins: number;
    losses: number;
  };
  by_city: Record<
    string,
    { win_rate: number; total_trades: number; roi: number; brier: number; avg_edge: number }
  >;
}

export interface BankrollPoint {
  recorded_at: string;
  bankroll: number;
  open_positions_value: number;
  total_equity: number;
}

export interface LogLine {
  time: string;
  level: string;
  msg: string;
  ts: string;
}

// ── Fetch helpers ────────────────────────────────────────────────────────────
async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(`${API_BASE}${path}`);
  if (!r.ok) throw new Error(`${path} → ${r.status}`);
  return (await r.json()) as T;
}

export const api = {
  status: () => getJSON<Status>("/status"),
  positions: () => getJSON<Position[]>("/positions"),
  trades: () => getJSON<Trade[]>("/trades?limit=100"),
  cities: () => getJSON<City[]>("/cities"),
  stats: () => getJSON<Stats>("/stats"),
  bankroll: () => getJSON<BankrollPoint[]>("/bankroll?days=30"),
  log: (n = 100) => getJSON<LogLine[]>(`/log?n=${n}`),
  apifyActors: () => getJSON<{ actors: string[]; count: number }>("/apify-actors"),
  start: () => fetch(`${API_BASE}/agent/start`, { method: "POST" }).then((r) => r.json()),
  stop: () => fetch(`${API_BASE}/agent/stop`, { method: "POST" }).then((r) => r.json()),
};

// ── Polling hook (DESIGN §5.3; FR-UI-06) ────────────────────────────────────
export function usePoll<T>(fetcher: () => Promise<T>, intervalMs = 30_000) {
  const [data, setData] = useState<T | null>(null);
  const [online, setOnline] = useState<boolean>(false);
  const saved = useRef(fetcher);
  saved.current = fetcher;

  const tick = useCallback(async () => {
    try {
      const d = await saved.current();
      setData(d);
      setOnline(true);
    } catch {
      setOnline(false); // API not running yet — keep last data, stay silent
    }
  }, []);

  useEffect(() => {
    tick();
    const id = setInterval(tick, intervalMs);
    return () => clearInterval(id);
  }, [tick, intervalMs]);

  return { data, online, refresh: tick };
}
