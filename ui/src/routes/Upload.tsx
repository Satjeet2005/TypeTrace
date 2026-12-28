import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { DetectResponse } from "../api/types";
import { WorkspaceHeader } from "../components/chrome/WorkspaceHeader";
import { EngineOffline, ErrorDialog } from "../components/system/SystemStates";
import { useSession, type Prior } from "../state/session";

const MAX_MB = 10;
const TYPES = ["image/png", "image/jpeg", "image/webp"];

/** Detection notices (MISSING_SCREENS E): every one is derived from the /v1/detect response. */
function notices(d: DetectResponse): { text: string; fatal: boolean }[] {
  const out: { text: string; fatal: boolean }[] = [];
  const usable = d.lines.filter((l) => !l.too_small && l.script === "latin");
  if (d.lines.length === 0) out.push({ text: "No text found in this image.", fatal: true });
  else if (usable.length === 0 && d.lines.every((l) => l.script !== "latin")) out.push({ text: "Only Latin text is supported.", fatal: true });
  else if (usable.length === 0) out.push({ text: `Text is under ${d.min_text_px} px tall: too small to measure.`, fatal: true });
  else {
    const small = d.lines.filter((l) => l.too_small).length;
    if (small) out.push({ text: `${small} line${small > 1 ? "s" : ""} under ${d.min_text_px} px tall will be skipped.`, fatal: false });
    const non = d.lines.filter((l) => l.script !== "latin").length;
    if (non) out.push({ text: `${non} non-Latin line${non > 1 ? "s" : ""} will be skipped.`, fatal: false });
  }
  return out;
}

export function Upload() {
  const nav = useNavigate();
  const { session, set } = useSession();
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const file = session.file;
  const preview = session.imageUrl;
  const detect: DetectResponse | null = session.detect;
  const [phase, setPhase] = useState<"idle" | "detecting" | "ready">(session.detect ? "ready" : "idle");
  const [err, setErr] = useState<Error | null>(null);
  const [invalid, setInvalid] = useState<string | null>(null);
  const dpr = session.dpr;
  const prior = session.prior;
  const text = session.knownText;
  const setDpr = (v: string) => set({ dpr: v });
  const setPrior = (v: Prior) => set({ prior: v });
  const setText = (v: string) => set({ knownText: v });

  const take = useCallback(async (f: File) => {
    setInvalid(null); setErr(null);
    if (!TYPES.includes(f.type)) return setInvalid("Use a PNG, JPEG or WebP screenshot.");
    if (f.size > MAX_MB * 1024 * 1024) return setInvalid(`That file is over ${MAX_MB} MB.`);
    if (session.imageUrl) URL.revokeObjectURL(session.imageUrl);
    const url = URL.createObjectURL(f);
    set({ file: f, imageUrl: url, detect: null, body: null });
    setPhase("detecting");
    try {
      set({ detect: await api.detect(f, f.name) });
      setPhase("ready");
    } catch (e) {
      setErr(e as Error); setPhase("idle");
    }
  }, [session.imageUrl, set]);

  // A file handed over by the landing page (no preview yet) is detected on arrival.
  const handedOver = useRef(false);
  useEffect(() => {
    if (handedOver.current) return;
    handedOver.current = true;
    if (session.file && !session.imageUrl && !session.detect) void take(session.file);
  }, [session.file, session.imageUrl, session.detect, take]);

  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const f = [...(e.clipboardData?.files ?? [])][0];
      if (f) void take(f);
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [take]);

  const notes = detect ? notices(detect) : [];
  const fatal = notes.some((n) => n.fatal);

  /** Known text goes straight to analysis when there is a single usable line; otherwise pick lines first. */
  const run = () => {
    if (!detect) return;
    const lines = detect.lines.filter((l) => !l.too_small && l.script === "latin");
    const known = text.trim();
    if (known && lines.length === 1) {
      set({ body: { upload_id: detect.upload_id, dpr: dpr ? Number(dpr) : null, hinting_prior: prior, regions: [{ bbox_px: lines[0]!.bbox_px, text: known }] } });
      nav("/analyse");
    } else nav("/regions");
  };

  if (err instanceof ApiError && err.offline) return <EngineOffline />;
  return (
    <div className="flex h-full min-h-0 flex-col bg-sky" data-testid="upload">
      <WorkspaceHeader stamp="UPLOAD / PLATE 00" />
      <main className="flex flex-1 items-center justify-center overflow-y-auto p-6">
        <div className="w-full max-w-[620px]">
          <h1 className="mb-1 text-[28px] font-semibold tracking-[-0.04em] text-ink">Find the type in a screenshot</h1>
          <p className="mb-5 text-[14px] text-ink-2">Drop a PNG, JPEG or WebP. TypeTrace re-renders the text with the real font file and shows the difference.</p>
          <div
            data-testid="dropzone"
            className={`optical-plate flex min-h-[220px] flex-col items-center justify-center gap-2 rounded-[8px] p-5 text-center ${drag ? "is-dragging" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) void take(f); }}
          >
            {preview ? (
              <img src={preview} alt="Uploaded screenshot" className="max-h-[200px] max-w-full border border-hairline" />
            ) : (
              <p className="text-[14px] text-ink-2">Drag a screenshot here, or paste with <kbd className="font-mono-tab">Ctrl V</kbd></p>
            )}
            <button type="button" className="text-[13px] font-medium text-cobalt hover:text-ink" onClick={() => input.current?.click()}>
              {file ? "Choose another" : "Choose a file"}
            </button>
            <input ref={input} data-testid="file-input" type="file" accept={TYPES.join(",")} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void take(f); }} />
          </div>
          {invalid && <p role="alert" className="mt-2 text-[12.5px] text-amber">§ {invalid}</p>}
          {phase === "detecting" && <p className="mt-2 font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3" data-testid="detecting">Detecting text lines…</p>}
          {detect && (
            <div className="mt-3 space-y-1" data-testid="detect-notes">
              <p className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">{detect.lines.length} line{detect.lines.length === 1 ? "" : "s"} detected</p>
              {detect.dpr_guess && <p role="status" className="text-[12.5px] text-ink-2" data-testid="dpr-guess">§ DPR guessed {detect.dpr_guess.dpr}× ({detect.dpr_guess.reason}). Change it below if wrong.</p>}
              {notes.map((n) => <p key={n.text} role="status" className={`text-[12.5px] ${n.fatal ? "text-amber" : "text-ink-2"}`}>§ {n.text}</p>)}
            </div>
          )}
          <div className="mt-4 grid grid-cols-1 gap-3 border-y border-hairline py-3 sm:grid-cols-3">
            <label className="text-[11px] uppercase tracking-[0.08em] text-ink-3">Known text
              <input value={text} onChange={(e) => setText(e.target.value)} placeholder="optional, one line" className="mt-1 block w-full border border-hairline bg-white px-2 py-1 text-[13px] normal-case tracking-normal text-ink" />
            </label>
            <label className="text-[11px] uppercase tracking-[0.08em] text-ink-3">DPR
              <select value={dpr} onChange={(e) => setDpr(e.target.value)} className="mt-1 block w-full border border-hairline bg-white px-2 py-1 text-[13px] normal-case tracking-normal text-ink">
                <option value="">Unknown</option><option value="1">1×</option><option value="2">2×</option><option value="3">3×</option>
              </select>
            </label>
            <label className="text-[11px] uppercase tracking-[0.08em] text-ink-3">Rendered on
              <select value={prior} onChange={(e) => setPrior(e.target.value as Prior)} className="mt-1 block w-full border border-hairline bg-white px-2 py-1 text-[13px] normal-case tracking-normal text-ink">
                <option value="auto">Auto</option><option value="mac_win">macOS / Windows</option><option value="linux">Linux</option>
              </select>
            </label>
          </div>
          <button type="button" data-testid="analyse" disabled={phase !== "ready" || fatal} onClick={run} className="pill-glossy mt-4 px-5 py-2 text-[13.5px] font-semibold disabled:opacity-40">
            Analyse
          </button>
        </div>
      </main>
      {err && !(err instanceof ApiError && err.offline) && <ErrorDialog error={err} onRetry={() => file && void take(file)} onClose={() => setErr(null)} />}
    </div>
  );
}
