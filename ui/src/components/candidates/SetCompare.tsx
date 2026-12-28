import { useState } from "react";
import { Link } from "react-router-dom";
import type { Candidate, RegionResult } from "../../api/types";
import { baseDpr, trim } from "../../lib/format";
import { useFontFace } from "../../lib/useFontFace";
import "../../candidates/candidates.css";

interface Member {
  name: string;
  fontId: string;
  license: string | null;
}

/** Members of the equivalence set, from the engine's parallel `members` / `member_font_ids` / `member_licenses` arrays. */
export function membersOf(c: Candidate): Member[] {
  return c.members.map((name, i) => ({ name, fontId: c.member_font_ids[i] ?? c.font_id, license: c.member_licenses[i] ?? c.license ?? null }));
}

function Specimen({ m, c, text, sizePx, mode }: { m: Member; c: Candidate; text: string; sizePx: number; mode: "stacked" | "overlay" }) {
  const fam = useFontFace(m.fontId);
  const style: React.CSSProperties = {
    fontFamily: fam ? `"${fam}", sans-serif` : "sans-serif",
    fontWeight: c.params.weight ?? undefined,
    fontSize: sizePx,
    letterSpacing: `${c.params.tracking_px / c.params.size_px}em`,
    lineHeight: 1.25,
    whiteSpace: "nowrap",
  };
  return mode === "overlay" ? (
    <div aria-hidden className="absolute left-0 top-0" style={{ ...style, color: "#111317", opacity: 0.5 }}>{text}</div>
  ) : (
    <div data-testid="set-specimen" style={style}>{text}</div>
  );
}

/**
 * Equivalence-set view: the observed text drawn by the browser in every member font, stacked or overlaid.
 * Members have identical Latin letter outlines, so the letters cannot tell them apart; spacing can differ slightly. This shows both, with each
 * member's font name and licence. Specimens are a browser preview, not engine output.
 */
export function SetCompare({ result: r, backTo }: { result: RegionResult; backTo: string }) {
  const best = r.best ?? r.candidates[0];
  const [mode, setMode] = useState<"stacked" | "overlay">("stacked");
  if (!best) return null;
  const members = membersOf(best);
  const sizePx = Math.min(44, Math.max(20, best.params.size_px / baseDpr(r)));
  return (
    <div className="tt-cand flex min-h-screen w-full flex-col bg-white text-[#111317]" data-testid="set-compare">
      <header className="sticky top-0 z-30 flex h-12 w-full shrink-0 items-center justify-between border-b border-[#E4E6EB] bg-white px-5">
        <div className="flex min-w-0 items-center gap-3">
          <Link to={backTo} className="shrink-0 text-[12.5px] font-medium text-[#5C626E] transition-colors hover:text-[#111317]">← Result</Link>
          <span className="h-3.5 w-px shrink-0 bg-[#E4E6EB]"></span>
          <Link to="/" className="shrink-0 text-[15px] font-semibold tracking-[-0.03em]">TypeTrace</Link>
        </div>
        <div data-testid="matchup" className="truncate text-[14px] font-medium tracking-[-0.015em]">
          {members.length} designs, <em className="font-editorial text-[1.2em] font-normal italic text-[#5C626E]">one set of letters</em>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[920px] flex-1 px-6 py-8">
        <p className="font-mono-tab text-[10.5px] uppercase tracking-[0.08em] text-[#8A909C]">Equivalent set / {members.length} families</p>
        <h1 className="mt-2 text-[22px] font-semibold tracking-[-0.025em]">These fonts share one set of letter outlines.</h1>
        <p className="mt-2 max-w-[62ch] text-[13.5px] leading-[1.55] text-[#5C626E]">Their Latin letter outlines are identical, so the letters cannot separate them. Spacing tables can still differ (for example the width of a word space), which shows as a small shift in the overlay. The CSS lists all of them as a font stack.</p>
        <div className="mt-6 flex items-center gap-6 border-b border-[#E4E6EB]" role="tablist" aria-label="Layout">
          {(["stacked", "overlay"] as const).map((m) => (
            <button key={m} type="button" role="tab" aria-selected={mode === m} data-testid={`set-tab-${m}`} onClick={() => setMode(m)} className={`hairline-tab${mode === m ? " is-active" : ""}`}>{m === "stacked" ? "Stacked" : "Overlay"}</button>
          ))}
        </div>
        {mode === "stacked" ? (
          <ul className="divide-y divide-[#E4E6EB]" data-testid="set-members">
            {members.map((m) => (
              <li key={m.fontId} data-testid="set-member" className="grid grid-cols-1 gap-2 py-5 sm:grid-cols-[180px_1fr] sm:items-center sm:gap-6">
                <div className="min-w-0">
                  <div className="text-[13.5px] font-semibold">{m.name}</div>
                  <div className="font-mono-tab mt-0.5 text-[11px] text-[#5C626E]">{m.license ?? "licence n/a"}</div>
                </div>
                <div className="min-w-0 overflow-x-auto"><Specimen m={m} c={best} text={r.text} sizePx={sizePx} mode="stacked" /></div>
              </li>
            ))}
          </ul>
        ) : (
          <div className="py-8" data-testid="set-overlay">
            <div className="relative overflow-hidden border border-[#E4E6EB] p-6" style={{ height: sizePx * 1.25 + 48 }}>
              <div className="relative h-full">{members.map((m) => <Specimen key={m.fontId} m={m} c={best} text={r.text} sizePx={sizePx} mode="overlay" />)}</div>
            </div>
            <p className="font-mono-tab mt-3 text-[11px] text-[#5C626E]">{members.map((m) => m.name).join(" + ")} at {trim(best.params.size_px / baseDpr(r), 1)} px, each at 50% ink. Letter shapes coincide; any drift comes from spacing, such as word-space width.</p>
          </div>
        )}
        <p className="font-mono-tab mt-4 text-[10.5px] text-[#8A909C]">BROWSER PREVIEW / drawn from the engine's font files, not engine output</p>
      </main>
    </div>
  );
}
