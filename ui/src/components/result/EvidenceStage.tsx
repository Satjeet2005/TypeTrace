import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { RegionResult } from "../../api/types";
import { useFontFace } from "../../lib/useFontFace";
import { num, trim } from "../../lib/format";
import { ticks } from "../../lib/ruler";

export type Mode = "Slider" | "Overlay" | "Difference";
type Bg = "grey" | "light" | "dark" | "checker";
const BG_CLASS: Record<Bg, string> = { grey: "canvas-bg-grey", light: "canvas-bg-light", dark: "canvas-bg-dark", checker: "canvas-bg-checker" };
const ZOOMS = [1, 2, 3.4];
const MICROSCOPE = 3.4;

const maskStyle = (url: string, color: string, pixelated: boolean): React.CSSProperties => ({
  backgroundColor: color,
  WebkitMaskImage: `url(${url})`,
  maskImage: `url(${url})`,
  WebkitMaskSize: "100% 100%",
  maskSize: "100% 100%",
  imageRendering: pixelated ? "pixelated" : "auto",
});

interface Props {
  result: RegionResult;
  /** Mode the canvas opens in (Approximate / Unknown open in Difference, MISSING_SCREENS A3, A4). */
  initialMode?: Mode;
  /** Highlight the drafting guide of a hovered parameter row (size -> cap/x-height, tracking -> advance lines). */
  guide?: "size" | "tracking" | null;
  /** Mobile (< 768 px): read-only, Slider only, no microscope or overlay controls (MISSING_SCREENS H). */
  compact?: boolean;
}

/**
 * Evidence canvas (original vs reconstruction, overlay, residual heatmap) plus the per-glyph
 * keycap strip and 3.4x microscope. Every pixel shown is an engine image; guides and boxes come
 * from ``metrics`` and ``evidence.glyph_boxes``. Nothing is rendered from browser text.
 */
export function EvidenceStage({ result: r, initialMode = "Slider", guide, compact = false }: Props) {
  const ev = r.evidence;
  const [modeState, setMode] = useState<Mode>(initialMode);
  const mode: Mode = compact ? "Slider" : modeState;
  const [bg, setBg] = useState<Bg>("grey");
  const [zoomIdx, setZoomIdx] = useState(0);
  const [slider, setSlider] = useState(54);
  const [opacity, setOpacity] = useState(65);
  const [blend, setBlend] = useState<"normal" | "difference">("normal");
  const [selected, setSelected] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [box, setBox] = useState({ w: 800, h: 480 });
  const canvasRef = useRef<HTMLDivElement>(null);
  const family = useFontFace(r.best?.font_id);

  useEffect(() => setMode(initialMode), [initialMode, r]);
  useEffect(() => setSelected(null), [r]);

  useLayoutEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setBox({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    setBox({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  const size = ev.crop_size_px;
  const origin = ev.crop_origin_px ?? [0, 0];
  const boxes = ev.glyph_boxes;
  const errors = ev.per_glyph_error;
  const ok = ev.glyph_error_ok ?? 0.09;
  const warn = ev.glyph_error_warn ?? 0.42;

  const step = useCallback((d: number) => setSelected((s) => (s == null ? 0 : Math.min(Math.max(s + d, 0), boxes.length - 1))), [boxes.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
      if (e.key === "1") setMode("Slider");
      else if (e.key === "2") setMode("Overlay");
      else if (e.key === "3") setMode("Difference");
      else if (e.key === "Escape") setSelected(null);
      else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const dir = e.key === "ArrowRight" ? 1 : -1;
        if (selected != null) step(dir);
        else if (mode === "Slider") setSlider((v) => Math.min(100, Math.max(0, v + dir * (e.shiftKey ? 10 : 1))));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode, selected, step]);

  if (!size || !ev.original_png || !ev.reconstruction_png) {
    return <div className="subpixel-grid flex min-h-[380px] flex-1 items-center justify-center font-mono-tab text-[12px] text-ink-3" data-testid="no-evidence">No evidence images for this region</div>;
  }
  const [w, h] = size;
  const padL = compact ? 0 : 28;
  const padT = compact ? 0 : 24;
  const fit = compact ? Math.min((box.w - 32) / w, (box.h - 56) / h) : Math.min((box.w - 28 - 80) / w, (box.h - 24 - 90) / h);
  const zoom = selected != null ? MICROSCOPE : (ZOOMS[zoomIdx] ?? 1);
  const s = Math.max(fit, 0.05) * (selected != null ? 1 : zoom);
  const sw = w * s;
  const sh = h * s;
  const dark = bg === "dark";
  const ink = dark ? "#F3F5F8" : "#111317";
  const pixelated = s * (selected != null ? MICROSCOPE : 1) >= 2.5;

  const ox = padL + (box.w - padL - sw) / 2;
  const oy = padT + (box.h - padT - sh) / 2;
  const sel = selected != null ? boxes[selected] : undefined;
  let transform = "scale(1) translate3d(0,0,0)";
  if (sel) {
    const gx = ((sel.x0 + sel.x1) / 2) * s;
    const gy = ((sel.y0 + sel.y1) / 2) * s;
    transform = `scale(${MICROSCOPE}) translate3d(${sw / 2 - gx}px, ${sh / 2 - gy}px, 0)`;
  }
  const m = r.metrics;
  const baseY = m ? m.baseline_px - origin[1] : null;
  const xhY = m && m.x_height_px != null && baseY != null ? baseY - m.x_height_px : null;
  const capY = m && m.cap_height_px != null && baseY != null ? baseY - m.cap_height_px : null;
  const label = r.best ? `${r.best.canonical_family || r.best.family}${r.best.params.weight != null ? ` ${Math.round(r.best.params.weight)}` : ""}` : "";
  const active = hover ?? selected;

  return (
    <section className={`relative flex min-w-0 flex-1 flex-col ${compact ? "border-y border-hairline" : "min-h-[380px]"}`} aria-label="Evidence">
      {compact && <div className="font-mono-tab flex items-center justify-between border-b border-hairline bg-panel px-4 py-2 text-[10px] uppercase tracking-[0.08em] text-ink-2"><span>EVIDENCE / SLIDER</span><span className="text-ink-3">SWIPE TO COMPARE</span></div>}
      <div ref={canvasRef} data-testid="evidence-canvas" className={`relative flex items-center justify-center overflow-hidden transition-colors duration-150 ${compact ? "h-[184px] touch-none select-none" : "flex-1 pl-7 pt-6"} ${BG_CLASS[bg]}`}>
        {/* rulers */}
        {!compact && <div aria-hidden className="pointer-events-none absolute inset-0 z-10 select-none">
          <div className="font-mono-tab absolute left-0 top-0 flex h-6 w-7 items-center justify-center border-b border-r border-ink/15 bg-canvas/90 text-[8.5px] text-ink-2">px</div>
          <div className="absolute left-7 right-0 top-0 h-6 overflow-hidden border-b border-ink/15 bg-canvas/85" data-testid="ruler-top">
            {selected != null ? [] : ticks(w, s, ox - 28, box.w - 28).map((t) => <span key={t.v} className="font-mono-tab absolute top-0 h-full border-l border-ink/25 pl-[3px] pt-0.5 text-[8.5px] text-ink-2" style={{ left: t.pos }}>{t.v + origin[0]}</span>)}
          </div>
          <div className="absolute bottom-0 left-0 top-6 w-7 overflow-hidden border-r border-ink/15 bg-canvas/85" data-testid="ruler-left">
            {selected != null ? [] : ticks(h, s, oy - 24, box.h - 24).map((t) => <span key={t.v} className="font-mono-tab absolute left-0 w-full border-t border-ink/25 pl-0.5 pt-px text-[8.5px] text-ink-2" style={{ top: t.pos }}>{t.v + origin[1]}</span>)}
          </div>
        </div>}

        {!compact && <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.06]" viewBox="0 0 800 500" preserveAspectRatio="xMidYMid slice">
          <circle cx="400" cy="250" r="190" fill="none" stroke="currentColor" strokeWidth="1" />
          <line x1="400" y1="0" x2="400" y2="500" stroke="currentColor" strokeWidth="1" strokeDasharray="3 4" />
          <line x1="0" y1="250" x2="800" y2="250" stroke="currentColor" strokeWidth="1" strokeDasharray="3 4" />
        </svg>}

        {/* toolbar */}
        {!compact && <div className="pointer-events-none absolute left-10 right-4 top-9 z-20 flex flex-wrap items-center justify-between gap-2">
          <div className="glass-pill pointer-events-auto flex items-center gap-1 rounded-full p-1" role="tablist" aria-label="Evidence mode">
            {(["Slider", "Overlay", "Difference"] as Mode[]).map((mo, i) => (
              <button key={mo} role="tab" aria-selected={mode === mo} type="button" onClick={() => setMode(mo)}
                className={`flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium transition-all duration-150 ${mode === mo ? "bg-ink text-white" : "text-ink-2 hover:text-ink"}`}>
                <span>{mo}</span><kbd className="font-mono-tab rounded px-1 text-[10px] opacity-70">{i + 1}</kbd>
              </button>
            ))}
            {mode === "Overlay" && (
              <div className="ml-1 flex items-center gap-2.5 border-l border-hairline px-2.5">
                <label htmlFor="opacity" className="font-mono-tab text-[11px] text-ink-2">{opacity}%</label>
                <input id="opacity" type="range" min={0} max={100} value={opacity} onChange={(e) => setOpacity(+e.target.value)} className="h-1 w-16 cursor-pointer accent-ink" aria-label="Overlay opacity" />
                <button type="button" onClick={() => setBlend((b) => (b === "normal" ? "difference" : "normal"))} className="font-mono-tab cursor-pointer rounded-[3px] border border-strong px-1.5 py-0.5 text-[10px] text-ink-2 hover:text-ink">{blend === "normal" ? "Normal" : "Difference"}</button>
              </div>
            )}
          </div>
          <div className="glass-pill pointer-events-auto flex items-center gap-2.5 rounded-full px-2.5 py-1.5">
            <div className="flex items-center gap-1.5 border-r border-hairline pr-2.5" role="group" aria-label="Canvas background">
              {(["grey", "light", "dark", "checker"] as Bg[]).map((b) => (
                <button key={b} type="button" aria-label={`${b} canvas`} aria-pressed={bg === b} onClick={() => setBg(b)}
                  className={`h-3.5 w-3.5 cursor-pointer rounded-full border transition-transform ${bg === b ? "scale-110 border-ink" : "border-black/20"} ${b === "grey" ? "bg-canvas" : b === "light" ? "bg-white" : b === "dark" ? "bg-canvas-dark" : ""}`}
                  style={b === "checker" ? { backgroundImage: "conic-gradient(#ccc 90deg, #fff 90deg 180deg, #ccc 180deg 270deg, #fff 270deg)", backgroundSize: "6px 6px" } : undefined} />
              ))}
            </div>
            <button type="button" onClick={() => { setSelected(null); setZoomIdx((z) => (z + 1) % ZOOMS.length); }} title="Click to cycle zoom (100% / 200% / 340%)" className="font-mono-tab min-w-[66px] cursor-pointer text-right text-[11px] text-ink-2 hover:text-ink">Zoom {Math.round(zoom * 100)}%</button>
          </div>
        </div>}

        {/* stage */}
        <div className="relative" style={{ width: sw, height: sh, transform, transition: "transform 460ms cubic-bezier(0.16, 1, 0.3, 1)", transformOrigin: "center" }} data-testid="stage" data-selected={selected ?? ""}>
          {mode !== "Difference" ? (
            <>
              <div data-layer="original" className="absolute inset-0" style={maskStyle(ev.original_png, ink, pixelated)} />
              <div data-layer="reconstruction" className="absolute inset-0"
                style={{ ...maskStyle(ev.reconstruction_png, "#0066FF", pixelated),
                  clipPath: mode === "Slider" && selected == null ? `inset(0 0 0 ${slider}%)` : undefined,
                  opacity: mode === "Overlay" ? opacity / 100 : 1,
                  mixBlendMode: mode === "Overlay" && blend === "difference" ? "difference" : "normal" }} />
            </>
          ) : (
            ev.heatmap_png && <img data-layer="heatmap" alt="Residual heatmap" src={ev.heatmap_png} className="absolute inset-0 h-full w-full" style={{ imageRendering: pixelated ? "pixelated" : "auto" }} />
          )}

          {/* drafting guides from real metrics + glyph boxes (hidden when there is no data) */}
          <svg aria-hidden className="pointer-events-none absolute inset-0 overflow-visible" width={sw} height={sh} viewBox={`0 0 ${w} ${h}`} fill="none">
            {baseY != null && <line x1={-w} x2={2 * w} y1={baseY} y2={baseY} stroke={dark ? "#F3F5F8" : "#111317"} strokeOpacity={guide === "size" ? 0.9 : 0.25} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" strokeWidth={1} data-guide="baseline" />}
            {xhY != null && <line x1={-w} x2={2 * w} y1={xhY} y2={xhY} stroke="#0062E6" strokeOpacity={guide === "size" ? 1 : 0.4} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" strokeWidth={1} data-guide="x-height" />}
            {capY != null && <line x1={-w} x2={2 * w} y1={capY} y2={capY} stroke="#0062E6" strokeOpacity={guide === "size" ? 1 : 0.25} strokeDasharray="2 3" vectorEffect="non-scaling-stroke" strokeWidth={1} data-guide="cap-height" />}
            {guide === "tracking" && boxes.map((b, i) => (
              <g key={i} stroke="#0062E6" strokeOpacity={0.6} vectorEffect="non-scaling-stroke">
                <line x1={b.x0} x2={b.x0} y1={b.y0} y2={b.y1} vectorEffect="non-scaling-stroke" strokeWidth={1} />
              </g>
            ))}
            {active != null && boxes[active] && (() => {
              const b = boxes[active]!;
              const e = errors[active]?.l1 ?? 0;
              const c = e >= warn ? "#FF6B00" : "#0062E6";
              const t = 5 / s; // 5 px tick arms in screen px
              return (
                <g>
                  <rect x={b.x0} y={b.y0} width={b.x1 - b.x0} height={b.y1 - b.y0} fill="rgba(0,98,230,0.12)" />
                  {selected != null && (
                    <>
                      <line x1={b.x0} x2={b.x0} y1={0} y2={h} stroke="#111317" strokeOpacity={0.5} vectorEffect="non-scaling-stroke" />
                      <line x1={b.x1} x2={b.x1} y1={0} y2={h} stroke="#111317" strokeOpacity={0.5} vectorEffect="non-scaling-stroke" />
                      {[[b.x0, b.y0, 1, 1], [b.x1, b.y0, -1, 1], [b.x0, b.y1, 1, -1], [b.x1, b.y1, -1, -1]].map(([x, y, dx, dy], i) => (
                        <path key={i} d={`M${x! + dx! * t} ${y}H${x}V${y! + dy! * t}`} stroke={c} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
                      ))}
                    </>
                  )}
                </g>
              );
            })()}
            {sel && (
              <path fillRule="evenodd" fill={dark ? "rgba(24,26,31,0.86)" : "rgba(235,238,242,0.86)"}
                d={`M${-w} ${-h}H${2 * w}V${2 * h}H${-w}Z M${sel.x0} ${sel.y0}V${sel.y1}H${sel.x1}V${sel.y0}Z`} />
            )}
          </svg>

          {mode === "Slider" && selected == null && (
            <>
              <div aria-hidden className="pointer-events-none absolute z-10 w-[1.5px] bg-reconstruct" style={{ left: `${slider}%`, top: -400, bottom: -400 }}>
                <div className="glass-pill font-mono-tab absolute left-0 top-1/2 flex h-8 w-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border-[1.5px] border-reconstruct text-[11px] text-reconstruct shadow-[0_4px_16px_rgba(0,98,230,0.28)]">↔</div>
              </div>
              <input type="range" min={0} max={100} value={slider} onChange={(e) => setSlider(+e.target.value)} aria-label="Before and after comparison slider"
                className="absolute z-10 cursor-ew-resize opacity-0" style={{ left: -200, right: -200, top: -200, bottom: -200, width: "calc(100% + 400px)", height: "calc(100% + 400px)" }} />
            </>
          )}
        </div>

        <span className={`font-mono-tab pointer-events-none absolute ${compact ? "bottom-2.5 left-3 text-[9.5px]" : "bottom-3 left-10 text-[10.5px]"} uppercase tracking-[0.06em] text-ink-3`}>{mode === "Difference" ? "RESIDUAL" : "ORIGINAL"}</span>
        <span className={`font-mono-tab pointer-events-none absolute uppercase tracking-[0.06em] text-reconstruct ${compact ? "bottom-2.5 right-3 text-[9.5px]" : "bottom-3 right-4 text-[10.5px]"}`}>{compact ? label : `RECONSTRUCTION${label ? ` / ${label}` : ""}`}</span>
      </div>

      {/* per-glyph keycaps */}
      {!compact && <div className="shrink-0 border-t border-hairline bg-white px-4 py-2.5" data-testid="keycaps">
        <div className="mb-2 flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="font-mono-tab text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ink">Per-glyph error</span>
            <span className="h-3 w-px bg-hairline" />
            <span className="font-mono-tab truncate text-[11px] text-ink-2">
              {sel ? `${sel.char} / error ${num(errors[selected!]?.l1 ?? 0, 3)} / ← → step, Esc to exit` : "Click any keycap to zoom 3.4× with drafting geometry"}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-2.5">
            {selected != null && <button type="button" onClick={() => setSelected(null)} className="font-mono-tab cursor-pointer rounded-[3px] border border-strong bg-panel px-2 py-0.5 text-[10px] font-medium hover:bg-white">Reset 1× (Esc)</button>}
            <div className="font-mono-tab hidden items-center gap-1.5 text-[10px] text-ink-3 sm:flex">
              <span>0.00</span>
              <span className="h-1.5 w-12 rounded-[1px] border border-black/10" style={{ background: "linear-gradient(90deg, #0E9F6E 0%, #0066FF 50%, #FF6B00 100%)" }} />
              <span>{trim(warn, 2)}+</span>
            </div>
          </div>
        </div>
        <div className="relative">
          <span aria-hidden className="pointer-events-none absolute inset-x-0 bottom-[13px] border-b border-dashed border-hairline" />
          <div role="listbox" aria-label="Per-glyph residual error" className="glyph-scroll relative flex items-center gap-1.5 overflow-x-auto py-1">
            {errors.map((g, i) => {
              const tone = g.l1 >= warn ? "#FF6B00" : g.l1 > ok ? "#0066FF" : "#0E9F6E";
              return (
                <button key={i} role="option" aria-selected={selected === i} type="button" title={`${g.char}: ${num(g.l1, 3)}`} data-glyph={i}
                  onClick={() => setSelected((c) => (c === i ? null : i))} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
                  className={`foundry-keycap ${g.l1 >= warn ? "is-outlier" : ""} ${selected === i ? "is-selected" : ""}`}>
                  {(["tl", "tr", "bl", "br"] as const).map((c) => (
                    <span key={c} aria-hidden className={`keycap-vf absolute h-1.5 w-1.5 border-[#0062E6] ${selected === i ? "border-[#60A5FA]" : ""} ${c === "tl" ? "left-[2px] top-[2px] border-l border-t" : c === "tr" ? "right-[2px] top-[2px] border-r border-t" : c === "bl" ? "bottom-[2px] left-[2px] border-b border-l" : "bottom-[2px] right-[2px] border-b border-r"}`} />
                  ))}
                  <span className="text-[17px] leading-none" style={{ fontFamily: family ? `"${family}", var(--font-sans)` : undefined }}>{g.char}</span>
                  <span className="h-[2.5px] rounded-[1px]" style={{ width: `${Math.min(100, Math.max(18, Math.round((g.l1 / warn) * 100)))}%`, background: tone }} />
                </button>
              );
            })}
          </div>
        </div>
      </div>}
    </section>
  );
}
