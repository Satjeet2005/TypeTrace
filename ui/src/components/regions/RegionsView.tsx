import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { BBox, DetectedLine, DetectResponse } from "../../api/types";
import { estimate } from "../../lib/latency";
import { ticks } from "../../lib/ruler";

/** More lines than this shows the "many lines" notice and the filter bar. */
export const MANY_LINES = 30;
/** Style group colours (DESIGN: blue, teal, amber). */
const STYLE_COLOR: Record<string, string> = { A: "#0062E6", B: "#0D9488", C: "#D97706" };

/** A line the user can include / edit. ``text`` set by the user is sent as known text. */
export interface RegionDraft {
  key: string;
  bbox: BBox;
  ocrText: string;
  text: string; // current (possibly edited) text
  edited: boolean;
  included: boolean;
  line: DetectedLine | null; // null for hand-drawn boxes
  skip: "too_small" | "non_latin" | null;
}

/** Drafts from detection. ``includeSmall`` (the "Continue anyway" choice) keeps lines under min_text_px selectable. */
export function draftsFrom(d: DetectResponse, includeSmall = false): RegionDraft[] {
  return d.lines.map((l) => {
    const skip = l.script !== "latin" ? "non_latin" : l.too_small && !includeSmall ? "too_small" : null;
    return { key: `l${l.id}`, bbox: l.bbox_px, ocrText: l.ocr.text, text: l.ocr.text, edited: false, line: l, skip, included: skip === null };
  });
}

/**
 * Neutral client-side grouping by box height (the engine does not classify styles): lines whose
 * heights differ by more than 35% start a new group. Labelled "Style A/B/C" (at most 3).
 */
export function clusterByHeight(drafts: RegionDraft[]): Map<string, string> {
  const items = drafts.filter((d) => d.skip === null).map((d) => ({ key: d.key, h: d.bbox.y1 - d.bbox.y0 })).sort((a, b) => a.h - b.h);
  const out = new Map<string, string>();
  let g = 0;
  items.forEach((it, i) => {
    if (i > 0 && it.h / Math.max(1, items[i - 1]!.h) > 1.35) g += 1;
    out.set(it.key, String.fromCharCode(65 + Math.min(g, 2)));
  });
  return out;
}

const SKIP_COPY = { too_small: "Too small to measure", non_latin: "Not Latin text" } as const;

/** Per-character OCR text: characters under the API's confidence threshold get the wavy underline. */
function OcrText({ d, thr }: { d: RegionDraft; thr: number }) {
  const chars = d.line?.ocr.chars ?? [];
  if (d.edited || chars.length === 0 || chars.map((c) => c.char).join("") !== d.text) return <span>{d.text}</span>;
  return (
    <span>
      {chars.map((c, i) => (c.conf < thr ? <span key={i} className="ocr-uncertain" title={`${Math.round(c.conf * 100)}% sure`}>{c.char}</span> : c.char))}
    </span>
  );
}

interface Props {
  imageUrl: string;
  detect: DetectResponse;
  drafts: RegionDraft[];
  onChange: (d: RegionDraft[]) => void;
  onAnalyse: (drafts?: RegionDraft[]) => void;
  onBack?: () => void;
  /** "Choose another screenshot" (non-Latin / nothing usable). */
  onChooseAnother?: () => void;
  fileName?: string;
  busy?: boolean;
}

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];

/**
 * Region select (design: detection-states workspace). The canvas shows the real screenshot with the engine's
 * boxes; the inspector lists lines with inline OCR editing and style groups. Counts, scripts, thresholds and the
 * time estimate come from /v1/detect (and measured latency), nothing is invented.
 */
export function RegionsView({ imageUrl, detect, drafts, onChange, onAnalyse, onBack, onChooseAnother, fileName, busy }: Props) {
  const [sel, setSel] = useState<string | null>(drafts.length > MANY_LINES ? null : (drafts.find((d) => d.included)?.key ?? null));
  const [hover, setHover] = useState<string | null>(null);
  const [tool, setTool] = useState<"select" | "draw">("select");
  const [zoomIdx, setZoomIdx] = useState(2);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [space, setSpace] = useState(false);
  const [panning, setPanning] = useState<{ x: number; y: number; px: number; py: number } | null>(null);
  const [filter, setFilter] = useState("");
  const [rubber, setRubber] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [box, setBox] = useState({ w: 900, h: 600 });
  const canvas = useRef<HTMLElement>(null);
  const plate = useRef<HTMLDivElement>(null);
  const W = detect.width_px;
  const H = detect.height_px;
  const zoom = ZOOMS[zoomIdx] ?? 1;
  const n = drafts.filter((d) => d.included).length;
  const styles = useMemo(() => clusterByHeight(drafts), [drafts]);
  const styleNames = [...new Set(styles.values())].sort();
  const many = drafts.length > MANY_LINES;
  const nonLatin = drafts.filter((d) => d.skip === "non_latin");
  const allNonLatin = drafts.length > 0 && nonLatin.length === drafts.length;
  const usable = drafts.filter((d) => d.skip === null);
  const patch = (key: string, p: Partial<RegionDraft>) => onChange(drafts.map((d) => (d.key === key ? { ...d, ...p } : d)));
  const flagged = useMemo(() => drafts.filter((d) => d.included && !d.edited && d.line?.ocr.chars.some((c) => c.conf < detect.low_ocr_conf)).length, [drafts, detect.low_ocr_conf]);

  useLayoutEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setBox({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    setBox({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);

  // keyboard: V select, B draw, Space pans, +/- zoom
  useEffect(() => {
    const typing = (t: EventTarget | null) => { const e = t as HTMLElement | null; return !!e && (/^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) || e.isContentEditable); };
    const down = (e: KeyboardEvent) => {
      if (typing(e.target) || e.metaKey || e.ctrlKey) return;
      if (e.key === " ") { e.preventDefault(); setSpace(true); }
      else if (e.key.toLowerCase() === "v") setTool("select");
      else if (e.key.toLowerCase() === "b") setTool("draw");
      else if (e.key === "+" || e.key === "=") setZoomIdx((z) => Math.min(ZOOMS.length - 1, z + 1));
      else if (e.key === "-") setZoomIdx((z) => Math.max(0, z - 1));
    };
    const up = (e: KeyboardEvent) => { if (e.key === " ") setSpace(false); };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  }, []);

  // fit the screenshot into the canvas (below the 24 px ruler, right of the 28 px one, room for the plate marks)
  const TOP = 84; // ruler + toolbar zone
  const fit = Math.max(0.05, Math.min((box.w - 28 - 90) / W, (box.h - TOP - 70) / H, 1));
  const s = fit * zoom;
  const sw = W * s;
  const sh = H * s;
  const ox = 28 + (box.w - 28 - sw) / 2 + pan.x;
  const oy = TOP + (box.h - TOP - 20 - sh) / 2 + pan.y;

  const toImg = (e: React.PointerEvent) => {
    const r = plate.current!.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };

  /** Click on a box: plain = only this line, Shift (or many lines) = toggle (design). */
  const pick = (d: RegionDraft, additive: boolean) => {
    if (d.skip) return;
    setSel(d.key);
    if (additive || many) patch(d.key, { included: !d.included });
    else if (d.included && n === 1) patch(d.key, { included: false });
    else onChange(drafts.map((x) => ({ ...x, included: x.key === d.key })));
  };

  const stampLabel = (i: number) => String(i + 1).padStart(many ? 3 : 2, "0");
  const visible = filter.trim() ? drafts.filter((d) => d.text.toLowerCase().includes(filter.trim().toLowerCase())) : drafts;
  const estSel = estimate(n);
  const estAll = estimate(usable.length);

  return (
    <div className="flex h-full min-h-0 select-none flex-col" data-testid="regions">
      <header className="relative z-30 flex h-12 w-full shrink-0 items-center justify-between overflow-hidden border-b border-hairline bg-white px-5">
        <div aria-hidden className="pointer-events-none absolute inset-0" style={{ background: "linear-gradient(90deg, var(--sky-wash) 0%, transparent 32%, transparent 68%, var(--sky-wash) 100%)" }} />
        <div className="relative z-10 flex min-w-0 items-center gap-3">
          {onBack && <button type="button" onClick={onBack} className="shrink-0 cursor-pointer text-[12.5px] font-medium text-ink-2 transition-colors duration-150 hover:text-ink">← Upload</button>}
          <span className="h-3.5 w-px shrink-0 bg-hairline" />
          <Link to="/upload" className="shrink-0 text-[15px] font-semibold tracking-[-0.03em] text-ink">TypeTrace</Link>
          <span className="hidden h-3.5 w-px shrink-0 bg-hairline sm:inline-block" />
          <span className="font-mono-tab hidden truncate text-[11.5px] text-ink-2 sm:inline" data-testid="file-meta">{fileName ?? "screenshot"} <span className="text-ink-3">/ {W} × {H} px</span></span>
        </div>
        <nav aria-label="Primary" className="relative z-10 flex h-full shrink-0 items-center gap-5 text-[13px] font-medium">
          <Link to="/upload" aria-current="page" className="relative flex h-full items-center text-ink">Analyse<span className="absolute inset-x-0 bottom-0 h-[1.5px] bg-ink" /></Link>
          <Link to="/compare" className="relative flex h-full items-center text-ink-2 hover:text-ink">Compare</Link>
        </nav>
      </header>

      <main className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        <section
          ref={canvas}
          data-testid="region-canvas"
          className="canvas-stage relative flex min-h-[340px] min-w-0 flex-1 items-center justify-center overflow-hidden"
          style={{ cursor: panning ? "grabbing" : space ? "grab" : tool === "draw" ? "crosshair" : "default" }}
          onPointerDown={(e) => { if (space || e.button === 1) { setPanning({ x: e.clientX, y: e.clientY, px: pan.x, py: pan.y }); (e.currentTarget as Element).setPointerCapture?.(e.pointerId); } }}
          onPointerMove={(e) => { if (panning) setPan({ x: panning.px + e.clientX - panning.x, y: panning.py + e.clientY - panning.y }); }}
          onPointerUp={() => setPanning(null)}
        >
          <div aria-hidden className="pointer-events-none absolute inset-0 z-10 select-none">
            <div className="font-mono-tab absolute left-0 top-0 flex h-6 w-7 items-center justify-center border-b border-r border-ink/15 bg-canvas/90 text-[8.5px] text-ink-2">px</div>
            <div className="absolute left-7 right-0 top-0 h-6 overflow-hidden border-b border-ink/15 bg-canvas/85" data-testid="ruler-top">
              {ticks(W, s, ox - 28, box.w - 28).map((t) => <span key={t.v} className="font-mono-tab absolute top-0 h-full border-l border-ink/25 pl-[3px] pt-0.5 text-[8.5px] text-ink-2" style={{ left: t.pos }}>{t.v}</span>)}
            </div>
            <div className="absolute bottom-0 left-0 top-6 w-7 overflow-hidden border-r border-ink/15 bg-canvas/85">
              {ticks(H, s, oy - 24, box.h - 24).map((t) => <span key={t.v} className="font-mono-tab absolute left-0 w-full border-t border-ink/25 pl-0.5 pt-px text-[8.5px] text-ink-2" style={{ top: t.pos }}>{t.v}</span>)}
            </div>
          </div>

          <div className="pointer-events-none absolute left-10 right-4 top-9 z-20 flex items-center justify-between gap-3">
            <div className="glass-pill pointer-events-auto flex items-center gap-1 rounded-full p-1" role="group" aria-label="Canvas tools">
              {([["select", "Select", "V"], ["draw", "Draw box", "B"]] as const).map(([t, label, k]) => (
                <button key={t} type="button" data-testid={`tool-${t}`} aria-pressed={tool === t} onClick={() => setTool(t)}
                  className={`flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium transition-colors duration-150 ${tool === t ? "bg-ink text-white" : "text-ink-2"}`}>
                  <span>{label}</span>
                  <kbd className={`font-mono-tab rounded px-1 text-[10px] ${tool === t ? "bg-white/15 text-white/75" : "bg-ink/5 text-ink-3"}`}>{k}</kbd>
                </button>
              ))}
            </div>
            <div className="glass-pill font-mono-tab pointer-events-auto flex items-center gap-1 rounded-full px-2 py-1 text-[11.5px] text-ink">
              <button type="button" aria-label="Zoom out" onClick={() => setZoomIdx((z) => Math.max(0, z - 1))} className="flex h-6 w-6 cursor-pointer items-center justify-center rounded-full hover:bg-black/5">−</button>
              <button type="button" title="Reset zoom & pan" onClick={() => { setZoomIdx(2); setPan({ x: 0, y: 0 }); }} className="min-w-[46px] cursor-pointer px-1.5 text-center hover:text-[#0062E6]"><span data-testid="zoom-label">{Math.round(zoom * 100)}</span>%</button>
              <button type="button" aria-label="Zoom in" onClick={() => setZoomIdx((z) => Math.min(ZOOMS.length - 1, z + 1))} className="flex h-6 w-6 cursor-pointer items-center justify-center rounded-full hover:bg-black/5">+</button>
            </div>
          </div>

          <div className="absolute" style={{ left: ox, top: oy, width: sw, height: sh }}>
            <div aria-hidden className="pointer-events-none absolute -inset-3.5">
              <span className="absolute left-0 top-0 h-3 w-3 border-l-[1.5px] border-t-[1.5px] border-ink/30" />
              <span className="absolute right-0 top-0 h-3 w-3 border-r-[1.5px] border-t-[1.5px] border-ink/30" />
              <span className="absolute bottom-0 left-0 h-3 w-3 border-b-[1.5px] border-l-[1.5px] border-ink/30" />
              <span className="absolute bottom-0 right-0 h-3 w-3 border-b-[1.5px] border-r-[1.5px] border-ink/30" />
              <span className="font-mono-tab absolute -top-5 left-0 text-[9.5px] uppercase tracking-[0.08em] text-ink-2" data-testid="plate-stamp">PLATE 01 / {allNonLatin ? "NON-LATIN SCRIPT" : many ? `${drafts.length} LINES DETECTED` : `${drafts.length} ${drafts.length === 1 ? "REGION" : "REGIONS"} DETECTED`}</span>
            </div>
            <div
              ref={plate}
              className="relative h-full w-full overflow-hidden rounded-[8px] border border-strong bg-white shadow-[0_16px_44px_rgba(17,19,23,0.08)]"
              onPointerDown={(e) => { if (tool === "draw" && !space) { const p = toImg(e); setRubber({ x0: p.x, y0: p.y, x1: p.x, y1: p.y }); (e.currentTarget as Element).setPointerCapture?.(e.pointerId); e.stopPropagation(); } }}
              onPointerMove={(e) => { if (rubber) { const p = toImg(e); setRubber({ ...rubber, x1: p.x, y1: p.y }); } }}
              onPointerUp={() => {
                if (!rubber) return;
                const b = { x0: Math.round(Math.min(rubber.x0, rubber.x1)), y0: Math.round(Math.min(rubber.y0, rubber.y1)), x1: Math.round(Math.max(rubber.x0, rubber.x1)), y1: Math.round(Math.max(rubber.y0, rubber.y1)) };
                setRubber(null);
                if (b.x1 - b.x0 < 6 || b.y1 - b.y0 < 6) return;
                const key = `d${drafts.length}-${b.x0}-${b.y0}`;
                onChange([...drafts, { key, bbox: b, ocrText: "", text: "", edited: false, included: true, line: null, skip: null }]);
                setSel(key); setTool("select");
              }}
            >
              <img src={imageUrl} alt="Uploaded screenshot" draggable={false} className="pointer-events-none block h-full w-full" />
              <div className="absolute inset-0 z-10">
                {drafts.map((d, i) => {
                  const on = d.included;
                  const focus = sel === d.key;
                  const hov = hover === d.key;
                  const color = d.skip === "non_latin" ? "#6B7280" : d.skip ? "#9AA3B2" : STYLE_COLOR[styles.get(d.key) ?? "A"] ?? "#0062E6";
                  const alpha = d.skip ? "10" : many ? (on ? "30" : hov ? "1E" : "08") : on ? "1F" : hov ? "10" : "00";
                  const style: React.CSSProperties = {
                    left: d.bbox.x0 * s, top: d.bbox.y0 * s, width: (d.bbox.x1 - d.bbox.x0) * s, height: (d.bbox.y1 - d.bbox.y0) * s,
                    borderColor: color, backgroundColor: `${color}${alpha}`,
                    outline: focus && !many ? `1.5px solid ${color}` : undefined, outlineOffset: 2,
                  };
                  return (
                    <button key={d.key} type="button" data-testid="region-box" data-included={on} data-skip={d.skip ?? ""} aria-pressed={on}
                      aria-label={`Line ${i + 1}: ${d.text}`} title={d.skip === "non_latin" ? `${d.line?.script_name ?? "Non-Latin"} script: Latin only` : d.skip ? SKIP_COPY[d.skip] : undefined}
                      onClick={(e) => { e.stopPropagation(); if (space || tool === "draw") return; pick(d, e.shiftKey); }}
                      onMouseEnter={() => setHover(d.key)} onMouseLeave={() => setHover((h) => (h === d.key ? null : h))}
                      className={`canvas-box absolute border-[1.5px] ${many ? "rounded-[2px] border" : "rounded-[4px]"} ${d.skip ? "cursor-not-allowed border-dashed" : tool === "draw" ? "pointer-events-none" : "cursor-pointer"}`}
                      style={style}>
                      {!many && (d.bbox.y1 - d.bbox.y0) * s >= 12 && (
                        <span className="font-mono-tab absolute -left-[1.5px] -top-[18px] rounded-t-[3px] px-1.5 py-[2px] text-[9.5px] leading-none text-white" style={{ backgroundColor: color }}>
                          {d.skip === "non_latin" ? `× ${d.line?.script_name ?? "Non-Latin"}` : stampLabel(i)}
                        </span>
                      )}
                    </button>
                  );
                })}
                {rubber && <div className="pointer-events-none absolute rounded-[4px] border-[1.5px] border-dashed border-[#0062E6] bg-[#0062E6]/10" style={{ left: Math.min(rubber.x0, rubber.x1) * s, top: Math.min(rubber.y0, rubber.y1) * s, width: Math.abs(rubber.x1 - rubber.x0) * s, height: Math.abs(rubber.y1 - rubber.y0) * s }} />}
              </div>
            </div>
          </div>

          {drafts.length === 0 && tool !== "draw" && (
            <div data-testid="empty-prompt" className="absolute z-20 w-full max-w-[340px] rounded-[8px] border border-strong bg-white/95 px-6 py-5 text-center shadow-[0_16px_40px_rgba(17,19,23,0.10)] backdrop-blur-md">
              <span className="font-mono-tab text-[9.5px] uppercase tracking-[0.08em] text-ink-3">DETECTION RESULT / 0 LINES</span>
              <h2 className="mt-1.5 text-[22px] font-semibold leading-tight tracking-[-0.025em] text-ink">No text <em className="font-editorial text-[1.18em] font-normal italic">found.</em></h2>
              <p className="mt-1.5 text-[13px] leading-[1.45] text-ink-2">Draw a box around the text you want to identify.</p>
              <button type="button" data-testid="empty-draw" onClick={() => setTool("draw")} className="pill-glossy mt-4 cursor-pointer rounded-full px-5 py-2 text-[13px] font-semibold tracking-[-0.01em]">Draw box (B)</button>
            </div>
          )}
          {!(drafts.length === 0 && tool !== "draw") && (
            <div className="glass-pill font-mono-tab pointer-events-none absolute bottom-3.5 left-10 z-20 w-fit max-w-[calc(100%-3.5rem)] rounded-full px-3 py-1 text-[10.5px] text-ink-2">Click to select · Shift+Click for multiple · Space+Drag to pan</div>
          )}
        </section>

        <aside className="flex max-h-[46vh] w-full shrink-0 flex-col border-t border-hairline bg-white lg:max-h-none lg:w-[360px] lg:border-l lg:border-t-0" aria-label="Lines">
          <div className="shrink-0 border-b border-hairline px-4 pb-3 pt-3.5">
            <div className="flex items-center justify-between">
              <span className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">DETECTED REGIONS / <span className="font-semibold text-ink" data-testid="line-count">{drafts.length}</span></span>
              <button type="button" onClick={() => onChange(drafts.map((d) => ({ ...d, included: d.skip === null })))} className="font-mono-tab cursor-pointer text-[11px] text-ink-2 transition-colors hover:text-ink">Reset</button>
            </div>
            <div className="mt-1 flex items-baseline justify-between gap-2">
              <h1 className="text-[18px] font-semibold tracking-[-0.025em] text-ink" data-testid="inspector-heading">
                {drafts.length === 0 ? <>No text <em className="font-editorial text-[1.18em] font-normal italic">detected</em></> : allNonLatin ? <>Unsupported <em className="font-editorial text-[1.18em] font-normal italic">script</em></> : <>Select <em className="font-editorial text-[1.18em] font-normal italic">lines</em> to inspect</>}
              </h1>
              {drafts.length === 0 && <span className="font-mono-tab text-[10px] text-ink-3">manual mode</span>}
              {allNonLatin && <span className="font-mono-tab text-[10px] text-ink-3">Latin only</span>}
              {many && styleNames.length > 1 && <span className="font-mono-tab text-[10px] text-ink-3">{styleNames.length} style groups</span>}
              {!many && styleNames.length > 1 && (
                <span className="flex items-center gap-2" data-testid="style-filter">
                  {styleNames.map((nm) => (
                    <button key={nm} type="button" className="font-mono-tab cursor-pointer text-[10px] text-[#0062E6] hover:text-ink" title="Select only the lines of this style (grouped by text height)" onClick={() => onChange(drafts.map((d) => (d.skip ? d : { ...d, included: styles.get(d.key) === nm })))}>Only style {nm}</button>
                  ))}
                </span>
              )}
            </div>
          </div>

          <div className="shrink-0" data-testid="detect-notices">
            {many && (
              <div role="alert" data-testid="notice-many" className="flex items-start gap-2 border-b border-[#D97706]/35 bg-[#FFFBEB] px-4 py-2.5">
                <span aria-hidden className="font-mono-tab shrink-0 text-[12px] font-semibold leading-snug text-[#B45309]">§</span>
                <p className="m-0 text-[12px] leading-[1.45] text-ink"><strong>{drafts.length} lines found.</strong> Select the ones you need{estAll ? `; analysing all takes about ${estAll.replace("~", "")}` : ""}.</p>
              </div>
            )}
            {nonLatin.length > 0 && (
              <div role="alert" data-testid="notice-non-latin" className="flex items-start gap-2 border-b border-strong bg-panel px-4 py-2.5">
                <span aria-hidden className="font-mono-tab shrink-0 text-[12px] font-semibold leading-snug text-[#B45309]">§</span>
                <p className="m-0 text-[12px] leading-[1.45] text-ink">
                  {allNonLatin ? "This text isn’t Latin script. TypeTrace currently supports Latin only." : `${nonLatin.length} line${nonLatin.length === 1 ? " isn’t" : "s aren’t"} Latin script and ${nonLatin.length === 1 ? "is" : "are"} skipped. TypeTrace currently supports Latin only.`}
                </p>
              </div>
            )}
          </div>

          {many && (
            <div className="shrink-0 border-b border-hairline bg-panel px-4 py-2">
              <div className="flex items-center gap-2">
                <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={`Filter ${drafts.length} detected lines…`} aria-label="Filter detected lines" data-testid="line-filter" className="h-7 min-w-0 flex-1 rounded-[3px] border border-strong bg-white px-2.5 text-[12px] text-ink placeholder:text-ink-3" />
                <button type="button" onClick={() => onChange(drafts.map((d) => ({ ...d, included: false })))} className="font-mono-tab shrink-0 cursor-pointer text-[10.5px] text-ink-2 hover:text-ink">Clear</button>
              </div>
            </div>
          )}

          <ul className="inspector-scroll min-h-0 flex-1 overflow-y-auto" data-testid="region-list">
            {drafts.length === 0 && (
              <li className="p-6 text-center text-[12.5px] leading-[1.5] text-ink-3">0 text regions found.<br />Use <span className="font-medium text-ink">Draw box (B)</span> to outline a line manually.</li>
            )}
            {visible.map((d) => {
              const i = drafts.indexOf(d);
              const color = d.skip ? "#6B7280" : STYLE_COLOR[styles.get(d.key) ?? "A"] ?? "#0062E6";
              if (d.skip === "non_latin") {
                return (
                  <li key={d.key} data-testid="region-row" data-skip="non_latin" aria-disabled="true" className="relative cursor-not-allowed border-b border-hairline bg-panel/75 px-4 py-3 opacity-80">
                    <div className="flex items-start gap-2.5">
                      <span aria-hidden className="font-mono-tab mt-0.5 flex h-[15px] w-[15px] shrink-0 items-center justify-center rounded-[2px] border border-strong bg-[#F0F1F4] text-[10px] font-bold text-neutral">×</span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[14px] font-medium text-ink-2">{d.ocrText}</div>
                        <div className="font-mono-tab mt-1 flex items-center justify-between text-[10.5px] text-ink-3"><span>{d.line?.script_name ?? "Non-Latin"} / unsupported</span><span>{d.bbox.x1 - d.bbox.x0}×{d.bbox.y1 - d.bbox.y0} px</span></div>
                      </div>
                    </div>
                  </li>
                );
              }
              const low = !d.edited && d.line?.ocr.chars.some((c) => c.conf < detect.low_ocr_conf);
              return (
                <li key={d.key} data-testid="region-row" data-selected={sel === d.key} data-skip={d.skip ?? ""}
                  className={`line-row relative border-b border-hairline px-4 transition-colors ${many ? "py-2" : "py-3"}`}
                  style={{ backgroundColor: d.included ? "rgba(0,98,230,0.04)" : "#FFFFFF" }}
                  onClick={() => setSel(d.key)} onMouseEnter={() => setHover(d.key)} onMouseLeave={() => setHover((h) => (h === d.key ? null : h))}>
                  <span aria-hidden className="absolute inset-y-0 left-0 w-[2px]" style={{ backgroundColor: color, opacity: d.included ? 1 : 0.35 }} />
                  <div className="flex items-start gap-2.5">
                    <button type="button" role="checkbox" aria-checked={d.included} aria-label={`Include line ${i + 1}`} disabled={d.skip !== null}
                      onClick={(e) => { e.stopPropagation(); patch(d.key, { included: !d.included }); }}
                      className={`mt-0.5 flex h-[15px] w-[15px] shrink-0 cursor-pointer items-center justify-center rounded-[2px] border text-[9.5px] font-bold ${d.included ? "border-ink bg-ink text-white" : "border-strong bg-white text-transparent hover:border-ink"} ${d.skip ? "cursor-not-allowed opacity-50" : ""}`}>✓</button>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono-tab flex h-4 min-w-[20px] shrink-0 items-center justify-center rounded-[2px] border bg-white px-1 text-[9px] font-semibold" style={{ color, borderColor: `${color}40` }}>{stampLabel(i)}</span>
                        {styles.has(d.key) && styleNames.length > 1 && <span data-testid="style-chip" className="font-mono-tab rounded-[2px] border border-hairline px-1 text-[9px] text-ink-2">Style {styles.get(d.key)}</span>}
                        {!d.skip && sel === d.key ? (
                          <input aria-label={`Text of line ${i + 1}`} value={d.text} onClick={(e) => e.stopPropagation()} onChange={(e) => patch(d.key, { text: e.target.value, edited: e.target.value !== d.ocrText || d.line === null })} placeholder={d.line ? "" : "Type the text in this box"} className="min-w-0 flex-1 border border-hairline bg-white px-1.5 py-0.5 text-[12.5px] text-ink" />
                        ) : (
                          <span className={`truncate text-[12.5px] font-medium ${d.skip ? "text-ink-3" : "text-ink"}`}><OcrText d={d} thr={detect.low_ocr_conf} /></span>
                        )}
                      </div>
                      {d.skip ? (
                        <div className="font-mono-tab mt-1 text-[10.5px] text-ink-3">§ {SKIP_COPY[d.skip]}: skipped · {d.bbox.y1 - d.bbox.y0} px tall</div>
                      ) : low ? (
                        <div className="font-mono-tab mt-0.5 text-[10px] text-[#B45309]">§ uncertain characters · verify OCR</div>
                      ) : !many ? (
                        <div className="font-mono-tab mt-1 text-[10.5px] text-ink-3">{d.bbox.x1 - d.bbox.x0}×{d.bbox.y1 - d.bbox.y0} px</div>
                      ) : null}
                      {d.edited && <p className="mt-0.5 text-[11.5px] text-ink-3">Edited text is used as the known text.</p>}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>

          <footer className="shrink-0 space-y-2 border-t border-hairline bg-panel p-4">
            <button type="button" data-testid="analyse-regions" disabled={n === 0 || busy} onClick={() => onAnalyse()} className="pill-glossy w-full cursor-pointer rounded-full px-4 py-2.5 text-[13px] font-semibold tracking-[-0.01em] disabled:opacity-40">
              {busy ? "Starting…" : `Analyse selected (${n})${n > 0 && many && estSel ? ` · ${estSel}` : ""} →`}
            </button>
            {allNonLatin || (drafts.length > 0 && usable.length === 0) ? (
              onChooseAnother && <button type="button" data-testid="choose-another" onClick={onChooseAnother} className="w-full cursor-pointer rounded-[4px] border border-strong bg-white px-4 py-2 text-[12.5px] font-medium text-ink transition-colors hover:border-ink">Choose another screenshot</button>
            ) : (
              <button type="button" data-testid="analyse-all" disabled={usable.length === 0 || busy}
                onClick={() => { const all = drafts.map((d) => ({ ...d, included: d.skip === null })); onChange(all); onAnalyse(all); }}
                className="w-full cursor-pointer rounded-[4px] border border-strong bg-white px-4 py-2 text-[12px] font-medium text-ink-2 transition-colors hover:border-ink hover:text-ink disabled:cursor-not-allowed disabled:opacity-45">
                Analyse all {many ? "" : "lines "}({usable.length}){many && estAll && <span className="font-mono-tab text-[11px] text-ink-3"> · {estAll}</span>}
              </button>
            )}
            <p className="text-[12px] text-ink-2" data-testid="region-summary">{n} line{n === 1 ? "" : "s"} selected{flagged > 0 ? `, ${flagged} with uncertain text` : ""}</p>
          </footer>
        </aside>
      </main>
    </div>
  );
}
