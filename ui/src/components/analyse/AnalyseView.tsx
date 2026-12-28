import { useEffect, useMemo, useState } from "react";
import type { TraceEvent } from "../../api/types";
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
}

/** Analysis progress, driven entirely by the SSE trace: stage timings and per-font best D. */
export function AnalyseView({ events, status, regions, elapsedS, slowAfterS = 8, error, onCancel, onRetry, onBack, onBackground }: Props) {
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

  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="analyse" data-status={status}>
      <WorkspaceHeader stamp="ANALYSIS / PLATE 03" back={onBack ? { to: "/regions", label: "\u2190 Lines" } : undefined} />
      <main className="mx-auto grid w-full max-w-[980px] flex-1 grid-cols-1 gap-8 overflow-y-auto p-8 md:grid-cols-2">
        <section aria-label="Stages">
          <h1 className="mb-1 text-[22px] font-semibold tracking-[-0.03em] text-ink">
            {status === "done" ? "Analysis complete" : status === "error" ? "Analysis failed" : status === "cancelled" ? "Analysis cancelled" : "Analysing"}
          </h1>
          <p className="mb-4 font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">
            Line {Math.min(regionsDone + 1, regions)} of {regions} · {elapsedS.toFixed(1)} s
          </p>
          <ol className="divide-y divide-subtle border-y border-hairline" data-testid="stages">
            {STAGES.map((s, i) => {
              const done = stageMs.has(s.key);
              const active = status === "running" && s.key === current;
              return (
                <li key={s.key} data-stage={s.key} data-state={done ? "done" : active ? "active" : "todo"} className="flex items-center gap-3 py-2 text-[13px]">
                  <span className="font-mono-tab w-5 text-[10px] text-ink-3">{String(i + 1).padStart(2, "0")}</span>
                  <span className={done ? "text-ink" : active ? "font-semibold text-ink" : "text-ink-3"}>{s.label}</span>
                  <span className="font-mono-tab ml-auto text-[11px] text-ink-3">{done ? `${Math.round(stageMs.get(s.key)!)} ms` : active ? "…" : ""}</span>
                </li>
              );
            })}
          </ol>
          {status === "running" && elapsedS > slowAfterS && (
            <div role="status" data-testid="slow" className="font-mono-tab mt-3 flex flex-wrap items-center gap-3 rounded-[2px] border border-[#D97706]/45 bg-white/95 px-3.5 py-2 text-[11px] text-[#B45309] shadow-sm">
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
            <div role="alert" className="mt-3 border-y border-hairline py-2.5 text-[13px]" data-testid="analyse-error">
              <p className="text-ink">{status === "cancelled" ? "You cancelled this analysis." : (error?.message ?? "The engine hit an error.")}</p>
              {error?.errorId && <p className="font-mono-tab mt-1 text-[11px] text-ink-3">Error ID {error.errorId}</p>}
              <button type="button" onClick={onRetry} className="mt-2 text-[12.5px] font-medium text-cobalt hover:text-ink">Try again</button>
            </div>
          )}
          {status === "running" && onCancel && <button type="button" onClick={onCancel} className="mt-4 text-[12.5px] font-medium text-ink-2 hover:text-ink">Cancel</button>}
        </section>
        <section aria-label="Leaderboard">
          <h2 className="font-mono-tab mb-2 text-[10px] uppercase tracking-[0.08em] text-ink-3">Closest so far (residual D)</h2>
          {board.length === 0 ? (
            <p className="text-[13px] text-ink-3">Waiting for the first fit.</p>
          ) : (
            <ul className="space-y-1.5" data-testid="leaderboard">
              {board.map(([id, d], i) => (
                <li key={id} className="grid grid-cols-[1.5rem_1fr_3.5rem] items-center gap-2 text-[12.5px]">
                  <span className="font-mono-tab text-[10px] text-ink-3">{String(i + 1).padStart(2, "0")}</span>
                  <span className="truncate">
                    <span className="text-ink">{id.replace(/\.(ttf|otf)$/i, "").replace(/\[.*\]/, "")}</span>
                    <span className="mt-0.5 block h-[3px] bg-subtle"><span className="block h-full bg-cobalt" style={{ width: `${Math.max(4, 100 - (d / max) * 90)}%` }} /></span>
                  </span>
                  <span className="font-mono-tab text-right text-[11.5px] text-ink">{d.toFixed(3)}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="font-mono-tab mt-4 text-[10.5px] uppercase tracking-[0.08em] text-ink-3" data-testid="steps">{steps} fit evaluations</p>
        </section>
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
