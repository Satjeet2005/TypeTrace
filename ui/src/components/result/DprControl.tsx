/** 1x / 2x / 3x segmented control (DESIGN 4: DPR strip control, now inside the DPR warning). */
export function DprControl({ value, onChange }: { value: number; onChange: (dpr: number) => void }) {
  return (
    <div role="group" aria-label="Device pixel ratio" className="flex shrink-0 items-center rounded-[4px] border border-strong bg-panel p-0.5">
      {[1, 2, 3].map((d) => (
        <button key={d} type="button" aria-pressed={value === d} data-dpr={d} onClick={() => onChange(d)}
          className={`font-mono-tab cursor-pointer rounded-[3px] px-2 py-0.5 text-[11px] transition-colors ${value === d ? "bg-ink text-white" : "text-ink-2 hover:text-ink"}`}>
          {d}×
        </button>
      ))}
    </div>
  );
}
