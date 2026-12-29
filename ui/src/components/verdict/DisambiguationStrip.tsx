/** "A sample containing a G R t 1 would separate them." Clicking opens N-way candidate compare. */
export function DisambiguationStrip({ chars, onOpen }: { chars: string[]; onOpen?: () => void }) {
  if (chars.length === 0) return null;
  return (
    <button type="button" onClick={onOpen} data-testid="disambiguation-strip" className="mt-2.5 flex w-full flex-wrap items-center gap-1.5 text-left text-[12.5px] text-ink-2 hover:text-ink">
      <span>A sample containing</span>
      {chars.map((c) => (
        <kbd key={c} className="font-mono-tab rounded-[4px] border border-strong bg-white px-1.5 py-0.5 text-[11.5px] text-ink shadow-[0_1px_0_rgba(17,19,23,0.06)]">{c}</kbd>
      ))}
      <span>would separate them.</span>
    </button>
  );
}
