import type { RegionResult } from "../../api/types";
import { displayName, num } from "../../lib/format";
import { FontName } from "../verdict/FontName";
import { LicenseTag } from "../verdict/LicenseTag";

/** Ranked candidates (framed index stamps); real licence strings and residuals from the API. */
export function CandidateList({ result, onCompare }: { result: RegionResult; onCompare?: (rank: number) => void }) {
  return (
    <ul className="divide-y divide-subtle" data-testid="candidates">
      {result.candidates.slice(0, 5).map((c, i) => (
        <li key={c.font_id} className="group flex items-center gap-2.5 py-1.5">
          <span className="font-mono-tab flex h-5 w-6 items-center justify-center rounded-[2px] border border-hairline text-[10px] text-ink-2">{String(i + 1).padStart(2, "0")}</span>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <FontName fontId={c.font_id} name={displayName(c)} className="truncate text-[13.5px] font-medium text-ink" />
              <LicenseTag license={c.license} />
            </div>
            <div className="font-mono-tab text-[10.5px] text-ink-3">{c.style}{c.params.weight != null ? ` / wght ${Math.round(c.params.weight)}` : ""}</div>
          </div>
          <span className="font-mono-tab text-[11.5px] text-ink-2">{num(c.d_score, 3)}</span>
          {i > 0 && onCompare && (
            <button type="button" onClick={() => onCompare(i)} className="text-[12px] font-medium text-cobalt opacity-0 transition-opacity group-hover:opacity-100 focus:opacity-100">Compare →</button>
          )}
        </li>
      ))}
    </ul>
  );
}
