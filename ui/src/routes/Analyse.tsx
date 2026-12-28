import { useEffect, useRef, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { TraceEvent } from "../api/types";
import { AnalyseView, useElapsed, type RunStatus } from "../components/analyse/AnalyseView";
import { EngineOffline, SystemFrame } from "../components/system/SystemStates";
import { recordLatency } from "../lib/latency";
import { useSession } from "../state/session";

export function Analyse() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { session, set } = useSession();
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [status, setStatus] = useState<RunStatus>("running");
  const [error, setError] = useState<{ message: string; errorId: string | null } | null>(null);
  const [offline, setOffline] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const started = useRef<number | null>(null);
  const source = useRef<EventSource | null>(null);
  const runId = useRef<string | null>(null);
  /** One start per attempt: React StrictMode runs effects twice in dev, and a duplicate POST would replace the running job. */
  const starts = useRef(new Map<number, Promise<{ id: string }>>());
  const elapsed = useElapsed(started.current, status === "running");
  const body = session.body;

  useEffect(() => {
    if (!body) return;
    let alive = true;
    started.current = Date.now();
    setEvents([]); setStatus("running"); setError(null);
    (async () => {
      try {
        // coming back from "Run in background": attach to the run the engine is still working on
        const resume = session.background?.id;
        if (!resume && !starts.current.has(attempt)) starts.current.set(attempt, api.analyzeStart(body));
        const { id } = resume ? { id: resume } : await starts.current.get(attempt)!;
        if (resume) set({ background: null });
        runId.current = id;
        if (!alive) return;
        const es = new EventSource(api.traceUrl(id));
        source.current = es;
        const push = (m: MessageEvent) => setEvents((e) => [...e, JSON.parse(m.data) as TraceEvent]);
        for (const t of ["stage", "candidate", "region"]) es.addEventListener(t, push as EventListener);
        es.addEventListener("done", () => {
          es.close();
          if (started.current) recordLatency(body.regions.length, Date.now() - started.current);
          void qc.invalidateQueries({ queryKey: ["analysis", id] });
          nav(`/result/${id}`, { replace: true });
        });
        es.addEventListener("cancelled", () => {
          es.close();
          setStatus("cancelled");
        });
        es.addEventListener("error", ((m: MessageEvent) => {
          es.close();
          try {
            const ev = JSON.parse(m.data) as TraceEvent;
            setError({ message: ev.message ?? "The engine hit an error.", errorId: ev.error_id ?? null });
          } catch {
            setError({ message: "Lost the connection to the engine.", errorId: null });
          }
          setStatus("error");
        }) as EventListener);
      } catch (e) {
        if (!alive) return;
        if (e instanceof ApiError && e.offline) setOffline(true);
        else { setError({ message: (e as Error).message, errorId: e instanceof ApiError ? e.errorId : null }); setStatus("error"); }
      }
    })();
    return () => { alive = false; source.current?.close(); };
  }, [body, attempt, nav, qc]);

  const lineIdx = Math.min(events.filter((e) => e.type === "region").length, (body?.regions.length ?? 1) - 1);
  const bb = body?.regions[lineIdx]?.bbox_px;
  const cropFor = bb && session.imageUrl && session.detect ? { url: session.imageUrl, bbox: bb, imgW: session.detect.width_px, imgH: session.detect.height_px } : null;
  if (!body) return <Navigate to="/upload" replace />;
  if (offline) return <SystemFrame stamp="× ENGINE OFFLINE"><EngineOffline /></SystemFrame>;
  return (
    <AnalyseView
      events={events}
      status={status}
      regions={body.regions.length}
      elapsedS={elapsed}
      error={error}
      onCancel={() => {
        // ask the engine to stop (it ends at the next candidate / stage); the SSE "cancelled" event flips the view
        if (runId.current) void api.cancel(runId.current).catch(() => { source.current?.close(); setStatus("cancelled"); });
      }}
      onBackground={() => {
        if (!runId.current) return;
        source.current?.close();
        set({ background: { id: runId.current, name: session.file?.name ?? "screenshot", body, status: "running" } });
        nav("/upload");
      }}
      crop={cropFor}
      onRetry={() => setAttempt((a) => a + 1)}
      onBack={() => nav("/regions")}
    />
  );
}
