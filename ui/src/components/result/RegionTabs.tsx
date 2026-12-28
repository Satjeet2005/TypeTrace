import { useEffect } from "react";
import type { RegionResult } from "../../api/types";
import { VERDICT_LABEL, VERDICT_MARK, truncate } from "../../lib/format";

const MARK_TONE = { match: "text-match", equivalent_set: "text-ink", approximate: "text-amber-text", unknown: "text-neutral" } as const;

/** MISSING_SCREENS D: hairline tab bar over the evidence canvas, `[` / `]` step tabs. */
export function RegionTabs({ regions, active, onChange, onCopyAll }: { regions: RegionResult[]; active: number; onChange: (i: number) => void; onCopyAll?: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      if (e.key === "[") onChange(Math.max(0, active - 1));
      if (e.key === "]") onChange(Math.min(regions.length - 1, active + 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, regions.length, onChange]);
  if (regions.length < 2) return null;
  const count = (v: RegionResult["verdict"]) => regions.filter((r) => r.verdict === v).length;
  const summary = [`${regions.length} lines`, ...(["match", "equivalent_set", "approximate", "unknown"] as const).filter(count).map((v) => `${count(v)} ${v === "equivalent_set" ? "equivalent" : v}`)].join(" / ");
  return (
    <div className="z-20 flex w-full shrink-0 items-center justify-between gap-4 border-b border-hairline bg-white px-4" data-testid="region-tabs">
      <div role="tablist" aria-label="Analysed text lines" className="region-tabs-scroll flex min-w-0 flex-1 items-center divide-x divide-[#F0F1F4] overflow-x-auto">
        {regions.map((r, i) => (
          <button key={i} role="tab" type="button" aria-selected={i === active} onClick={() => onChange(i)} className={`region-tab${i === active ? " is-active" : ""}`}>
            <span className={`font-mono-tab flex h-4 min-w-[20px] items-center justify-center rounded-[2px] border px-1 text-[9.5px] font-semibold ${i === active ? "border-ink bg-ink text-white" : "border-hairline bg-white text-ink-2"}`}>{String(i + 1).padStart(2, "0")}</span>
            <span className="max-w-[175px] truncate">{truncate(r.text || "(no text)", 24)}</span>
            <span title={VERDICT_LABEL[r.verdict]} aria-label={VERDICT_LABEL[r.verdict]} className={`font-mono-tab text-[11px] font-bold ${MARK_TONE[r.verdict]}`}>{VERDICT_MARK[r.verdict]}</span>
          </button>
        ))}
      </div>
      <div className="flex shrink-0 items-center gap-3.5 border-l border-hairline pl-3">
        <span data-testid="region-summary" className="font-mono-tab hidden text-[11px] text-ink-2 md:inline">{summary}</span>
        {onCopyAll && <button type="button" onClick={onCopyAll} className="font-mono-tab cursor-pointer whitespace-nowrap text-[11.5px] font-medium text-[#0062E6] transition-colors duration-150 hover:text-ink">Copy all CSS</button>}
      </div>
    </div>
  );
}
