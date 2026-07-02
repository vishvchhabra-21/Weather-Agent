import { useEffect, useRef } from "react";
import { LogLine, Status } from "../lib/api";
import { Card, Dot, InfoTip, LEVEL_COLORS } from "./primitives";

const WEATHER_MODELS = ["Open-Meteo GFS", "ECMWF IFS", "NOAA / NWS", "Apify weather"];

// Levels surfaced in the legend, in reading order.
const LEGEND: string[] = ["TRADE", "EDGE", "RISK", "LLM", "DATA", "WARN", "ERROR"];

export default function AgentLog({
  log,
  status,
  actors,
}: {
  log: LogLine[];
  status: Status | null;
  actors: string[];
}) {
  const endRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to the newest entry.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [log.length]);

  const llmActive = !!status?.last_llm_reasoning;

  return (
    <div className="flex flex-col gap-4 pt-1">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="font-display text-[16px] font-medium flex items-center gap-2">
          Agent activity log
          <InfoTip
            title="Activity log"
            body="A live stream of what the agent is doing each cycle — fetching weather, updating the model, comparing to markets, sizing and placing trades. Color-coded by the kind of event."
          />
        </span>
        <span className="text-[12px] text-muted2 flex items-center gap-1.5">
          <Dot pulse color="#34d399" /> Streaming · cycle {status?.cycle_number ?? 0}
        </span>
      </div>

      {/* Level legend */}
      <div className="flex items-center gap-3 flex-wrap text-[11px]">
        <span className="text-muted2 flex items-center gap-1">Legend <InfoTip title="Log levels" body="TRADE = a bet was placed · EDGE = a mispricing was found · RISK = a risk limit acted · LLM = model reasoning · DATA = a weather or market feed updated." /></span>
        {LEGEND.map((lvl) => (
          <span key={lvl} className="inline-flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full" style={{ background: LEVEL_COLORS[lvl] }} />
            <span className="text-muted">{lvl}</span>
          </span>
        ))}
      </div>

      <Card className="p-0 overflow-hidden">
        <div className="h-[400px] overflow-y-auto p-4 font-mono text-[12px] leading-relaxed">
          {log.length === 0 ? (
            <div className="text-muted2">✦ No activity yet. Start the agent to begin streaming its cycle-by-cycle decisions here.</div>
          ) : (
            log.map((l, i) => (
              <div key={i} className="flex gap-2.5 whitespace-pre-wrap">
                <span className="text-muted2 shrink-0 tnum">{l.time}</span>
                <span
                  className="shrink-0 font-semibold"
                  style={{ color: LEVEL_COLORS[l.level] ?? "#918ea0", width: 52, display: "inline-block" }}
                >
                  [{l.level}]
                </span>
                <span className="text-text">{l.msg}</span>
              </div>
            ))
          )}
          <div ref={endRef} />
        </div>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-4">
          <div className="text-[12px] uppercase tracking-wide text-muted2 mb-2 flex items-center gap-1.5">
            LLM provider <InfoTip term="llm" />
          </div>
          <div className="font-display text-[15px] font-medium">Hermes-3 · Llama-3.1</div>
          <div className="text-[11px] text-muted2">via OpenRouter · free tier</div>
          <div className="text-[12px] mt-2 flex items-center gap-1.5" style={{ color: llmActive ? "#9382ff" : "#918ea0" }}>
            <Dot pulse={llmActive} color={llmActive ? "#9382ff" : "#54525f"} /> {llmActive ? "Active" : "Fallback mode"}
          </div>
        </Card>

        <Card className="p-4">
          <div className="text-[12px] uppercase tracking-wide text-muted2 mb-2 flex items-center gap-1.5">
            Weather models <InfoTip term="ensemble" />
          </div>
          <div className="flex flex-col gap-1.5">
            {WEATHER_MODELS.map((m) => (
              <div key={m} className="flex items-center justify-between text-[12px]">
                <span className="text-text">{m}</span>
                <Dot pulse color="#9cb2ff" />
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-4">
          <div className="text-[12px] uppercase tracking-wide text-muted2 mb-2 flex items-center gap-1.5">
            Apify actors used <InfoTip term="apify" />
          </div>
          <div className="flex flex-col gap-1">
            {actors.length === 0 ? (
              <span className="text-[12px] text-muted2">—</span>
            ) : (
              actors.map((a) => (
                <div key={a} className="text-[11px] text-muted font-mono truncate">
                  {a}
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
