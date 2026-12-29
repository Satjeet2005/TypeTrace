import type { Candidate, RegionResult } from "../api/types";

/** True Unicode minus (DESIGN 2.3) for readouts; ASCII '-' stays in copyable code. */
export const U_MINUS = "\u2212";

export function num(v: number, digits = 3): string {
  const s = Math.abs(v).toFixed(digits);
  return v < 0 && Number(s) !== 0 ? U_MINUS + s : s;
}

export function signed(v: number, digits = 3): string {
  const s = Math.abs(v).toFixed(digits);
  return (v < 0 ? U_MINUS : "+") + s;
}

/** Trim trailing zeros: 48 -> "48", 63.66 -> "63.66". */
export function trim(v: number, digits = 2): string {
  return Number(v.toFixed(digits)).toString();
}

export const em = (v: number) => `${num(v, 3)} em`;

export function truncate(text: string, n = 24): string {
  return text.length <= n ? text : `${text.slice(0, n - 1)}\u2026`;
}

export const VERDICT_MARK = { match: "\u2713", equivalent_set: "=", approximate: "\u2248", unknown: "\u00d7" } as const;
export const VERDICT_LABEL = {
  match: "Match",
  equivalent_set: "Equivalent set",
  approximate: "Approximate",
  unknown: "Unknown",
} as const;

/** CSS weight names for the header ("SemiBold 600"). */
export function weightName(w: number): string {
  const names: [number, string][] = [
    [150, "Thin"], [250, "ExtraLight"], [350, "Light"], [450, "Regular"], [550, "Medium"],
    [650, "SemiBold"], [750, "Bold"], [850, "ExtraBold"], [1001, "Black"],
  ];
  return names.find(([max]) => w < max)?.[1] ?? "Regular";
}

export interface CssValues {
  family: string;
  /** font-family stack: the canonical family, or every member family for an equivalent set. */
  stack: string[];
  sizePx: number;
  /** CSS font-weight: the exact axis value snapped to the nearest 100 (MISSING_SCREENS B). */
  weight: number;
  /** Exact fitted weight (variable axis value); equals ``weight`` for static fonts. */
  weightExact: number;
  letterSpacingEm: number;
  dpr: number;
}

/** The DPR the engine used (or the first assumed one) when the user has not chosen one. */
export function baseDpr(r: RegionResult): number {
  return r.dpr ?? r.assumed_dpr?.[0] ?? 1;
}

/**
 * CSS values for ``dpr``, derived from engine values only: ``font-size = size_px / dpr``
 * (the engine's fitted device-pixel size); weight, spacing and family are the engine's own.
 */
export function cssValues(r: RegionResult, dpr: number, useAlternative = false, pick?: Candidate | null): CssValues | null {
  const picked = pick && pick.font_id !== r.best?.font_id ? pick : null;
  const best: Candidate | null | undefined = picked ?? (useAlternative ? alternative(r) : r.best);
  const css = r.css[0];
  if (!best || !css) return null;
  const sizeDevice = picked || useAlternative ? best.params.size_px : (r.size_px ?? best.params.size_px);
  // an equivalent set is written as one stack of its identical-outline member families (engine css[].font_family)
  const stack = !picked && !useAlternative && r.verdict === "equivalent_set" && best.members.length > 1 ? best.members : [displayName(best)];
  const exact = picked || useAlternative ? (best.params.weight ?? css.font_weight) : css.font_weight;
  return {
    family: displayName(best),
    stack,
    sizePx: sizeDevice / dpr,
    weight: snapWeight(exact),
    weightExact: Math.round(exact),
    letterSpacingEm: picked || useAlternative ? best.params.tracking_px / sizeDevice : css.letter_spacing_em,
    dpr,
  };
}

/** One name per equivalence group (the engine's canonical family), else the file's family. */
export function displayName(c: Candidate): string {
  return c.canonical_family || c.family;
}

/** Nearest CSS weight step (100..900). */
export function snapWeight(w: number): number {
  return Math.min(900, Math.max(100, Math.round(w / 100) * 100));
}

/** Closest open alternative of an Unknown verdict: the engine's best candidate. */
export function alternative(r: RegionResult): Candidate | null | undefined {
  return r.best;
}

export type SnippetFormat = "CSS" | "rem" | "Tailwind" | "JSON";

/** A comment line for the verdicts that need one (MISSING_SCREENS A3, A4). */
export function verdictComment(r: RegionResult): string | null {
  if (r.verdict === "approximate") return "/* closest match, not exact */";
  if (r.verdict === "unknown") return "/* closest open alternative; original font unknown */";
  return null;
}

export function snippet(r: RegionResult, v: CssValues, fmt: SnippetFormat): string {
  const fam = v.stack.map((f) => `'${f}'`).join(", ") + (v.stack.length > 1 ? ", sans-serif" : "");
  const size = trim(v.sizePx, 2);
  const ls = trim(v.letterSpacingEm, 3);
  const comment = verdictComment(r);
  const axis = v.weightExact !== v.weight ? `/* variable font: wght ${v.weightExact} */` : null;
  const head = [comment, axis].filter(Boolean).join("\n");
  const headNl = head ? `${head}\n` : "";
  switch (fmt) {
    case "CSS":
      return `${headNl}font-family: ${fam};\nfont-size: ${size}px;\nfont-weight: ${v.weight};\nletter-spacing: ${ls}em;`;
    case "rem":
      return `${headNl}font-family: ${fam};\nfont-size: ${trim(v.sizePx / 16, 3)}rem;\nfont-weight: ${v.weight};\nletter-spacing: ${ls}em;`;
    case "Tailwind":
      return `${comment ? `// ${comment.slice(3, -3).trim()}\n` : ""}font-[${v.stack[0]?.replace(/ /g, "_")}] text-[${size}px] font-[${v.weight}] tracking-[${ls}em]`;
    case "JSON":
      return JSON.stringify(
        { fontFamily: v.stack, fontSize: `${size}px`, fontWeight: v.weight, fontWeightAxis: v.weightExact, letterSpacing: `${ls}em`, dpr: v.dpr },
        null,
        2,
      );
  }
}

/** CSS block for "Copy all CSS" (one per region, each commented with the text). */
export function regionCssBlock(r: RegionResult, dpr: number): string {
  const v = cssValues(r, dpr);
  if (!v) return `/* ${r.text || "region"}: no result */`;
  return `/* ${r.text} */\n${snippet(r, v, "CSS")}`;
}
