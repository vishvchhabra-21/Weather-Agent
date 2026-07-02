// Plain-English explanations for every metric/term shown in the UI.
// Keyed by a short slug so an <InfoTip term="..."/> stays consistent everywhere.
// Each entry: a short title + a 1–3 sentence explanation aimed at a non-expert.

export interface GlossaryEntry {
  title: string;
  body: string;
}

export const GLOSSARY: Record<string, GlossaryEntry> = {
  // ── Money / performance ────────────────────────────────────────────────────
  bankroll: {
    title: "Bankroll",
    body: "The agent's virtual cash for paper trading. It starts at $1,000 and rises or falls as trades resolve. No real money is ever used.",
  },
  openPnl: {
    title: "Open P&L",
    body: "Unrealized profit/loss on positions that are still open — how much you'd gain or lose if every open position settled at the current market price right now.",
  },
  realizedPnl: {
    title: "Realized P&L",
    body: "Profit or loss that is already locked in from positions that have fully resolved (the market closed and paid out).",
  },
  totalPnl: {
    title: "Total P&L",
    body: "Bankroll change since the $1,000 start — realized profit/loss plus the value of open positions.",
  },
  exposure: {
    title: "Exposure",
    body: "How much of the bankroll is currently committed to open bets. Shown as a % of bankroll and in dollars. The risk engine caps total exposure at 40%.",
  },
  winRate: {
    title: "Win Rate",
    body: "Share of resolved trades that ended profitable. Useful, but a high win rate with small wins and big losses can still lose money — read it alongside ROI.",
  },
  roi: {
    title: "ROI (Return on Investment)",
    body: "Total profit as a percentage of the money staked. +8% means the agent earned 8 cents for every dollar it risked.",
  },
  brier: {
    title: "Brier Score",
    body: "Measures how well-calibrated the forecasts are — the average squared gap between predicted probability and what actually happened. Lower is better (0 = perfect, 0.25 = a coin-flip guesser).",
  },
  sharpe: {
    title: "Sharpe Ratio",
    body: "Return earned per unit of risk (volatility). Higher is better: it rewards steady gains and penalizes wild swings. Above 1 is generally considered good.",
  },
  maxDrawdown: {
    title: "Max Drawdown",
    body: "The largest peak-to-trough drop in equity so far — the worst losing streak measured from a high point. Smaller is safer.",
  },
  cumulativeEquity: {
    title: "Cumulative Equity",
    body: "Total account value over time (bankroll + value of open positions). The trend line shows whether the strategy is growing the account.",
  },

  // ── Risk engine ─────────────────────────────────────────────────────────────
  kelly: {
    title: "Kelly Criterion",
    body: "A formula for bet sizing that maximizes long-run growth: bigger edge → bigger bet. This agent uses fractional Kelly (20% of full Kelly) to stay conservative and smooth out variance.",
  },
  kellyFraction: {
    title: "Kelly Fraction",
    body: "The share of bankroll this specific bet used, as recommended by the Kelly formula, before caps are applied. Larger edges produce larger fractions.",
  },
  maxBet: {
    title: "Max Bet",
    body: "A hard cap on any single position (5% of bankroll) so one bad trade can't do outsized damage, even if Kelly suggests more.",
  },
  exposureCap: {
    title: "Exposure Cap",
    body: "The ceiling on total money in open positions at once (40% of bankroll). New trades are blocked once this is reached.",
  },
  circuitBreaker: {
    title: "Circuit Breaker",
    body: "An automatic safety halt. If the account drops 10% in a day, the agent stops opening new trades until conditions reset — preventing a bad day from becoming a disaster.",
  },

  // ── Signals / edge ────────────────────────────────────────────────────────
  edge: {
    title: "Edge",
    body: "The gap between the agent's estimated probability and the market's price. A +12% edge means the model thinks the outcome is 12 percentage points more likely than the market is pricing. Edge is why a trade is worth taking.",
  },
  modelProb: {
    title: "Model Probability (MDL)",
    body: "The agent's own estimate of how likely the outcome is, built from weather-forecast data. Compared against the market price to find an edge.",
  },
  marketPrice: {
    title: "Market Price (MKT)",
    body: "What Polymarket is currently charging for the 'YES' share, which equals the crowd's implied probability. A price of 0.60 = the market thinks there's a 60% chance.",
  },
  signal: {
    title: "Trade Signal",
    body: "The agent's recommendation this cycle. BUY YES / BUY NO when the edge clears the threshold, otherwise HOLD. Direction depends on whether the model is more or less confident than the market.",
  },
  bucket: {
    title: "Temperature Bucket",
    body: "Weather markets ask 'will the daily high land in this range?' Each bucket is a 1°F band (e.g. 71–72°F). The agent estimates the probability for each bucket.",
  },
  side: {
    title: "Side (YES / NO)",
    body: "Which outcome the position is betting on. YES pays out if the event happens; NO pays out if it doesn't. You can profit from either side if it's mispriced.",
  },

  // ── Hedging ─────────────────────────────────────────────────────────────
  hedge: {
    title: "Hedge",
    body: "A protective trade on the opposite side of an existing position. When the forecast shifts enough against an open bet, the agent opens a counter-position to cap the potential loss instead of riding it out.",
  },

  // ── Weather model ─────────────────────────────────────────────────────────
  ensemble: {
    title: "Ensemble Forecast",
    body: "Weather models are run many times with slightly different starting conditions (here, 31 GFS members). The spread of outcomes gives a probability distribution, not just one guess.",
  },
  sigma: {
    title: "σ (Forecast Spread)",
    body: "The standard deviation of the ensemble forecast — how much the members disagree. A small σ means high confidence; a large σ means an uncertain forecast and a wider probability spread.",
  },
  station: {
    title: "Weather Station",
    body: "Markets resolve against the official high recorded at a specific airport station (e.g. KNYC for New York). The agent forecasts that exact station.",
  },

  // ── Trade lifecycle ─────────────────────────────────────────────────────────
  entryPrice: {
    title: "Entry Price",
    body: "The share price the agent paid when opening the position (between 0 and 1). Profit is the difference between this and the resolution/exit price.",
  },
  currentPrice: {
    title: "Current Price",
    body: "The market's latest price for this position's share. Compared to the entry price, it drives the unrealized P&L.",
  },
  hoursToResolution: {
    title: "Hours to Resolution",
    body: "Time until this market closes and settles. Turns amber under 6 hours — the forecast is most reliable close to resolution, so it's a key moment for hedging decisions.",
  },
  status: {
    title: "Trade Status",
    body: "FILLED = position opened · RESOLVED = market settled and paid · HEDGED = a protective opposite trade was added · SKIP = signal seen but not traded · EXPIRED = closed with no fill.",
  },

  // ── Infra ────────────────────────────────────────────────────────────────
  cycle: {
    title: "Cycle",
    body: "One full pass of the agent: fetch weather → update the model → compare to markets → size and place trades. Cycles repeat on a fixed interval.",
  },
  llm: {
    title: "LLM Reasoning",
    body: "A large language model (run free via OpenRouter) reviews each cycle's signals and explains the trade decisions in plain language. It adds judgment on top of the statistical model.",
  },
  apify: {
    title: "Apify Scrapers",
    body: "Apify is a scraping platform. The agent uses it to pull local per-country weather data that isn't available from the global forecast APIs.",
  },
  cityStatus: {
    title: "City Status",
    body: "ACTIVE = holding a live position · WATCH = an edge is forming, monitoring closely · IDLE = no actionable signal right now.",
  },
};
