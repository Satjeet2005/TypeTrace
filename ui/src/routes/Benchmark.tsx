import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { WorkspaceHeader } from "../components/chrome/WorkspaceHeader";

/**
 * Benchmark (docs/ui/benchmark.html). It renders only from the JSON written by `typetrace bench report`
 * (served at /benchmark/report.json). M5's frozen run does not exist yet, so there is no such file and
 * this is the "not run yet" state; the page is not linked from the navigation until the report exists.
 */
type State = "loading" | "missing" | "found";

export function Benchmark() {
  const [state, setState] = useState<State>("loading");
  useEffect(() => {
    fetch("/benchmark/report.json", { headers: { accept: "application/json" } })
      .then((r) => setState(r.ok && (r.headers.get("content-type") ?? "").includes("json") ? "found" : "missing"))
      .catch(() => setState("missing"));
  }, []);
  return (
    <div className="flex min-h-screen w-full flex-col bg-white text-ink" data-testid="benchmark" data-state={state}>
      <WorkspaceHeader stamp="BENCHMARK / NOT RUN" />
      <main className="subpixel-grid flex flex-1 items-center justify-center p-6">
        <div className="relative w-full max-w-[520px] border border-strong bg-white p-7 shadow-[0_18px_48px_rgba(17,19,23,0.06)] sm:p-8">
          {["-left-2.5 -top-2.5 border-l-[1.5px] border-t-[1.5px]", "-right-2.5 -top-2.5 border-r-[1.5px] border-t-[1.5px]", "-bottom-2.5 -left-2.5 border-b-[1.5px] border-l-[1.5px]", "-bottom-2.5 -right-2.5 border-b-[1.5px] border-r-[1.5px]"].map((c) => <span key={c} aria-hidden className={`pointer-events-none absolute h-3 w-3 border-ink/35 ${c}`} />)}
          <div className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">BENCH REPORT / FROZEN EVALUATION</div>
          {state === "found" ? (
            <>
              <h1 className="mt-2.5 text-[24px] font-semibold leading-[1.15] tracking-[-0.025em]">A benchmark report was found.</h1>
              <p className="mt-2 text-[13.5px] leading-[1.5] text-ink-2">The renderer for the report is wired to the schema of `typetrace bench report`, which ships with M5.</p>
            </>
          ) : (
            <>
              <h1 className="mt-2.5 text-[24px] font-semibold leading-[1.15] tracking-[-0.025em]">Benchmark <em className="font-editorial text-[1.18em] font-normal italic">not run yet.</em></h1>
              <p className="mt-2 text-[13.5px] leading-[1.5] text-ink-2" data-testid="benchmark-empty">No frozen evaluation has been written. This page shows only numbers from <code className="font-mono-tab text-[12px]">typetrace bench report</code>; it never shows placeholder results.</p>
              <div className="mt-5 flex items-center justify-between gap-3 border-y border-hairline py-3">
                <code className="font-mono-tab select-text text-[13px] text-ink"><span className="mr-2 text-ink-3">$</span>typetrace bench report</code>
              </div>
            </>
          )}
          <div className="mt-5 flex items-center justify-between">
            <Link to="/upload" className="font-mono-tab text-[12px] font-medium text-cobalt hover:text-ink">← Back to Analyse</Link>
          </div>
        </div>
      </main>
    </div>
  );
}
