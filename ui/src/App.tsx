import { useEffect, useState } from "react";
import AgentLog from "./components/AgentLog";
import Cities from "./components/Cities";
import Overview from "./components/Overview";
import Positions from "./components/Positions";
import { Dot, InfoTip } from "./components/primitives";
import { api, usePoll } from "./lib/api";
import { countdown, usd, usdSigned } from "./lib/format";

const TABS = [
  { id: "OVERVIEW", label: "Overview" },
  { id: "POSITIONS", label: "Positions" },
  { id: "CITIES", label: "Cities" },
  { id: "AGENT LOG", label: "Agent Log" },
] as const;
type Tab = (typeof TABS)[number]["id"];

export default function App() {
  const [tab, setTab] = useState<Tab>("OVERVIEW");
  const [, setNow] = useState(0); // ticks the header countdown every second

  const status = usePoll(api.status, 30_000);
  const positions = usePoll(api.positions, 30_000);
  const trades = usePoll(api.trades, 30_000);
  const cities = usePoll(api.cities, 30_000);
  const stats = usePoll(api.stats, 30_000);
  const bankroll = usePoll(api.bankroll, 30_000);
  const log = usePoll(() => api.log(120), 5_000); // FR-UI-05: log every 5s
  const actors = usePoll(api.apifyActors, 60_000);

  useEffect(() => {
    const id = setInterval(() => setNow((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const s = status.data;
  const running = s?.agent_running ?? false;
  const pnl = (s?.bankroll ?? 1000) - (s?.starting_bankroll ?? 1000);

  async function toggleAgent() {
    if (running) await api.stop();
    else await api.start();
    setTimeout(status.refresh, 400);
  }

  const apiOffline = !status.online;

  return (
    <div className="min-h-screen text-text font-sans">
      {/* HEADER */}
      <header className="px-4 sm:px-6 pt-4 pb-3 flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3 sm:gap-5">
          <span className="flex items-center gap-2 font-display font-medium text-[16px] tracking-tight">
            <span aria-hidden className="text-primary text-[13px]">✦</span>
            CWT Weather Agent
            <Dot pulse={running} color={running ? "#34d399" : "#54525f"} />
          </span>
          <span className="hidden md:flex items-center gap-4 text-[12px] text-muted2">
            <span>Cycle {s?.cycle_number ?? 0}</span>
            <span className="tnum">Next {running ? countdown(s?.next_cycle_at ?? null) : "—:—"}</span>
            <span className="hidden lg:inline">{s?.cities_monitored ?? 0} cities monitored</span>
          </span>
        </div>

        <div className="flex items-center gap-3 sm:gap-4">
          <div className="text-right leading-tight">
            <div className="text-[10px] uppercase tracking-wide text-muted2 flex items-center gap-1 justify-end">
              Bankroll <InfoTip term="bankroll" />
            </div>
            <div className="font-display text-[15px] font-medium tnum">{usd(s?.bankroll)}</div>
          </div>
          <span
            className="hidden sm:inline-flex items-center px-2.5 py-1 rounded-full text-[12px] font-medium tnum border"
            style={{
              color: pnl >= 0 ? "#34d399" : "#fb7185",
              borderColor: pnl >= 0 ? "#34d39955" : "#fb718555",
              background: pnl >= 0 ? "#34d39914" : "#fb718514",
            }}
          >
            {usdSigned(pnl)}
          </span>
          <button
            onClick={toggleAgent}
            className="px-3.5 py-2 rounded-[5px] text-[13px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary focus:outline-none"
            style={
              running
                ? { color: "#fb7185", border: "1px solid #fb718566", background: "transparent" }
                : { color: "#ffffff", background: "#5046e4", border: "1px solid #5046e4" }
            }
          >
            {running ? "◼ Halt agent" : "▶ Start agent"}
          </button>
        </div>
      </header>

      <div className="aurora" />

      {/* NAV — floating pill group */}
      <nav className="px-4 sm:px-6 py-3 flex items-center gap-3 flex-wrap">
        <div className="inline-flex items-center gap-1 p-1 rounded-full bg-surface border border-border/70 shadow-glow">
          {TABS.map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                aria-pressed={active}
                className="px-3.5 py-1.5 rounded-full text-[13px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary focus:outline-none"
                style={{
                  color: active ? "#ffffff" : "#a8a6b7",
                  background: active ? "#5046e4" : "transparent",
                }}
              >
                {t.label}
              </button>
            );
          })}
        </div>
        {apiOffline && (
          <span className="ml-auto text-[12px] text-loss flex items-center gap-1.5">
            <Dot color="#fb7185" /> Backend offline — start the API with{" "}
            <code className="font-mono text-[11px] text-muted">uvicorn api.main:app</code> on :8000
          </span>
        )}
      </nav>

      {/* CONTENT */}
      <main className="px-4 sm:px-6 pb-8 max-w-[1600px] mx-auto">
        {tab === "OVERVIEW" && (
          <Overview
            status={s}
            stats={stats.data}
            bankroll={bankroll.data ?? []}
            cities={cities.data ?? []}
          />
        )}
        {tab === "POSITIONS" && (
          <Positions positions={positions.data ?? []} trades={trades.data ?? []} />
        )}
        {tab === "CITIES" && <Cities cities={cities.data ?? []} />}
        {tab === "AGENT LOG" && (
          <AgentLog log={log.data ?? []} status={s} actors={actors.data?.actors ?? []} />
        )}
      </main>
    </div>
  );
}
