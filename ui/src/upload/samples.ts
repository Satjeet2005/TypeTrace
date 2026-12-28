import type { RegionResult } from "../api/types";

/**
 * Sample specimens on the upload screen: real fixture screenshots with the engine's real result for the
 * headline region of each (scripts/make_ui_fixtures.py). Nothing here is invented copy.
 */
const results = import.meta.glob("../../fixtures/*/region-*/result.json", { eager: true, import: "default" }) as Record<string, RegionResult>;
const shots = import.meta.glob("../../fixtures/*/screenshot.png", { eager: true, query: "?url", import: "default" }) as Record<string, string>;

export interface Sample {
  slug: string;
  title: string;
  /** Fixture region whose result is quoted on the card (the largest text on the screenshot). */
  region: string;
  url: string;
  /** e.g. `Inter 700 / 56 px`, prefixed `≈` when the engine's verdict was not a match. */
  subtitle: string;
}

const SPECS: [slug: string, title: string, region: string][] = [
  ["saas-hero", "SaaS Hero", "region-01"],
  ["hero", "Hero Phrase", "region-00"],
  ["mobile-nav", "Mobile Nav", "region-00"],
  ["fresh-roboto", "Roboto Line", "region-00"],
];

function subtitle(r: RegionResult | undefined): string {
  const css = r?.css[0];
  if (!r || !r.best || !css) return "no result";
  const px = Number.isInteger(css.font_size_px) ? css.font_size_px : Math.round(css.font_size_px * 10) / 10;
  const name = r.best.canonical_family || r.best.family;
  return `${r.verdict === "match" ? "" : "≈ "}${name} ${Math.round(css.font_weight / 100) * 100} / ${px} px`;
}

export const SAMPLES: Sample[] = SPECS.map(([slug, title, region]) => ({
  slug,
  title,
  region,
  url: shots[`../../fixtures/${slug}/screenshot.png`] ?? "",
  subtitle: subtitle(results[`../../fixtures/${slug}/${region}/result.json`]),
}));

/** Fetch a sample screenshot as a File so it goes through the same validation and detection as a drop. */
export async function sampleFile(s: Sample): Promise<File> {
  const blob = await (await fetch(s.url)).blob();
  return new File([blob], `${s.slug}.png`, { type: "image/png" });
}
