// Display formatting rules from DESIGN §5.1.
export const usd = (n: number | null | undefined) =>
  n == null ? "—" : `$${n.toFixed(2)}`;

export const usdSigned = (n: number | null | undefined) =>
  n == null ? "—" : `${n >= 0 ? "+" : "-"}$${Math.abs(n).toFixed(2)}`;

export const pct = (n: number | null | undefined, digits = 1) =>
  n == null ? "—" : `${(n * 100).toFixed(digits)}%`;

export const pctSigned = (n: number | null | undefined, digits = 1) =>
  n == null ? "—" : `${n >= 0 ? "+" : ""}${(n * 100).toFixed(digits)}%`;

export const price = (n: number | null | undefined) =>
  n == null ? "—" : n.toFixed(3);

export const temp = (n: number | null | undefined) =>
  n == null ? "—" : `${Math.round(n)}°F`;

export const num = (n: number | null | undefined, digits = 3) =>
  n == null ? "—" : n.toFixed(digits);

export function countdown(nextIso: string | null): string {
  if (!nextIso) return "--:--";
  const diff = new Date(nextIso).getTime() - Date.now();
  if (diff <= 0) return "00:00";
  const m = Math.floor(diff / 60000);
  const s = Math.floor((diff % 60000) / 1000);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}
