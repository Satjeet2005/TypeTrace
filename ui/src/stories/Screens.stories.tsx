import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { AnalyseView } from "../components/analyse/AnalyseView";
import { RegionsView, draftsFrom, type RegionDraft } from "../components/regions/RegionsView";
import { fixtureDetect, fixtureEvents, fixtureScreenshotUrl } from "../lib/fixtures";

// Real fixtures: /v1/detect output and the engine's recorded SSE trace events.

const meta: Meta = { title: "Screens" };
export default meta;
type S = StoryObj;

function Regions({ name, tweak }: { name: string; tweak?: (d: RegionDraft[]) => RegionDraft[] }) {
  const detect = fixtureDetect(name)!;
  const [drafts, setDrafts] = useState(() => (tweak ? tweak(draftsFrom(detect)) : draftsFrom(detect)));
  return <RegionsView imageUrl={fixtureScreenshotUrl(name)} detect={detect} drafts={drafts} onChange={setDrafts} onAnalyse={() => {}} onBack={() => {}} />;
}

export const RegionSelect_Default: S = { render: () => <Regions name="saas-hero" /> };
export const RegionSelect_Mobile: S = { render: () => <Regions name="mobile-nav" /> };
export const RegionSelect_PricingTable: S = { render: () => <Regions name="pricing-table" /> };
/** A line the user edited: sent as known text. */
export const RegionSelect_EditedText: S = {
  render: () => <Regions name="hero" tweak={(d) => d.map((r) => ({ ...r, text: "Ideas into reality!", edited: true }))} />,
};
/** A line excluded by the engine's rule (too small to measure). */
export const RegionSelect_SkippedLine: S = {
  render: () => <Regions name="saas-hero" tweak={(d) => d.map((r, i) => (i === 0 ? { ...r, included: false, skip: "too_small" as const } : r))} />,
};

const ev = (name: string, i = 0) => fixtureEvents(name, i);
const noop = () => {};

export const Analyse_Early: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 3)} status="running" regions={1} elapsedS={0.6} onCancel={noop} />,
};
export const Analyse_MidFit: S = {
  render: () => <AnalyseView events={ev("saas-hero", 1).slice(0, Math.ceil(ev("saas-hero", 1).length * 0.7))} status="running" regions={3} elapsedS={2.4} onCancel={noop} />,
};
export const Analyse_Slow: S = {
  render: () => <AnalyseView events={ev("saas-hero", 1).slice(0, Math.ceil(ev("saas-hero", 1).length * 0.7))} status="running" regions={3} elapsedS={11.2} onCancel={noop} />,
};
export const Analyse_Done: S = { render: () => <AnalyseView events={ev("hero")} status="done" regions={1} elapsedS={1.8} /> };
export const Analyse_Error: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 2)} status="error" regions={1} elapsedS={3.1} error={{ message: "The engine hit an unexpected error.", errorId: "a1b2c3d4e5f6" }} onRetry={noop} />,
};
export const Analyse_Cancelled: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 4)} status="cancelled" regions={1} elapsedS={1.2} onRetry={noop} />,
};
