import type { Candidate, RegionResult } from "../api/types";
import verdict from "../generated/verdict.json";

/** `equivalent_delta` from configs/default.toml (build-time), never a literal in the UI. */
export const EQUIVALENT_DELTA: number = verdict.equivalent_delta;

interface TierStat { n: number; precision: number; lo: number; hi: number }
export type TierReport = Partial<Record<"match" | "likely_match" | "best_guess", TierStat>> | null;
export const TIERS = (verdict as { tiers: TierReport }).tiers;

/** Every other design within `equivalent_delta` of the best candidate's D (the "Best guess" list; never a fixed top-N). */
export function rivals(r: RegionResult): Candidate[] {
  const b = r.best;
  if (!b) return [];
  const seen = new Set<string>([b.group]);
  return r.candidates.filter((c) => {
    if (c.group === b.group || seen.has(c.group)) return false;
    if (c.d_score - b.d_score >= EQUIVALENT_DELTA) return false;
    seen.add(c.group);
    return true;
  });
}

/** `approximate` with no rival design within the delta: shown as "Likely match". */
export const isLikelyMatch = (r: RegionResult): boolean => r.verdict === "approximate" && rivals(r).length === 0;

/** "93.1% (95% CI 89.0 to 95.8, n = 226)" from the generated report, or null before any measurement exists. */
export function tierText(key: "match" | "likely_match" | "best_guess"): string | null {
  const t = TIERS?.[key];
  return t ? `${(100 * t.precision).toFixed(1)}% (95% interval ${(100 * t.lo).toFixed(1)} to ${(100 * t.hi).toFixed(1)}, n = ${t.n})` : null;
}
