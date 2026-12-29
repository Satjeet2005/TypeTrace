import type { ReactNode } from "react";

export interface Metric {
  label: string;
  value: ReactNode;
  tone?: "ink" | "match" | "amber" | "neutral";
  mark?: string;
  title?: string;
}

const TONE = { ink: "text-ink", match: "text-match", amber: "text-amber-text", neutral: "text-neutral" } as const;

/** Three-column hairline plate (MISSING_SCREENS A1-A4). Values come from the caller's API fields. */
export function MetricPlate({ metrics }: { metrics: [Metric, Metric, Metric] }) {
  return (
    <div className="mt-2.5 grid grid-cols-3 divide-x divide-hairline border-y border-hairline" data-testid="metric-plate">
      {metrics.map((m, i) => (
        <div key={m.label} className={i === 0 ? "py-2 pr-2" : i === 1 ? "px-2.5 py-2" : "py-2 pl-2.5"} title={m.title}>
          <div className="font-mono-tab text-[9.5px] uppercase tracking-[0.06em] text-ink-3">{m.label}</div>
          <div className="font-mono-tab mt-0.5 text-[12.5px] font-semibold text-ink">
            {m.mark && <span aria-hidden className={`mr-0.5 ${TONE[m.tone ?? "ink"]}`}>{m.mark}</span>}
            <span className={m.mark ? "" : m.tone ? TONE[m.tone] : ""}>{m.value}</span>
          </div>
        </div>
      ))}
    </div>
  );
}
