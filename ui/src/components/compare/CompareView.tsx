import { useMemo, useState } from "react";
import type { ComparePair, CompareResponse, CompareStatus, RegionResult } from "../../api/types";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

const TONE: Record<CompareStatus, { stroke: string; label: string }> = {
  mismatch: { stroke: "#d97706", label: "Style differs" },
  match: { stroke: "#16a34a", label: "Matches" },
  content_diff: { stroke: "#0062e6", label: "Different text" },
  unpaired: { stroke: "#9aa3b2", label: "No counterpart" },
};
const ORDER: CompareStatus[] = ["mismatch", "match", "content_diff", "unpaired"];

interface Props {
  result: CompareResponse;
  designUrl: string;
  buildUrl: string;
  designName?: string;
  buildName?: string;
  /** Image sizes (device px) so boxes can be placed in image coordinates. */
  designSize: { w: number; h: number };
  buildSize: { w: number; h: number };
  onInspect?: (region: RegionResult, side: "design" | "build") => void;
  onBack?: () => void;
}

function Plate({ title, url, size, pairs, side, sel, onSel }: { title: string; url: string; size: { w: number; h: number }; pairs: ComparePair[]; side: "design" | "build"; sel: number | null; onSel: (i: number) => void }) {
  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col" aria-label={title}>
      <h2 className="font-mono-tab border-b border-hairline bg-white px-4 py-2 text-[10px] uppercase tracking-[0.08em] text-ink-3">{title}</h2>
      <div className="canvas-bg-grey min-h-0 flex-1 overflow-auto p-4">
        <div className="relative mx-auto bg-white shadow-sm" style={{ width: Math.min(size.w, 720), aspectRatio: `${size.w} / ${size.h}` }}>
          <img src={url} alt={title} draggable={false} className="block h-full w-full" />
          <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="none">
            {pairs.map((p) => {
              const r = side === "design" ? p.design : p.build;
              if (!r) return null;
              const b = r.region;
              return <rect key={p.index} data-testid="compare-box" data-status={p.status} x={b.x0} y={b.y0} width={b.x1 - b.x0} height={b.y1 - b.y0} fill={sel === p.index ? `${TONE[p.status].stroke}22` : "transparent"} stroke={TONE[p.status].stroke} strokeWidth={sel === p.index ? 3 : 1.75} vectorEffect="non-scaling-stroke" style={{ cursor: "pointer" }} onClick={() => onSel(p.index)} />;
            })}
          </svg>
        </div>
      </div>
    </section>
  );
}

/** Compare mode: two plates with status-coloured regions, a summary bar and the ranked fix table. */
export function CompareView({ result, designUrl, buildUrl, designName = "Design", buildName = "Build", designSize, buildSize, onInspect, onBack }: Props) {
  const toast = useToast();
  const [sel, setSel] = useState<number | null>(null);
  const fixes = useMemo(() => [...result.fixes].sort((a, b) => b.impact - a.impact), [result.fixes]);
  const pair = result.pairs.find((p) => p.index === sel) ?? null;
  const copyAll = () => {
    const css = fixes.map((f) => `/* line ${f.region_index + 1} */ ${f.css}`).join("\n");
    void navigator.clipboard?.writeText(css);
    toast(`${fixes.length} fix${fixes.length === 1 ? "" : "es"} copied`);
  };
  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="compare">
      <WorkspaceHeader stamp="COMPARE / PLATE 04" back={onBack ? { to: "/compare", label: "← New comparison" } : undefined} />
      <div className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-b border-hairline bg-white px-5 py-2 text-[12.5px]" data-testid="compare-summary">
        {ORDER.map((s) => (
          <span key={s} className="flex items-center gap-1.5">
            <span aria-hidden className="inline-block h-2 w-2 rounded-full" style={{ background: TONE[s].stroke }} />
            <strong className="font-mono-tab font-medium text-ink">{result.summary[s] ?? 0}</strong>
            <span className="text-ink-2">{TONE[s].label.toLowerCase()}</span>
          </span>
        ))}
      </div>
      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col md:flex-row">
          <Plate title={designName} url={designUrl} size={designSize} pairs={result.pairs} side="design" sel={sel} onSel={setSel} />
          <Plate title={buildName} url={buildUrl} size={buildSize} pairs={result.pairs} side="build" sel={sel} onSel={setSel} />
        </div>
        <aside className="flex w-full shrink-0 flex-col border-t border-hairline bg-white lg:w-[400px] lg:border-l lg:border-t-0" aria-label="Fixes">
          <div className="flex items-center justify-between border-b border-hairline px-4 py-2">
            <h2 className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">Fixes, biggest first</h2>
            <button type="button" disabled={fixes.length === 0} onClick={copyAll} className="text-[12px] font-medium text-cobalt hover:text-ink disabled:opacity-40">Copy all</button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {fixes.length === 0 ? (
              <p className="p-4 text-[13px] text-ink-2" data-testid="no-fixes">{result.pairs.length === 0 ? "No text lines were found to compare." : "No style differences found in the paired lines."}</p>
            ) : (
              <table className="w-full text-left text-[12.5px]" data-testid="fix-table">
                <tbody className="divide-y divide-subtle">
                  {fixes.map((f, i) => (
                    <tr key={i} data-impact={f.impact} className={`cursor-pointer align-top ${sel === f.region_index ? "bg-panel" : ""}`} onClick={() => setSel(f.region_index)}>
                      <td className="px-4 py-2"><div className="font-mono-tab text-[10px] text-ink-3">LINE {f.region_index + 1} / {f.prop}</div><div className="mt-0.5"><span className="text-ink-3 line-through">{f.build}</span> <span className="text-ink-3">→</span> <strong className="font-semibold text-ink">{f.design}</strong></div></td>
                      <td className="px-4 py-2 text-right"><span className="font-mono-tab text-[11px] text-ink-2">{f.impact.toFixed(2)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {pair && (
              <div className="border-t border-hairline p-4 text-[12.5px]" data-testid="pair-detail">
                <p className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">Line {pair.index + 1}: {TONE[pair.status].label}</p>
                <p className="mt-1 text-ink-2">Design: <span className="text-ink">{pair.design_text || "—"}</span></p>
                <p className="text-ink-2">Build: <span className="text-ink">{pair.build_text || "—"}</span></p>
                <div className="mt-2 flex gap-4">
                  {pair.design && onInspect && <button type="button" className="font-medium text-cobalt hover:text-ink" onClick={() => onInspect(pair.design!, "design")}>Inspect design →</button>}
                  {pair.build && onInspect && <button type="button" className="font-medium text-cobalt hover:text-ink" onClick={() => onInspect(pair.build!, "build")}>Inspect build →</button>}
                </div>
              </div>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
