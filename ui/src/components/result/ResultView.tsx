import { useEffect, useMemo, useState } from "react";
import type { AnalyzeResponse } from "../../api/types";
import { useIsMobile } from "../../lib/useIsMobile";
import { baseDpr, regionCssBlock } from "../../lib/format";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";
import { VerdictHeader } from "../verdict/VerdictHeader";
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
  backTo?: { to: string; label: string };
}

/** The Result screen for an analysis: every value on it comes from ``response`` (the API contract). */
export function ResultView({ response, region: controlled, onRegionChange, onEditText, onCompare, backTo }: Props) {
  const [inner, setInner] = useState(0);
  const idx = Math.min(controlled ?? inner, response.regions.length - 1);
  const r = response.regions[idx];
  const setRegion = (i: number) => (onRegionChange ? onRegionChange(i) : setInner(i));
  const [dprChoice, setDprChoice] = useState<Record<number, number>>({});
  const [alt, setAlt] = useState(false);
  const [guide, setGuide] = useState<"size" | "tracking" | null>(null);
  const [copyKey, setCopyKey] = useState(0);
  const toast = useToast();
  const mobile = useIsMobile();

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

  const dpr = r ? (dprChoice[idx] ?? baseDpr(r)) : 1;
  const mode: Mode = r && (r.verdict === "approximate" || r.verdict === "unknown") ? "Difference" : "Slider";
  const copyAll = useMemo(
    () => () => {
      void navigator.clipboard?.writeText(response.regions.map((x, i) => regionCssBlock(x, dprChoice[i] ?? baseDpr(x))).join("\n\n"));
      toast(`CSS for ${response.regions.length} lines copied`);
    },
    [response, dprChoice, toast],
  );

  if (!r) return null;
  return (
    <div className="flex h-full min-h-0 flex-col" data-testid="result" data-verdict={r.verdict}>
      <WorkspaceHeader stamp={`RESULT / PLATE ${String(idx + 1).padStart(2, "0")}`} back={backTo} />
      <RegionTabs regions={response.regions} active={idx} onChange={setRegion} onCopyAll={copyAll} />
      <main className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col max-lg:order-3">
          <EvidenceStage result={r} initialMode={mode} guide={guide} compact={mobile} />
        </div>
        <div className="flex w-full shrink-0 flex-col border-t border-hairline bg-white lg:w-[380px] lg:overflow-y-auto lg:border-l lg:border-t-0 max-lg:contents">
          <div className="space-y-3.5 p-4 max-lg:order-1">
            <VerdictHeader result={r} onOpenCompare={() => onCompare?.(idx, 1)} alternativeChosen={alt} onChooseAlternative={() => setAlt((a) => !a)} />
            <WarningsArea result={r} dpr={dpr} onDpr={(d) => setDprChoice((c) => ({ ...c, [idx]: d }))} onEditText={onEditText && (() => onEditText(idx))} />
            <CodeCard result={r} dpr={dpr} useAlternative={alt && r.verdict === "unknown"} copyKey={copyKey} />
          </div>
          <div className="space-y-3.5 p-4 pt-0 max-lg:order-4">
            <section className="border-t border-hairline pt-1">
              <h2 className="font-mono-tab mb-1.5 text-[10px] uppercase tracking-[0.08em] text-ink-3">Parameters</h2>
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
