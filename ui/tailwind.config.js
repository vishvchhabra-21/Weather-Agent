/** @type {import('tailwindcss').Config} */
// Palette + typography from the Reflect "starlit violet cosmos" style reference.
// A near-black indigo void, a single lavender accent, and rim-light glows instead
// of drop shadows. Semantic green/red are retained (trading dashboard needs them)
// but tuned to sit calmly on the violet canvas.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#030014",        // void canvas — page background
        surface: "#060317",   // midnight surface — cards
        surface2: "#10093a",  // deep indigo — elevated / hover
        border: "#241d44",    // subtle violet hairline
        borderlt: "#332a5c",  // brighter divider
        primary: "#9382ff",   // lavender accent — links, active, focus, headings punctuation
        iris: "#5046e4",      // supporting violet — primary CTA fill
        text: "#f4f0ff",      // lilac white — primary text
        muted: "#a8a6b7",     // ash — secondary text
        muted2: "#918ea0",    // fog — tertiary / metadata
        steel: "#54525f",     // deepest readable neutral
        // ── Semantic (kept for a trading UI, tuned for the violet canvas) ──
        profit: "#34d399",    // emerald — gains, wins, YES, active
        loss: "#fb7185",      // rose — losses, NO, circuit breaker
        danger: "#fb7185",
        warning: "#fbbf24",   // amber — caution, watch, edge
        edge: "#fbbf24",
        risk: "#fb923c",
        llm: "#c4b5fd",       // light violet — LLM reasoning
        data: "#9cb2ff",      // cosmic blue — data feeds
        info: "#918ea0",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        display: ["'DM Sans'", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "'SF Mono'", "ui-monospace", "monospace"],
      },
      borderRadius: {
        none: "0px",
        sm: "5px",     // buttons, inputs, small controls (Reflect: 5px)
        DEFAULT: "5px",
        lg: "12px",
        xl: "16px",
        "2xl": "16px", // cards (Reflect: 16px)
        badge: "32px",
        full: "999px",
      },
      boxShadow: {
        // Rim-light inset glow — Reflect's signature elevation (no drop shadows).
        glow: "inset 0 0 24px rgba(255,255,255,0.04)",
        glow2: "inset 0 0 24px rgba(255,255,255,0.06)",
        violet: "inset 0 -7px 11px rgba(147,130,255,0.14)",
        tip: "0 12px 40px rgba(3,0,20,0.7)",
      },
      keyframes: {
        pulse2: {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
        twinkle: {
          "0%, 100%": { opacity: "0.5" },
          "50%": { opacity: "0.9" },
        },
        tipin: {
          "0%": { opacity: "0", transform: "translateY(-2px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        pulse2: "pulse2 1.8s ease-in-out infinite",
        twinkle: "twinkle 6s ease-in-out infinite",
        tipin: "tipin 0.12s ease-out",
      },
    },
  },
  plugins: [],
};
