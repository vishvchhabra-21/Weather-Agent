# Wireframe Document
## CWT Weather AI Trading Agent — UI Wireframes
**Author:** Vishv Chhabra
**Version:** 1.0
**Date:** 2026-06-29
**References:** BRD.md, SRS.md (FR-UI-01 through FR-UI-07), DESIGN.md (Section 5)

---

## Wireframe Conventions

```
┌─┐  Solid borders = primary containers (cards, panels)
│ │
└─┘

╔═╗  Double borders = high-priority data / KPI values
║ ║
╚═╝

[  ]  Square brackets = interactive elements (buttons, tabs)
<  >  Angle brackets = dynamic data values
···   Ellipsis = truncated text
●     Filled dot = active/online status indicator
○     Empty dot = inactive status indicator
▓▓▓   Block fill = chart bar or progress fill
░░░   Light fill = chart bar empty area
```

---

## 1. Global Shell

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ ● CWT//WEATHER·AGENT   CYCLE·<N>   NEXT·RUN·<MM:SS>   8·CITIES·MONITORED                           │
│                                    BANKROLL·$<X,XXX.XX>   P&L·+$<XX.XX>        [⏹ HALT]            │
├─────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ [OVERVIEW]  [POSITIONS]  [CITIES]  [AGENT LOG]                                                      │
├─────────────────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                                     │
│   TAB CONTENT AREA                                                                                  │
│                                                                                                     │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Header specifications:**
- Left cluster: logo + cycle counter + countdown + city count
- Right cluster: bankroll (green), P&L (green if positive, red if negative), HALT button (red border, becomes START with green border)
- Height: 40px
- Font: monospace, 11px
- Bottom border: 1px `#1a2e20`

**Nav tab specifications:**
- Active tab: `#22c55e` text + 2px bottom border
- Inactive tab: `#6b8a74` text, hover → `#e2f0e8`
- Font: UPPERCASE, 10px, bold, tracked 0.04em

---

## 2. Tab 1: Overview

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                          OVERVIEW TAB                                               │
│                                                                                                     │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌────────────┐│
│ │  BANKROLL    │ │  OPEN P&L    │ │  EXPOSURE    │ │  WIN RATE    │ │ BRIER SCORE  │ │   SHARPE   ││
│ │  $1,169.46   │ │  +$12.46     │ │  18.4%       │ │  73.4%       │ │  0.142       │ │   2.31     ││
│ │ +16.9% start │ │ 5 positions  │ │ $184/$1,169  │ │ 38 resolved  │ │ avg cities   │ │ 30d rolling││
│ └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘ └────────────┘│
│                                                                                                     │
│ ┌───────────────────────────────────────────────────────────┐ ┌──────────┐ ┌────────────────────┐  │
│ │  CUMULATIVE P&L — 30 DAYS                                 │ │   RISK   │ │   AGENT STATUS     │  │
│ │  +$169.46  +16.9% ROI  48 cycles complete                 │ │  ENGINE  │ │                    │  │
│ │                                                           │ │          │ │ HERMES AGENT  ● RUN│  │
│ │  $1,200 ╔══════════════════════════════════════╗          │ │  ╭────╮  │ │ OPENROUTER    ● ACT│  │
│ │         ║                                      ║          │ │ ╭┤18% ├╮ │ │ OPEN-METEO    ● SYN│  │
│ │  $1,100 ╠══════════════════════════════════════╣          │ │ │╰────╯│ │ │ NOAA NWS      ● SYN│  │
│ │         ║                    ╔═════════════════╣          │ │ │Expos.│ │ │ APIFY SCRAPER ● SYN│  │
│ │  $1,000 ╠════════════════════╣░░░░░░░░░░░░░░░░░╣          │ │ ╰──────╯ │ │ POLY GAMMA    ● SYN│  │
│ │         ║░░░░░░░░░░░░░░░░░░░░║░░░░░░░░░░░░░░░░░║          │ │          │ │ PAPER TRADER  ● ACT│  │
│ │   Day 1  ·  Day 8  ·  Day 15 ·  Day 22  ·  Day 30         │ │  ╭────╮  │ │ TELEGRAM BOT  ● ONL│  │
│ │                                                           │ │ ╭┤73% ├╮ │ │                    │  │
│ │   MAX DD: -$18.40     CIRCUIT BREAKER AT -10%             │ │ │╰────╯│ │ │ Last LLM call:     │  │
│ └───────────────────────────────────────────────────────────┘ │ │W.Rate│ │ │ "NYC sea-breeze    │  │
│                                                               │ ╰──────╯ │ │ pattern confirmed. │  │
│                                                               │          │ │ KLGA 3–4°F below   │  │
│                                                               │  ╭────╮  │ │ Midtown..."        │  │
│                                                               │ ╭┤14% ├╮ │ └────────────────────┘  │
│                                                               │ │╰────╯│ │                         │
│                                                               │ │Edge  │ │                         │
│                                                               │ ╰──────╯ │                         │
│                                                               │          │                         │
│                                                               │ KELLY  20%│                        │
│                                                               │ MAX BET 5%│                        │
│                                                               │ CAP    40%│                        │
│                                                               │ CB    -10%│                        │
│                                                               └──────────┘                         │
│                                                                                                     │
│ ┌─────────────────────────────────────────────  LIVE CITY SIGNALS  ────────────────────────────────┐│
│ │ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────┐ ┌──────┐││
│ │ │🇺🇸 KLGA   │ │🇺🇸 KORD   │ │🇭🇰 VHHH   │ │🇺🇸 KMIA   │ │🇬🇧 EGLL   │ │🇫🇷 LFPB   │ │🇺🇸KLAX│ │🇯🇵RJTT│││
│ │ │BUY YES▲  │ │BUY YES▲  │ │BUY NO ▼  │ │BUY YES▲  │ │SKIP ─    │ │BUY NO ▼  │ │SKIP ─│ │BUYYES│││
│ │ │ 76°F     │ │ 71°F     │ │ 87°F     │ │ 92°F     │ │ 63°F     │ │ 70°F     │ │ 78°F │ │ 85°F │││
│ │ │MDL  78%  │ │MDL  72%  │ │MDL  31%  │ │MDL  83%  │ │MDL  54%  │ │MDL  28%  │ │MDL 69│ │MDL 74│││
│ │ │MKT  64%  │ │MKT  60%  │ │MKT  36%  │ │MKT  66%  │ │MKT  52%  │ │MKT  36%  │ │MKT 60│ │MKT 62│││
│ │ │EDG +14.2%│ │EDG +11.8%│ │EDG -5.1% │ │EDG +16.7%│ │EDG +2.1% │ │EDG -8.3% │ │EDG+9%│ │EDG12%│││
│ │ └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────┘ └──────┘││
│ └────────────────────────────────────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**KPI Card specs (6 cards, equal width, 1/6 each):**
- Height: 72px
- LABEL: 9px, uppercase, muted
- VALUE: 18px, bold, colored by type
- SUB: 9px, muted

**P&L Chart specs:**
- Width: ~58% of content area
- Height: 124px
- X-axis: Day markers, 9px muted
- Y-axis: No labels (clean chart)
- Grid: faint green lines `rgba(34,197,94,0.05)`
- Area fill: gradient green→transparent
- Line: 1.5px solid `#22c55e`

**Gauge specs:**
- SVG ring gauge, 72x72px
- Center label: percentage, 12px, green
- Below gauge: label, 9px muted

**City Signal Strip specs:**
- 8 equal cards per row
- Active border: `#22c55e/40` + `bg-primary/5`
- Watch border: `#f59e0b/30` + `bg-yellow-500/5`
- Signal badge: green for YES, orange for NO, muted for SKIP

---

## 3. Tab 2: Positions

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                        POSITIONS TAB                                                │
│                                                                                                     │
│ ┌─────────────────────────────────────────────────────────────────────────────────────────────────┐ │
│ │ CITY   MARKET          SIDE  ENTRY  CURRENT  MODEL PROB     KELLY  SIZE$   P&L        HRS  ●  │ │
│ ├────────────────────────────────────────────────────────────────────────────────────────────────┤ │
│ │ NYC    74–75°F  [YES]  YES   0.640   0.710   [▓▓▓▓▓▓▓░] 78%  4.7%  $47.30  +$6.82   9.2h  ● │ │
│ │ MIA    91–92°F  [YES]  YES   0.660   0.690   [▓▓▓▓▓▓▓▓░]83%  3.9%  $38.90  +$2.41  14.5h  ● │ │
│ │ CHI    70–71°F  [YES]  YES   0.600   0.580   [▓▓▓▓▓▓░░░]72%  3.5%  $35.10  -$1.89   6.7h  ● │ │
│ │ PAR    69–70°F  [NO]   NO    0.360   0.330   [▓▓░░░░░░░]28%  2.3%  $22.50  +$1.97  18.3h  ● │ │
│ │ TOK    84–85°F  [YES]  YES   0.620   0.650   [▓▓▓▓▓▓▓░░]74%  4.1%  $41.20  +$3.15   3.1h  ● │ │
│ └─────────────────────────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                                     │
│ ┌─────────────────────────────────────────────────────────────────────────────────────────────────┐ │
│ │ TRADE LOG                                                                                       │ │
│ ├─────────────────────────────────────────────────────────────────────────────────────────────────┤ │
│ │ TIME      CITY  MARKET     SIDE  SIZE$   EDGE    STATUS     P&L                                │ │
│ ├─────────────────────────────────────────────────────────────────────────────────────────────────┤ │
│ │ 14:32:08  NYC   74–75°F   YES   $47.30  14.2%  [FILLED]    +$6.82                             │ │
│ │ 14:28:41  TOK   84–85°F   YES   $41.20  12.5%  [FILLED]    +$3.15                             │ │
│ │ 14:19:17  PAR   69–70°F   NO    $22.50   8.3%  [FILLED]    +$1.97                             │ │
│ │ 14:11:03  CHI   70–71°F   YES   $35.10  11.8%  [HEDGED]    -$1.89                             │ │
│ │ 14:01:22  MIA   91–92°F   YES   $38.90  16.7%  [FILLED]    +$2.41                             │ │
│ │ 13:44:09  NYC   73–74°F   NO    $18.40   9.1%  [RESOLVED]  +$12.40                            │ │
│ │ 13:31:55  LON   62–63°F   YES   $14.20   6.2%  [SKIP]      —                                  │ │
│ └─────────────────────────────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Positions table specs:**
- NO border-radius on table or cells
- Alternating row hover: `bg-secondary/20`
- Side badge: green border+text for YES, orange for NO
- Model prob column: inline progress bar `[▓▓▓▓▓░░░]` + percentage
- P&L: green if positive, red if negative
- Hours column: amber if < 6h (approaching resolution)
- Status dot (●): green if P&L positive, red if negative

**Trade log badge colors:**
- FILLED: `text-primary` (green)
- RESOLVED: `text-blue-400`
- HEDGED: `text-yellow-400`
- SKIP: `text-muted-foreground` (gray)
- EXPIRED: `text-destructive` (red)

---

## 4. Tab 3: Cities

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                         CITIES TAB                                                  │
│                                                                                                     │
│ ┌────────────────────────┐  ┌────────────────────────┐  ┌────────────────────────┐  ┌────────────┐ │
│ │ 🇺🇸 New York             │  │ 🇺🇸 Chicago              │  │ 🇭🇰 Hong Kong            │  │ 🇺🇸 Miami  │ │
│ │ KLGA · Airport Station │  │ KORD · Airport Station │  │ VHHH · Airport Station │  │ KMIA · Apt │ │
│ │                [BUY YES]│  │                [BUY YES]│  │                 [BUY NO]│  │   [BUY YES]│ │
│ │                         │  │                         │  │                         │  │            │ │
│ │  76°F ~~~~~~~~~~~~~~    │  │  71°F ~~~~~~~~~~~~~~    │  │  87°F ~~~~~~~~~~~~~~    │  │  92°F~~~   │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ ┌──────┬──────┬──────┐  │  │ ┌──────┬──────┬──────┐  │  │ ┌──────┬──────┬──────┐  │  │ ┌──────┐ │ │
│ │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ │ │
│ │ │ 78%  │ 64%  │+14.2%│  │  │ │ 72%  │ 60%  │+11.8%│  │  │ │ 31%  │ 36%  │-5.1% │  │  │ │ 83%  │ │ │
│ │ └──────┴──────┴──────┘  │  │ └──────┴──────┴──────┘  │  │ └──────┴──────┴──────┘  │  │ └──────┘ │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ GFS 31-MEMBER ENSEMBLE  │  │ GFS 31-MEMBER ENSEMBLE  │  │ GFS 31-MEMBER ENSEMBLE  │  │ GFS ENSEM. │ │
│ │ [▓▓▓▓▓▓▓▓▓▓▓▓▓░░░] 78% │  │ [▓▓▓▓▓▓▓▓▓▓▓░░░░░] 72% │  │ [▓▓▓▓▓░░░░░░░░░░░] 31% │  │ [▓▓▓▓▓▓▓▓] │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ ● ACTIVELY TRADING      │  │ ● ACTIVELY TRADING      │  │ ● ACTIVELY TRADING      │  │ ● ACTIVE   │ │
│ └────────────────────────┘  └────────────────────────┘  └────────────────────────┘  └────────────┘ │
│                                                                                                     │
│ ┌────────────────────────┐  ┌────────────────────────┐  ┌────────────────────────┐  ┌────────────┐ │
│ │ 🇬🇧 London               │  │ 🇫🇷 Paris                │  │ 🇺🇸 Los Angeles          │  │ 🇯🇵 Tokyo  │ │
│ │ EGLL · Airport Station │  │ LFPB · Airport Station │  │ KLAX · Airport Station │  │ RJTT · Apt │ │
│ │                  [SKIP]│  │                 [BUY NO]│  │                  [SKIP]│  │   [BUY YES]│ │
│ │                         │  │                         │  │                         │  │            │ │
│ │  63°F ~~~~~~~~~~~~~~    │  │  70°F ~~~~~~~~~~~~~~    │  │  78°F ~~~~~~~~~~~~~~    │  │  85°F~~~   │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ ┌──────┬──────┬──────┐  │  │ ┌──────┬──────┬──────┐  │  │ ┌──────┬──────┬──────┐  │  │ ┌──────┐ │ │
│ │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ MKT  │ EDGE │  │  │ │MODEL │ │ │
│ │ │ 54%  │ 52%  │ +2.1%│  │  │ │ 28%  │ 36%  │ -8.3%│  │  │ │ 69%  │ 60%  │ +9.4%│  │  │ │ 74%  │ │ │
│ │ └──────┴──────┴──────┘  │  │ └──────┴──────┴──────┘  │  │ └──────┴──────┴──────┘  │  │ └──────┘ │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ GFS 31-MEMBER ENSEMBLE  │  │ GFS 31-MEMBER ENSEMBLE  │  │ GFS 31-MEMBER ENSEMBLE  │  │ GFS ENSEM. │ │
│ │ [▓▓▓▓▓▓▓▓░░░░░░░░] 54% │  │ [▓▓▓▓░░░░░░░░░░░░░] 28% │  │ [▓▓▓▓▓▓▓▓▓▓░░░░░░] 69% │  │ [▓▓▓▓▓▓▓░] │ │
│ │                         │  │                         │  │                         │  │            │ │
│ │ ○ MONITORING — BELOW THR│  │ ● ACTIVELY TRADING      │  │ ◎ MONITORING            │  │ ● ACTIVE   │ │
│ └────────────────────────┘  └────────────────────────┘  └────────────────────────┘  └────────────┘ │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**City card specs:**
- Grid: 4 columns, auto-rows
- Card height: ~220px
- Active border: `1px solid rgba(34,197,94,0.40)` + `background: rgba(34,197,94,0.03)`
- Watch border: `1px solid rgba(245,158,11,0.30)` + `background: rgba(245,158,11,0.03)`
- Idle border: `1px solid #1a2e20`
- Temperature: 30px, bold, white
- Sparkline: 80px wide, 28px tall, last 15 data points
- Status footer: text matches border color

---

## 5. Tab 4: Agent Log

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       AGENT LOG TAB                                                 │
│                                                                                                     │
│ HERMES AGENT — REAL-TIME LOG                              ● STREAMING · CYCLE 48                   │
│                                                                                                     │
│ ┌─────────────────────────────────────────────────────────────────────────────────────────────────┐ │
│ │ 14:33:01  [INFO]   Cycle 48 started — scanning 8 cities                                        │ │
│ │ 14:33:02  [DATA]   Open-Meteo GFS 31-member ensemble fetched (NYC, CHI, MIA, LAX)              │ │
│ │ 14:33:03  [DATA]   Apify global-weather-scraper → TOK, HKG, LON, PAR complete                  │ │
│ │ 14:33:05  [DATA]   Polymarket Gamma API → 47 active weather markets found                       │ │
│ │ 14:33:06  [EDGE]   NYC 74-75°F: model=78.0% mkt=64.0% edge=+14.2% → SIGNAL BUY YES            │ │
│ │ 14:33:06  [EDGE]   MIA 91-92°F: model=83.0% mkt=66.0% edge=+16.7% → SIGNAL BUY YES            │ │
│ │ 14:33:06  [EDGE]   LON 62-63°F: model=54.0% mkt=52.0% edge=+2.1% → SKIP (below threshold)     │ │
│ │ 14:33:07  [RISK]   Kelly sizing: NYC $47.30 (4.7%), MIA $38.90 (3.9%) — within limits          │ │
│ │ 14:33:07  [RISK]   Gross exposure check: ($184.00 + $86.20) / $1169 = 23.1% < 40% ✓            │ │
│ │ 14:33:08  [TRADE]  Paper trade: NYC YES $47.30 @ 0.640 — FILLED                                │ │
│ │ 14:33:08  [TRADE]  Paper trade: MIA YES $38.90 @ 0.660 — FILLED                                │ │
│ │ 14:33:09  [LLM]    DeepSeek R1: "NYC sea-breeze pattern detected. KLGA vs Midtown gap ~3°F      │ │
│ │                    confirmed. Forecast ensemble tightly clustered at 76°F."                      │ │
│ │ 14:33:10  [INFO]   Bankroll snapshot written: $1,169.46 total equity                            │ │
│ │ 14:33:10  [INFO]   Cycle 48 complete. Next run in 28:52                                         │ │
│ └─────────────────────────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                                     │
│ ┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────────────────────────┐   │
│ │    LLM PROVIDER      │  │   WEATHER MODELS     │  │       APIFY ACTORS USED                  │   │
│ │                      │  │                      │  │                                          │   │
│ │ DeepSeek R1          │  │ Open-Meteo GFS  ●    │  │ agentx/global-weather-scraper            │   │
│ │ via OpenRouter (free)│  │ ECMWF IFS       ●    │  │ parseforge/open-meteo-scraper            │   │
│ │ deepseek-r1:free     │  │ NOAA NWS        ●    │  │ parseforge/polymarket-scraper            │   │
│ │                      │  │ Apify Weather   ●    │  │ nexgendata/weather-forecast-scraper      │   │
│ │ ● ACTIVE · 20 RPM    │  │                      │  │                                          │   │
│ └──────────────────────┘  └──────────────────────┘  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Log stream specs:**
- Height: 384px, scrollable
- Auto-scroll to bottom on new entries
- Polling: GET /log?n=100 every 5 seconds
- Log line: `TIME [LEVEL] message`
- TIME: 9px, muted
- [LEVEL] column: fixed 52px width, bold, color by level:
  - `[TRADE]` → `#22c55e` (green)
  - `[EDGE]`  → `#f59e0b` (amber)
  - `[RISK]`  → `#f97316` (orange)
  - `[LLM]`   → `#a78bfa` (purple)
  - `[DATA]`  → `#60a5fa` (blue)
  - `[INFO]`  → `#6b8a74` (muted)
  - `[WARN]`  → `#fbbf24` (yellow)
  - `[ERROR]` → `#ef4444` (red)
- Message: 10px, `#e2f0e8`

---

## 6. Responsive Breakpoints

| Breakpoint | Width | Layout Change |
|---|---|---|
| Desktop (default) | ≥1280px | Full multi-column layout as wireframed |
| Laptop | ≥1024px | KPI cards: 3+3 grid; Charts stack vertically |
| Tablet | ≥768px | Single column; Cities: 2-column grid |
| Mobile | <768px | Single column; minimal — not primary target |

---

## 7. Loading & Empty States

```
┌──────────────────────────────────────────────────────┐
│                                                      │
│    ● AGENT NOT YET STARTED                           │
│                                                      │
│    No data available. Start the agent to begin       │
│    scanning weather markets.                         │
│                                                      │
│    [▶ START AGENT]                                   │
│                                                      │
└──────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────┐
│                                                      │
│    ⚡ SCANNING...                                     │
│    Cycle 1 in progress. First data in ~2 minutes.    │
│    [▓▓▓▓▓▓░░░░░░░░░░░░░░]  Fetching NYC...           │
│                                                      │
└──────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────┐
│  POSITIONS TABLE — NO OPEN POSITIONS                 │
│                                                      │
│    ○ No open positions.                              │
│    Agent has scanned <N> markets this cycle.         │
│    No signals exceeded the 10% edge threshold.       │
│                                                      │
└──────────────────────────────────────────────────────┘
```

---

## 8. Interaction States

### Button States
```
Default:  ┌──────────────┐   border: #1a2e20, text: #6b8a74
          │  [HALT AGENT]│
          └──────────────┘

Hover:    ┌──────────────┐   border: #ef4444, text: #ef4444
          │  [⏹ HALT]    │
          └──────────────┘

Active:   ██████████████    background: #ef4444, text: white
          [⏹ STOPPING...]
```

### City Card States
```
Active (trading):
  ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐    border: rgba(34,197,94,0.40)
  │  ● ACTIVELY TRADING   │    bg: rgba(34,197,94,0.03)
  └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘

Watch (monitoring):
  ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐    border: rgba(245,158,11,0.30)
  │  ◎ MONITORING         │    bg: rgba(245,158,11,0.03)
  └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘

Idle:
  ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐    border: #1a2e20
  │  ○ IDLE               │    bg: #0a1510
  └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘
```

---

*End of Wireframe Document*
