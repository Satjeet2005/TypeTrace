import type { Meta, StoryObj } from "@storybook/react-vite";
import type { RegionResult, WarningItem } from "../api/types";
import { ResultView } from "../components/result/ResultView";
import { fixtureResponse } from "../lib/fixtures";

// Every story renders a REAL engine result (scripts/make_ui_fixtures.py). Stories marked
// "synthetic warning" add one WarningItem to a real result because the engine produces that
// code only for inputs not in the fixture set.

const meta: Meta = { title: "Result" };
export default meta;
type S = StoryObj;

const view = (name: string, region = 0, extra: WarningItem[] = []) => {
  const resp = fixtureResponse(name);
  if (extra.length) {
    const r: RegionResult = resp.regions[region]!;
    resp.regions[region] = { ...r, warning_items: [...r.warning_items, ...extra], warnings: [...r.warnings, ...extra.map((w) => w.text)] };
  }
  return <ResultView response={resp} region={region} onRegionChange={() => {}} />;
};

/** A1: Match. */
export const A1_Match: S = { render: () => view("hero") };
/** A2: Equivalent set. */
export const A2_Equivalent: S = { render: () => view("state-equivalent") };
/** A3: Approximate. */
export const A3_Approximate: S = { render: () => view("pricing-table", 4) };
/** A4: Unknown (a held-out family). */
export const A4_Unknown: S = { render: () => view("state-unknown") };

/** B: variable weight, CSS value and exact axis value side by side. */
export const B_VariableWeight: S = { render: () => view("hero") };
/** B: unresolvable size / spacing on a short, small, compressed word. */
export const B_RangesUnresolvable: S = { render: () => view("state-short-jpeg") };

/** C: one story per warning code. */
export const C_DprGuessed: S = { render: () => view("fresh-roboto") };
export const C_DprAssumed: S = { render: () => view("state-small") };
export const C_HintedInput: S = { render: () => view("state-hinted") };
export const C_ThinWeight: S = { render: () => view("state-small") };
export const C_SizeAndTrackingUnresolvable: S = { render: () => view("state-short-jpeg") };
export const C_LowOcrConfidence: S = {
  render: () => view("hero", 0, [{ code: "low_ocr_confidence", severity: "warn", text: "synthetic warning" }]),
};
export const C_DegradedImage: S = {
  render: () => view("state-approximate", 0, [{ code: "degraded_image", severity: "info", text: "synthetic warning" }]),
};
export const C_ManyWarnings: S = {
  render: () =>
    view("state-small", 0, [
      { code: "low_ocr_confidence", severity: "warn", text: "synthetic warning" },
      { code: "degraded_image", severity: "info", text: "synthetic warning" },
    ]),
};

/** D: several regions (tabs, summary, Copy all CSS). */
export const D_MultiRegion: S = { render: () => view("saas-hero", 1) };
export const D_MultiRegionMobile: S = { render: () => view("mobile-nav", 2) };

