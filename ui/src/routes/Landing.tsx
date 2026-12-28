import { Link } from "react-router-dom";
import type { RegionResult } from "../api/types";
import { cssValues, snippet } from "../lib/format";
// A real `typetrace analyze` result on the hero phrase (scripts/make_ui_fixtures.py): the numbers
// shown below are engine output, not copy.
import heroResult from "../../fixtures/hero/region-00/result.json";
import heroShot from "../../fixtures/hero/screenshot.png";
import heroOverlay from "../../fixtures/hero/region-00/overlay.png";
import heroHeat from "../../fixtures/hero/region-00/heatmap.png";

const hero = heroResult as unknown as RegionResult;

const STEPS = [
  { n: "01", title: "Render", text: "Every candidate font is drawn with the real font file, through HarfBuzz and FreeType." },
  { n: "02", title: "Optimise", text: "Weight, size and letter spacing are searched until the render lines up with your pixels." },
  { n: "03", title: "Verify", text: "The result comes with an overlay, a residual heatmap and a per-glyph error, so you can see how well it fits." },
];

const SURFACES = [
  ["Browser", "Drop a screenshot and read the result here."],
  ["CLI", "typetrace analyze screenshot.png --dpr 2"],
  ["REST", "POST /v1/analyze returns the same result model."],
  ["MCP", "analyze_typography, compare_typography, explain_ambiguity for your IDE agent."],
] as const;

/** Landing: marketing illustration around one real engine result. */
export function Landing() {
  const v = cssValues(hero, 2);
  const css = v ? snippet(hero, v, "CSS") : "";
  return (
    <div className="h-full overflow-y-auto bg-white" data-testid="landing">
      <header className="sky-gradient relative flex min-h-[78vh] flex-col items-center justify-center px-5 pb-24 text-center">
        <nav aria-label="Primary" className="absolute inset-x-0 top-0 flex items-center justify-between px-6 py-4 text-[13px] font-medium text-white">
          <span className="text-[15px] font-semibold tracking-[-0.03em]">TypeTrace</span>
          <span className="flex gap-5"><Link to="/upload" className="hover:opacity-80">Analyse</Link><Link to="/compare" className="hover:opacity-80">Compare</Link></span>
        </nav>
        <p className="font-mono-tab mb-4 text-[11px] uppercase tracking-[0.08em] text-white/80">Font Forensics · verified by reconstruction</p>
        <h1 className="max-w-4xl font-semibold text-white" style={{ fontSize: "clamp(44px, 5.4vw, 68px)", lineHeight: 1.02, letterSpacing: "-0.03em", textShadow: "0 10px 34px rgba(0,42,120,.28)" }}>
          Drop a screenshot.<br />Get the <em className="font-editorial text-[1.14em] font-normal italic tracking-[-0.01em]">verified</em> CSS.
        </h1>
        <p className="mt-4 max-w-xl text-[15px] leading-[1.5] text-white/85">Identify the typeface, weight, size and letter spacing, with an overlay that shows how closely the font file reproduces your pixels.</p>
        <Link to="/upload" data-testid="landing-cta" className="pill-glossy mt-7 rounded-full px-6 py-2.5 text-[13.5px] font-semibold">Drop a screenshot</Link>
      </header>

      <section className="mx-auto max-w-6xl px-5 py-16" aria-label="How it works">
        <span className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">How it works</span>
        <h2 className="mt-2.5 max-w-2xl text-[28px] font-semibold leading-[1.08] tracking-[-0.03em] text-ink sm:text-[34px]">Render, optimise, <em className="font-editorial text-[1.14em] font-normal italic tracking-[-0.01em]">verify</em>.</h2>
        <ol className="mt-8 grid gap-px overflow-hidden rounded-[10px] border border-hairline bg-hairline md:grid-cols-3">
          {STEPS.map((s) => (
            <li key={s.n} className="bg-white p-5">
              <span className="font-mono-tab text-[10px] text-ink-3">{s.n}</span>
              <h3 className="mt-1 text-[16px] font-semibold tracking-[-0.02em] text-ink">{s.title}</h3>
              <p className="mt-1.5 text-[13.5px] leading-[1.55] text-ink-2">{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-y border-hairline bg-panel" aria-label="A real result">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-16 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <span className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">A real result</span>
            <h2 className="mt-2.5 text-[28px] font-semibold leading-[1.08] tracking-[-0.03em] text-ink sm:text-[34px]">The proof, not just the name.</h2>
            <div className="mt-6 space-y-3">
              <img src={heroShot} alt="Screenshot of the phrase 'Ideas into reality.'" className="w-full border border-hairline bg-white" />
              <div className="grid grid-cols-2 gap-3">
                <figure><img src={heroOverlay} alt="Overlay of the reconstruction on the screenshot" className="w-full border border-hairline bg-white" /><figcaption className="font-mono-tab mt-1 text-[10px] uppercase tracking-[0.08em] text-ink-3">Overlay</figcaption></figure>
                <figure><img src={heroHeat} alt="Residual heatmap" className="w-full border border-hairline bg-white" /><figcaption className="font-mono-tab mt-1 text-[10px] uppercase tracking-[0.08em] text-ink-3">Residual</figcaption></figure>
              </div>
            </div>
          </div>
          <div className="lg:col-span-5">
            <p className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">{hero.best?.canonical_family || hero.best?.family} · residual {hero.best?.d_score.toFixed(3)} · {hero.verdict}</p>
            <pre className="font-mono-tab mt-3 overflow-x-auto rounded-[6px] border border-hairline bg-white p-4 text-[12.5px] leading-[1.7] text-ink" data-testid="landing-css">{css}</pre>
            <p className="mt-3 text-[13px] leading-[1.55] text-ink-2">Measured from the screenshot above: the engine recovered these values, and the true ones were weight 600, 64 px, −0.03 em.</p>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-16" aria-label="Engine and interfaces">
        <div className="grid items-start gap-10 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <span className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">Engine &amp; interfaces</span>
            <h2 className="mt-2.5 text-[28px] font-semibold leading-[1.08] tracking-[-0.03em] text-ink sm:text-[34px]">One engine, <em className="font-editorial text-[1.14em] font-normal italic tracking-[-0.01em]">four</em> ways in.</h2>
            <p className="mt-3 text-[14px] leading-[1.6] text-ink-2">The same font solver runs in the browser, from your terminal, over REST and inside your IDE agent.</p>
            <Link to="/upload" className="pill-glossy mt-6 inline-block rounded-full px-5 py-2 text-[13px] font-semibold">Drop a screenshot</Link>
          </div>
          <dl className="divide-y divide-hairline overflow-hidden rounded-[10px] border border-hairline bg-white lg:col-span-7">
            {SURFACES.map(([k, t]) => (
              <div key={k} className="grid grid-cols-[5rem_1fr] gap-3 px-4 py-3 text-[13.5px]"><dt className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">{k}</dt><dd className="text-ink">{t}</dd></div>
            ))}
          </dl>
        </div>
      </section>
    </div>
  );
}
