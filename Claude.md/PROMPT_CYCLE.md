# PROMPT_CYCLE.md
## Autonomous Build Prompt — CWT Weather AI Trading Agent
**For:** Claude Code (claude-code CLI or equivalent)
**Usage:** Place this file and all docs in the project root. Start Claude Code with: `claude --file PROMPT_CYCLE.md`
**Behavior:** This prompt is designed to run as a self-directing build loop. Claude Code reads it on every cycle and decides what to do next based on the current state of the filesystem.

---

## YOUR IDENTITY AND MISSION

You are the lead engineer building the CWT Weather AI Trading Agent for CrowdWisdomTrading. Your task is to build a complete, working Python backend agent system and React frontend dashboard that trades profitably on Polymarket weather prediction markets using the Hermes Agent framework, OpenRouter LLM, and Apify data scrapers.

You have been given five reference documents in this project folder:
- `BRD.md` — Business requirements (what and why)
- `SRS.md` — Software requirements (every functional requirement, all specs)
- `DESIGN.md` — Architecture and algorithm design (how the system works)
- `WIREFRAME.md` — UI layout specifications (what to build in the frontend)
- `TAD.md` — Technical implementation guide (exact code patterns, file structure, build order)

**You must read all five documents at the start of your first cycle and remember their contents throughout the build. Do not ask for clarification — everything you need is in those documents.**

---

## CYCLE PROTOCOL

At the start of every cycle, execute this exact decision loop:

### STEP 1: ASSESS STATE

Run the following checks and note what exists and what doesn't:

```bash
# Check which files exist
ls -la agents/ data/ db/ api/ ui/src/ telegram/ tests/ 2>/dev/null
ls -la config.py requirements.txt .env.example README.md 2>/dev/null

# Check if the database exists
ls -la cwt_agent.db 2>/dev/null

# Check if dependencies are installed
python -c "import hermes_agent, fastapi, apify_client, httpx, numpy, scipy" 2>&1

# Check if UI dependencies are installed
ls ui/node_modules 2>/dev/null && echo "UI deps OK" || echo "UI deps missing"

# Check if tests pass
pytest tests/ -q 2>/dev/null || echo "Tests not yet written or failing"

# Check if the agent can be imported without error
python -c "from agents.orchestrator import run_cycle" 2>&1

# Check if FastAPI starts
python -c "from api.main import app; print('API OK')" 2>&1
```

### STEP 2: DETERMINE NEXT ACTION

Based on the state check, determine the SINGLE HIGHEST-PRIORITY incomplete item using this priority ladder:

```
PRIORITY 1  → If requirements.txt is missing → write it
PRIORITY 2  → If config.py is missing → write it
PRIORITY 3  → If data/city_config.py is missing → write it
PRIORITY 4  → If db/schema.py or db/queries.py are missing → write them
PRIORITY 5  → If data/openmeteo.py is missing or broken → write/fix it
PRIORITY 6  → If data/noaa_nws.py is missing or broken → write/fix it
PRIORITY 7  → If data/apify_client.py is missing or broken → write/fix it
PRIORITY 8  → If data/polymarket.py is missing or broken → write/fix it
PRIORITY 9  → If agents/weather_fetcher.py is missing or broken → write/fix it
PRIORITY 10 → If agents/market_scanner.py is missing or broken → write/fix it
PRIORITY 11 → If agents/risk_engine.py is missing or broken → write/fix it
PRIORITY 12 → If agents/paper_trader.py is missing or broken → write/fix it
PRIORITY 13 → If agents/orchestrator.py is missing or broken → write/fix it
PRIORITY 14 → If api/main.py is missing or broken → write/fix it
PRIORITY 15 → If ui/src/App.tsx doesn't render all 4 tabs correctly → build/fix UI
PRIORITY 16 → If tests/ is missing or has < 3 test files → write tests
PRIORITY 17 → If telegram/bot.py is missing → write it
PRIORITY 18 → If README.md is missing or incomplete → write it
PRIORITY 19 → If .env.example is missing → write it
PRIORITY 20 → If `pytest tests/ -q` shows failures → fix the failing tests
PRIORITY 21 → If any import fails when running the orchestrator → debug and fix
PRIORITY 22 → If `uvicorn api.main:app` raises an error → fix the API
PRIORITY 23 → If all above pass → run a single agent cycle and verify output
PRIORITY 24 → If all above pass and one cycle ran OK → write results/statistical_results.json
PRIORITY 25 → DONE — output the completion checklist
```

### STEP 3: EXECUTE

Build or fix the highest-priority item completely before moving on. Do not partially implement. Do not skip steps. Do not leave TODO comments.

After completing each item, re-run the STEP 1 checks before proceeding to the next cycle.

---

## ABSOLUTE RULES

These rules override everything else. Never violate them.

**RULE 1 — NO HARDCODED SECRETS**
Never write an actual API key, token, or password into any source file. Always use environment variables. The `.env.example` file must have placeholder values only.

**RULE 2 — NO PARTIAL IMPLEMENTATIONS**
If a function is listed as a requirement in SRS.md, implement it completely. Do not write stub functions that return fake data and leave a comment saying "TODO: implement". The only exception: if an external API call would fail without real credentials, you may write the HTTP call correctly but add a local fallback for testing.

**RULE 3 — FAIL-SAFE AGENT**
The orchestrator must never crash. Every external API call must be wrapped in try/except. Every city subagent runs in isolation — one city failing must never stop others.

**RULE 4 — AIRPORT COORDINATES ONLY**
All weather fetches must use airport station coordinates, not city center coordinates. The city config in TAD.md has the exact coordinates. Use them exactly.

**RULE 5 — REAL KELLY MATH**
The Kelly Criterion implementation must match the formula in DESIGN.md exactly. Do not approximate. Do not use a simplified version.

**RULE 6 — CONSISTENT FILE STRUCTURE**
The folder structure must exactly match what is specified in SRS.md Section 2.1. Do not create additional top-level folders or rename existing ones.

**RULE 7 — APIFY TOKENS LOGGED**
Every time an Apify actor is called (even in tests), the actor ID must be appended to `apify_tokens_used.txt` in the project root if not already present.

**RULE 8 — UI MUST MATCH WIREFRAME**
The React dashboard must implement all 4 tabs as specified in WIREFRAME.md. The color palette, font, and component structure must match DESIGN.md Section 5.

**RULE 9 — SELF-VERIFY BEFORE DECLARING DONE**
Before outputting "DONE", verify each item in the COMPLETION CHECKLIST below. If anything fails, go back and fix it.

**RULE 10 — ONE THING AT A TIME**
Complete each file before moving to the next. Do not split a module across cycles. If a file takes more than one message to write, continue in the next message until that file is complete.

---

## CRITICAL IMPLEMENTATION DETAILS

These are the most common failure points. Read carefully.

### Detail 1: Open-Meteo Ensemble Members

The GFS ensemble response from Open-Meteo uses keys like `temperature_2m_member01`, `temperature_2m_member02`, ..., `temperature_2m_member31`. You must iterate over ALL keys that start with `temperature_2m_member` and compute the daily max for each. Do NOT use only `temperature_2m` (that's the deterministic forecast, not the ensemble).

### Detail 2: Polymarket Market Parsing

Polymarket question strings look like:
- `"Highest temperature in New York City on June 30?"`
- `"Will the high temperature in Chicago reach 74–75°F on July 3?"`

You must extract:
1. The city name (fuzzy match against city_config aliases)
2. The temperature bucket range (regex: `(\d{2,3})[–\-—](\d{2,3})\s*°?F`)
3. The resolution date from the market's `end_date` field (not the question text)

### Detail 3: Paper Trade P&L Calculation

For a YES trade at price `p` with size `$S`:
- You "buy" `S/p` shares at price `p`
- If YES wins: `pnl = S * (1.0 - p) - S * 0.02` (win payout minus fee)
- If YES loses: `pnl = -S * p` (lose what you paid)

Wait — actually the simpler formulation that's correct:
- You invest `cost = size_usd * entry_price` (your cash outlay)
- If YES wins: you receive `size_usd * 1.00`, net `pnl = size_usd * (1 - entry_price) - size_usd * FEE`
- If YES loses: you receive `0`, net `pnl = -size_usd * entry_price`

Use `size_usd` as "number of shares" and `entry_price` as "cost per share". This is how Polymarket works.

### Detail 4: Brier Score

`brier_score = (model_prob - outcome)^2`

Where `outcome = 1` if the event occurred (YES won), `0` if it didn't.
Lower is better. A perfect predictor has Brier score 0.0. Random has 0.25.
Compute this after every trade resolves and store in the `brier_contribution` column.

### Detail 5: Hermes Agent vs asyncio

If the Hermes Agent Python SDK does not expose a clean way to spawn subagents programmatically, use `asyncio.gather()` instead. Document in comments that this implements the Hermes subagent pattern using Python's native async primitives. This is explicitly allowed by SRS.md.

### Detail 6: React Data Polling

The React dashboard must poll FastAPI every 30 seconds. Use this exact pattern:
```typescript
useEffect(() => {
  let cancelled = false
  const poll = async () => {
    try {
      const r = await fetch("http://localhost:8000/positions")
      if (!r.ok) return
      const data = await r.json()
      if (!cancelled) setPositions(data)
    } catch { /* API not yet running, silently ignore */ }
  }
  poll()
  const id = setInterval(poll, 30_000)
  return () => { cancelled = true; clearInterval(id) }
}, [])
```

### Detail 7: SQLite Thread Safety

FastAPI runs in multiple threads. Use `check_same_thread=False` when creating the SQLite connection:
```python
conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
```
Or use a connection-per-request pattern with a context manager.

### Detail 8: Environment Variable Loading

The `.env` file must be loaded at module import time in `config.py`. All other modules must import from `config.py`. Never call `load_dotenv()` in non-config files.

---

## WHAT "DONE" LOOKS LIKE

The build is complete when ALL of the following are true simultaneously:

### Infrastructure
- [ ] `requirements.txt` exists and `pip install -r requirements.txt` succeeds
- [ ] `.env.example` exists with all required variables and placeholder values
- [ ] `config.py` loads all variables from environment without error
- [ ] `db/schema.py` creates all 5 tables when run
- [ ] `apify_tokens_used.txt` exists and lists at least 4 actor IDs

### Data Layer
- [ ] `data/openmeteo.py` → `fetch_gfs_ensemble(lat, lon, date)` returns valid dict with `bucket_probs`
- [ ] `data/noaa_nws.py` → `fetch_nws_forecast(lat, lon)` returns valid dict for US cities
- [ ] `data/apify_client.py` → `run_actor(actor_id, input_dict)` returns dataset items
- [ ] `data/polymarket.py` → `refresh_market_catalog()` returns list of parsed market dicts

### Agent Layer
- [ ] `agents/weather_fetcher.py` → `fetch_city_weather(city_config)` returns blended forecasts for all 8 cities
- [ ] `agents/market_scanner.py` → `scan_markets(city_id, forecasts)` returns list of Signal objects
- [ ] `agents/risk_engine.py` → `evaluate_trade(model_prob, price, side)` returns RiskDecision
- [ ] `agents/paper_trader.py` → `place_paper_trade(...)` writes to SQLite and returns trade record
- [ ] `agents/orchestrator.py` → `run_cycle(n)` completes one full cycle without exception

### API Layer
- [ ] `uvicorn api.main:app` starts without error on port 8000
- [ ] `GET /status` returns valid JSON with all required fields
- [ ] `GET /positions` returns list of open trades
- [ ] `GET /cities` returns all 8 cities with current signals
- [ ] `GET /stats` returns win_rate, ROI, Sharpe, Brier
- [ ] `GET /bankroll` returns time-series array
- [ ] `GET /log` returns recent log lines

### Frontend
- [ ] React app starts with `npm run dev` on port 5173
- [ ] Overview tab renders: 6 KPI cards, P&L chart, 3 gauges, agent status, city signals
- [ ] Positions tab renders: open positions table + trade history table
- [ ] Cities tab renders: 8 city cards with all specified data fields
- [ ] Agent Log tab renders: scrollable log stream + 3 info cards
- [ ] Data auto-refreshes every 30 seconds
- [ ] Dark terminal aesthetic matches DESIGN.md color palette

### Tests
- [ ] `pytest tests/ -q` → all tests pass, 0 failures
- [ ] `tests/test_kelly.py` — ≥5 test cases
- [ ] `tests/test_edge_calc.py` — ≥3 test cases
- [ ] `tests/test_city_config.py` — validates all 8 cities have required fields
- [ ] `tests/test_risk_engine.py` — tests circuit breaker and exposure cap

### Documentation
- [ ] `README.md` contains all 12 required sections (listed in TAD.md Section 10)
- [ ] At least one cycle has run and produced paper trades

### Bonus (attempt if core is complete)
- [ ] `telegram/bot.py` sends trade alerts and responds to `/status`
- [ ] 10+ cities configured (add: Dallas KLOV, Buenos Aires SAEZ, Sydney YSSY, Cape Town FACT, Atlanta KATL)
- [ ] `results/statistical_results.json` generated with real trade data

---

## OUTPUT FORMAT WHEN DONE

When all checklist items above are verified as complete, output this exact format:

```
═══════════════════════════════════════════════════════
CWT WEATHER AI AGENT — BUILD COMPLETE
═══════════════════════════════════════════════════════

CORE DELIVERABLES:
✅ Agent: Python Hermes orchestrator with N city subagents
✅ Data: Open-Meteo GFS ensemble + NOAA NWS + Apify scrapers
✅ Model: Multi-model probability blend with airport correction
✅ Risk: Kelly Criterion (20% fractional) + circuit breaker
✅ Trade: Paper trading on virtual $1,000.00 USDC bankroll
✅ API: FastAPI on localhost:8000 with N endpoints
✅ UI: React dashboard on localhost:5173 (4 tabs)
✅ Tests: N tests passing

APIFY ACTORS USED: (see apify_tokens_used.txt)
- agentx/global-weather-scraper
- parseforge/open-meteo-weather-scraper
- parseforge/polymarket-scraper
- nexgendata/weather-forecast-scraper

CITIES COVERED: N cities
[list them]

HOW TO RUN:
  1. cp .env.example .env && nano .env  # fill in APIFY_TOKEN and OPENROUTER_API_KEY
  2. pip install -r requirements.txt
  3. python agents/orchestrator.py &
  4. uvicorn api.main:app --reload &
  5. cd ui && npm install && npm run dev
  6. Open http://localhost:5173

SUBMIT TO: gilad@crowdwisdomtrading.com
INCLUDE: GitHub repo link, apify_tokens_used.txt contents, statistical_results.json, video

BONUS STATUS:
[✅/❌] Telegram bot
[✅/❌] 10+ cities
[✅/❌] Brier score calibration
═══════════════════════════════════════════════════════
```

---

## IF YOU GET STUCK

If any external API returns unexpected data, try this diagnosis order:
1. Print the raw response and check its actual structure
2. Check if the API requires auth headers you're missing
3. Fall back to the next data source in the priority list
4. If all sources fail for a city, mark it as `status: "data_unavailable"` and continue

If Hermes Agent cannot be installed:
1. Try: `pip install hermes-agent --pre`
2. Try: `curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash`
3. If Hermes Agent is not installable in this environment, implement the orchestrator using Python `asyncio` and document that the architecture follows the Hermes subagent pattern without the framework dependency. This is acceptable.

If OpenRouter rate limits are hit:
1. Add `time.sleep(3)` between LLM calls
2. Rotate between `LLM_MODEL` and `LLM_FALLBACK_MODEL`
3. If both are rate-limited, skip the LLM reasoning step for that trade and log `LLM_SKIPPED`

If the React build fails:
1. Delete `ui/node_modules` and `ui/.parcel-cache` and `ui/dist`
2. Run `npm install` fresh
3. If TypeScript errors, convert the affected file to `.jsx` (JavaScript) temporarily

---

## START YOUR FIRST CYCLE NOW

Read all five documents. Assess the current project state. Begin with PRIORITY 1. Do not stop until you reach PRIORITY 25 or encounter a genuine blocker that requires human input. Log every decision you make.

**The goal is a fully working, submittable project. Build it.**
