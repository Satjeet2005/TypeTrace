import type { Candidate, RegionResult } from "../../api/types";
import { displayName, num, signed, weightName } from "../../lib/format";
import { isLikelyMatch, rivals, tierText } from "../../lib/tiers";
import { DisambiguationStrip } from "./DisambiguationStrip";
import { FontName } from "./FontName";
import { LicenseTag } from "./LicenseTag";
import { MetricPlate } from "./MetricPlate";

interface Props {
  result: RegionResult;
  onOpenCompare?: () => void;
  /** Unknown: the user chose "use the closest open alternative" (shows its CSS in the code card). */
  alternativeChosen?: boolean;
  onChooseAlternative?: () => void;
}

const Stamp = ({ left, right, tone = "text-ink-3" }: { left: string; right?: React.ReactNode; tone?: string }) => (
  <div className={`font-mono-tab flex items-center justify-between text-[10px] uppercase tracking-[0.08em] ${tone}`}>
    <span data-testid="verdict-stamp">{left}</span>
    {right}
  </div>
);
const Explain = ({ children }: { children: React.ReactNode }) => (
  <p className="mt-2.5 text-[13px] leading-[1.5] text-ink-2" data-testid="verdict-explain">{children}</p>
);
const residual = (c: Candidate) => num(c.d_score, 3);

/** A1 Match. */
function MatchHeader({ result: r }: Props) {
  const b = r.best;
  if (!b) return null;
  return (
    <div data-verdict="match">
      <Stamp left="SPECIMEN MATCH" right={<LicenseTag license={b.license} />} />
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <FontName fontId={b.font_id} name={displayName(b)} className="text-[28px] font-semibold leading-none tracking-[-0.03em] text-ink" />
        {b.params.weight != null && (
          <span className="font-mono-tab text-[12px] text-ink-2">{weightName(b.params.weight)} <strong className="font-semibold text-ink">{Math.round(b.params.weight)}</strong></span>
        )}
      </div>
      <MetricPlate metrics={[
        { label: "Verdict", value: "Match", mark: "\u2713", tone: "match" },
        { label: "Residual", value: residual(b) },
        { label: "Margin", value: b.margin_to_next == null ? "\u2014" : signed(b.margin_to_next), tone: b.margin_to_next == null ? "ink" : "match" },
      ]} />
    </div>
  );
}

/** A2 Equivalent set: one design drawn by several families with identical outlines (members of one engine group). */
function EquivalentHeader({ result: r, onOpenCompare }: Props) {
  const b = r.best;
  if (!b) return null;
  // identical-outline families of the best design, plus near-duplicate designs the engine put in the set
  const near = r.candidates.filter((c) => c.in_equivalent_set && c.group !== b.group).map(displayName);
  const members = [...new Set([...(b.members.length ? b.members : [displayName(b)]), ...near])];
  return (
    <div data-verdict="equivalent_set">
      <Stamp left="EQUIVALENT SET" right={<span className="font-semibold text-[#0062E6]">{members.length} FAMILIES</span>} />
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <h1 className="text-[24px] font-semibold leading-none tracking-[-0.025em] text-ink">Equivalent <em className="font-editorial text-[1.18em] font-normal italic">set</em></h1>
        {members.length > 1 && (
          <button type="button" data-testid="compare-set" onClick={onOpenCompare} className="font-mono-tab cursor-pointer text-[11px] font-medium text-[#0062E6] transition-colors hover:text-ink">Compare the set →</button>
        )}
      </div>
      <details open={members.length <= 4} className="mt-2.5 border-t border-hairline" data-testid="equivalent-members">
        <summary className="cursor-pointer py-1.5 text-[12.5px] font-medium text-cobalt hover:text-ink">Show the {members.length} families</summary>
        <ul className="max-h-48 divide-y divide-subtle overflow-y-auto">
          {members.map((m) => (
            <li key={m} className="flex items-baseline justify-between gap-2 py-2">
              <span className="flex min-w-0 items-baseline gap-2">
                {m === displayName(b) ? <FontName fontId={b.font_id} name={m} className="truncate text-[18px] font-semibold leading-tight tracking-[-0.02em] text-ink" /> : <span className="truncate text-[18px] font-semibold leading-tight tracking-[-0.02em] text-ink">{m}</span>}
                <LicenseTag license={b.license} />
              </span>
              {m === displayName(b) && <span className="font-mono-tab shrink-0 text-[12px] text-ink-2">{residual(b)}</span>}
            </li>
          ))}
        </ul>
      </details>
      <MetricPlate metrics={[
        { label: "Verdict", value: "Equivalent", mark: "=", tone: "ink" },
        { label: "Residual", value: residual(b) },
        { label: "Families", value: members.length },
      ]} />
      <Explain>{members.length} families draw these letters with identical or near-identical outlines, so the screenshot cannot tell them apart. Any of them reproduces it.</Explain>
      <DisambiguationStrip chars={r.disambiguating_chars} onOpen={onOpenCompare} />
    </div>
  );
}

/** A3 Approximate: "Likely match" (no rival design within equivalent_delta) or "Best guess: one of these". */
function ApproximateHeader({ result: r, onOpenCompare }: Props) {
  const b = r.best;
  if (!b) return null;
  const likely = isLikelyMatch(r);
  const set = rivals(r);
  const measured = tierText(likely ? "likely_match" : "best_guess");
  return (
    <div data-verdict="approximate" data-tier={likely ? "likely_match" : "best_guess"}>
      <Stamp tone="text-[#B45309]" left={likely ? "LIKELY MATCH" : "BEST GUESS"} right={<LicenseTag license={b.license} />} />
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <FontName fontId={b.font_id} name={displayName(b)} className="text-[28px] font-semibold leading-none tracking-[-0.03em] text-ink" />
        {b.params.weight != null && (
          <span className="font-mono-tab text-[12px] text-ink-2">{weightName(b.params.weight)} <strong className="font-semibold text-ink">{Math.round(b.params.weight)}</strong></span>
        )}
      </div>
      <MetricPlate metrics={[
        { label: "Verdict", value: likely ? "Likely match" : "Best guess", mark: "\u2248", tone: "amber" },
        { label: "Residual", value: residual(b) },
        { label: "Margin", value: b.margin_to_next == null ? "\u2014" : signed(b.margin_to_next) },
      ]} />
      {likely ? (
        <Explain>Likely match: {displayName(b)}. No other font in the index fits as well, but the fit is less certain, so treat the family as likely rather than confirmed.{measured ? <> Measured precision of this tier on held-out lines: <span data-testid="tier-precision">{measured}</span>.</> : null}</Explain>
      ) : (
        <>
          <Explain>Best guess: one of these. {set.length + 1} designs fit the screenshot about equally well, so the data cannot choose between them.{measured ? <> Measured precision of the first choice in this tier: <span data-testid="tier-precision">{measured}</span>.</> : null}</Explain>
          <ul data-testid="best-guess-set" className="mt-2 divide-y divide-subtle border-t border-hairline">
            {[b, ...set].map((c) => (
              <li key={c.group} className="flex items-baseline justify-between gap-2 py-1.5 text-[13px] text-ink">
                <span className="truncate font-medium">{displayName(c)}</span>
                <span className="font-mono-tab text-[11px] text-ink-2">{residual(c)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <DisambiguationStrip chars={r.disambiguating_chars} onOpen={onOpenCompare} />
    </div>
  );
}

/** A4 Unknown. */
function UnknownHeader({ result: r, alternativeChosen, onChooseAlternative }: Props) {
  const b = r.best;
  const n = r.index_families;
  return (
    <div data-verdict="unknown">
      <Stamp tone="text-[#6B7280]" left="NOT IN INDEX" right={n != null ? <span className="text-ink-3">{n} FAMILIES</span> : undefined} />
      <h1 className="mt-1 text-[24px] font-semibold leading-none tracking-[-0.025em] text-ink">Font not <em className="font-editorial text-[1.18em] font-normal italic">found</em></h1>
      {b && (
        <div className="mt-2.5 flex items-center justify-between gap-2 border-y border-hairline py-1.5">
          <span className="text-[12.5px] text-ink-2">Closest open alternative</span>
          <span className="flex min-w-0 items-center gap-2">
            <FontName fontId={b.font_id} name={displayName(b)} className="truncate text-[16px] text-ink" />
            <LicenseTag license={b.license} />
          </span>
        </div>
      )}
      <MetricPlate metrics={[
        { label: "Verdict", value: "Unknown", mark: "\u00d7", tone: "neutral" },
        { label: "Residual", value: b ? residual(b) : "\u2014" },
        { label: "Index", value: n == null ? "\u2014" : `${n} families` },
      ]} />
      <Explain>
        {n == null ? "This font isn't one of the open-licence families TypeTrace knows." : `This font isn't one of the ${n} open-licence families TypeTrace knows.`} It may be a commercial or custom font.
      </Explain>
      <ol className="mt-2 divide-y divide-subtle border-y border-hairline text-[13px]" data-testid="unknown-next-steps">
        <li>
          <button type="button" onClick={onChooseAlternative} aria-pressed={alternativeChosen} className="flex w-full items-center justify-between py-1.5 text-left text-cobalt hover:text-ink">
            <span>Use the closest open alternative</span>
            <span aria-hidden>{alternativeChosen ? "\u2713" : "\u2192"}</span>
          </button>
        </li>
      </ol>
    </div>
  );
}

/** Specimen header: one component per verdict so each can be replaced by its final design. */
export function VerdictHeader(props: Props) {
  switch (props.result.verdict) {
    case "match":
      return <MatchHeader {...props} />;
    case "equivalent_set":
      return <EquivalentHeader {...props} />;
    case "approximate":
      return <ApproximateHeader {...props} />;
    case "unknown":
      return <UnknownHeader {...props} />;
  }
}
