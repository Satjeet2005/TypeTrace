import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { CompareResponse, RegionResult } from "../api/types";
import { CompareView } from "../components/compare/CompareView";
import { ResultView } from "../components/result/ResultView";
import { WorkspaceHeader } from "../components/chrome/WorkspaceHeader";
import { CompareSkeleton, EngineOffline, ErrorDialog, SystemFrame } from "../components/system/SystemStates";
import { useNavigate } from "react-router-dom";
import { useToast } from "../components/chrome/Toast";
import { useIsMobile } from "../lib/useIsMobile";
import { useSession } from "../state/session";
import { FontUrlContext } from "../lib/useFontFace";

const TYPES = ["image/png", "image/jpeg", "image/webp"];
interface Pick { file: File; url: string; w: number; h: number }

function load(file: File): Promise<Pick> {
  return new Promise((res, rej) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => res({ file, url, w: img.naturalWidth, h: img.naturalHeight });
    img.onerror = () => rej(new Error("That file is not a readable image."));
    img.src = url;
  });
}

function Drop({ label, pick, onPick, id }: { label: string; pick: Pick | null; onPick: (f: File) => void; id: string }) {
  return (
    <label className="optical-plate flex min-h-[200px] flex-1 cursor-pointer flex-col items-center justify-center gap-2 rounded-[8px] p-4 text-center" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) onPick(f); }}>
      <span className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">{label}</span>
      {pick ? <img src={pick.url} alt={label} className="max-h-[150px] max-w-full border border-hairline" /> : <span className="text-[13px] text-ink-2">Drop or choose a screenshot</span>}
      <input data-testid={id} type="file" accept={TYPES.join(",")} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onPick(f); }} />
    </label>
  );
}

export function Compare() {
  const nav = useNavigate();
  const toast = useToast();
  const mobile = useIsMobile();
  const { session } = useSession();
  const [design, setDesign] = useState<Pick | null>(null);
  const [build, setBuild] = useState<Pick | null>(null);
  const [dprD, setDprD] = useState("");
  const [dprB, setDprB] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<Error | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [inspect, setInspect] = useState<RegionResult | null>(null);
  // revoke each object URL only when its own pick is replaced or the page unmounts (a shared effect revoked the first pick when the second arrived)
  useEffect(() => () => { if (design) URL.revokeObjectURL(design.url); }, [design]);
  useEffect(() => () => { if (build) URL.revokeObjectURL(build.url); }, [build]);

  const pick = (set: (p: Pick) => void) => async (f: File) => {
    if (!TYPES.includes(f.type)) return setErr(new Error("Use a PNG, JPEG or WebP screenshot."));
    try { set(await load(f)); } catch (e) { setErr(e as Error); }
  };
  const run = async () => {
    if (!design || !build) return;
    setBusy(true); setErr(null);
    try { setResult(await api.compare(design.file, build.file, dprD ? Number(dprD) : undefined, dprB ? Number(dprB) : undefined)); }
    catch (e) { setErr(e as Error); }
    finally { setBusy(false); }
  };

  if (err instanceof ApiError && err.offline) return <SystemFrame stamp="× ENGINE OFFLINE"><EngineOffline /></SystemFrame>;
  if (mobile) {
    return (
      <div className="flex h-full min-h-0 flex-col" data-testid="compare-gate">
        <WorkspaceHeader stamp="COMPARE" readOnly resultTo={session.imageUrl ? "/regions" : "/upload"} />
        <main className="subpixel-grid flex flex-1 items-center justify-center p-5">
          <div className="relative w-full border border-strong bg-white p-6 shadow-[0_14px_36px_rgba(17,19,23,0.06)]">
            {["-left-2 -top-2 border-l-[1.5px] border-t-[1.5px]", "-right-2 -top-2 border-r-[1.5px] border-t-[1.5px]", "-bottom-2 -left-2 border-b-[1.5px] border-l-[1.5px]", "-bottom-2 -right-2 border-b-[1.5px] border-r-[1.5px]"].map((c) => <span key={c} aria-hidden className={`pointer-events-none absolute h-3 w-3 border-ink/35 ${c}`} />)}
            <div className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">COMPARE MODE / DESKTOP ONLY</div>
            <h1 className="mt-2 text-[22px] font-semibold leading-[1.15] tracking-[-0.025em] text-ink">Open on a <em className="font-editorial text-[1.16em] font-normal italic">larger</em> screen to compare screenshots.</h1>
            <p className="mt-2 text-[13px] leading-[1.5] text-ink-2">Synchronized side-by-side plates, region pairing, and ranked diff tables require a tablet or desktop viewport (≥ 768 px).</p>
            <div className="mt-5 flex items-center justify-between border-t border-hairline pt-4">
              <button type="button" onClick={() => nav(-1)} className="font-mono-tab text-[12px] font-medium text-cobalt hover:text-ink">← Back to Result</button>
              <button type="button" onClick={() => { void navigator.clipboard?.writeText(window.location.href); toast("Link copied"); }} className="font-mono-tab text-[11.5px] text-ink-2 hover:text-ink">Copy link</button>
            </div>
          </div>
        </main>
      </div>
    );
  }
  if (busy) return <div className="flex h-full min-h-0 flex-col"><WorkspaceHeader stamp="COMPARE / PLATE 04" /><CompareSkeleton /></div>;
  if (result && design && build) {
    return (
      <FontUrlContext.Provider value={api.fontUrl}>
        <CompareView result={result} designUrl={design.url} buildUrl={build.url} designName={design.file.name} buildName={build.file.name} designSize={{ w: design.w, h: design.h }} buildSize={{ w: build.w, h: build.h }} onInspect={(r) => setInspect(r)} onBack={() => setResult(null)} />
        {inspect && (
          <div className="fixed inset-0 z-40 bg-white" role="dialog" aria-modal="true" aria-label="Inspect line">
            <ResultView response={{ id: result.id, upload_id: "", regions: [inspect] }} backTo={undefined} />
            <button type="button" onClick={() => setInspect(null)} className="pill-glossy absolute right-5 top-2 z-50 px-3 py-1 text-[12.5px] font-semibold">Close</button>
          </div>
        )}
      </FontUrlContext.Provider>
    );
  }
  return (
    <div className="flex h-full min-h-0 flex-col bg-sky" data-testid="compare-upload">
      <WorkspaceHeader stamp="COMPARE / PLATE 04" />
      <main className="flex flex-1 items-center justify-center overflow-y-auto p-6">
        <div className="w-full max-w-[760px]">
          <h1 className="mb-1 text-[28px] font-semibold tracking-[-0.04em] text-ink">Does the build match the design?</h1>
          <p className="mb-5 text-[14px] text-ink-2">Drop the design and the built page. TypeTrace pairs the text lines, fits both sides and lists the CSS to change.</p>
          <div className="flex flex-col gap-4 sm:flex-row">
            <Drop id="design-input" label="Design" pick={design} onPick={pick(setDesign)} />
            <Drop id="build-input" label="Build" pick={build} onPick={pick(setBuild)} />
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 border-y border-hairline py-3">
            {([["Design DPR", dprD, setDprD], ["Build DPR", dprB, setDprB]] as const).map(([l, v, set]) => (
              <label key={l} className="text-[11px] uppercase tracking-[0.08em] text-ink-3">{l}
                <select value={v} onChange={(e) => set(e.target.value)} className="mt-1 block w-full border border-hairline bg-white px-2 py-1 text-[13px] normal-case tracking-normal text-ink"><option value="">Unknown</option><option value="1">1×</option><option value="2">2×</option><option value="3">3×</option></select>
              </label>
            ))}
          </div>
          {err && <p role="alert" className="mt-2 text-[12.5px] text-amber">§ {err.message}</p>}
          <button type="button" data-testid="run-compare" disabled={!design || !build || busy} onClick={() => void run()} className="pill-glossy mt-4 px-5 py-2 text-[13.5px] font-semibold disabled:opacity-40">{busy ? "Comparing…" : "Compare"}</button>
        </div>
      </main>
      {err && !(err instanceof ApiError && err.offline) && err instanceof ApiError && <ErrorDialog error={err} onRetry={() => void run()} onClose={() => setErr(null)} />}
    </div>
  );
}
