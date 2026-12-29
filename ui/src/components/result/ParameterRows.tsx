import type { RegionResult } from "../../api/types";
import { baseDpr, cssValues, num, trim, weightName } from "../../lib/format";

const Row = ({ label, value, note, dim, children, guide, onHover }: { label: string; value: string; note?: string; dim?: boolean; children?: React.ReactNode; guide?: "size" | "tracking" | "weight"; onHover?: (p: "size" | "tracking" | null) => void }) => (
  <div data-param-guide={guide} className={`py-2 ${guide ? "-mx-1.5 rounded-[3px] px-1.5 transition-colors hover:bg-[#FAFAFA]" : ""}`}
    onMouseEnter={guide === "size" || guide === "tracking" ? () => onHover?.(guide) : undefined} onMouseLeave={guide === "size" || guide === "tracking" ? () => onHover?.(null) : undefined}>
    <div className="grid grid-cols-[104px_1fr_auto] items-baseline gap-2">
      <span className="text-[13px] text-ink-2">{label}</span>
      <span className={`font-mono-tab text-[13px] ${dim ? "text-ink-3" : "font-medium text-ink"}`}>{value}</span>
      <span className="font-mono-tab text-right text-[11.5px] text-ink-3">{note}</span>
    </div>
    {children}
  </div>
);

const Marginalia = ({ children }: { children: string }) => (
  <p className="mt-1 text-[11px] leading-snug text-ink-2"><span aria-hidden className="mr-1 font-mono-tab text-amber-text">§</span>{children}</p>
);

/** MISSING_SCREENS B: value, optional range, unresolvable flag. No invented confidence percentages. */
export function ParameterRows({ result: r, dpr, onHover }: { result: RegionResult; dpr: number; onHover?: (p: "size" | "tracking" | null) => void }) {
  const v = cssValues(r, dpr);
  if (!v || !r.best) return null;
  const unreliable = r.warning_items.some((w) => w.code === "measurement_unreliable");
  const sizeBad = r.warning_items.some((w) => w.code === "size_unresolvable");
  const trackBad = r.warning_items.some((w) => w.code === "tracking_unresolvable");
  // the engine's range is for the fitted DPR; rescale if the user changed DPR
  const k = baseDpr(r) / dpr;
  const sr = r.size_css_range;
  const tr = r.tracking_em_range;
  const sizeNote = sr ? `${trim(sr[0] * k, 2)} to ${trim(sr[1] * k, 2)}` : undefined;
  const trackNote = tr ? `${num(tr[0], 3)} to ${num(tr[1], 3)}` : undefined;
  const w = r.best.params.weight;
  return (
    <div className="divide-y divide-subtle" data-testid="parameters">
      <Row label="Weight" guide="weight" value={`${v.weight}`} note={w != null ? `wght ${v.weightExact}` : weightName(v.weightExact).toLowerCase()} />
      <div>
        <Row label="Size" guide="size" onHover={onHover} value={`${trim(v.sizePx, 2)} px`} note={sizeNote} dim={sizeBad || unreliable}>
          {unreliable && <Marginalia>Measurement unreliable: the fit is poor, so this value may be well off.</Marginalia>}
          {sizeBad && <Marginalia>Too small to measure exactly. Any value in this range looks the same.</Marginalia>}
        </Row>
      </div>
      <div>
        {tr || unreliable ? (
          <Row label="Letter spacing" guide="tracking" onHover={onHover} value={Math.abs(v.letterSpacingEm) < 0.0005 ? "0.000 em" : `${v.letterSpacingEm > 0 ? "+" : "\u2212"}${num(Math.abs(v.letterSpacingEm), 3)} em`} note={trackNote} dim={trackBad || unreliable}>
            {unreliable && <Marginalia>Measurement unreliable: the fit is poor, so this value may be well off.</Marginalia>}
            {trackBad && <Marginalia>Too small to measure exactly. Any value in this range looks the same.</Marginalia>}
          </Row>
        ) : (
          <Row label="Letter spacing" value="—" note="one letter only" dim />
        )}
      </div>
      <Row label="Line height" value="—" note="one line only" dim />
    </div>
  );
}
