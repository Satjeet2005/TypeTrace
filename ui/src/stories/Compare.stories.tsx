import type { Meta, StoryObj } from "@storybook/react-vite";
import { CompareView } from "../components/compare/CompareView";
import { Landing } from "../routes/Landing";
import { fixtureCompare } from "../lib/fixtures";
import { SessionProvider } from "../state/session";

const meta: Meta = { title: "Compare mode and Landing" };
export default meta;
type S = StoryObj;

const f = fixtureCompare();

/** Real `POST /v1/compare` output on a design page and a build page with deliberate differences. */
export const Compare_Result: S = {
  render: () => (f ? <CompareView {...f} designName="design.png" buildName="build.png" /> : <p className="p-6">Run scripts/make_compare_fixture.py first.</p>),
};
/** Synthetic: the real result with every status forced to match and no fixes (the empty state). */
export const Compare_NoDifferences: S = {
  render: () => (f ? <CompareView {...f} result={{ ...f.result, fixes: [], pairs: f.result.pairs.map((p) => ({ ...p, status: "match" as const, fixes: [] })), summary: { match: f.result.pairs.length } }} /> : <p className="p-6">Run scripts/make_compare_fixture.py first.</p>),
};
/** The prototype's scroll scene (640vh track), driven by the hero fixture. Scroll inside the story to play it. */
export const Landing_Page: S = { render: () => <SessionProvider><Landing /></SessionProvider> };
