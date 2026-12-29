/**
 * Measured analysis time per line, kept in this browser: every finished analysis records
 * `elapsed ms / lines`. Time estimates on the region screen are shown only when a measurement exists.
 */
const KEY = "typetrace.latency.v1";
interface Rec { lines: number; ms: number }

function read(): Rec[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]") as Rec[];
    return Array.isArray(v) ? v.slice(-10) : [];
  } catch {
    return [];
  }
}

export function recordLatency(lines: number, ms: number): void {
  if (lines < 1 || ms <= 0) return;
  try {
    localStorage.setItem(KEY, JSON.stringify([...read(), { lines, ms }].slice(-10)));
  } catch {
    /* storage unavailable: no estimate */
  }
}

/** Mean seconds per line over the last runs, or null before the first measurement. */
export function secondsPerLine(): number | null {
  const r = read();
  if (r.length === 0) return null;
  const lines = r.reduce((a, x) => a + x.lines, 0);
  const ms = r.reduce((a, x) => a + x.ms, 0);
  return lines > 0 ? ms / lines / 1000 : null;
}

/** "~12 s" / "~3 min" for n lines, or null with no measurement. */
export function estimate(n: number): string | null {
  const s = secondsPerLine();
  if (s == null || n < 1) return null;
  const t = s * n;
  return t < 90 ? `~${Math.max(1, Math.round(t))} s` : `~${Math.round(t / 60)} min`;
}
