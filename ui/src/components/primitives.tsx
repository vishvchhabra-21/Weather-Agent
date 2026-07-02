import { ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { GLOSSARY } from "../lib/glossary";

// ── Status dot (● active / ○ idle), pulses when active ───────────────────────
export function Dot({ color = "#9382ff", pulse = false }: { color?: string; pulse?: boolean }) {
  return (
    <span
      className={pulse ? "motion-safe:animate-pulse2" : ""}
      style={{ color, fontSize: "9px", lineHeight: 1 }}
    >
      ●
    </span>
  );
}

// ── InfoTip: a small ⓘ that reveals a titled explanation card ─────────────────
// Portal-rendered so it is never clipped by table overflow or card corners.
// Opens on hover/focus, pins on click, closes on Escape or outside click,
// and flips to stay inside the viewport. Respects prefers-reduced-motion.
export function InfoTip({
  term,
  title,
  body,
  className = "",
}: {
  term?: keyof typeof GLOSSARY | string;
  title?: string;
  body?: string;
  className?: string;
}) {
  const entry = term ? GLOSSARY[term] : undefined;
  const t = title ?? entry?.title ?? "";
  const b = body ?? entry?.body ?? "";

  const anchorRef = useRef<HTMLButtonElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number; ready: boolean }>({
    top: 0,
    left: 0,
    ready: false,
  });

  // Position the card next to the anchor, clamped to the viewport.
  useLayoutEffect(() => {
    if (!open || !anchorRef.current) return;
    const a = anchorRef.current.getBoundingClientRect();
    const card = cardRef.current?.getBoundingClientRect();
    const w = card?.width ?? 264;
    const h = card?.height ?? 96;
    const gap = 8;
    let left = a.left + a.width / 2 - w / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
    const below = a.bottom + gap;
    const top = below + h > window.innerHeight - 8 ? a.top - h - gap : below;
    setPos({ top, left, ready: true });
  }, [open, b]);

  // Close on Escape or a click outside the card + icon.
  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpen(false);
        setPinned(false);
      }
    }
    function onDown(e: MouseEvent) {
      const tgt = e.target as Node;
      if (anchorRef.current?.contains(tgt) || cardRef.current?.contains(tgt)) return;
      setOpen(false);
      setPinned(false);
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onDown);
    };
  }, [open]);

  if (!t && !b) return null;

  return (
    <>
      <button
        ref={anchorRef}
        type="button"
        aria-label={`What is ${t}?`}
        className={`inline-flex items-center justify-center align-middle w-[14px] h-[14px] rounded-full border border-muted2/40 text-muted2 hover:text-primary hover:border-primary focus:text-primary focus:border-primary focus-visible:ring-1 focus-visible:ring-primary focus:outline-none transition-colors cursor-help shrink-0 ${className}`}
        style={{ fontSize: "9px", fontWeight: 600, lineHeight: 1, fontStyle: "italic", fontFamily: "Georgia, serif" }}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => !pinned && setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => !pinned && setOpen(false)}
        onClick={(e) => {
          e.stopPropagation();
          setPinned((p) => !p);
          setOpen(true);
        }}
      >
        i
      </button>
      {open &&
        createPortal(
          <div
            ref={cardRef}
            role="tooltip"
            className="fixed z-50 w-[264px] bg-surface2 border border-primary/30 rounded-xl p-3 shadow-tip motion-safe:animate-tipin"
            style={{
              top: pos.top,
              left: pos.left,
              visibility: pos.ready ? "visible" : "hidden",
            }}
            onMouseEnter={() => setOpen(true)}
            onMouseLeave={() => !pinned && setOpen(false)}
          >
            <div className="font-display text-[12px] font-medium text-primary mb-1 flex items-center gap-1.5">
              <span aria-hidden className="text-primary">✦</span>
              {t}
            </div>
            <div className="text-[12px] leading-relaxed text-muted">{b}</div>
          </div>,
          document.body
        )}
    </>
  );
}

// ── Card container — midnight surface, 16px radius, inset rim-light glow ──────
export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`bg-surface border border-border/70 rounded-2xl shadow-glow ${className}`}>
      {children}
    </div>
  );
}

// ── KPI card ──────────────────────────────────────────────────────────────────
export function KPICard({
  label,
  value,
  sub,
  color = "#f4f0ff",
  info,
}: {
  label: string;
  value: string;
  sub?: string;
  color?: string;
  info?: keyof typeof GLOSSARY | string;
}) {
  return (
    <Card className="p-4 flex flex-col justify-between gap-2 min-h-[92px]">
      <div className="text-[11px] uppercase tracking-wide text-muted2 flex items-center gap-1.5">
        {label}
        {info && <InfoTip term={info} />}
      </div>
      <div className="font-display text-[23px] font-medium leading-none tnum" style={{ color }}>
        {value}
      </div>
      {sub && <div className="text-[11px] text-muted2 tnum">{sub}</div>}
    </Card>
  );
}

// ── Smooth progress bar (track + fill), replaces the old ASCII block bar ──────
export function Bar({ value, width = 56, color = "#9382ff" }: { value: number; width?: number; color?: string }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <span
      className="relative inline-block h-1.5 rounded-full bg-border align-middle overflow-hidden"
      style={{ width }}
    >
      <span
        className="absolute inset-y-0 left-0 rounded-full"
        style={{ width: `${pct}%`, background: color }}
      />
    </span>
  );
}

// ── Pill badge — 999px radius, tinted fill + border ──────────────────────────
export function Badge({ text, color }: { text: string; color: string }) {
  return (
    <span
      className="px-2 py-0.5 text-[10px] font-medium rounded-full border whitespace-nowrap"
      style={{ color, borderColor: `${color}55`, background: `${color}18` }}
    >
      {text}
    </span>
  );
}

// ── SVG ring gauge (76×76) ───────────────────────────────────────────────────
export function Gauge({
  value,
  label,
  color = "#9382ff",
  info,
}: {
  value: number; // 0..1
  label: string;
  color?: string;
  info?: keyof typeof GLOSSARY | string;
}) {
  const r = 27;
  const c = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(1, value));
  const dash = clamped * c;
  return (
    <div className="flex flex-col items-center gap-1.5">
      <svg width="76" height="76" viewBox="0 0 76 76">
        <circle cx="38" cy="38" r={r} fill="none" stroke="#241d44" strokeWidth="5" />
        <circle
          cx="38"
          cy="38"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={`${dash} ${c}`}
          transform="rotate(-90 38 38)"
        />
        <text x="38" y="42" textAnchor="middle" fontSize="13" fill={color} fontWeight="600" fontFamily="'DM Sans', Inter, sans-serif">
          {(clamped * 100).toFixed(0)}%
        </text>
      </svg>
      <div className="text-[10px] text-muted2 uppercase tracking-wide flex items-center gap-1">
        {label}
        {info && <InfoTip term={info} />}
      </div>
    </div>
  );
}

// ── Mini sparkline (inline SVG, last N points) ───────────────────────────────
export function Sparkline({
  points,
  width = 84,
  height = 30,
  color = "#9382ff",
}: {
  points: number[];
  width?: number;
  height?: number;
  color?: string;
}) {
  if (points.length < 2) {
    return <svg width={width} height={height} />;
  }
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || 1;
  const step = width / (points.length - 1);
  const d = points
    .map((p, i) => `${i === 0 ? "M" : "L"} ${(i * step).toFixed(1)} ${(height - ((p - min) / span) * height).toFixed(1)}`)
    .join(" ");
  return (
    <svg width={width} height={height}>
      <path d={d} fill="none" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" opacity="0.85" />
    </svg>
  );
}

// Log-level → color (cosmos palette).
export const LEVEL_COLORS: Record<string, string> = {
  TRADE: "#34d399",
  EDGE: "#fbbf24",
  RISK: "#fb923c",
  LLM: "#c4b5fd",
  DATA: "#9cb2ff",
  INFO: "#918ea0",
  WARN: "#fbbf24",
  ERROR: "#fb7185",
};
