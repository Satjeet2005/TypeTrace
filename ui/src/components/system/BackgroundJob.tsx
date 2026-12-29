import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import { useSession } from "../../state/session";

/**
 * Follows an analysis the user sent to the background. The engine keeps running it (`?wait=false`);
 * this polls `GET /v1/analyze/{id}` (202 while running) and shows the design's top-right job stamp.
 */
export function BackgroundJob() {
  const { session, set } = useSession();
  const nav = useNavigate();
  const here = useLocation().pathname;
  const job = session.background;
  const id = job?.id;
  const running = job?.status === "running";

  useEffect(() => {
    if (!id || !running) return;
    let alive = true;
    const tick = async () => {
      try {
        const r = await api.analysis(id);
        if (alive && "regions" in r) set({ background: { ...session.background!, status: "done" } });
      } catch (e) {
        if (alive) set({ background: { ...session.background!, status: "error", message: (e as Error).message } });
      }
    };
    const t = window.setInterval(() => void tick(), 1500);
    return () => { alive = false; window.clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, running]);

  if (!job || here === "/analyse") return null;
  return (
    <div role="status" data-testid="bg-job" data-status={job.status} className="font-mono-tab fixed right-5 top-16 z-40 flex items-center gap-2 rounded-[2px] border border-white/80 bg-white/95 px-3 py-1.5 text-[11px] text-ink shadow-sm">
      <span aria-hidden className={`text-cobalt ${running ? "tick-pulse" : ""}`}>▪</span>
      <span>{running ? `Fitting ${job.name} in background…` : job.status === "done" ? `${job.name} is ready` : `${job.name} failed: ${job.message ?? "engine error"}`}</span>
      {running && <button type="button" data-testid="bg-back" className="font-medium text-cobalt underline underline-offset-2 hover:text-ink" onClick={() => { set({ body: job.body }); nav("/analyse"); }}>← Back to progress</button>}
      {job.status === "done" && <button type="button" data-testid="bg-open" className="font-medium text-cobalt underline underline-offset-2 hover:text-ink" onClick={() => { set({ background: null }); nav(`/result/${job.id}`); }}>Open result →</button>}
      {!running && <button type="button" aria-label="Dismiss" className="text-ink-3 hover:text-ink" onClick={() => set({ background: null })}>×</button>}
    </div>
  );
}
