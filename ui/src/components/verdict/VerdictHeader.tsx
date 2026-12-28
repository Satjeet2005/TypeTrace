import type { Candidate, RegionResult } from "../../api/types";
import { displayName, num, signed, weightName } from "../../lib/format";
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

const Stamp = ({ left, right }: { left: string; right?: React.ReactNode }) => (
  <div className="font-mono-tab flex items-center justify-between text-[10px] uppercase tracking-[0.08em] text-ink-3">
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
        { label: "Match", value: "Match", mark: "\u2713", tone: "match" },
        { label: "Residual", value: residual(b) },
        { label: "Margin", value: b.margin_to_next == null ? "\u2014" : signed(b.margin_to_next), tone: b.margin_to_next == null ? "ink" : "match" },
      ]} />
    </div>
  );
}

/** A2 Equivalent set: one design drawn by several families with identical outlines. */
function EquivalentHeader({ result: r, onOpenCompare }: Props) {
  const b = r.best;
  if (!b) return null;
  const members = b.members.length ? b.members : [displayName(b)];
  const others = members.filter((m) => m !== displayName(b));
  return (
    <div data-verdict="equivalent_set">
      <Stamp left="SPECIMEN SET" right={<LicenseTag license={b.license} />} />
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <FontName fontId={b.font_id} name={displayName(b)} className="text-[28px] font-semibold leading-none tracking-[-0.03em] text-ink" />
        {b.params.weight != null && (
          <span className="font-mono-tab text-[12px] text-ink-2">{weightName(b.params.weight)} <strong className="font-semibold text-ink">{Math.round(b.params.weight)}</strong></span>
        )}
      </div>
      <MetricPlate metrics={[
        { label: "Equivalent", value: "Equivalent", mark: "=", tone: "ink" },
        { label: "Residual", value: residual(b) },
        { label: "Families", value: members.length },
      ]} />
      <Explain>{members.length} families draw these letters with identical outlines, so the screenshot cannot tell them apart. Any of them reproduces it.</Explain>
      {others.length > 0 && (
        <details className="mt-2 border-y border-hairline py-1.5" data-testid="equivalent-members">
          <summary className="cursor-pointer text-[12.5px] font-medium text-cobalt hover:text-ink">Show the {members.length} families</summary>
          <ul className="mt-1.5 max-h-40 divide-y divide-subtle overflow-y-auto text-[13px] text-ink-2">
            {members.map((m) => <li key={m} className="py-1">{m}{m === displayName(b) ? <span className="font-mono-tab ml-2 text-[10px] uppercase tracking-[0.08em] text-ink-3">shown</span> : null}</li>)}
          </ul>
        </details>
      )}
      <DisambiguationStrip chars={r.disambiguating_chars} onOpen={onOpenCompare} />
    </div>
  );
}

/** A3 Approximate. */
function ApproximateHeader({ result: r }: Props) {
  const b = r.best;
  if (!b) return null;
  return (
    <div data-verdict="approximate">
      <Stamp left="CLOSEST REPRODUCIBLE" right={<LicenseTag license={b.license} />} />
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <FontName fontId={b.font_id} name={displayName(b)} className="text-[28px] font-semibold leading-none tracking-[-0.03em] text-ink" />
        {b.params.weight != null && (
          <span className="font-mono-tab text-[12px] text-ink-2">{weightName(b.params.weight)} <strong className="font-semibold text-ink">{Math.round(b.params.weight)}</strong></span>
        )}
      </div>
      <MetricPlate metrics={[
        { label: "Approximate", value: "Approximate", mark: "\u2248", tone: "amber" },
        { label: "Residual", value: residual(b) },
        { label: "Margin", value: b.margin_to_next == null ? "\u2014" : signed(b.margin_to_next) },
      ]} />
      <Explain>Best guess: {displayName(b)}. The fit is less certain, so treat the family as likely rather than confirmed. This is the closest font that reproduces the screenshot.</Explain>
    </div>
  );
}

/** A4 Unknown. */
function UnknownHeader({ result: r, alternativeChosen, onChooseAlternative }: Props) {
  const b = r.best;
  const n = r.index_families;
  return (
    <div data-verdict="unknown">
      <Stamp left="NOT IN INDEX" />
      <h1 className="mt-1 text-[28px] font-semibold leading-none tracking-[-0.03em] text-ink">Font not <em className="font-editorial text-[1.14em] font-normal italic tracking-[-0.01em]">found</em></h1>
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
        { label: "Unknown", value: "Unknown", mark: "\u00d7", tone: "neutral" },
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
