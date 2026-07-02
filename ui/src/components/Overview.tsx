import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BankrollPoint, City, Stats, Status } from "../lib/api";
import { pct, pctSigned, num, usd, usdSigned } from "../lib/format";
import { Card, Dot, Gauge, InfoTip, KPICard } from "./primitives";

const SOURCES: [string, string, "ACT" | "SYN"][] = [
  ["Hermes agent", "orchestrator", "ACT"],
  ["OpenRouter LLM", "reasoning", "ACT"],
  ["Open-Meteo", "global model", "SYN"],
  ["NOAA / NWS", "local (US)", "SYN"],
  ["Apify scrapers", "local (intl)", "SYN"],
  ["Polymarket Gamma", "market prices", "SYN"],
  ["Paper trader", "execution", "ACT"],
];

export default function Overview({
  status,
  stats,
  bankroll,
  cities,
}: {
  status: Status | null;
  stats: Stats | null;
  bankroll: BankrollPoint[];
  cities: City[];
}) {
  const o = stats?.overall;
  const chartData = bankroll.map((b, i) => ({ i, equity: b.total_equity }));
  const pnl = (status?.bankroll ?? 1000) - (status?.starting_bankroll ?? 1000);

  return (
    <div className="flex flex-col gap-4">
      {/* PAGE INTRO */}
      <div className="flex items-baseline justify-between gap-3 flex-wrap pt-1">
        <h1 className="font-display text-[20px] font-medium tracking-tight flex items-center gap-2">
          Trading overview
          <InfoTip
            title="What am I looking at?"
            body="A live view of the paper-trading agent: how the virtual bankroll is doing, how much risk is on, and the current signal for every city it watches. Hover any ⓘ for a plain-English explanation."
          />
        </h1>
        <span className="text-[12px] text-muted2">
          Paper trading · virtual $1,000 start · no real funds
        </span>
      </div>

      {/* KPI ROW */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <KPICard
          label="Bankroll"
          info="bankroll"
          value={usd(status?.bankroll)}
          sub={`${pctSigned(pnl / (status?.starting_bankroll ?? 1000))} since start`}
        />
        <KPICard
          label="Open P&L"
          info="openPnl"
          value={usdSigned(status?.open_pnl)}
          sub={`${status?.open_positions_count ?? 0} open positions`}
          color={(status?.open_pnl ?? 0) >= 0 ? "#34d399" : "#fb7185"}
        />
        <KPICard
          label="Exposure"
          info="exposure"
          value={pct(status?.exposure_pct)}
          sub={`${usd(status?.exposure_usd)} of ${usd(status?.bankroll)}`}
          color={(status?.exposure_pct ?? 0) > 0.35 ? "#fbbf24" : "#f4f0ff"}
        />
        <KPICard
          label="Win rate"
          info="winRate"
          value={pct(o?.win_rate)}
          sub={`${o?.total_trades ?? 0} resolved`}
          color="#34d399"
        />
        <KPICard label="Brier score" info="brier" value={num(o?.avg_brier_score, 3)} sub="lower is better" />
        <KPICard label="Sharpe" info="sharpe" value={num(o?.sharpe_ratio, 2)} sub="return per unit risk" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.6fr_0.75fr_1fr] gap-4">
        {/* EQUITY CHART */}
        <Card className="p-4">
          <div className="flex items-baseline justify-between mb-3">
            <span className="font-display text-[14px] font-medium flex items-center gap-1.5">
              Cumulative equity <span className="text-muted2 text-[12px] font-sans">· 30 days</span>
              <InfoTip term="cumulativeEquity" />
            </span>
            <span className="text-[12px] text-muted2 tnum">
              {usdSigned(pnl)} · {pctSigned(o?.total_roi)} ROI · {status?.cycle_number ?? 0} cycles
            </span>
          </div>
          <div style={{ height: 168 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
                <defs>
                  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#9382ff" stopOpacity={0.45} />
                    <stop offset="100%" stopColor="#9382ff" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(147,130,255,0.09)" />
                <XAxis dataKey="i" tick={{ fill: "#918ea0", fontSize: 10 }} tickLine={false} axisLine={{ stroke: "#241d44" }} />
                <YAxis domain={["auto", "auto"]} tick={{ fill: "#918ea0", fontSize: 10 }} tickLine={false} axisLine={false} width={48} />
                <Tooltip
                  contentStyle={{ background: "#10093a", border: "1px solid #241d44", borderRadius: 12, fontSize: 12, color: "#f4f0ff" }}
                  labelStyle={{ color: "#918ea0" }}
                  formatter={(v: number) => [usd(v), "equity"]}
                />
                <Area type="monotone" dataKey="equity" stroke="#9382ff" strokeWidth={2} fill="url(#g)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="text-[11px] text-muted2 mt-2 flex items-center gap-1.5">
            Max drawdown {pct(o?.max_drawdown_pct)} <InfoTip term="maxDrawdown" />
            <span className="text-steel">·</span> circuit breaker at −10%
            <InfoTip term="circuitBreaker" />
          </div>
        </Card>

        {/* RISK GAUGES */}
        <Card className="p-4 flex flex-col items-center gap-3">
          <div className="text-[12px] uppercase tracking-wide text-muted2 self-start flex items-center gap-1.5">
            Risk engine
            <InfoTip
              title="Risk engine"
              body="Sizes every bet with fractional Kelly and enforces hard safety limits: a per-trade cap, a total-exposure cap, and a daily circuit breaker."
            />
          </div>
          <div className="flex items-start justify-around w-full gap-1">
            <Gauge value={(status?.exposure_pct ?? 0) / 0.4} label="Exposure" info="exposure" color="#fbbf24" />
            <Gauge value={o?.win_rate ?? 0} label="Win rate" info="winRate" color="#34d399" />
            <Gauge value={(o?.avg_edge ?? 0) / 0.3} label="Avg edge" info="edge" color="#9cb2ff" />
          </div>
          <div className="text-[11px] text-muted grid grid-cols-2 gap-x-4 gap-y-1.5 self-stretch pt-2 border-t border-border/70">
            <span className="flex items-center gap-1">Kelly 20% <InfoTip term="kelly" /></span>
            <span className="flex items-center gap-1">Max bet 5% <InfoTip term="maxBet" /></span>
            <span className="flex items-center gap-1">Exp. cap 40% <InfoTip term="exposureCap" /></span>
            <span className="flex items-center gap-1">Breaker −10% <InfoTip term="circuitBreaker" /></span>
          </div>
        </Card>

        {/* AGENT STATUS */}
        <Card className="p-4">
          <div className="text-[12px] uppercase tracking-wide text-muted2 mb-3">Agent &amp; data feeds</div>
          <div className="flex flex-col gap-2">
            {SOURCES.map(([name, role, st]) => (
              <div key={name} className="flex items-center justify-between text-[12px]">
                <span className="text-text">
                  {name} <span className="text-muted2 text-[11px]">· {role}</span>
                </span>
                <Dot pulse color={st === "SYN" ? "#9cb2ff" : "#34d399"} />
              </div>
            ))}
            <div className="flex items-center justify-between text-[12px]">
              <span className="text-text">
                Telegram bot <span className="text-muted2 text-[11px]">· alerts</span>
              </span>
              <Dot color="#54525f" />
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-border/70">
            <div className="text-[11px] text-muted2 mb-1 flex items-center gap-1.5">
              Latest LLM reasoning <InfoTip term="llm" />
            </div>
            <div className="text-[12px] text-llm leading-relaxed line-clamp-4">
              {status?.last_llm_reasoning ? `“${status.last_llm_reasoning.slice(0, 200)}…”` : "—"}
            </div>
          </div>
        </Card>
      </div>

      {/* CITY SIGNAL STRIP */}
      <Card className="p-4">
        <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
          <span className="text-[12px] uppercase tracking-wide text-muted2 flex items-center gap-1.5">
            Live city signals <InfoTip term="signal" />
          </span>
          <span className="flex items-center gap-3 text-[11px] text-muted2">
            <span className="flex items-center gap-1">MDL model <InfoTip term="modelProb" /></span>
            <span className="flex items-center gap-1">MKT market <InfoTip term="marketPrice" /></span>
            <span className="flex items-center gap-1">EDG edge <InfoTip term="edge" /></span>
          </span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
          {cities.map((c) => {
            const buy = c.signal.startsWith("BUY");
            const isYes = c.signal.includes("YES");
            const sigColor = !buy ? "#918ea0" : isYes ? "#34d399" : "#fbbf24";
            const border =
              c.status === "active"
                ? "border-primary/40"
                : c.status === "watch"
                ? "border-warning/30"
                : "border-border/70";
            return (
              <div key={c.city_id} className={`border rounded-xl p-2.5 bg-surface2/40 ${border}`}>
                <div className="text-[12px] truncate">{c.flag} {c.station}</div>
                <div className="text-[11px] font-medium mt-0.5" style={{ color: sigColor }}>
                  {c.signal}
                </div>
                <div className="font-display text-[18px] font-medium leading-tight mt-1 tnum">
                  {c.forecast_temp_f != null ? `${Math.round(c.forecast_temp_f)}°` : "—"}
                </div>
                <div className="text-[10px] text-muted2 tnum mt-1">MDL {c.model_prob_best_bucket != null ? pct(c.model_prob_best_bucket, 0) : "—"}</div>
                <div className="text-[10px] text-muted2 tnum">MKT {c.market_price != null ? pct(c.market_price, 0) : "—"}</div>
                <div className="text-[10px] tnum" style={{ color: (c.edge ?? 0) >= 0 ? "#34d399" : "#fb7185" }}>
                  EDG {c.edge != null ? pctSigned(c.edge) : "—"}
                </div>
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
