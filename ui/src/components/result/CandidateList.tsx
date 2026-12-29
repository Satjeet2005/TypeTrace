import type { RegionResult } from "../../api/types";
import { displayName, num } from "../../lib/format";
import { FontName } from "../verdict/FontName";
import { LicenseTag } from "../verdict/LicenseTag";

/** Ranked candidates (framed index stamps); real licence strings and residuals from the API. */
export function CandidateList({ result, onCompare }: { result: RegionResult; onCompare?: (rank: number) => void }) {
  return (
    <ul className="divide-y divide-[#F0F1F4]" data-testid="candidates">
      {result.candidates.slice(0, 5).map((c, i) => {
        const first = i === 0;
        const tone = first && result.verdict === "match" ? "#0E9F6E" : c.in_equivalent_set ? "#0062E6" : "#5C626E";
        return (
          <li key={c.font_id} className={`group -mx-1.5 flex h-8 items-center justify-between px-1.5 text-[13px] transition-colors duration-150 ${first ? "bg-[#FAFAFA]" : "hover:bg-[#FAFAFA]"}`}>
            <div className="flex min-w-0 items-center gap-2">
              <span className={`font-mono-tab flex h-4 min-w-[20px] items-center justify-center rounded-[2px] border bg-white px-1 text-[9.5px] ${first ? "border-strong font-semibold text-ink" : "border-hairline font-medium text-ink-2"}`}>{String(i + 1).padStart(2, "0")}</span>
              <FontName fontId={c.font_id} name={displayName(c)} className={`truncate text-ink ${first ? "font-semibold" : "font-medium"}`} />
              <LicenseTag license={c.license} />
            </div>
            <div className="flex items-center gap-2.5">
              {i > 0 && onCompare && (
                <button type="button" onClick={() => onCompare(i)} className="font-mono-tab cursor-pointer text-[10.5px] font-medium text-[#0062E6] opacity-0 transition-opacity hover:text-ink focus:opacity-100 group-hover:opacity-100">Compare →</button>
              )}
              <span className={`font-mono-tab text-[12px] ${first ? "font-semibold" : ""}`} style={{ color: tone }} title={`${c.style}${c.params.weight != null ? ` / wght ${Math.round(c.params.weight)}` : ""}`}>{num(c.d_score, 3)}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
