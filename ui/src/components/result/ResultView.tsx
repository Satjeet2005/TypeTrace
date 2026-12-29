import { useEffect, useMemo, useState } from "react";
import type { AnalyzeResponse } from "../../api/types";
import { useIsMobile } from "../../lib/useIsMobile";
import { baseDpr, regionCssBlock } from "../../lib/format";
import { useSession } from "../../state/session";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";
import { VerdictHeader } from "../verdict/VerdictHeader";
import { DprControl } from "./DprControl";
import { CandidateList } from "./CandidateList";
import { CodeCard } from "./CodeCard";
import { EvidenceStage, type Mode } from "./EvidenceStage";
import { ParameterRows } from "./ParameterRows";
import { RegionTabs } from "./RegionTabs";
import { WarningsArea } from "./WarningsArea";

interface Props {
  response: AnalyzeResponse;
  region?: number;
  onRegionChange?: (i: number) => void;
  onEditText?: (region: number) => void;
  onCompare?: (region: number, rank: number) => void;
  /** font_id of the candidate the user chose on the proof sheet, per region index. */
  picks?: Record<number, string>;
  /** Re-run the analysis at another DPR (needed when the matched font has an optical-size axis). */
  onRefit?: (dpr: number) => Promise<void> | void;
  backTo?: { to: string; label: string };
}

/** The Result screen for an analysis: every value on it comes from ``response`` (the API contract). */
export function ResultView({ response, region: controlled, onRegionChange, onEditText, onCompare, onRefit, backTo, picks }: Props) {
  const [inner, setInner] = useState(0);
  const idx = Math.min(controlled ?? inner, response.regions.length - 1);
  const r = response.regions[idx];
  const setRegion = (i: number) => (onRegionChange ? onRegionChange(i) : setInner(i));
  const [dprChoice, setDprChoice] = useState<Record<number, number>>({});
  const [alt, setAlt] = useState(false);
  const [guide, setGuide] = useState<"size" | "tracking" | null>(null);
  const [copyKey, setCopyKey] = useState(0);
  const toast = useToast();
  const fileName = useSession().session.file?.name;
  const mobile = useIsMobile();
  const [refitting, setRefitting] = useState(false);

  useEffect(() => setAlt(false), [idx]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
      if (e.key.toLowerCase() === "c" && !e.metaKey && !e.ctrlKey) setCopyKey((k) => k + 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const pick = r ? r.candidates.find((c) => c.font_id === picks?.[idx]) : undefined;
  const dpr = r ? (dprChoice[idx] ?? baseDpr(r)) : 1;
  const mode: Mode = r && (r.verdict === "approximate" || r.verdict === "unknown") ? "Difference" : "Slider";
  const copyAll = useMemo(
    () => () => {
      void navigator.clipboard?.writeText(response.regions.map((x, i) => regionCssBlock(x, dprChoice[i] ?? baseDpr(x))).join("\n\n"));
      toast(`CSS for ${response.regions.length} lines copied`);
    },
    [response, dprChoice, toast],
  );

  const changeDpr = (d: number) => {
    setDprChoice((c) => ({ ...c, [idx]: d }));
    // opsz = size / DPR changes the glyph shapes, so those fonts must be fitted again
    if (onRefit && r && "opsz" in (r.best?.params.axes ?? {})) {
      setRefitting(true);
      void Promise.resolve(onRefit(d)).finally(() => setRefitting(false));
    }
  };

  if (!r) return null;
  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="result" data-verdict={r.verdict}>
      <WorkspaceHeader stamp={fileName ? `RESULT / ${fileName.toUpperCase()}` : `RESULT / PLATE ${String(idx + 1).padStart(2, "0")}`} back={backTo} readOnly={mobile} resultTo={window.location.pathname + window.location.search} />
      <RegionTabs regions={response.regions} active={idx} onChange={setRegion} onCopyAll={copyAll} />
      <main className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col max-lg:order-3">
          <EvidenceStage result={r} initialMode={mode} guide={guide} compact={mobile} />
        </div>
        <div className="flex w-full shrink-0 flex-col border-t border-hairline bg-white lg:w-[380px] lg:overflow-y-auto lg:border-l lg:border-t-0 max-lg:contents">
          <div className="space-y-3.5 p-4 max-lg:order-1" aria-busy={refitting}>
            {refitting && <p role="status" data-testid="refitting" className="font-mono-tab text-[11px] uppercase tracking-[0.08em] text-ink-3">Re-fitting at the new DPR…</p>}
            <VerdictHeader result={r} onOpenCompare={() => onCompare?.(idx, 1)} alternativeChosen={alt} onChooseAlternative={() => setAlt((a) => !a)} />
            <WarningsArea result={r} dpr={dpr} onDpr={changeDpr} onEditText={onEditText && (() => onEditText(idx))} />
            <CodeCard result={r} dpr={dpr} useAlternative={alt && r.verdict === "unknown"} copyKey={copyKey} pick={pick} />
          </div>
          <div className="space-y-3.5 p-4 pt-0 max-lg:order-4">
            <section className="border-t border-hairline pt-1">
              <div className="mb-1.5 flex items-center justify-between">
                <h2 className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">Parameters</h2>
                {!mobile && <span className="font-mono-tab text-[9.5px] text-ink-3">Hover row to show guide</span>}
                {!r.warning_items.some((w) => w.code === "dpr_assumed" || w.code === "dpr_guessed") && <DprControl value={dpr} onChange={changeDpr} />}
              </div>
              <ParameterRows result={r} dpr={dpr} onHover={setGuide} />
            </section>
            <section className="border-t border-hairline pt-2">
              <h2 className="font-mono-tab mb-1.5 text-[10px] uppercase tracking-[0.08em] text-ink-3">Candidates</h2>
              <CandidateList result={r} onCompare={(rank) => onCompare?.(idx, rank)} />
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}
