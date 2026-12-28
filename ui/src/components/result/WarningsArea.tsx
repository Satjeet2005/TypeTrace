import { useState, type ReactNode } from "react";
import type { RegionResult, WarningCode } from "../../api/types";
import { DprControl } from "./DprControl";

interface Notice {
  key: string;
  label: string;
  text: string;
  action?: ReactNode;
}

const COPY: Partial<Record<WarningCode, { label: string; text: string }>> = {
  hinted_input: { label: "Linux-style rendering", text: "Letter spacing looks rounded to whole pixels, so values are approximate." },
  size_unresolvable: { label: "Size range only", text: "The text is too small to measure size exactly." },
  tracking_unresolvable: { label: "Letter spacing range only", text: "Too few or too small letters to measure spacing exactly." },
  degraded_image: { label: "Compressed image", text: "JPEG artefacts reduce accuracy." },
  measurement_unreliable: { label: "Measurement unreliable", text: "The fit is poor, so size and spacing are rough guesses." },
  thin_weight: { label: "Very thin strokes", text: "Thin weights are hard to measure at small sizes." },
};

/** Codes shown to the user, most consequential first. ``verdict_note`` is engine detail (shown as a tooltip). */
const ORDER: WarningCode[] = ["hinted_input", "measurement_unreliable", "low_ocr_confidence", "dpr_guessed", "dpr_assumed", "size_unresolvable", "tracking_unresolvable", "degraded_image", "thin_weight", "ocr_failed", "seed_disagreement"];

/** MISSING_SCREENS C: flush hairline notices under the specimen header, max 3 then "+N more". */
export function WarningsArea({ result, dpr, onDpr, onEditText, max = 3 }: { result: RegionResult; dpr: number; onDpr: (d: number) => void; onEditText?: () => void; max?: number }) {
  const [all, setAll] = useState(false);
  const items = [...result.warning_items];
  if (result.rendering_profile === "hinted_integer_advances" && !items.some((w) => w.code === "hinted_input")) {
    items.push({ code: "hinted_input", severity: "warn", text: "hinted integer glyph advances fit best" });
  }
  const notices: Notice[] = [];
  for (const code of ORDER) {
    const w = items.find((i) => i.code === code);
    if (!w) continue;
    if (code === "dpr_guessed") {
      const g = result.dpr_guess;
      notices.push({ key: code, label: `DPR guessed ${dpr}\u00d7${g ? ` (${g.width_px} px wide)` : ""}`, text: g && dpr === g.dpr ? `${g.reason.replace(/^\d+ px wide /, "")}. Check it.` : "Sizes depend on the screen's pixel density.", action: <DprControl value={dpr} onChange={onDpr} /> });
    } else if (code === "dpr_assumed") {
      notices.push({ key: code, label: `DPR assumed ${dpr}\u00d7`, text: "Sizes depend on the screen's pixel density.", action: <DprControl value={dpr} onChange={onDpr} /> });
    } else if (code === "low_ocr_confidence") {
      notices.push({ key: code, label: "Text may be misread", text: "Check the text; a wrong letter changes the match.", action: onEditText && <button type="button" onClick={onEditText} className="shrink-0 text-[12px] font-medium text-cobalt hover:text-ink">Edit text →</button> });
    } else {
      const c = COPY[code];
      notices.push({ key: code, label: c?.label ?? code.replace(/_/g, " "), text: c?.text ?? w.text });
    }
  }
  if (notices.length === 0) return null;
  const shown = all ? notices : notices.slice(0, max);
  return (
    <section aria-label="Warnings" data-testid="warnings" className="border-y border-hairline">
      <ul className="divide-y divide-subtle">
        {shown.map((n) => (
          <li key={n.key} data-warning={n.key} className="flex items-start justify-between gap-3 py-2">
            <div className="min-w-0 text-[12.5px] leading-snug">
              <span aria-hidden className="mr-1 font-mono-tab text-amber-text">§</span>
              <strong className="font-semibold text-ink">{n.label}</strong>
              <span className="ml-1.5 text-ink-2">{n.text}</span>
            </div>
            {n.action}
          </li>
        ))}
      </ul>
      {notices.length > max && !all && (
        <button type="button" onClick={() => setAll(true)} className="mb-1.5 text-[12px] font-medium text-cobalt hover:text-ink">+{notices.length - max} more</button>
      )}
    </section>
  );
}
