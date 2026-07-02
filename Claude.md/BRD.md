# Business Requirements Document (BRD)
## CWT Weather AI Trading Agent
**Project:** Polymarket Weather Market Prediction & Paper Trading System
**Client:** CrowdWisdomTrading (CWT) — gilad@crowdwisdomtrading.com
**Author:** Vishv Chhabra
**Version:** 1.0
**Date:** 2026-06-29
**Submission Deadline:** 7 days from receipt

---

## 1. Executive Summary

CrowdWisdomTrading requires an autonomous AI agent that trades profitably on Polymarket weather prediction markets across a minimum of 5 global cities. The agent must fetch global and local weather data, build a probability model that compares forecast probabilities against market-implied probabilities, and place paper trades using risk-managed position sizing (Kelly Criterion). The system must be accompanied by a user interface that surfaces agent decisions, risk metrics, and historical prediction performance in real time.

This document defines every business objective, scope boundary, constraint, and success criterion that the engineering implementation must satisfy. It is the single source of truth for what the system must do and why.

---

## 2. Business Context

### 2.1 The Market Opportunity

Polymarket hosts 167+ active weather markets at any given time, covering daily city temperatures, precipitation events, hurricane landfalls, and global climate benchmarks. Each contract asks a binary question (e.g., "Will the high temperature at LaGuardia Airport on July 3 fall between 74–75°F?") and resolves to $1.00 (YES) or $0.00 (NO).

The core inefficiency that this system exploits: **market prices lag professional weather model updates**. When GFS or ECMWF publishes a new 6-hourly model run that materially shifts a temperature forecast, the Polymarket price does not instantly adjust — it adjusts only when enough traders act on the new information. This window (5–60 minutes on major markets, hours on secondary markets) is the primary source of edge.

### 2.2 Why This Agent Is Needed

Manual trading of this edge is impractical at scale:
- Weather models update every 6 hours across dozens of cities simultaneously
- Each city requires matching the correct airport station to the correct Polymarket contract
- Position sizing requires mathematical Kelly calculations per trade
- Hedging decisions must be made within minutes of model shifts

An automated Hermes Agent running on a 30-minute cycle solves all four problems simultaneously.

### 2.3 Stakeholder Summary

| Stakeholder | Role | Primary Interest |
|---|---|---|
| Gilad (CWT CEO) | Evaluator / Business Owner | Profitable edge, clean code, scalable architecture |
| Vishv Chhabra | Developer / Intern Candidate | Demonstrate full-stack AI agent competency |
| Polymarket | Platform | N/A (public API used, paper trading mode) |

---

## 3. Business Objectives

### BO-01: Demonstrate Profitable Edge in Paper Trading
The system must generate positive expected value over a minimum of 20 paper trades during the 7-day assessment period. The minimum acceptable return is +5% on starting bankroll ($1,000 USDC simulated).

### BO-02: Cover Minimum 5 Cities Simultaneously
The agent must run concurrently across at minimum 5 global cities. Each city must have its own weather data pipeline, market scanner, and independent position tracking.

### BO-03: Implement Sound Risk Management
Every trade must be sized using the Kelly Criterion (fractional, 20%). The system must enforce hard caps: max 5% bankroll per trade, max 40% gross exposure, and a -10% daily drawdown circuit breaker.

### BO-04: Deliver Working Hermes Agent Architecture
The orchestration must use the NousResearch Hermes Agent framework as the top-level agent, with subagents spawned per city. The LLM provider must be OpenRouter with a free-tier model.

### BO-05: Demonstrate Apify Integration
The system must use Apify actors for at least one data scraping operation (weather or Polymarket data) and include the Apify tokens used in the submission.

### BO-06: Provide a User Interface
A dashboard must exist that shows live agent status, open positions, Kelly sizing details, risk metrics, and prior prediction history. Evaluators must be able to understand what the agent is doing without reading code.

### BO-07: Submit Full Deliverables Package
GitHub repository, Apify tokens used, output examples, statistical results, and a video recording of the agent running and placing orders.

---

## 4. Scope

### 4.1 In Scope

| # | Feature |
|---|---|
| S-01 | Multi-city weather data ingestion (Open-Meteo GFS 31-member ensemble, NOAA NWS, Apify scrapers) |
| S-02 | Polymarket weather market discovery and parsing (Gamma API + CLOB API + Apify scraper) |
| S-03 | Airport-station-to-market matching with city-center correction |
| S-04 | Multi-model forecast blending (weighted probability from ECMWF, GFS, NWS) |
| S-05 | Edge calculation: model_probability vs market_implied_probability |
| S-06 | Kelly Criterion position sizing with fractional Kelly and hard caps |
| S-07 | Paper trading execution (virtual $1,000 USDC bankroll, SQLite persistence) |
| S-08 | Hedging logic triggered by material model forecast shifts |
| S-09 | Hermes Agent orchestration with per-city subagents |
| S-10 | OpenRouter LLM integration for qualitative signal reasoning |
| S-11 | FastAPI REST backend exposing agent state to the UI |
| S-12 | React dashboard (or Streamlit fallback) with 6 functional panels |
| S-13 | Brier score calibration tracking per city after resolution |
| S-14 | SQLite database for all state persistence |
| S-15 | Telegram bot for trade alerts and daily summary (bonus) |
| S-16 | Scaling to 10+ cities (bonus) |
| S-17 | Statistical results export (win rate, Sharpe, ROI, Brier scores) |

### 4.2 Out of Scope

| # | Exclusion | Reason |
|---|---|---|
| OS-01 | Live USDC trading with real funds | Paper trading only per project spec |
| OS-02 | Custom weather model training | Use existing NWP model APIs |
| OS-03 | Mobile application | Web dashboard only |
| OS-04 | Non-weather Polymarket markets | Scope limited to weather category |
| OS-05 | User authentication / multi-user | Single-user system for assessment |

---

## 5. Business Rules

### BR-01: Minimum Edge Threshold
The system must only place trades when `model_probability − market_price ≥ 0.10` (10 percentage points). Smaller divergences do not reliably cover Polymarket's ~2% fee structure.

### BR-02: Forecast Horizon Limit
The system must not place new trades on markets resolving more than 72 hours in the future. Forecast accuracy degrades significantly beyond this horizon.

### BR-03: Airport Station Resolution
All temperature forecasts must be fetched for the exact GPS coordinates of the airport weather station that Polymarket uses for resolution — not city-center coordinates. City-center bias introduces 3–8°F systematic error on 1–2°F bucket markets.

### BR-04: Minimum Liquidity
The system must not trade markets with total liquidity below $200 USDC. Insufficient liquidity creates unrealistic paper fill assumptions.

### BR-05: Kelly Circuit Breaker
If cumulative daily drawdown exceeds 10% of the starting bankroll for that day, the system must halt all new position opening until the next calendar day (UTC).

### BR-06: Confidence Floor
The system must not trade when the model ensemble standard deviation across member forecasts exceeds 3°F. High disagreement between model members signals genuinely unpredictable weather.

### BR-07: LLM Reasoning Log
Every trade decision must include a text summary generated by the OpenRouter LLM explaining the meteorological rationale. This log must be stored and surfaced in the UI.

---

## 6. Constraints

| Type | Constraint |
|---|---|
| Framework | Must use NousResearch Hermes Agent as the primary orchestration framework |
| LLM Provider | Must use OpenRouter with a free-tier model (DeepSeek R1, Llama 4, or equivalent) |
| Data Scraping | Must use Apify for at least one data pipeline |
| Language | Python (backend/agents); React or Streamlit (frontend) |
| Database | SQLite (lightweight, zero-config, assessment-appropriate) |
| Trading Mode | Paper trading only — no real funds, no wallet connections |
| Timeline | 5–7 calendar days |
| Budget | $0 in API costs (all free-tier sources) |

---

## 7. Assumptions

- A-01: Polymarket weather markets for the 5 target cities will be available with sufficient liquidity throughout the 7-day window.
- A-02: Open-Meteo, NOAA NWS, and Polymarket Gamma APIs will remain accessible on their free tiers without requiring payment.
- A-03: The evaluator will run the system locally using the provided setup instructions.
- A-04: The 7-day period will include at minimum 10 markets that resolve, enabling meaningful statistical measurement.
- A-05: Hermes Agent framework is installable on the developer's local environment.

---

## 8. Success Criteria

| ID | Criterion | Measurement |
|---|---|---|
| SC-01 | Agent covers ≥5 cities | Count of cities with active pipelines |
| SC-02 | ≥20 paper trades placed | Trade log row count |
| SC-03 | Positive ROI on paper bankroll | (Final bankroll − $1,000) / $1,000 > 0 |
| SC-04 | Hermes Agent orchestration functional | Agent runs full cycle without manual intervention |
| SC-05 | Apify actor integration confirmed | Apify token list included in submission |
| SC-06 | UI shows all 6 required panels | Visual confirmation in video |
| SC-07 | Statistical results exportable | Win rate, Sharpe ratio, Brier scores computed |
| SC-08 | Video demonstrating live trades | Recorded Loom or equivalent |
| SC-09 | GitHub repo with clean structure | Public repo link in email |

---

## 9. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Polymarket weather market liquidity too low | Medium | High | Expand to 10+ cities; secondary markets always available |
| Hermes Agent framework learning curve | High | High | Implement core logic as plain Python first; wrap in Hermes second pass |
| Free OpenRouter model rate limits hit | Medium | Medium | Implement exponential backoff; rotate between free model IDs |
| Weather markets close before enough trades resolve | Medium | High | Target short-horizon (<48h) markets preferentially |
| Airport vs city-center mismatch causing losses | Low | High | Hard-coded airport GPS coordinates; unit tested |

---

## 10. Deliverables Checklist

- [ ] GitHub/GitLab repository (public)
- [ ] Apify tokens used (listed in submission email)
- [ ] Output examples (screenshots of dashboard + trades)
- [ ] Statistical results file
- [ ] Video recording of agent running and placing orders
- [ ] README with setup instructions
- [ ] This BRD and all project documentation

---

*End of BRD*
