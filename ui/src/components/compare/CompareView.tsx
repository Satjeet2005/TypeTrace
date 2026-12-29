import { useMemo, useState } from "react";
import type { ComparePair, CompareResponse, CompareStatus, Fix, RegionResult } from "../../api/types";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

/** Region colour semantics (DESIGN Screen 6): orange mismatch, green match, grey content diff, dashed amber unpaired. */
const TONE: Record<CompareStatus, { stroke: string; label: string; tab: string }> = {
  mismatch: { stroke: "#FF6B00", label: "Style differs", tab: "Mismatches" },
  match: { stroke: "#0E9F6E", label: "Matches", tab: "Identical" },
  content_diff: { stroke: "#6B7280", label: "Different text", tab: "Content diff" },
  unpaired: { stroke: "#D97706", label: "No counterpart", tab: "Unpaired" },
};
const ORDER: CompareStatus[] = ["mismatch", "match", "content_diff", "unpaired"];
const ZOOMS = [75, 100, 125, 150, 175, 200];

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

const Crop = () => (
  <>
    {["left-2.5 top-2.5 border-l border-t", "right-2.5 top-2.5 border-r border-t", "bottom-2.5 left-2.5 border-b border-l", "bottom-2.5 right-2.5 border-b border-r"].map((c) => <span key={c} aria-hidden className={`pointer-events-none absolute z-10 h-3 w-3 border-ink/30 ${c}`} />)}
  </>
);

function Plate({ label, name, url, size, pairs, side, sel, hover, zoom, onSel }: { label: string; name: string; url: string; size: { w: number; h: number }; pairs: ComparePair[]; side: "design" | "build"; sel: number | null; hover: number | null; zoom: number; onSel: (i: number) => void }) {
  return (
    <section className="flex min-h-0 min-w-0 flex-col" aria-label={label}>
      <div className="font-mono-tab mb-1.5 flex justify-between gap-3 text-[10px] uppercase tracking-[0.08em] text-ink-3"><span>{label}</span><span className="truncate normal-case tracking-normal">{name}</span></div>
      <div className="relative min-h-0 flex-1 border border-strong bg-white/80">
        <Crop />
        <div className="absolute inset-0 overflow-auto">
          <div className="relative m-4 bg-white" style={{ width: `calc(${zoom}% - 2rem)`, aspectRatio: `${size.w} / ${size.h}` }}>
            <img src={url} alt={label} draggable={false} className="block h-full w-full" />
            <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${size.w} ${size.h}`} preserveAspectRatio="none">
              {pairs.map((p) => {
                const r = side === "design" ? p.design : p.build;
                if (!r) return null;
                const b = r.region;
                const on = sel === p.index || hover === p.index;
                const t = TONE[p.status];
                return <rect key={p.index} data-testid="compare-box" data-status={p.status} x={b.x0} y={b.y0} width={b.x1 - b.x0} height={b.y1 - b.y0} rx={4} fill={on ? `${t.stroke}1F` : "transparent"} stroke={t.stroke} strokeDasharray={p.status === "unpaired" ? "6 4" : undefined} strokeWidth={on ? 3 : 1.75} vectorEffect="non-scaling-stroke" style={{ cursor: "pointer" }} onClick={() => onSel(p.index)} />;
              })}
            </svg>
          </div>
        </div>
      </div>
    </section>
  );
}

const propLabel = (f: Fix) => f.prop;
const CSS = ({ text }: { text: string }) => {
  const [k, ...rest] = text.split(":");
  return <><span style={{ color: "var(--color-syn-prop)" }}>{k}</span><span style={{ color: "var(--color-syn-punct)" }}>:</span>{rest.join(":")}</>;
};

/** Compare mode (prototype tpl-compare): dual plates, state tabs, summary bar and the ranked fix table, all from POST /v1/compare. */
export function CompareView({ result, designUrl, buildUrl, designName = "Design", buildName = "Build", designSize, buildSize, onInspect, onBack }: Props) {
  const toast = useToast();
  const [sel, setSel] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [zoom, setZoom] = useState(100);
  const [copied, setCopied] = useState<number | null>(null);
  const count = (s: CompareStatus) => result.summary[s] ?? 0;
  const [tab, setTab] = useState<CompareStatus>(() => (count("mismatch") > 0 ? "mismatch" : ORDER.find((s) => count(s) > 0) ?? "mismatch"));
  const fixes = useMemo(() => [...result.fixes].sort((a, b) => b.impact - a.impact), [result.fixes]);
  const pairOf = (i: number): ComparePair | undefined => result.pairs.find((p) => p.index === i);
  const tabPairs = result.pairs.filter((p) => p.status === tab);
  const tabFixes = tab === "mismatch" ? fixes : [];
  const copyAll = () => {
    const css = fixes.map((f) => `/* line ${f.region_index + 1}: ${f.prop} */ ${f.css}`).join("\n");
    void navigator.clipboard?.writeText(css);
    toast(`${fixes.length} fix${fixes.length === 1 ? "" : "es"} copied`);
  };
  const regionOf = (p: ComparePair): [RegionResult, "design" | "build"] | null => (p.design ? [p.design, "design"] : p.build ? [p.build, "build"] : null);

  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="compare">
      <WorkspaceHeader stamp="REFERENCE VS IMPLEMENTATION" back={onBack ? { to: "/compare", label: "← New comparison" } : undefined}>
        {onBack && <a href="/compare" className="hidden rounded-[4px] border border-strong bg-white px-3 py-1 text-[12px] font-medium text-ink-2 transition-colors hover:border-ink hover:text-ink sm:inline-block">Replace pair</a>}
      </WorkspaceHeader>

      <div className="flex shrink-0 items-center justify-between gap-4 overflow-x-auto border-b border-hairline bg-white px-5" data-testid="compare-summary">
        <div className="flex items-center gap-6" role="tablist" aria-label="Pair status">
          {ORDER.map((s) => (
            <button key={s} type="button" role="tab" aria-selected={tab === s} data-status={s} onClick={() => setTab(s)} className={`hairline-tab whitespace-nowrap ${tab === s ? "is-active" : ""}`}>
              {TONE[s].tab} <span className="font-mono-tab ml-1 text-[10.5px] text-ink-3">{count(s)}</span>
            </button>
          ))}
        </div>
        <div className="font-mono-tab hidden shrink-0 items-center gap-2 text-[11px] text-ink-3 md:flex">
          <span className="uppercase tracking-[0.06em]">Sync zoom</span>
          <div className="flex items-center rounded-[3px] border border-hairline">
            <button type="button" aria-label="Zoom out" disabled={zoom <= ZOOMS[0]!} onClick={() => setZoom((z) => ZOOMS[Math.max(0, ZOOMS.indexOf(z) - 1)]!)} className="px-2 py-0.5 hover:text-ink disabled:opacity-40">−</button>
            <span className="w-12 border-x border-hairline py-0.5 text-center text-ink" data-testid="zoom-label">{zoom}%</span>
            <button type="button" aria-label="Zoom in" disabled={zoom >= ZOOMS[ZOOMS.length - 1]!} onClick={() => setZoom((z) => ZOOMS[Math.min(ZOOMS.length - 1, ZOOMS.indexOf(z) + 1)]!)} className="px-2 py-0.5 hover:text-ink disabled:opacity-40">+</button>
          </div>
        </div>
      </div>

      <div className="proof-grid grid h-[46vh] max-h-[420px] min-h-[290px] shrink-0 grid-cols-1 gap-5 border-b border-hairline p-5 md:grid-cols-2">
        <Plate label="PLATE A / REFERENCE" name={designName} url={designUrl} size={designSize} pairs={result.pairs} side="design" sel={sel} hover={hover} zoom={zoom} onSel={setSel} />
        <Plate label="PLATE B / IMPLEMENTATION" name={buildName} url={buildUrl} size={buildSize} pairs={result.pairs} side="build" sel={sel} hover={hover} zoom={zoom} onSel={setSel} />
      </div>

      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-hairline bg-white px-5 py-3">
        <div className="font-mono-tab flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]">
          <strong className="font-sans text-[13px] font-semibold text-ink">{result.pairs.length} region{result.pairs.length === 1 ? "" : "s"} checked</strong>
          <span className="text-[#FF6B00]">▪ {count("mismatch")} differ</span>
          <span className="text-[#0E9F6E]">✓ {count("match")} match{count("match") === 1 ? "" : "es"}</span>
        </div>
        <button type="button" disabled={fixes.length === 0} onClick={copyAll} className="pill-glossy rounded-full px-4 py-1.5 text-[12.5px] font-semibold tracking-[-0.01em] disabled:opacity-40">Copy all fixes ({fixes.length})</button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto bg-white">
        {tab === "match" && <p className="font-mono-tab border-b border-hairline px-5 py-3 text-[12px] text-[#0E9F6E]" data-testid="notice-identical">✓ VERIFIED · {count("match")} region{count("match") === 1 ? "" : "s"} match within the engine's tolerance.</p>}
        {tab === "content_diff" && <p className="font-mono-tab border-b border-hairline px-5 py-3 text-[12px] text-[#B45309]" data-testid="notice-content">§ TEXT COPY CHANGED · {count("content_diff")} region{count("content_diff") === 1 ? "" : "s"} read differently; flagged separately from style mismatches.</p>}
        {tab === "unpaired" && <p className="font-mono-tab border-b border-hairline px-5 py-3 text-[12px] text-[#B45309]" data-testid="notice-unpaired">§ UNPAIRED · {count("unpaired")} region{count("unpaired") === 1 ? "" : "s"} have no counterpart in the other screenshot.</p>}

        {tab === "mismatch" ? (
          tabFixes.length === 0 ? (
            <p className="px-5 py-4 text-[13px] text-ink-2" data-testid="no-fixes">{result.pairs.length === 0 ? "No text lines were found to compare." : "No style differences found in the paired lines."}</p>
          ) : (
            <table className="w-full border-collapse text-left" data-testid="fix-table">
              <thead className="border-b border-hairline bg-panel"><tr className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">
                <th className="px-5 py-2.5 font-medium">Property</th><th className="px-4 py-2.5 font-medium">Expected</th><th className="px-4 py-2.5 font-medium">Found</th><th className="hidden px-4 py-2.5 font-medium md:table-cell">CSS fix</th><th className="px-5 py-2.5 text-right font-medium">Action</th>
              </tr></thead>
              <tbody className="divide-y divide-hairline text-[12.5px]">
                {tabFixes.map((f, i) => {
                  const p = pairOf(f.region_index);
                  const reg = p ? regionOf(p) : null;
                  return (
                    <tr key={i} data-impact={f.impact} data-region={f.region_index} className={`group cursor-pointer ${sel === f.region_index ? "bg-panel" : "hover:bg-panel"}`} onMouseEnter={() => setHover(f.region_index)} onMouseLeave={() => setHover(null)} onClick={() => setSel(f.region_index)}>
                      <td className="px-5 py-3"><span className="font-mono-tab mr-2 rounded-[2px] border border-[#FF6B00]/50 px-1 text-[10px] font-semibold text-[#FF6B00]">{String(f.region_index + 1).padStart(2, "0")}</span><span className="font-medium text-ink">{propLabel(f)}</span></td>
                      <td className="font-mono-tab px-4 py-3 text-[#0E9F6E]">{f.design}</td>
                      <td className="font-mono-tab px-4 py-3 text-[#E65C00]">{f.build}</td>
                      <td className="font-mono-tab hidden px-4 py-3 md:table-cell"><CSS text={f.css} /></td>
                      <td className="font-mono-tab whitespace-nowrap px-5 py-3 text-right text-[11.5px]">
                        <button type="button" className={copied === i ? "text-[#0E9F6E]" : "text-ink-2 hover:text-ink"} onClick={(e) => { e.stopPropagation(); void navigator.clipboard?.writeText(f.css); setCopied(i); window.setTimeout(() => setCopied(null), 1500); }}>{copied === i ? "Copied ✓" : "Copy"}</button>
                        {reg && onInspect && <><span className="mx-1.5 text-strong">/</span><button type="button" className="font-medium text-cobalt hover:text-ink" onClick={(e) => { e.stopPropagation(); onInspect(reg[0], reg[1]); }}>Inspect →</button></>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )
        ) : (
          <ul className="divide-y divide-hairline" data-testid="pair-list">
            {tabPairs.length === 0 && <li className="px-5 py-4 text-[13px] text-ink-2">Nothing in this state.</li>}
            {tabPairs.map((p) => {
              const reg = regionOf(p);
              return (
                <li key={p.index} data-testid="pair-detail" onMouseEnter={() => setHover(p.index)} onMouseLeave={() => setHover(null)} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-[12.5px] hover:bg-panel">
                  <div className="min-w-0">
                    <span className="font-mono-tab mr-2 rounded-[2px] border px-1 text-[10px] font-semibold" style={{ color: TONE[p.status].stroke, borderColor: `${TONE[p.status].stroke}80` }}>{String(p.index + 1).padStart(2, "0")}</span>
                    <span className="text-ink-2">Design: <span className="text-ink">{p.design_text || "—"}</span></span>
                    <span className="mx-2 text-strong">/</span>
                    <span className="text-ink-2">Build: <span className="text-ink">{p.build_text || "—"}</span></span>
                  </div>
                  {reg && onInspect && <button type="button" className="font-mono-tab text-[11.5px] font-medium text-cobalt hover:text-ink" onClick={() => onInspect(reg[0], reg[1])}>Inspect →</button>}
                </li>
              );
            })}
          </ul>
        )}
      </div>
      <p className="font-mono-tab shrink-0 border-t border-hairline bg-panel px-5 py-2.5 text-[11px] text-ink-3">Rows sorted by visual impact / Click any row to highlight that region / Inspect opens it on the Result screen</p>
    </div>
  );
}
