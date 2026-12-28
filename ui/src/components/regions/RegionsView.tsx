import { useMemo, useRef, useState } from "react";
import type { BBox, DetectedLine, DetectResponse } from "../../api/types";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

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

export function draftsFrom(d: DetectResponse): RegionDraft[] {
  return d.lines.map((l) => ({
    key: `l${l.id}`,
    bbox: l.bbox_px,
    ocrText: l.ocr.text,
    text: l.ocr.text,
    edited: false,
    line: l,
    skip: l.too_small ? "too_small" : l.script !== "latin" ? "non_latin" : null,
    included: !l.too_small && l.script === "latin",
  }));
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
  onAnalyse: () => void;
  onBack?: () => void;
  busy?: boolean;
}

/** Region select: the screenshot with detected lines, an inspector with inline OCR editing, a sticky footer. */
export function RegionsView({ imageUrl, detect, drafts, onChange, onAnalyse, onBack, busy }: Props) {
  const [sel, setSel] = useState<string | null>(drafts.find((d) => d.included)?.key ?? null);
  const [tool, setTool] = useState<"select" | "draw">("select");
  const [zoom, setZoom] = useState(1);
  const [rubber, setRubber] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const n = drafts.filter((d) => d.included).length;
  const styles = useMemo(() => clusterByHeight(drafts), [drafts]);
  const styleNames = [...new Set(styles.values())].sort();
  const patch = (key: string, p: Partial<RegionDraft>) => onChange(drafts.map((d) => (d.key === key ? { ...d, ...p } : d)));
  const W = detect.width_px;
  const H = detect.height_px;
  const flagged = useMemo(() => drafts.filter((d) => d.included && !d.edited && d.line?.ocr.chars.some((c) => c.conf < detect.low_ocr_conf)).length, [drafts, detect.low_ocr_conf]);

  const toImg = (e: React.PointerEvent) => {
    const r = stage.current!.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * W, y: ((e.clientY - r.top) / r.height) * H };
  };

  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="regions">
      <WorkspaceHeader stamp="REGIONS / PLATE 02" back={onBack ? { to: "/upload", label: "\u2190 Image" } : undefined} />
      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <section className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex h-10 shrink-0 items-center gap-3 border-b border-hairline bg-white px-4 text-[12.5px]">
            <div role="group" aria-label="Tool" className="flex gap-1">
              {(["select", "draw"] as const).map((t) => (
                <button key={t} type="button" aria-pressed={tool === t} onClick={() => setTool(t)} className={`hairline-tab px-2.5 py-1 capitalize ${tool === t ? "font-semibold text-ink" : "text-ink-3"}`}>{t}</button>
              ))}
            </div>
            <span className="h-3.5 w-px bg-hairline" />
            <button type="button" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.25, z / 1.25))} className="px-1.5 text-ink-2 hover:text-ink">{"\u2212"}</button>
            <span className="font-mono-tab w-12 text-center text-[11px] text-ink-3">{Math.round(zoom * 100)}%</span>
            <button type="button" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(4, z * 1.25))} className="px-1.5 text-ink-2 hover:text-ink">+</button>
            <span className="font-mono-tab ml-auto text-[11px] text-ink-3">{W} × {H} px</span>
          </div>
          <div className="canvas-bg-grey relative min-h-0 flex-1 overflow-auto p-6" data-testid="region-canvas">
            <div
              ref={stage}
              className="relative mx-auto select-none bg-white shadow-sm"
              style={{ width: `${Math.min(W, 1100) * zoom}px`, aspectRatio: `${W} / ${H}`, cursor: tool === "draw" ? "crosshair" : "default" }}
              onPointerDown={(e) => { if (tool === "draw") { const p = toImg(e); setRubber({ x0: p.x, y0: p.y, x1: p.x, y1: p.y }); (e.target as Element).setPointerCapture?.(e.pointerId); } }}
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
              <img src={imageUrl} alt="Uploaded screenshot" draggable={false} className="block h-full w-full" />
              <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
                {drafts.map((d) => {
                  const on = d.included;
                  const s = sel === d.key;
                  return (
                    <rect key={d.key} data-testid="region-box" data-included={on} x={d.bbox.x0} y={d.bbox.y0} width={d.bbox.x1 - d.bbox.x0} height={d.bbox.y1 - d.bbox.y0}
                      fill={s ? "rgba(0,98,230,.12)" : "transparent"} stroke={on ? "#0062e6" : "#9aa3b2"} strokeWidth={s ? 2.5 : 1.5} vectorEffect="non-scaling-stroke" strokeDasharray={on ? undefined : "4 3"}
                      style={{ cursor: "pointer", pointerEvents: tool === "select" ? "all" : "none" }} onClick={() => setSel(d.key)} />
                  );
                })}
                {rubber && <rect x={Math.min(rubber.x0, rubber.x1)} y={Math.min(rubber.y0, rubber.y1)} width={Math.abs(rubber.x1 - rubber.x0)} height={Math.abs(rubber.y1 - rubber.y0)} fill="rgba(0,98,230,.1)" stroke="#0062e6" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />}
              </svg>
            </div>
          </div>
        </section>
        <aside className="flex w-full shrink-0 flex-col border-t border-hairline bg-white lg:w-[380px] lg:border-l lg:border-t-0" aria-label="Lines">
          <h2 className="font-mono-tab flex items-center justify-between border-b border-hairline px-4 py-2 text-[10px] uppercase tracking-[0.08em] text-ink-3">
            <span>Lines <span className="text-ink">{drafts.length}</span></span>
            {styleNames.length > 1 && (
              <span className="flex items-center gap-2 normal-case tracking-normal" data-testid="style-filter">
                {styleNames.map((nm) => (
                  <button key={nm} type="button" className="text-[11px] font-medium text-cobalt hover:text-ink" title="Select only the lines of this style (grouped by text height)" onClick={() => onChange(drafts.map((d) => (d.skip ? d : { ...d, included: styles.get(d.key) === nm })))}>Only style {nm}</button>
                ))}
              </span>
            )}
          </h2>
          <ul className="min-h-0 flex-1 divide-y divide-subtle overflow-y-auto" data-testid="region-list">
            {drafts.length === 0 && <li className="p-4 text-[13px] text-ink-2">No lines. Use the Draw tool to box some text.</li>}
            {drafts.map((d, i) => (
              <li key={d.key} data-testid="region-row" data-selected={sel === d.key} className={`px-4 py-2.5 ${sel === d.key ? "bg-panel" : ""}`} onClick={() => setSel(d.key)}>
                <div className="flex items-center gap-2">
                  <input type="checkbox" aria-label={`Include line ${i + 1}`} checked={d.included} disabled={d.skip !== null} onChange={(e) => patch(d.key, { included: e.target.checked })} />
                  <span className="font-mono-tab text-[10px] text-ink-3">{String(i + 1).padStart(2, "0")}</span>
                  {styles.has(d.key) && styleNames.length > 1 && <span data-testid="style-chip" className="font-mono-tab rounded-[2px] border border-hairline px-1 text-[10px] text-ink-2">Style {styles.get(d.key)}</span>}
                  <span className="font-mono-tab ml-auto text-[10.5px] text-ink-3">{d.bbox.x1 - d.bbox.x0} × {d.bbox.y1 - d.bbox.y0}</span>
                </div>
                {d.skip ? (
                  <p className="mt-1 text-[12.5px] text-ink-3">{"\u00a7"} {SKIP_COPY[d.skip]}: skipped. <span className="text-ink-2">{d.ocrText}</span></p>
                ) : sel === d.key ? (
                  <input aria-label={`Text of line ${i + 1}`} value={d.text} onChange={(e) => patch(d.key, { text: e.target.value, edited: e.target.value !== d.ocrText || d.line === null })} placeholder={d.line ? "" : "Type the text in this box"} className="mt-1.5 block w-full border border-hairline bg-white px-2 py-1 text-[14px] text-ink" />
                ) : (
                  <p className="mt-1 truncate text-[14px] text-ink"><OcrText d={d} thr={detect.low_ocr_conf} /></p>
                )}
                {d.edited && <p className="mt-0.5 text-[11.5px] text-ink-3">Edited text is used as the known text.</p>}
              </li>
            ))}
          </ul>
          <footer className="sticky bottom-0 flex items-center justify-between gap-3 border-t border-hairline bg-white px-4 py-3">
            <span className="text-[12.5px] text-ink-2" data-testid="region-summary">
              {n} line{n === 1 ? "" : "s"} selected{flagged > 0 ? `, ${flagged} with uncertain text` : ""}
            </span>
            <button type="button" data-testid="analyse-regions" disabled={n === 0 || busy} onClick={onAnalyse} className="pill-glossy px-4 py-1.5 text-[13px] font-semibold disabled:opacity-40">{busy ? "Starting\u2026" : `Analyse ${n}`}</button>
          </footer>
        </aside>
      </main>
    </div>
  );
}
