import { City } from "../lib/api";
import { pct, pctSigned } from "../lib/format";
import { Bar, InfoTip, Sparkline } from "./primitives";
import { GLOSSARY } from "../lib/glossary";

// Deterministic decorative sparkline around the forecast high (visual only).
function sparkPoints(seed: string, center: number): number[] {
  let h = 0;
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const pts: number[] = [];
  for (let i = 0; i < 15; i++) {
    h = (h * 1103515245 + 12345) & 0x7fffffff;
    pts.push(center + ((h % 1000) / 1000 - 0.5) * 3);
  }
  return pts;
}

function statusMeta(status: string): { text: string; color: string; border: string } {
  if (status === "active")
    return { text: "● Actively trading", color: "#34d399", border: "border-primary/40" };
  if (status === "watch")
    return { text: "◎ Monitoring", color: "#fbbf24", border: "border-warning/30" };
  return { text: "○ Idle", color: "#918ea0", border: "border-border/70" };
}

export default function Cities({ cities }: { cities: City[] }) {
  return (
    <div className="pt-1">
      <div className="flex items-center gap-2 mb-3">
        <h1 className="font-display text-[20px] font-medium tracking-tight">Cities</h1>
        <InfoTip
          title="Cities"
          body="Each card is one weather market the agent watches. It compares its own forecast-based probability (model) against the market price to decide whether there's an edge worth trading."
        />
        <span className="ml-auto text-[12px] text-muted2 tnum">{cities.length} monitored</span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cities.map((c) => {
          const sm = statusMeta(c.status);
          const buy = c.signal.startsWith("BUY");
          const isYes = c.signal.includes("YES");
          const sigColor = !buy ? "#918ea0" : isYes ? "#34d399" : "#fbbf24";
          const mp = c.model_prob_best_bucket ?? 0;
          return (
            <div
              key={c.city_id}
              className={`bg-surface border ${sm.border} rounded-2xl shadow-glow p-4 flex flex-col gap-3`}
            >
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-display text-[15px] font-medium">{c.flag} {c.city_name}</div>
                  <div className="text-[11px] text-muted2 flex items-center gap-1">
                    {c.station} · station <InfoTip term="station" />
                  </div>
                </div>
                <span className="text-[11px] font-medium" style={{ color: sigColor }}>{c.signal}</span>
              </div>

              <div className="flex items-end justify-between">
                <div className="font-display text-[34px] font-medium leading-none tnum">
                  {c.forecast_temp_f != null ? `${Math.round(c.forecast_temp_f)}°` : "—"}
                  <span className="text-[13px] text-muted2">F</span>
                </div>
                <Sparkline points={sparkPoints(c.city_id, c.forecast_temp_f ?? 70)} color={sm.color} />
              </div>

              <div className="grid grid-cols-3 border border-border/70 rounded-xl text-center overflow-hidden">
                <Cell label="Model" info="modelProb" value={c.model_prob_best_bucket != null ? pct(c.model_prob_best_bucket, 0) : "—"} />
                <Cell label="Market" info="marketPrice" value={c.market_price != null ? pct(c.market_price, 0) : "—"} border />
                <Cell
                  label="Edge"
                  info="edge"
                  value={c.edge != null ? pctSigned(c.edge) : "—"}
                  color={(c.edge ?? 0) >= 0 ? "#34d399" : "#fb7185"}
                />
              </div>

              <div>
                <div className="text-[10px] text-muted2 mb-1 flex items-center gap-1 flex-wrap">
                  GFS 31-member ensemble <InfoTip term="ensemble" />
                  <span className="text-steel">·</span> σ {c.temp_std_f != null ? `${c.temp_std_f.toFixed(1)}°F` : "—"}
                  <InfoTip term="sigma" />
                  {c.best_bucket ? <><span className="text-steel">·</span> {c.best_bucket}°F</> : ""}
                </div>
                <div className="flex items-center gap-2 text-[12px]">
                  <Bar value={mp} width={120} color={sm.color} /> <span className="tnum">{pct(mp, 0)}</span>
                </div>
              </div>

              <div className="text-[11px] pt-2 border-t border-border/70 flex items-center gap-1" style={{ color: sm.color }}>
                {sm.text}
                <InfoTip term="cityStatus" />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Cell({
  label,
  value,
  color,
  border,
  info,
}: {
  label: string;
  value: string;
  color?: string;
  border?: boolean;
  info?: keyof typeof GLOSSARY;
}) {
  return (
    <div className={`py-1.5 ${border ? "border-x border-border/70" : ""}`}>
      <div className="text-[9px] text-muted2 uppercase tracking-wide flex items-center justify-center gap-0.5">
        {label}
        {info && <InfoTip term={info} />}
      </div>
      <div className="text-[12px] font-medium tnum mt-0.5" style={{ color: color ?? "#f4f0ff" }}>{value}</div>
    </div>
  );
}
