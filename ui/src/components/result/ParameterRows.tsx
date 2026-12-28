import type { RegionResult } from "../../api/types";
import { baseDpr, cssValues, em, num, trim } from "../../lib/format";

const Row = ({ label, value, note, dim, children }: { label: string; value: string; note?: string; dim?: boolean; children?: React.ReactNode }) => (
  <div className="py-1">
    <div className="flex min-h-7 items-center justify-between gap-3 text-[13px]">
      <span className="text-ink-2">{label}</span>
      <div className="flex flex-wrap items-baseline justify-end gap-x-2.5">
        <span className={`font-mono-tab text-[12px] ${dim ? "text-ink-3" : "text-ink"}`}>{value}</span>
        {note && <span className="font-mono-tab text-[11px] text-ink-3">{note}</span>}
      </div>
    </div>
    {children}
  </div>
);

const Marginalia = ({ children }: { children: string }) => (
  <p className="mb-1 text-[11.5px] leading-snug text-ink-2"><span aria-hidden className="mr-1 font-mono-tab text-amber-text">§</span>{children}</p>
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
      <Row label="Weight" value={`CSS ${v.weight}`} note={w != null ? `wght ${v.weightExact}` : "static"} />
      <div onMouseEnter={() => onHover?.("size")} onMouseLeave={() => onHover?.(null)}>
        <Row label="Size" value={`${trim(v.sizePx, 2)} px`} note={sizeNote} dim={sizeBad || unreliable}>
          {unreliable && <Marginalia>Measurement unreliable: the fit is poor, so this value may be well off.</Marginalia>}
          {sizeBad && <Marginalia>Too small to measure exactly. Any value in this range looks the same.</Marginalia>}
        </Row>
      </div>
      <div onMouseEnter={() => onHover?.("tracking")} onMouseLeave={() => onHover?.(null)}>
        {tr || unreliable ? (
          <Row label="Letter spacing" value={em(v.letterSpacingEm)} note={trackNote} dim={trackBad || unreliable}>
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
