import { useEffect, useMemo, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import type { RegionResult } from "../api/types";
import { useToast } from "../components/chrome/Toast";
import { useSession } from "../state/session";
import markup from "../landing/landing.html?raw";
import { mountScene, type Glyph, type SceneParams } from "../landing/scroll";
import "../landing/landing.css";
import "../landing/deltas.css";
// The hero is a real `typetrace analyze` result (scripts/make_ui_fixtures.py). The fit and scan beats
// are driven by it: the scrub ends at its fitted weight / tracking, the caliper labels come from its
// line metrics, and the glyph heat comes from its per-glyph error.
import heroResult from "../../fixtures/hero/region-00/result.json";

const hero = heroResult as unknown as RegionResult;

/** Size of the specimen headline on desktop (Tailwind `sm:text-[56px]` in the landing markup). */
const SPECIMEN_PX = 56;
const SPACE_ERR = 0.004;

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const f1 = (n: number) => n.toFixed(1);

function formatTracking(v: number): string {
  const abs = Math.abs(v).toFixed(3);
  return v < -0.0005 ? `−${abs} em` : v > 0.0005 ? `+${abs} em` : "0.000 em";
}

/** `prop: value;` lines of the engine's CSS, coloured like the prototype's syntax theme. */
function cssHtml(css: string): string {
  return css
    .split("\n")
    .map((line) => {
      const m = /^([\w-]+):\s*(.*?);?$/.exec(line);
      if (!m) return esc(line);
      const [, prop, val] = m as unknown as [string, string, string];
      const v = /^["'].*["']$/.test(val) ? `<span style="color:var(--syn-str)">${esc(val)}</span>` : esc(val);
      return `<span style="color:var(--syn-prop)">${prop}</span><span style="color:var(--syn-punct)">: </span>${v}<span style="color:var(--syn-punct)">;</span>`;
    })
    .join("\n");
}

function buildScene() {
  const best = hero.best!;
  const css = hero.css[0]!;
  const weight = best.params.weight ?? css.font_weight ?? 400;
  const m = hero.metrics!;
  const dpr = hero.dpr ?? 2;
  const sizeDev = best.params.size_px;
  const scale = SPECIMEN_PX / sizeDev; // device px of the source -> px of the on-page specimen
  const cap = (m.cap_height_px ?? 0) * scale;
  const xh = (m.x_height_px ?? 0) * scale;
  const stroke = (m.stroke_width_px ?? 0) * scale;
  const text = hero.text;

  const perGlyph = new Map<number, number>();
  for (const g of hero.evidence.per_glyph_error) perGlyph.set(g.cluster, g.l1);
  const glyphs: Glyph[] = [...text].map((ch, i) => ({ char: ch, err: ch === " " ? SPACE_ERR : (perGlyph.get(i) ?? 0.02) }));
  const at = Math.max(0, text.indexOf("reality"));
  const scanPath = [0, 1, 2, 3].map((k) => Math.min(glyphs.length - 1, at + k));

  const trackEm = best.params.tracking_px / sizeDev;
  const params: SceneParams = {
    glyphs,
    scanPath,
    wghtEnd: weight,
    trackEmEnd: trackEm,
    strokePxEnd: stroke,
    cssText: css.css,
  };
  const family = best.canonical_family || best.family;
  const reg = hero.region;
  const vals: Record<string, string> = {
    DPR_LABEL: `${dpr}× DPR / VERIFIED`,
    FAMILY: esc(family),
    FAMILY_UP: esc(family.toUpperCase()),
    WGHT: String(Math.round(weight)),
    WGHT_EXACT: f1(weight),
    TRACK_EM: trackEm.toFixed(4),
    REGION_PX: `${reg.x1 - reg.x0}×${reg.y1 - reg.y0}`,
    CAP_PX: f1(cap),
    XH_PX: f1(xh),
    XH_TOP_PCT: f1(cap > 0 ? (1 - xh / cap) * 100 : 28),
    STEM_START: "4.6 px / 460",
    LICENSE: esc((best.license ?? "OFL-1.1").split("-")[0] ?? "OFL"),
    WEIGHT_NAME: "Variable",
    CSS_SIZE: String(css.font_size_px),
    TRACK_LABEL: formatTracking(css.letter_spacing_em),
    D_SCORE: best.d_score.toFixed(3),
    MARGIN: (best.margin_to_next ?? 0).toFixed(3),
    CSS_HTML: cssHtml(css.css),
  };
  const html = markup.replace(/\{\{(\w+)\}\}/g, (_, k: string) => vals[k] ?? "");
  return { html, params };
}

/**
 * Landing: the prototype's scroll-driven scene (docs/ui/typetrace-prototype.html, route landing),
 * ported as markup + one imperative rAF loop (`landing/scroll.ts`) so the motion matches exactly.
 */
export function Landing() {
  const ref = useRef<HTMLDivElement>(null);
  const nav = useNavigate();
  const { hash } = useLocation();
  const toast = useToast();
  const { set } = useSession();
  const scene = useMemo(buildScene, []);

  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    document.documentElement.classList.add("tt-landing-root");
    const stop = mountScene(root, scene.params, {
      navigate: (p) => nav(p),
      toast,
      onFile: (file) => {
        set({ file, imageUrl: null, detect: null, body: null });
        toast(`Loaded ${file.name}`);
        nav("/upload");
      },
    });
    return () => {
      stop();
      document.documentElement.classList.remove("tt-landing-root");
    };
  }, [scene, nav, toast, set]);

  // a link from another route (e.g. the upload header's "CLI & MCP") lands on its section
  useEffect(() => {
    if (hash) requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView());
  }, [hash]);

  return <div ref={ref} className="tt-landing bg-white text-[#111317]" data-testid="landing" dangerouslySetInnerHTML={{ __html: scene.html }} />;
}
