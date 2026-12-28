import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { Candidate, RegionResult } from "../../api/types";
import { baseDpr, displayName, num, snapWeight, trim } from "../../lib/format";
import { useFontFace } from "../../lib/useFontFace";
import "../../candidates/candidates.css";

interface Props {
  result: RegionResult;
  /** Candidate index to compare the best fit against (1 = runner-up). */
  rank?: number;
  onRank?: (rank: number) => void;
  /** Where "← Result" goes. */
  backTo: string;
  /** The candidate (font_id) currently chosen for the CSS, if the user chose one. */
  picked?: string | null;
  /** Keep (the best fit) or Switch (the runner): the choice is stored client-side by the caller. */
  onDecide: (candidate: Candidate, kind: "keep" | "switch") => void;
}

const U = (c: string) => `U+${(c.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, "0")}`;

/** Style of a candidate's specimen: its own fitted weight and tracking (em), in its own font file. */
function specimenStyle(c: Candidate, family: string | null): React.CSSProperties {
  return {
    fontFamily: family ? `"${family}", sans-serif` : "sans-serif",
    fontWeight: c.params.weight ?? undefined,
    letterSpacing: `${c.params.tracking_px / c.params.size_px}em`,
  };
}

/**
 * Screen 5, Candidate compare (DESIGN §Screen 5): the proof sheet. Markup and classes are the prototype's
 * (tpl-candidates). Every value comes from `RegionResult.candidates[]` and `disambiguating_chars`; the
 * specimens are drawn by the browser from the engine's font files and are labelled "browser preview".
 */
export function CandidateCompare({ result: r, rank = 1, onRank, backTo, picked, onDecide }: Props) {
  const best = r.best ?? r.candidates[0];
  const runners = r.candidates.filter((c) => c.font_id !== best?.font_id).slice(0, 4);
  const runner = runners[Math.min(Math.max(rank - 1, 0), runners.length - 1)];
  const leftFam = useFontFace(best?.font_id);
  const rightFam = useFontFace(runner?.font_id);
  const [text, setText] = useState(r.text);
  const [mode, setMode] = useState<"stacked" | "overlay">("stacked");
  const [diff, setDiff] = useState(true);
  const [glyphMode, setGlyphMode] = useState<"side" | "superimpose">("side");
  const [flipped, setFlipped] = useState<Set<string>>(new Set());
  const leftRef = useRef<HTMLDivElement>(null);
  const rightRef = useRef<HTMLDivElement>(null);
  const [widths, setWidths] = useState<[number, number] | null>(null);

  useEffect(() => setText(r.text), [r.text]);
  useEffect(() => setFlipped(new Set()), [runner?.font_id]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
      if (e.metaKey || e.ctrlKey) return;
      if (e.key.toLowerCase() === "d" && mode === "stacked") setDiff((v) => !v);
      else if (e.key.toLowerCase() === "s") {
        setGlyphMode((m) => (m === "side" ? "superimpose" : "side"));
        setFlipped(new Set());
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode]);

  // measured widths of the two live specimens (browser preview, not engine output)
  useLayoutEffect(() => {
    if (mode !== "stacked") return;
    const measure = () => {
      const a = Math.round(leftRef.current?.getBoundingClientRect().width ?? 0);
      const b = Math.round(rightRef.current?.getBoundingClientRect().width ?? 0);
      if (a > 0 && b > 0) setWidths([a, b]);
    };
    measure();
    const id = requestAnimationFrame(measure);
    window.addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(id);
      window.removeEventListener("resize", measure);
    };
  }, [mode, text, leftFam, rightFam, runner?.font_id]);

  if (!best || !runner) {
    return (
      <div className="tt-cand flex min-h-screen w-full flex-col bg-white text-[#111317]" data-testid="candidates-empty">
        <p className="p-10 text-[14px] text-[#5C626E]">This line has no runner-up candidates to compare. <Link className="text-[#0052CC]" to={backTo}>Back to the result</Link></p>
      </div>
    );
  }

  const dpr = baseDpr(r);
  const left = displayName(best);
  const right = displayName(runner);
  const chars = r.disambiguating_chars.slice(0, 5);
  const delta = widths ? widths[1] - widths[0] : null;
  const lStyle = specimenStyle(best, leftFam);
  const rStyle = specimenStyle(runner, rightFam);
  const rows: { label: string; l: string; r: string; winLeft?: boolean }[] = [
    { label: "Residual", l: num(best.d_score, 3), r: num(runner.d_score, 3), winLeft: best.d_score <= runner.d_score },
    { label: "Weight", l: String(snapWeight(best.params.weight ?? r.css[0]?.font_weight ?? 400)), r: String(snapWeight(runner.params.weight ?? 400)) },
    { label: "Size", l: `${trim(best.params.size_px / dpr, 1)} px`, r: `${trim(runner.params.size_px / dpr, 1)} px` },
    { label: "Tracking", l: `${num(best.params.tracking_px / best.params.size_px, 3)} em`, r: `${num(runner.params.tracking_px / runner.params.size_px, 3)} em` },
    { label: "Hinting", l: best.params.hinting, r: runner.params.hinting },
    { label: "License", l: best.license ?? "n/a", r: runner.license ?? "n/a" },
  ];

  return (
    <div className="tt-cand flex min-h-screen w-full flex-col bg-white text-[#111317]" data-testid="candidate-compare">
      <header className="sticky top-0 z-30 flex h-12 w-full shrink-0 items-center justify-between border-b border-[#E4E6EB] bg-white px-5">
        <div className="flex min-w-0 items-center gap-3">
          <Link to={backTo} className="shrink-0 cursor-pointer text-[12.5px] font-medium text-[#5C626E] transition-colors duration-150 hover:text-[#111317]">← Result</Link>
          <span className="h-3.5 w-px shrink-0 bg-[#E4E6EB]"></span>
          <Link to="/" className="shrink-0 text-[15px] font-semibold tracking-[-0.03em] text-[#111317]">TypeTrace</Link>
        </div>
        <div className="flex h-full min-w-0 items-center gap-5">
          <div data-testid="matchup" className="truncate text-[14px] font-medium tracking-[-0.015em] text-[#111317]">
            {left} <em className="font-editorial mx-0.5 text-[1.2em] font-normal text-[#5C626E] italic">vs.</em> <span>{right}</span>
          </div>
          <span className="hidden h-3.5 w-px shrink-0 bg-[#E4E6EB] md:inline-block"></span>
          <nav aria-label="Primary" className="hidden h-full shrink-0 items-center gap-5 text-[13px] font-medium md:flex">
            <Link to="/upload" aria-current="page" className="relative flex h-full items-center text-[#111317] transition-colors duration-150">Analyse<span className="absolute inset-x-0 bottom-0 h-[1.5px] bg-[#111317]"></span></Link>
            <Link to="/compare" className="relative flex h-full items-center text-[#5C626E] transition-colors duration-150 hover:text-[#111317]">Compare</Link>
            <Link to="/#editorial-strip" className="relative flex h-full items-center text-[#5C626E] transition-colors duration-150 hover:text-[#111317]">CLI &amp; MCP</Link>
          </nav>
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[1fr_340px]">
        <section className="flex min-w-0 flex-col bg-white">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E4E6EB] bg-white px-6">
            <div className="flex items-center gap-6" role="tablist" aria-label="Phrase comparison layout">
              <button type="button" role="tab" aria-selected={mode === "stacked"} data-testid="tab-stacked" onClick={() => setMode("stacked")} className={`hairline-tab${mode === "stacked" ? " is-active" : ""}`}>Stacked</button>
              <button type="button" role="tab" aria-selected={mode === "overlay"} data-testid="tab-superimpose" onClick={() => setMode("overlay")} className={`hairline-tab${mode === "overlay" ? " is-active" : ""}`}>Superimpose</button>
            </div>
            <div className="flex items-center gap-5">
              <button type="button" data-testid="diff-toggle" disabled={mode !== "stacked"} aria-pressed={diff} onClick={() => setDiff((v) => !v)} title={`Toggle ${left} outline over runner-up (D)`}
                className={`flex cursor-pointer items-center gap-2 py-2 text-[12px] font-medium text-[#5C626E] transition-colors duration-150 hover:text-[#111317]${mode !== "stacked" ? " opacity-40" : ""}`}>
                <span aria-hidden="true" className="flex h-3.5 w-3.5 items-center justify-center rounded-[2px] border text-[9px] font-bold transition-colors duration-150"
                  style={diff ? { backgroundColor: "#E65C00", borderColor: "#E65C00", color: "#FFFFFF" } : { backgroundColor: "#FFFFFF", borderColor: "#CBD0D8", color: "transparent" }}>✓</span>
                <span>Outline diff</span>
              </button>
              <span className="hidden text-[11.5px] text-[#8A919E] sm:inline">Click phrase to edit · browser preview</span>
            </div>
          </div>

          <div className="proof-grid relative flex min-h-[260px] flex-1 flex-col justify-center overflow-x-auto border-b border-[#E4E6EB] px-6 py-10 sm:px-10">
            {mode === "stacked" ? (
              <div data-testid="stacked-stage" className="relative w-full max-w-2xl">
                <span aria-hidden="true" className="pointer-events-none absolute -top-4 -bottom-4 left-0 w-px bg-[#111317]/15"></span>
                <div className="relative pb-6 pl-4">
                  <div className="mb-2 flex items-baseline justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono-tab text-[10.5px] text-[#8A919E]">01</span>
                      <span className="text-[12.5px] font-semibold text-[#111317]">{left}</span>
                      <span className="font-mono-tab text-[10.5px] text-[#0E9F6E]">best fit</span>
                    </div>
                    <span data-testid="left-width" className="font-mono-tab text-[10.5px] text-[#8A919E]">{widths ? `${widths[0]} px` : "— px"}</span>
                  </div>
                  <div className="relative inline-block max-w-full">
                    <span aria-hidden="true" className="pointer-events-none absolute -inset-x-2 top-[6px] bottom-[6px] border-y border-dashed border-black/[0.08]"></span>
                    <Editable refEl={leftRef} testId="left-specimen" label={`Editable specimen text in ${left}`} text={text} onText={setText} style={lStyle} className="specimen-editable relative inline-block text-[36px] leading-none font-semibold whitespace-nowrap text-[#111317] sm:text-[46px]" />
                  </div>
                </div>
                <div className="ml-4 border-t border-[#E4E6EB]"></div>
                <div className="relative pt-6 pl-4">
                  <div className="mb-2 flex items-baseline justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono-tab text-[10.5px] text-[#8A919E]">02</span>
                      <span className="text-[12.5px] font-semibold text-[#0052CC]">{right}</span>
                      <span data-testid="width-delta" className="font-mono-tab text-[10.5px] text-[#5C626E]">{delta == null ? "" : delta === 0 ? "same width" : delta > 0 ? `+${delta} px wider` : `\u2212${Math.abs(delta)} px tighter`}</span>
                    </div>
                    <span data-testid="right-width" className="font-mono-tab text-[10.5px] text-[#8A919E]">{widths ? `${widths[1]} px` : "— px"}</span>
                  </div>
                  <div className="relative inline-block max-w-full">
                    <span aria-hidden="true" className="pointer-events-none absolute -inset-x-2 top-[6px] bottom-[6px] border-y border-dashed border-black/[0.08]"></span>
                    <Editable refEl={rightRef} testId="right-specimen" label="Editable specimen text in runner-up font" text={text} onText={setText} style={rStyle} className="specimen-editable relative inline-block text-[36px] leading-none font-semibold whitespace-nowrap text-[#111317] sm:text-[46px]" />
                    {diff && (
                      <div data-testid="diff-outline" aria-hidden="true" className="diff-outline-text pointer-events-none absolute inset-0 text-[36px] leading-none font-semibold whitespace-nowrap sm:text-[46px]" style={lStyle}>{text}</div>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div data-testid="overlay-stage" className="relative w-full max-w-2xl pl-4">
                <div className="mb-4 flex items-center gap-5 text-[12px] text-[#5C626E]">
                  <span className="flex items-center gap-2"><span className="h-[2px] w-3.5 bg-[#111317]"></span><span>{left}</span></span>
                  <span className="flex items-center gap-2"><span className="h-[2px] w-3.5 bg-[#0066FF]"></span><span>{right}</span></span>
                </div>
                <div className="relative inline-block">
                  <span aria-hidden="true" className="pointer-events-none absolute -inset-x-4 top-[7px] bottom-[8px] border-y border-dashed border-black/[0.11]"></span>
                  <div className="text-[40px] leading-none font-semibold whitespace-nowrap text-[#111317] sm:text-[54px]" style={lStyle}>{text}</div>
                  <div aria-hidden="true" className="pointer-events-none absolute inset-0 text-[40px] leading-none font-semibold whitespace-nowrap text-[#0066FF] opacity-70 sm:text-[54px]" style={rStyle}>{text}</div>
                </div>
              </div>
            )}
          </div>

          <div className="bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E6EB] px-6">
              <div className="flex items-baseline gap-2.5 py-3">
                <h2 className="text-[14px] font-semibold tracking-[-0.015em] text-[#111317]">Decisive characters</h2>
                <span className="text-[12.5px] text-[#8A919E]">Click any glyph to superimpose</span>
              </div>
              <div className="flex items-center gap-5" role="tablist" aria-label="Glyph comparison mode">
                <button type="button" role="tab" aria-selected={glyphMode === "side"} data-testid="glyph-side" onClick={() => { setGlyphMode("side"); setFlipped(new Set()); }} className={`hairline-tab${glyphMode === "side" ? " is-active" : ""}`}>Side by side</button>
                <button type="button" role="tab" aria-selected={glyphMode === "superimpose"} data-testid="glyph-super" onClick={() => { setGlyphMode("superimpose"); setFlipped(new Set()); }} className={`hairline-tab${glyphMode === "superimpose" ? " is-active" : ""}`}>Overlay all</button>
              </div>
            </div>
            {chars.length === 0 ? (
              <p data-testid="no-decisive" className="px-6 py-6 text-[12.5px] text-[#5C626E]">The engine found no single character that separates these two fits.</p>
            ) : (
              <div data-testid="glyph-grid" className="grid grid-cols-2 divide-y divide-[#E4E6EB] sm:grid-cols-5 sm:divide-x sm:divide-y-0">
                {chars.map((ch) => {
                  const sup = glyphMode === "superimpose" ? !flipped.has(ch) : flipped.has(ch);
                  return (
                    <button key={ch} type="button" data-testid={`glyph-${ch}`} data-overlay={sup} title={`Click to toggle overlay on '${ch}'`}
                      onClick={() => setFlipped((s) => { const n = new Set(s); if (n.has(ch)) n.delete(ch); else n.add(ch); return n; })}
                      className={`group relative cursor-pointer text-left transition-colors duration-150 ${sup ? "bg-[#F5F9FF]" : "bg-white hover:bg-[#FAFAFA]"}`}>
                      <div className="relative flex h-32 items-center justify-center px-2">
                        <span aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-7 border-b border-dashed border-black/[0.09]"></span>
                        {sup ? (
                          <div className="relative flex h-full w-full items-center justify-center">
                            <span className="text-[64px] leading-none font-semibold text-[#111317]" style={lStyle}>{ch}</span>
                            <span className="pointer-events-none absolute text-[64px] leading-none font-semibold text-[#0066FF] opacity-70" style={rStyle}>{ch}</span>
                          </div>
                        ) : (
                          <div className="relative flex h-full w-full items-center justify-center gap-3">
                            <span className="text-[60px] leading-none font-semibold text-[#111317]" style={lStyle}>{ch}</span>
                            <span className="text-[60px] leading-none font-semibold text-[#0066FF]" style={rStyle}>{ch}</span>
                          </div>
                        )}
                      </div>
                      <div className="font-mono-tab flex items-center justify-between gap-1 border-t border-[#F0F1F4] px-3 py-2 text-[10.5px]">
                        <span className="text-[#8A919E]">{U(ch)}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        <aside className="flex flex-col justify-between border-t border-[#E4E6EB] bg-[#FAFAFA] lg:border-t-0 lg:border-l">
          <div>
            <div className="border-b border-[#E4E6EB] p-5">
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-[#111317]">Compare {left} against</h2>
                <span className="font-mono-tab text-[10.5px] text-[#8A919E]">Δ residual</span>
              </div>
              <div data-testid="runner-list" className="divide-y divide-[#E4E6EB] border border-[#E4E6EB] bg-white">
                {runners.map((c, i) => {
                  const active = c.font_id === runner.font_id;
                  return (
                    <button key={c.font_id} type="button" data-testid={`runner-${i + 2}`} aria-pressed={active} onClick={() => onRank?.(i + 1)}
                      className={`flex w-full cursor-pointer items-center justify-between gap-2 px-3 py-2.5 text-left transition-colors duration-150 ${active ? "bg-[#F0F6FF]" : "bg-white hover:bg-[#FAFAFA]"}`}>
                      <div className="flex min-w-0 items-center gap-2">
                        <span className={`font-mono-tab flex h-4 min-w-[20px] items-center justify-center rounded-[2px] border px-1 text-[9.5px] font-semibold ${active ? "border-[#0052CC] bg-[#0052CC] text-white" : "border-[#E4E6EB] bg-white text-[#5C626E]"}`}>{String(i + 2).padStart(2, "0")}</span>
                        <span className={`truncate text-[13px] ${active ? "font-semibold text-[#111317]" : "font-medium text-[#5C626E]"}`}>{displayName(c)}</span>
                      </div>
                      <span className={`font-mono-tab shrink-0 text-[11.5px] ${active ? "font-semibold text-[#0052CC]" : "text-[#8A919E]"}`}>+{num(c.d_score - best.d_score, 3)}</span>
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="p-5">
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-[#111317]">Measured specs</h2>
                <span className="font-mono-tab text-[10.5px] text-[#8A919E]">DPR {trim(dpr, 2)}×</span>
              </div>
              <table data-testid="specs" className="w-full border-collapse border-y border-[#E4E6EB] text-left">
                <thead>
                  <tr className="border-b border-[#E4E6EB] text-[11px] font-medium text-[#8A919E]">
                    <th className="py-2 pr-2 font-medium">Spec</th>
                    <th className="px-2 py-2 font-medium text-[#111317]">{left}</th>
                    <th className="py-2 pl-2 text-right font-medium text-[#0052CC]">{right}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E4E6EB] text-[12.5px]">
                  {rows.map((x) => (
                    <tr key={x.label}>
                      <td className="py-2 pr-2 text-[#5C626E]">{x.label}</td>
                      <td className={`font-mono-tab px-2 py-2 text-[12px] ${x.winLeft ? "font-semibold text-[#0E9F6E]" : "text-[#111317]"}`}>{x.l}</td>
                      <td className="font-mono-tab py-2 pl-2 text-right text-[12px] text-[#111317]">{x.r}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="space-y-2.5 border-t border-[#E4E6EB] bg-white p-5">
            {picked && picked !== best.font_id && <p data-testid="picked-note" className="font-mono-tab text-[11px] text-[#5C626E]">Currently user-selected: {displayName(r.candidates.find((c) => c.font_id === picked) ?? best)}</p>}
            <button type="button" data-testid="keep" onClick={() => onDecide(best, "keep")} className="pill-glossy w-full cursor-pointer rounded-full px-4 py-2.5 text-[13px] font-semibold tracking-[-0.01em]">
              Keep {left} {snapWeight(best.params.weight ?? r.css[0]?.font_weight ?? 400)}
            </button>
            <button type="button" data-testid="switch" onClick={() => onDecide(runner, "switch")} className="w-full cursor-pointer rounded-[4px] border border-[#CBD0D8] bg-white px-4 py-2 text-[12.5px] font-medium text-[#111317] transition-colors duration-150 hover:border-[#111317]">
              Switch to {right}
            </button>
          </div>
        </aside>
      </main>
    </div>
  );
}

/** contenteditable specimen: the text is React state so both lines and the overlays stay in sync. */
function Editable({ refEl, text, onText, style, className, label, testId }: { refEl: React.RefObject<HTMLDivElement | null>; text: string; onText: (t: string) => void; style: React.CSSProperties; className: string; label: string; testId: string }) {
  // React must not rewrite the DOM text while the user types in this element, or the caret jumps.
  useLayoutEffect(() => {
    const el = refEl.current;
    if (el && el.textContent !== text) el.textContent = text;
  }, [text, refEl]);
  return (
    <div
      ref={refEl}
      data-testid={testId}
      contentEditable
      suppressContentEditableWarning
      spellCheck={false}
      aria-label={label}
      className={className}
      style={style}
      onInput={(e) => onText(e.currentTarget.textContent ?? "")}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          e.currentTarget.blur();
        }
      }}
    />
  );
}
