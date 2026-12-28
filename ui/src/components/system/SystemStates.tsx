import type { ReactNode } from "react";
import { ApiError } from "../../api/client";
import { useToast } from "../chrome/Toast";

/** MISSING_SCREENS G: engine offline, full-workspace hairline notice. */
export function EngineOffline() {
  const toast = useToast();
  return (
    <div role="alert" data-testid="engine-offline" className="flex h-full w-full items-center justify-center bg-white p-6">
      <div className="w-full max-w-md border-y border-hairline py-5">
        <p className="text-[15px] font-semibold tracking-[-0.02em] text-ink"><span aria-hidden className="mr-1.5 font-mono-tab text-amber">×</span>TypeTrace engine isn't running.</p>
        <p className="mt-1 text-[13px] text-ink-2">Start it with <code className="font-mono-tab text-[12px]">typetrace serve</code> and refresh.</p>
        <div className="mt-3 flex items-center justify-between border border-hairline bg-panel px-3 py-2">
          <code className="font-mono-tab text-[12px] text-ink">typetrace serve</code>
          <button type="button" className="text-[12px] font-medium text-cobalt hover:text-ink" onClick={() => { void navigator.clipboard?.writeText("typetrace serve"); toast("Copied"); }}>Copy</button>
        </div>
      </div>
    </div>
  );
}

/** MISSING_SCREENS G: request failed, 2 px amber top bar, server error id, Retry. */
export function ErrorDialog({ error, onRetry, onClose }: { error: ApiError | Error; onRetry?: () => void; onClose?: () => void }) {
  const id = error instanceof ApiError ? error.errorId : null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/20 p-4" data-testid="error-dialog">
      <div role="dialog" aria-modal="true" aria-label="Request failed" className="w-full max-w-sm overflow-hidden rounded-[6px] border border-hairline bg-white shadow-xl">
        <div className="h-[2px] bg-amber" />
        <div className="p-4">
          <h2 className="text-[15px] font-semibold tracking-[-0.02em]">Request failed</h2>
          <p className="mt-1 text-[13px] text-ink-2">{error.message}</p>
          {id && <p className="font-mono-tab mt-2 text-[11.5px] text-ink-3">Error ID <span className="text-ink">{id}</span></p>}
          <div className="mt-4 flex justify-end gap-2.5">
            {onClose && <button type="button" onClick={onClose} className="rounded-[4px] border border-strong bg-white px-3.5 py-1.5 text-[12.5px] font-medium text-ink-2 hover:text-ink">Close</button>}
            {onRetry && <button type="button" onClick={onRetry} className="pill-glossy rounded-full px-4 py-1.5 text-[12.5px] font-semibold">Retry</button>}
          </div>
        </div>
      </div>
    </div>
  );
}

/** MISSING_SCREENS G: loading skeleton: the layout's hairlines with the drafting grid and "—" values. */
export function ResultSkeleton(): ReactNode {
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col lg:flex-row" data-testid="result-skeleton" aria-busy="true">
      <div className="subpixel-grid relative min-h-[380px] flex-1" />
      <aside className="w-full shrink-0 space-y-3.5 border-t border-hairline bg-white p-4 lg:w-[380px] lg:border-l lg:border-t-0">
        <div className="border-b border-hairline pb-3"><div className="font-mono-tab text-[10px] text-ink-3">—</div><div className="mt-1 text-[28px] leading-none text-ink-3">—</div></div>
        <div className="grid grid-cols-3 divide-x divide-hairline border-y border-hairline py-2 font-mono-tab text-[12.5px] text-ink-3"><span>—</span><span className="pl-2.5">—</span><span className="pl-2.5">—</span></div>
        {["Weight", "Size", "Letter spacing", "Line height"].map((l) => (
          <div key={l} className="flex h-7 items-center justify-between border-b border-subtle text-[13px]"><span className="text-ink-2">{l}</span><span className="font-mono-tab text-[12px] text-ink-3">—</span></div>
        ))}
      </aside>
    </div>
  );
}
