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
    <div className="flex w-full shrink-0 items-end justify-between gap-4 border-b border-hairline bg-white px-4" data-testid="region-tabs">
      <div role="tablist" aria-label="Regions" className="flex min-w-0 gap-5 overflow-x-auto" style={{ maskImage: "linear-gradient(to right, transparent 0, black 12px, black calc(100% - 12px), transparent 100%)" }}>
        {regions.map((r, i) => (
          <button key={i} role="tab" type="button" aria-selected={i === active} onClick={() => onChange(i)} className={`hairline-tab flex shrink-0 items-center gap-2 whitespace-nowrap ${i === active ? "is-active" : ""}`}>
            <span className="font-mono-tab flex h-4 w-5 items-center justify-center rounded-[2px] border border-hairline text-[9.5px]">{String(i + 1).padStart(2, "0")}</span>
            <span>{truncate(r.text || "(no text)", 24)}</span>
            <span aria-label={VERDICT_LABEL[r.verdict]} className={`font-mono-tab ${MARK_TONE[r.verdict]}`}>{VERDICT_MARK[r.verdict]}</span>
          </button>
        ))}
      </div>
      <div className="font-mono-tab flex shrink-0 items-center gap-4 pb-2 text-[11px] text-ink-2">
        <span data-testid="region-summary">{summary}</span>
        {onCopyAll && <button type="button" onClick={onCopyAll} className="font-sans text-[12px] font-medium text-cobalt hover:text-ink">Copy all CSS</button>}
      </div>
    </div>
  );
}
