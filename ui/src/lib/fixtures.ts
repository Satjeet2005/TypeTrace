// Real `typetrace analyze` results (scripts/make_ui_fixtures.py) for Storybook, tests and the
// dev-only /fixture routes. Nothing here is hand-written: results, evidence images and trace
// events are engine output; this module only maps file names to asset URLs.
import type { AnalyzeResponse, CompareResponse, DetectResponse, RegionResult, TraceEvent } from "../api/types";

const results = import.meta.glob("../../fixtures/*/region-*/result.json", { eager: true, import: "default" }) as Record<string, RegionResult>;
const detects = import.meta.glob("../../fixtures/*/detect.json", { eager: true, import: "default" }) as Record<string, Omit<DetectResponse, "upload_id" | "min_text_px"> & { image: { width: number; height: number }; dpr: number | null }>;
const events = import.meta.glob("../../fixtures/*/region-*/events.json", { eager: true, import: "default" }) as Record<string, TraceEvent[]>;
const assets = import.meta.glob("../../fixtures/**/*.{png,jpg}", { eager: true, query: "?url", import: "default" }) as Record<string, string>;

const key = (p: string) => p.replace("../../fixtures/", "");
const asset = (rel: string): string => assets[`../../fixtures/${rel}`] ?? "";

export const fixtureNames = [...new Set(Object.keys(results).map((p) => key(p).split("/")[0]!))].sort();

function regionKeys(name: string): string[] {
  return Object.keys(results).filter((p) => key(p).startsWith(`${name}/`)).sort();
}

const EV_KEYS = ["overlay_png", "heatmap_png", "original_png", "reconstruction_png"] as const;

export function fixtureRegion(name: string, index: number): RegionResult {
  const p = regionKeys(name)[index];
  if (!p) throw new Error(`no fixture ${name}/${index}`);
  const r = structuredClone(results[p]!);
  const dir = key(p).replace("/result.json", "");
  for (const k of EV_KEYS) {
    const f = r.evidence[k];
    if (f) r.evidence[k] = asset(`${dir}/${f}`);
  }
  return r;
}

export function fixtureResponse(name: string): AnalyzeResponse {
  const n = regionKeys(name).length;
  return { id: `fixture-${name}`, upload_id: `fixture-${name}`, regions: Array.from({ length: n }, (_, i) => fixtureRegion(name, i)) };
}

export function fixtureScreenshotUrl(name: string): string {
  return asset(`${name}/screenshot.png`) || asset(`${name}/screenshot.jpg`);
}

export function fixtureDetect(name: string): DetectResponse | null {
  const d = detects[`../../fixtures/${name}/detect.json`];
  if (!d) return null;
  return { upload_id: `fixture-${name}`, width_px: d.image.width, height_px: d.image.height, lines: d.lines, min_text_px: 8, low_ocr_conf: 0.6, dpr_guess: null };
}

export function fixtureEvents(name: string, index: number): TraceEvent[] {
  const p = regionKeys(name)[index];
  return p ? (events[p.replace("result.json", "events.json")] ?? []) : [];
}

/** Hero fixture + a short label for sample cards, from the engine's own result. */
export function sampleLabel(name: string): string {
  const r = fixtureRegion(name, 0);
  const b = r.best;
  if (!b) return "";
  const css = r.css[0];
  return `${b.canonical_family || b.family}${css ? ` ${css.font_weight} / ${Math.round(css.font_size_px)}px` : ""}`;
}

// ---- compare mode (scripts/make_compare_fixture.py; absent until generated) ----
const cmpJson = import.meta.glob("../../fixtures/compare/response.json", { eager: true, import: "default" }) as Record<string, CompareResponse>;
const cmpSizes = import.meta.glob("../../fixtures/compare/sizes.json", { eager: true, import: "default" }) as Record<string, { design: { w: number; h: number }; build: { w: number; h: number } }>;

export function fixtureCompare() {
  const raw = Object.values(cmpJson)[0];
  const sizes = Object.values(cmpSizes)[0];
  if (!raw || !sizes) return null;
  const fix = (r: RegionResult | null | undefined) => {
    if (!r) return r;
    const c = structuredClone(r);
    for (const k of EV_KEYS) {
      const f = c.evidence[k];
      if (f) c.evidence[k] = asset(`compare/${f}`);
    }
    return c;
  };
  const result: CompareResponse = { ...raw, pairs: raw.pairs.map((p) => ({ ...p, design: fix(p.design) ?? null, build: fix(p.build) ?? null })) };
  return { result, designUrl: asset("compare/design.png"), buildUrl: asset("compare/build.png"), designSize: sizes.design, buildSize: sizes.build };
}
