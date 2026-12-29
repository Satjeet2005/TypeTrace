import { useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { RegionsView, draftsFrom, type RegionDraft } from "../components/regions/RegionsView";
import { ResultView } from "../components/result/ResultView";
import { fixtureDetect, fixtureResponse, fixtureScreenshotUrl } from "../lib/fixtures";
import { api } from "../api/client";
import { FontUrlContext } from "../lib/useFontFace";

/** Dev-only (`/fixture/:name?r=`): a real engine result from ui/fixtures rendered by the Result screen, for parity captures. */
export function FixtureResult() {
  const { name = "hero" } = useParams();
  const [sp, setSp] = useSearchParams();
  return (
    <FontUrlContext.Provider value={api.fontUrl}>
      <ResultView response={fixtureResponse(name)} region={Number(sp.get("r") ?? 0)} onRegionChange={(i) => setSp({ r: String(i) }, { replace: true })} backTo={{ to: "/upload", label: "← Regions" }} />
    </FontUrlContext.Provider>
  );
}

const NAMES = ["Cyrillic", "Greek", "Arabic"];

/**
 * Dev-only (`/fixture-regions/:name?nonlatin=1`): Region select on a real fixture detection. With `nonlatin`,
 * every line is relabelled as non-Latin (the engine's English-only OCR cannot produce that state on real text), so
 * the state is SYNTHETIC and only used for the design parity capture and its story.
 */
export function FixtureRegions() {
  const { name = "saas-hero" } = useParams();
  const [sp] = useSearchParams();
  const base = fixtureDetect(name);
  const detect = useMemo(() => {
    if (!base) return null;
    if (!sp.get("nonlatin")) return base;
    return { ...base, lines: base.lines.map((l, i) => ({ ...l, script: "other" as const, script_name: NAMES[i % 3]! })) };
  }, [base, sp]);
  const [drafts, setDrafts] = useState<RegionDraft[]>(() => (detect ? draftsFrom(detect) : []));
  if (!detect) return null;
  return <RegionsView imageUrl={fixtureScreenshotUrl(name)} detect={detect} drafts={drafts} onChange={setDrafts} onAnalyse={() => {}} fileName="screenshot.png" onBack={() => {}} onChooseAnother={() => {}} />;
}
