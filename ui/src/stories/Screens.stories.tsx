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
function RegionsDetect({ detect: base, name }: { detect: Parameters<typeof RegionsView>[0]["detect"]; name: string }) {
  const [drafts, setDrafts] = useState<RegionDraft[]>(() => draftsFrom(base));
  return <RegionsView imageUrl={fixtureScreenshotUrl(name)} detect={base} drafts={drafts} onChange={setDrafts} onAnalyse={() => {}} onBack={() => {}} onChooseAnother={() => {}} fileName="screenshot.png" />;
}
const realDetect = (name: string) => fixtureDetect(name)!;
/** E "No text found": a real detection with its lines removed (the engine returns no lines for a blank image). */
export const Detect_NoText: S = { render: () => <RegionsDetect name="saas-hero" detect={{ ...realDetect("saas-hero"), lines: [] }} /> };
/** E "Too many lines": the real pricing-table detection repeated to 40 lines (synthetic count, real boxes). */
export const Detect_ManyLines: S = {
  render: () => {
    const d = realDetect("pricing-table");
    const lines = Array.from({ length: 40 }, (_, i) => ({ ...d.lines[i % d.lines.length]!, id: i }));
    return <RegionsDetect name="pricing-table" detect={{ ...d, lines }} />;
  },
};
/** E "Non-Latin": SYNTHETIC. The engine's English-only OCR cannot produce this on real text, so a real detection is relabelled. */
export const Detect_NonLatin: S = {
  render: () => {
    const d = realDetect("saas-hero");
    const names = ["Cyrillic", "Greek", "Arabic"];
    return <RegionsDetect name="saas-hero" detect={{ ...d, lines: d.lines.map((l, i) => ({ ...l, script: "other" as const, script_name: names[i % 3]! })) }} />;
  },
};

export const RegionSelect_SkippedLine: S = {
  render: () => <Regions name="saas-hero" tweak={(d) => d.map((r, i) => (i === 0 ? { ...r, included: false, skip: "too_small" as const } : r))} />,
};

const ev = (name: string, i = 0) => fixtureEvents(name, i);
const noop = () => {};
/** The line being fitted, cut from the fixture's own screenshot by its detected box. */
const cropOf = (name: string, line: number) => {
  const d = fixtureDetect(name)!;
  return { url: fixtureScreenshotUrl(name), bbox: d.lines[line]!.bbox_px, imgW: d.width_px, imgH: d.height_px };
};

export const Analyse_Early: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 3)} status="running" regions={1} elapsedS={0.6} onCancel={noop} crop={cropOf("hero", 0)} />,
};
export const Analyse_MidFit: S = {
  render: () => <AnalyseView events={ev("saas-hero", 1).slice(0, Math.ceil(ev("saas-hero", 1).length * 0.7))} status="running" regions={3} elapsedS={2.4} onCancel={noop} crop={cropOf("saas-hero", 1)} />,
};
export const Analyse_Slow: S = {
  render: () => <AnalyseView events={ev("saas-hero", 1).slice(0, Math.ceil(ev("saas-hero", 1).length * 0.7))} status="running" regions={3} elapsedS={11.2} onCancel={noop} crop={cropOf("saas-hero", 1)} onBackground={noop} />,
};
export const Analyse_Done: S = { render: () => <AnalyseView events={ev("hero")} status="done" regions={1} elapsedS={1.8} /> };
export const Analyse_Error: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 2)} status="error" crop={cropOf("hero", 0)} onBack={noop} regions={1} elapsedS={3.1} error={{ message: "The engine hit an unexpected error.", errorId: "a1b2c3d4e5f6" }} onRetry={noop} />,
};
export const Analyse_Cancelled: S = {
  render: () => <AnalyseView events={ev("hero").slice(0, 4)} status="cancelled" crop={cropOf("hero", 0)} onBack={noop} regions={1} elapsedS={1.2} onRetry={noop} />,
};

/** G 05 Long analysis: the real recorded trace with elapsed past the 8 s threshold, so the slow notice and "Run in background" show. */
export const Analyse_LongRun: S = {
  render: () => <AnalyseView events={fixtureEvents("saas-hero", 0).slice(0, 14)} status="running" regions={1} elapsedS={9.4} onCancel={() => {}} onBackground={() => {}} crop={cropOf("saas-hero", 0)} />,
};
