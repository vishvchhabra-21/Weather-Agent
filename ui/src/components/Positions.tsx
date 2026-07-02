import { Position, Trade } from "../lib/api";
import { pct, price, usd, usdSigned } from "../lib/format";
import { Badge, Bar, Card, Dot, InfoTip } from "./primitives";
import { GLOSSARY } from "../lib/glossary";

const BADGE_COLORS: Record<string, string> = {
  FILLED: "#34d399",
  RESOLVED: "#9cb2ff",
  HEDGED: "#fbbf24",
  SKIP: "#918ea0",
  EXPIRED: "#fb7185",
};

function sideColor(side: string) {
  return side === "YES" ? "#34d399" : "#fbbf24";
}

// Column header with an optional info tip.
type Col = { label: string; info?: keyof typeof GLOSSARY };

function HeadRow({ cols }: { cols: Col[] }) {
  return (
    <thead className="text-muted2 text-[11px] uppercase tracking-wide">
      <tr className="border-b border-border/70">
        {cols.map((c) => (
          <th key={c.label} className="text-left px-3 py-2 font-medium whitespace-nowrap">
            <span className="inline-flex items-center gap-1">
              {c.label}
              {c.info && <InfoTip term={c.info} />}
            </span>
          </th>
        ))}
      </tr>
    </thead>
  );
}

const OPEN_COLS: Col[] = [
  { label: "City" },
  { label: "Market", info: "bucket" },
  { label: "Side", info: "side" },
  { label: "Entry", info: "entryPrice" },
  { label: "Current", info: "currentPrice" },
  { label: "Model prob", info: "modelProb" },
  { label: "Kelly", info: "kellyFraction" },
  { label: "Size", info: "kelly" },
  { label: "P&L", info: "openPnl" },
  { label: "Resolves", info: "hoursToResolution" },
  { label: "" },
];

const TRADE_COLS: Col[] = [
  { label: "Time" },
  { label: "City" },
  { label: "Market", info: "bucket" },
  { label: "Side", info: "side" },
  { label: "Size", info: "kelly" },
  { label: "Edge", info: "edge" },
  { label: "Status", info: "status" },
  { label: "P&L", info: "realizedPnl" },
];

export default function Positions({
  positions,
  trades,
}: {
  positions: Position[];
  trades: Trade[];
}) {
  return (
    <div className="flex flex-col gap-4 pt-1">
      {/* OPEN POSITIONS */}
      <Card className="p-0 overflow-hidden">
        <div className="px-4 py-3 font-display text-[14px] font-medium border-b border-border/70 flex items-center gap-2">
          Open positions
          <span className="text-muted2 text-[12px] font-sans tnum">({positions.length})</span>
          <InfoTip
            title="Open positions"
            body="Bets that are still live and haven't resolved yet. P&L here is unrealized — it moves with the market until each one settles."
          />
        </div>
        {positions.length === 0 ? (
          <Empty msg="No open positions right now. When a city's edge clears the 10% threshold, the agent opens a position and it appears here." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <HeadRow cols={OPEN_COLS} />
              <tbody>
                {positions.map((p) => (
                  <tr key={p.id} className="border-b border-border/40 hover:bg-surface2/60 transition-colors">
                    <td className="px-3 py-2 whitespace-nowrap">{p.flag} {p.city_id.toUpperCase()}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {p.bucket}°F {p.is_hedge && <Badge text="HEDGE" color="#fbbf24" />}
                    </td>
                    <td className="px-3 py-2"><Badge text={p.side} color={sideColor(p.side)} /></td>
                    <td className="px-3 py-2 tnum">{price(p.entry_price)}</td>
                    <td className="px-3 py-2 tnum">{price(p.current_price)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <Bar value={p.model_prob} width={40} /> <span className="tnum">{pct(p.model_prob, 0)}</span>
                    </td>
                    <td className="px-3 py-2 tnum">{pct(p.kelly_fraction)}</td>
                    <td className="px-3 py-2 tnum">{usd(p.size_usd)}</td>
                    <td className="px-3 py-2 tnum" style={{ color: p.unrealized_pnl >= 0 ? "#34d399" : "#fb7185" }}>
                      {usdSigned(p.unrealized_pnl)}
                    </td>
                    <td className="px-3 py-2 tnum" style={{ color: (p.hours_to_resolution ?? 99) < 6 ? "#fbbf24" : "#918ea0" }}>
                      {p.hours_to_resolution != null ? `${p.hours_to_resolution}h` : "—"}
                    </td>
                    <td className="px-3 py-2"><Dot color={p.unrealized_pnl >= 0 ? "#34d399" : "#fb7185"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* TRADE LOG */}
      <Card className="p-0 overflow-hidden">
        <div className="px-4 py-3 font-display text-[14px] font-medium border-b border-border/70 flex items-center gap-2">
          Trade history
          <InfoTip
            title="Trade history"
            body="Every trade the agent has placed, newest first — including resolved wins/losses, hedges, and signals it chose to skip."
          />
        </div>
        {trades.length === 0 ? (
          <Empty msg="No trades yet. Start the agent to begin scanning weather markets for mispriced temperature buckets." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <HeadRow cols={TRADE_COLS} />
              <tbody>
                {trades.map((t) => (
                  <tr key={t.id} className="border-b border-border/40 hover:bg-surface2/60 transition-colors">
                    <td className="px-3 py-2 text-muted2 tnum whitespace-nowrap">{(t.placed_at || "").slice(11, 19)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">{t.flag} {t.city_id.toUpperCase()}</td>
                    <td className="px-3 py-2 whitespace-nowrap">{t.bucket}°F</td>
                    <td className="px-3 py-2"><Badge text={t.side} color={sideColor(t.side)} /></td>
                    <td className="px-3 py-2 tnum">{usd(t.size_usd)}</td>
                    <td className="px-3 py-2 text-edge tnum">{pct(Math.abs(t.edge))}</td>
                    <td className="px-3 py-2">
                      <Badge text={t.badge} color={BADGE_COLORS[t.badge] ?? "#918ea0"} />
                    </td>
                    <td className="px-3 py-2 tnum" style={{ color: (t.pnl_usd ?? 0) >= 0 ? "#34d399" : "#fb7185" }}>
                      {t.pnl_usd == null ? "—" : usdSigned(t.pnl_usd)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function Empty({ msg }: { msg: string }) {
  return (
    <div className="px-4 py-10 text-center text-muted2 text-[12px] max-w-md mx-auto leading-relaxed">
      <div className="text-primary/60 text-[15px] mb-1">✦</div>
      {msg}
    </div>
  );
}
