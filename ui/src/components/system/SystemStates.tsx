import { useState, type ReactNode } from "react";
import { api, ApiError } from "../../api/client";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

/** Where `typetrace serve` listens by default (and where the dev proxy points). */
export const ENGINE_HOST = "127.0.0.1:8765";

const Rulers = () => (
  <div aria-hidden className="pointer-events-none absolute inset-0 z-10 select-none">
    <div className="font-mono-tab absolute left-0 top-0 flex h-6 w-7 items-center justify-center border-b border-r border-ink/15 bg-canvas/90 text-[8.5px] text-ink-2">px</div>
    <div className="absolute left-7 right-0 top-0 h-6 overflow-hidden border-b border-ink/15 bg-canvas/85">
      {Array.from({ length: 17 }, (_, i) => <span key={i} className="font-mono-tab absolute top-0.5 text-[8.5px] text-ink-2" style={{ left: i * 100 + 4 }}>{i * 100}</span>)}
    </div>
    <div className="absolute bottom-0 left-0 top-6 w-7 overflow-hidden border-r border-ink/15 bg-canvas/85">
      {Array.from({ length: 11 }, (_, i) => <span key={i} className="font-mono-tab absolute left-0.5 text-[8.5px] text-ink-2" style={{ top: i * 100 + 3 }}>{i * 100}</span>)}
    </div>
  </div>
);

const Crop = ({ o = "-2.5", n = "w-3 h-3", c = "border-ink/35 border-[1.5px]" }: { o?: string; n?: string; c?: string }) => (
  <>
    {(["top-left", "top-right", "bottom-left", "bottom-right"] as const).map((k) => {
      const [v, h] = k.split("-") as ["top" | "bottom", "left" | "right"];
      return <span key={k} aria-hidden className={`pointer-events-none absolute ${n} ${c} ${v === "top" ? "border-b-0" : "border-t-0"} ${h === "left" ? "border-r-0" : "border-l-0"}`} style={{ [v]: `${Number(o) * 4}px`, [h]: `${Number(o) * 4}px` }} />;
    })}
  </>
);

/** The workspace bar above a system state, as in the design (the state stands in for the page body). */
export function SystemFrame({ stamp, children }: { stamp: string; children: ReactNode }) {
  return <div className="flex h-screen min-h-0 flex-col"><WorkspaceHeader stamp={stamp} />{children}</div>;
}

/** G 01: engine offline. The endpoint is the real default host; "Refresh" re-checks `GET /v1/health` and reports what happened. */
export function EngineOffline() {
  const toast = useToast();
  const [last, setLast] = useState("connection refused");
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    setBusy(true);
    try {
      const h = await api.health();
      setLast(`ok · v${h.version}`);
      window.location.reload();
    } catch {
      setLast("connection refused");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section role="alert" data-testid="engine-offline" className="subpixel-grid relative flex h-full min-h-0 w-full flex-1 items-center justify-center overflow-hidden p-6 pl-12 pt-12">
      <Rulers />
      <div className="relative z-20 w-full max-w-[520px] border border-strong bg-white p-7 shadow-[0_18px_48px_rgba(17,19,23,0.06)] sm:p-8">
        <Crop />
        <div className="font-mono-tab flex items-center justify-between text-[10px] uppercase tracking-[0.08em] text-ink-3">
          <span>API UNREACHABLE</span>
          <span data-testid="offline-endpoint">{ENGINE_HOST}</span>
        </div>
        <h1 className="mt-2.5 text-[24px] font-semibold leading-[1.15] tracking-[-0.025em] text-ink">
          <span className="font-mono-tab mr-1.5 text-[#6B7280]" aria-hidden>×</span>TypeTrace engine isn’t <em className="font-editorial text-[1.18em] font-normal italic">running.</em>
        </h1>
        <p className="mt-2 text-[13.5px] leading-[1.5] text-ink-2">Start it with the command below and refresh this page.</p>
        <div className="mt-5 flex items-center justify-between gap-3 border-y border-hairline py-3">
          <code className="font-mono-tab select-text text-[13px] text-ink"><span className="mr-2 text-ink-3">$</span>typetrace serve</code>
          <button type="button" className="font-mono-tab text-[11.5px] font-medium text-cobalt transition-colors hover:text-ink" onClick={() => { void navigator.clipboard?.writeText("typetrace serve"); toast("Copied"); }}>Copy</button>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <span className="font-mono-tab text-[11px] text-ink-3" data-testid="offline-last">Last check: {last}</span>
          <button type="button" disabled={busy} onClick={() => void refresh()} className="pill-glossy rounded-full px-4 py-1.5 text-[12.5px] font-semibold">Refresh</button>
        </div>
      </div>
    </section>
  );
}

/** G 02: request failed. Endpoint, status and error id come from the failed response. */
export function ErrorDialog({ error, onRetry, onClose }: { error: ApiError | Error; onRetry?: () => void; onClose?: () => void }) {
  const toast = useToast();
  const api_ = error instanceof ApiError ? error : null;
  const id = api_?.errorId ?? null;
  const where = api_?.endpoint ? `${api_.endpoint.toUpperCase().replace("/V1", "/V1")} · ${api_.status}` : api_ ? String(api_.status) : null;
  return (
    <div className="subpixel-grid fixed inset-x-0 bottom-0 top-12 z-50 flex items-center justify-center bg-white/60 p-6 backdrop-blur-[1px]" data-testid="error-dialog">
      <div role="dialog" aria-modal="true" aria-labelledby="reqFailTitle" className="relative z-20 w-full max-w-[420px] overflow-hidden rounded-[6px] border border-strong bg-white p-6 shadow-[0_18px_48px_rgba(17,19,23,0.10)]">
        <span aria-hidden className="absolute inset-x-0 top-0 h-[2px] bg-[#D97706]" />
        <div className="font-mono-tab flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-[10px] uppercase tracking-[0.08em] text-[#B45309]">
          <span>§ REQUEST FAILED</span>
          {where && <span className="text-ink-3" data-testid="error-endpoint">{where}</span>}
        </div>
        <h2 id="reqFailTitle" className="mt-2 text-[17px] font-semibold tracking-[-0.02em] text-ink">Could not complete the request</h2>
        <p className="mt-1.5 text-[13px] leading-[1.5] text-ink-2">{error.message}</p>
        {id && (
          <div className="font-mono-tab mt-4 flex items-center justify-between gap-3 border-y border-hairline py-2.5 text-[11.5px]">
            <span className="text-ink-2">Error ID <strong className="ml-1.5 select-text font-semibold text-ink">{id}</strong></span>
            <button type="button" className="font-medium text-cobalt transition-colors hover:text-ink" onClick={() => { void navigator.clipboard?.writeText(id); toast("Copied"); }}>Copy ID</button>
          </div>
        )}
        <div className="mt-5 flex items-center justify-end gap-2.5">
          {onClose && <button type="button" onClick={onClose} className="rounded-[4px] border border-strong bg-white px-3.5 py-1.5 text-[12.5px] font-medium text-ink-2 transition-colors hover:border-ink hover:text-ink">Close</button>}
          {onRetry && <button type="button" onClick={onRetry} className="pill-glossy rounded-full px-4 py-1.5 text-[12.5px] font-semibold">Retry</button>}
        </div>
      </div>
    </div>
  );
}

const Dash = ({ c = "" }: { c?: string }) => <span className={`font-mono-tab text-ink-3 ${c}`}>—</span>;

/** G 03: loading skeleton for Result: hairlines, drafting grid and "—", no shimmer. */
export function ResultSkeleton(): ReactNode {
  const lab = "font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3";
  return (
    <main className="flex h-full min-h-0 flex-1 flex-col overflow-hidden lg:flex-row" data-testid="result-skeleton" aria-busy="true" aria-label="Loading result">
      <section className="relative flex min-h-[340px] min-w-0 flex-1 flex-col">
        <div className="subpixel-grid relative flex flex-1 items-center justify-center overflow-hidden pl-7 pt-6">
          <Rulers />
          <div className="relative border border-dashed border-ink/20 bg-white/55 px-12 py-7">
            <Crop o="-2" c="border-ink/30 border-[1.5px]" />
            <div className="font-mono-tab text-center text-[12px] uppercase tracking-[0.06em] text-ink-3">LOADING SPECIMEN / —</div>
          </div>
          <span className="font-mono-tab pointer-events-none absolute bottom-3 left-10 text-[10.5px] uppercase tracking-[0.06em] text-ink-3">ORIGINAL / —</span>
          <span className="font-mono-tab pointer-events-none absolute bottom-3 right-4 text-[10.5px] uppercase tracking-[0.06em] text-ink-3">RECONSTRUCTION / —</span>
        </div>
        <div className="shrink-0 border-t border-hairline bg-white px-4 py-2.5">
          <div className="font-mono-tab mb-2 flex items-center justify-between text-[10.5px] text-ink-3"><span className="uppercase tracking-[0.08em]">PER-GLYPH ERROR</span><span>—</span></div>
          <div className="flex items-center gap-1.5 overflow-hidden py-1">
            {Array.from({ length: 16 }, (_, i) => (
              <div key={i} className="flex h-[42px] w-[34px] shrink-0 flex-col items-center justify-between rounded-[5px] border border-hairline bg-white px-1 py-1.5"><span className="font-mono-tab text-[12px] text-strong">—</span><span className="h-[2.5px] w-full bg-subtle" /></div>
            ))}
          </div>
        </div>
      </section>
      <aside className="w-full shrink-0 space-y-4 overflow-y-auto border-t border-hairline bg-white p-4 lg:w-[380px] lg:border-l lg:border-t-0">
        <div>
          <div className={`${lab} flex items-center justify-between`}><span>SPECIMEN MATCH</span><span>—</span></div>
          <div className="mt-2 flex items-baseline justify-between"><Dash c="text-[24px] leading-none text-strong" /><Dash c="text-[12px]" /></div>
          <div className="mt-3 grid grid-cols-3 divide-x divide-hairline border-y border-hairline">
            {["Verdict", "Residual", "Margin"].map((l, i) => (
              <div key={l} className={`py-2 ${i === 0 ? "pr-2" : i === 1 ? "px-2.5" : "pl-2.5"}`}><div className="font-mono-tab text-[9.5px] uppercase tracking-[0.06em] text-ink-3">{l}</div><Dash c="mt-0.5 block text-[12.5px]" /></div>
            ))}
          </div>
        </div>
        <div className="overflow-hidden rounded-[6px] border border-hairline bg-[#FAFAFA]">
          <div className="font-mono-tab flex items-center justify-between border-b border-hairline bg-white px-3 py-2 text-[11px] text-ink-3"><span>CSS · rem · Tailwind · JSON</span><span>—</span></div>
          <div className="font-mono-tab p-3 text-[12px] leading-[1.65] text-ink-3">{["font-family", "font-weight", "font-size", "letter-spacing"].map((k) => <div key={k}>{k}: —;</div>)}</div>
        </div>
        <div className="border-t border-hairline pt-2">
          <div className={`${lab} mb-1.5`}>Parameters</div>
          <div className="divide-y divide-subtle text-[13px]">{["Weight", "Size", "Letter spacing", "Line height"].map((l) => <div key={l} className="flex items-center justify-between py-2"><span className="text-ink-2">{l}</span><Dash /></div>)}</div>
        </div>
        <div className="border-t border-hairline pt-2">
          <div className={`${lab} mb-1.5`}>Candidates</div>
          <div className="font-mono-tab divide-y divide-subtle text-[12px] text-ink-3">{["01", "02", "03"].map((n) => <div key={n} className="flex h-8 items-center justify-between"><span>{n} / —</span><span>—</span></div>)}</div>
        </div>
      </aside>
    </main>
  );
}

/** G 04: loading skeleton for Compare (design/build plates, summary and the fix table, all "—"). */
export function CompareSkeleton(): ReactNode {
  const lab = "font-mono-tab flex justify-between mb-1.5 text-[10px] uppercase tracking-[0.08em] text-ink-3";
  return (
    <section className="flex h-full min-h-0 flex-1 flex-col overflow-hidden" data-testid="compare-skeleton" aria-busy="true" aria-label="Loading comparison">
      <div className="font-mono-tab flex shrink-0 items-center justify-between border-b border-hairline bg-white px-5 py-2 text-[11px] text-ink-3"><span>SYNC ZOOM / —</span><span>PAIRING REGIONS…</span></div>
      <div className="proof-grid grid h-[45vh] min-h-[260px] shrink-0 grid-cols-1 gap-5 border-b border-hairline p-5 md:grid-cols-2">
        {["PLATE A / REFERENCE", "PLATE B / IMPLEMENTATION"].map((t) => (
          <div key={t} className="flex min-h-0 flex-col">
            <div className={lab}><span>{t}</span><span>—</span></div>
            <div className="relative flex flex-1 items-center justify-center border border-strong bg-white/80"><Crop o="0.6" n="w-3 h-3" c="border-ink/30 border" /><Dash c="text-[12px]" /></div>
          </div>
        ))}
      </div>
      <div className="font-mono-tab flex shrink-0 items-center justify-between border-b border-hairline bg-white px-5 py-3 text-[12px] text-ink-3"><span>— regions checked</span><span>Copy all fixes (—)</span></div>
      <div className="flex-1 overflow-y-auto bg-white">
        <table className="w-full border-collapse text-left">
          <thead className="border-b border-hairline bg-[#FAFAFA]"><tr className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">
            {["Property", "Expected", "Found", "CSS fix", "Action"].map((h, i) => <th key={h} className={`py-2.5 font-medium ${i === 0 ? "px-5" : i === 4 ? "px-5 text-right" : "px-4"}`}>{h}</th>)}
          </tr></thead>
          <tbody className="font-mono-tab divide-y divide-hairline text-[12.5px] text-ink-3">
            {[0, 1, 2].map((r) => <tr key={r}>{[0, 1, 2, 3, 4].map((c) => <td key={c} className={`py-3 ${c === 0 ? "px-5" : c === 4 ? "px-5 text-right" : "px-4"}`}>—</td>)}</tr>)}
          </tbody>
        </table>
      </div>
    </section>
  );
}
