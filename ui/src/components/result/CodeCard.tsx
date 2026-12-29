import { useEffect, useMemo, useState } from "react";
import type { Candidate, RegionResult } from "../../api/types";
import { cssValues, snippet, type SnippetFormat } from "../../lib/format";
import { useToast } from "../chrome/Toast";

const FORMATS: SnippetFormat[] = ["CSS", "rem", "Tailwind", "JSON"];

/** Syntax-colour one line: `prop: value;` (CSS/rem), comments, JSON/Tailwind as plain text. */
function Line({ text, fmt }: { text: string; fmt: SnippetFormat }) {
  if (text.startsWith("/*") || text.startsWith("//")) return <div className="syn-punct">{text}</div>;
  const m = fmt === "CSS" || fmt === "rem" ? /^([\w-]+):\s*(.*?);?$/.exec(text) : null;
  if (!m) return <div className="syn-val">{text}</div>;
  const val = m[2] ?? "";
  return (
    <div>
      <span className="syn-prop">{m[1]}</span><span className="syn-punct">: </span>
      <span className={val.startsWith("'") || val.startsWith('"') ? "syn-str" : "syn-val"}>{val}</span><span className="syn-punct">;</span>
    </div>
  );
}

/** CSS / rem / Tailwind / JSON tabs + Copy. Values are derived from engine fields (size_px / dpr). */
export function CodeCard({ result, dpr, useAlternative, copyKey, pick }: { result: RegionResult; dpr: number; useAlternative?: boolean; copyKey?: number; pick?: Candidate | null }) {
  const [fmt, setFmt] = useState<SnippetFormat>("CSS");
  const toast = useToast();
  const v = cssValues(result, dpr, useAlternative, pick);
  const text = useMemo(() => (v ? snippet(result, v, fmt) : ""), [result, v, fmt]);
  const copy = () => {
    void navigator.clipboard?.writeText(text);
    toast(`${fmt} copied`);
  };
  useEffect(() => {
    if (copyKey) copy();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [copyKey]);
  return (
    <div className="overflow-hidden rounded-[6px] border border-hairline bg-panel" data-testid="code-card">
      <div className="flex items-center justify-between border-b border-hairline bg-white px-2.5 py-2">
        <div role="tablist" aria-label="Output format" className="flex items-center gap-1">
          {FORMATS.map((f) => (
            <button key={f} role="tab" type="button" aria-selected={fmt === f} onClick={() => setFmt(f)}
              className={`font-mono-tab cursor-pointer rounded-[3px] px-2 py-0.5 text-[11px] font-medium transition-colors ${fmt === f ? "bg-ink text-white" : "text-ink-2 hover:text-ink"}`}>{f}</button>
          ))}
        </div>
        <button type="button" onClick={copy} title="Copy snippet (C)" className="pill-glossy rounded-full px-3.5 py-1 text-[11.5px] font-semibold tracking-[-0.01em]">Copy</button>
      </div>
      {pick && pick.font_id !== result.best?.font_id && (
        <p data-testid="user-selected" className="font-mono-tab border-b border-hairline bg-white px-3 py-1.5 text-[11px] text-ink-2">User-selected: {pick.canonical_family || pick.family} (engine best: {result.best?.canonical_family || result.best?.family})</p>
      )}
      <pre className="font-mono-tab m-0 select-text overflow-x-auto p-3 text-[12px] leading-[1.6]" data-testid="code-output">
        {text.split("\n").map((l, i) => <Line key={i} text={l} fmt={fmt} />)}
      </pre>
    </div>
  );
}
