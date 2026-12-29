import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { TraceEvent } from "../../api/types";
import { ticks } from "../../lib/ruler";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

/** The engine's pipeline stages, in order (TraceEvent.stage). */
export const STAGES: { key: NonNullable<TraceEvent["stage"]>; label: string }[] = [
  { key: "preprocess", label: "Preprocess" },
  { key: "ocr", label: "Read text" },
  { key: "metrics", label: "Line metrics" },
  { key: "retrieval", label: "Retrieve fonts" },
  { key: "screen", label: "Screen candidates" },
  { key: "variants", label: "Text variants" },
  { key: "refine", label: "Refine fit" },
  { key: "full_line", label: "Fit full line" },
];

export type RunStatus = "running" | "done" | "error" | "cancelled";

interface Props {
  events: TraceEvent[];
  status: RunStatus;
  regions: number;
  /** Elapsed seconds; the 'slow' notice shows past ``slowAfterS``. */
  elapsedS: number;
  slowAfterS?: number;
  error?: { message: string; errorId: string | null } | null;
  onCancel?: () => void;
  onRetry?: () => void;
  onBack?: () => void;
  /** Let the engine keep fitting while the user leaves (the engine runs the job; the app polls it). */
  onBackground?: () => void;
  /** The line being fitted, cut from the user's own screenshot (an engine input, not a rendering). */
  crop?: { url: string; bbox: { x0: number; y0: number; x1: number; y1: number }; imgW: number; imgH: number } | null;
  /** Which line (0-based) is being fitted. */
  fileName?: string;
}

/** Analysis progress (prototype tpl-analyse), driven entirely by the SSE trace: stage timings and per-font best D. */
export function AnalyseView({ events, status, regions, elapsedS, slowAfterS = 8, error, onCancel, onRetry, onBack, onBackground, crop }: Props) {
  const toast = useToast();
  const region = Math.max(0, ...events.map((e) => e.region));
  const mine = events.filter((e) => e.region === region);
  const stageMs = new Map(mine.filter((e) => e.type === "stage" && e.stage).map((e) => [e.stage!, e.ms ?? 0]));
  const current = STAGES.find((s) => !stageMs.has(s.key))?.key;
  const board = useMemo(() => {
    const best = new Map<string, number>();
    for (const e of mine) if (e.type === "candidate" && e.font_id && e.d != null) best.set(e.font_id, Math.min(best.get(e.font_id) ?? Infinity, e.d));
    return [...best.entries()].sort((a, b) => a[1] - b[1]).slice(0, 8);
  }, [mine]);
  const steps = mine.filter((e) => e.type === "candidate").length;
  const regionsDone = events.filter((e) => e.type === "region").length;
  const max = Math.max(0.0001, ...board.map(([, d]) => d));
  const running = status === "running";
  const lineNo = Math.min(regionsDone + 1, regions);
  const stamp = status === "done" ? `COMPLETE / ${regions} LINE${regions === 1 ? "" : "S"}` : status === "error" ? "INTERRUPTED" : status === "cancelled" ? "CANCELLED" : `ANALYSING / LINE ${lineNo} OF ${regions}`;

  // the stage: the real line crop, scaled to fit, with real image-pixel rulers
  const stageRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 700, h: 400 });
  useLayoutEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setBox({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    setBox({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, []);
  const bw = crop ? Math.max(1, crop.bbox.x1 - crop.bbox.x0) : 1;
  const bh = crop ? Math.max(1, crop.bbox.y1 - crop.bbox.y0) : 1;
  const sc = crop ? Math.min((box.w - 28 - 96) / bw, (box.h - 24 - 120) / bh, 4) : 1;
  const px = bw * sc;
  const py = bh * sc;
  const ox = 28 + (box.w - 28 - px) / 2;
  const oy = 24 + (box.h - 24 - py) / 2;

  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="analyse" data-status={status}>
      <WorkspaceHeader stamp={stamp} back={onBack ? { to: "/regions", label: "\u2190 Lines" } : undefined}>
        {running && onCancel && <button type="button" data-testid="cancel" title="Cancel run (Esc)" onClick={onCancel} className="rounded-[4px] border border-hairline bg-white px-3 py-1 text-[12px] font-medium text-ink-2 transition-colors hover:border-strong hover:text-ink">Cancel</button>}
      </WorkspaceHeader>

      <section aria-label="Analysis pipeline stages" className="z-20 grid w-full shrink-0 grid-cols-4 divide-x divide-hairline border-b border-hairline bg-white lg:grid-cols-8" data-testid="stages">
        {STAGES.map((st, i) => {
          const done = stageMs.has(st.key);
          const active = running && st.key === current;
          return (
            <div key={st.key} data-stage={st.key} data-state={done ? "done" : active ? "active" : "todo"} className={`relative flex flex-col justify-between px-3 py-2 transition-colors duration-150 ${active ? "bg-[rgba(46,164,255,0.06)]" : "bg-white"}`}>
              {active && <span aria-hidden className="absolute inset-x-0 bottom-0 h-[2px] bg-cobalt" />}
              <div className="flex items-center justify-between gap-1">
                <span className={`truncate text-[11.5px] font-medium ${done || active ? "text-ink" : "text-ink-3"}`}><span className="font-mono-tab mr-1 text-[9.5px] text-ink-3">{String(i + 1).padStart(2, "0")}</span>{st.label}</span>
                {done ? <span className="text-[10.5px] font-bold text-[#0E9F6E]" aria-label="Completed">✓</span> : active ? <span className="tick-pulse h-1.5 w-1.5 bg-cobalt" aria-label="Running" /> : null}
              </div>
              <span className="font-mono-tab mt-0.5 text-[10px] text-ink-3">{done ? `${Math.round(stageMs.get(st.key)!)} ms` : "—"}</span>
            </div>
          );
        })}
      </section>

      <main className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
        <section ref={stageRef} className="subpixel-grid relative flex min-h-[340px] min-w-0 flex-1 flex-col items-center justify-center overflow-hidden pl-7 pt-6" aria-label="Optimiser stage">
          <div aria-hidden className="pointer-events-none absolute inset-0 z-10 select-none">
            <div className="font-mono-tab absolute left-0 top-0 flex h-6 w-7 items-center justify-center border-b border-r border-ink/15 bg-canvas/90 text-[8.5px] text-ink-2">px</div>
            <div className="absolute left-7 right-0 top-0 h-6 overflow-hidden border-b border-ink/15 bg-canvas/85" data-testid="ruler-top">
              {crop && ticks(bw, sc, ox - 28, box.w - 28).map((t) => <span key={t.v} className="font-mono-tab absolute top-0 h-full border-l border-ink/25 pl-[3px] pt-0.5 text-[8.5px] text-ink-2" style={{ left: t.pos }}>{t.v + crop.bbox.x0}</span>)}
            </div>
            <div className="absolute bottom-0 left-0 top-6 w-7 overflow-hidden border-r border-ink/15 bg-canvas/85">
              {crop && ticks(bh, sc, oy - 24, box.h - 24).map((t) => <span key={t.v} className="font-mono-tab absolute left-0 w-full border-t border-ink/25 pl-0.5 pt-px text-[8.5px] text-ink-2" style={{ top: t.pos }}>{t.v + crop.bbox.y0}</span>)}
            </div>
          </div>
          <svg aria-hidden className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.06]" viewBox="0 0 800 500" preserveAspectRatio="xMidYMid slice">
            <circle cx="400" cy="250" r="190" fill="none" stroke="currentColor" strokeWidth="1" />
            <line x1="400" y1="0" x2="400" y2="500" stroke="currentColor" strokeDasharray="3 5" />
            <line x1="0" y1="250" x2="800" y2="250" stroke="currentColor" strokeDasharray="3 5" />
          </svg>

          {crop && (
            <div className="relative z-10" style={{ width: px, height: py }} data-testid="specimen">
              <div aria-hidden className="pointer-events-none absolute -inset-x-6 -inset-y-5 rounded-[8px] border border-ink/12 bg-white/95 shadow-[0_18px_48px_rgba(17,19,23,0.06)]" />
              <div aria-hidden className="pointer-events-none absolute -inset-x-5 -inset-y-4 bg-cobalt/[0.02]">
                {["left-0 top-0 border-l-[1.5px] border-t-[1.5px]", "right-0 top-0 border-r-[1.5px] border-t-[1.5px]", "bottom-0 left-0 border-b-[1.5px] border-l-[1.5px]", "bottom-0 right-0 border-b-[1.5px] border-r-[1.5px]"].map((c) => <span key={c} className={`absolute h-3.5 w-3.5 border-cobalt/75 ${c}`} />)}
                <span className="font-mono-tab absolute -top-7 left-0 rounded-[3px] border border-cobalt/25 bg-white px-1.5 py-0.5 text-[9.5px] tracking-[0.06em] text-cobalt" data-testid="region-tag">REGION {String(lineNo).padStart(2, "0")} / {bw}×{bh} px</span>
              </div>
              <div className="absolute inset-0" role="img" aria-label="The line being fitted, from your screenshot" style={{ backgroundImage: `url(${crop.url})`, backgroundRepeat: "no-repeat", backgroundSize: `${crop.imgW * sc}px ${crop.imgH * sc}px`, backgroundPosition: `${-crop.bbox.x0 * sc}px ${-crop.bbox.y0 * sc}px`, imageRendering: sc >= 2.5 ? "pixelated" : "auto" }} />
              {running && <div aria-hidden className="scan-line pointer-events-none absolute -inset-y-5 z-20 w-6" />}
            </div>
          )}

          {running && elapsedS > slowAfterS && (
            <div role="status" data-testid="slow" className="font-mono-tab absolute bottom-5 left-1/2 z-20 flex max-w-[calc(100%-3rem)] -translate-x-1/2 flex-wrap items-center gap-3 rounded-[2px] border border-[#D97706]/40 bg-white/95 px-3 py-1.5 text-[11px] text-[#B45309] shadow-sm">
              <span className="flex items-center gap-1.5"><span aria-hidden className="font-semibold">{"\u00a7"}</span><span>{board.length > 0 ? `Still fitting: ${steps} fit evaluations, ${board.length} fonts ranked…` : "Still screening fonts…"}</span></span>
              {onBackground && (
                <>
                  <span className="hidden h-3 w-px bg-[#D97706]/30 sm:inline-block" />
                  <button type="button" data-testid="run-in-background" onClick={onBackground} className="font-medium text-cobalt underline underline-offset-2 transition-colors hover:text-ink">Run in background →</button>
                </>
              )}
            </div>
          )}

          {(status === "error" || status === "cancelled") && (
            <div role="dialog" aria-modal="true" aria-labelledby="overlayTitle" data-testid="analyse-error" className="absolute inset-0 z-30 flex items-center justify-center bg-canvas/80 p-4 backdrop-blur-sm">
              <div className="relative w-full max-w-sm overflow-hidden rounded-[6px] border border-strong bg-white p-5 shadow-[0_18px_44px_rgba(17,19,23,0.10)]">
                <span aria-hidden className="absolute inset-x-0 top-0 h-[2px] bg-[#D97706]" />
                <h3 id="overlayTitle" className="text-[15px] font-semibold tracking-[-0.015em] text-ink">{status === "cancelled" ? "Analysis cancelled" : "Engine fit interrupted"}</h3>
                <p className="mt-1.5 text-[13px] leading-[1.5] text-ink-2">{status === "cancelled" ? "You cancelled this analysis. You can retry with the same lines." : (error?.message ?? "The engine hit an error.")}</p>
                {error?.errorId && status === "error" && (
                  <div className="font-mono-tab mt-3.5 flex items-center justify-between rounded-[4px] border border-hairline bg-panel px-3 py-2 text-[11.5px] text-ink-2">
                    <span>Error ID <strong className="font-medium text-ink">{error.errorId}</strong></span>
                    <button type="button" className="font-sans text-[11.5px] font-medium text-cobalt hover:underline" onClick={() => { void navigator.clipboard?.writeText(error.errorId!); toast("Copied"); }}>Copy ID</button>
                  </div>
                )}
                <div className="mt-5 flex items-center justify-end gap-2">
                  {onBack && <button type="button" onClick={onBack} className="rounded-[4px] border border-strong bg-white px-3 py-1.5 text-[12px] font-medium text-ink-2 transition-colors hover:border-ink hover:text-ink">Back to regions</button>}
                  <button type="button" onClick={onRetry} className="rounded-[4px] border border-ink bg-ink px-3.5 py-1.5 text-[12px] font-semibold text-white transition-colors hover:bg-[#262C36]">Retry fit</button>
                </div>
              </div>
            </div>
          )}
        </section>

        <aside aria-label="Leaderboard" className="flex max-h-[42vh] w-full shrink-0 flex-col border-t border-hairline bg-white lg:max-h-none lg:w-[360px] lg:border-l lg:border-t-0">
          <div className="shrink-0 border-b border-hairline px-4 pb-3 pt-3.5">
            <div className="font-mono-tab flex items-center justify-between text-[10px] uppercase tracking-[0.08em] text-ink-3">
              <span>SOLVER LEADERBOARD</span>
              <span data-testid="steps">ITER <strong className="font-semibold text-ink">{steps}</strong></span>
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <h1 className="text-[18px] font-semibold tracking-[-0.025em] text-ink">Ranking <em className="font-editorial text-[1.18em] font-normal italic">candidates</em></h1>
              <span className="font-mono-tab text-[11px] text-ink-2">err <strong className="font-semibold text-[#FF6B00]">{board[0] ? board[0][1].toFixed(3) : "—"}</strong></span>
            </div>
          </div>
          <div className="font-mono-tab flex shrink-0 items-center justify-between border-b border-hairline bg-panel px-4 py-1.5 text-[9.5px] uppercase tracking-[0.08em] text-ink-3"><span>Rank / Typeface</span><span>Residual ↓</span></div>
          {board.length === 0 ? (
            <p className="px-4 py-3 text-[13px] text-ink-3">Waiting for the first fit.</p>
          ) : (
            <ul className="flex-1 divide-y divide-hairline overflow-y-auto" data-testid="leaderboard">
              {board.map(([id, d], i) => (
                <li key={id} className={`relative px-4 py-3 transition-colors duration-150 ${i === 0 ? "bg-cobalt/[0.03]" : "bg-white"}`}>
                  {i === 0 && <span aria-hidden className="absolute inset-y-0 left-0 w-[2px] bg-cobalt" />}
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="font-mono-tab flex h-4 min-w-[20px] shrink-0 items-center justify-center rounded-[2px] border border-hairline bg-white px-1 text-[9.5px] font-semibold text-ink-2">{String(i + 1).padStart(2, "0")}</span>
                      <span className={`truncate text-[13px] ${i === 0 ? "font-semibold text-ink" : "text-ink-2"}`}>{id.replace(/\.(ttf|otf)$/i, "").replace(/\[.*\]/, "")}</span>
                    </div>
                    <span className="font-mono-tab text-[12px] text-ink">{d.toFixed(3)}</span>
                  </div>
                  <span className="mt-1.5 block h-[3px] bg-subtle"><span className={`block h-full ${i === 0 ? "bg-cobalt" : "bg-strong"}`} style={{ width: `${Math.max(8, 100 - (d / max) * 90)}%` }} /></span>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </main>
    </div>
  );
}

/** Elapsed seconds since ``start`` (ms epoch), ticking while ``running``. */
export function useElapsed(start: number | null, running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(() => setNow(Date.now()), 200);
    return () => window.clearInterval(t);
  }, [running]);
  return start ? Math.max(0, (now - start) / 1000) : 0;
}
