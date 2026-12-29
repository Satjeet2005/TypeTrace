/** 2 px-radius licence tag; the real licence string from the API (OFL / Apache / UFL). */
export function LicenseTag({ license }: { license: string | null | undefined }) {
  if (!license) return null;
  const short = license.replace(/-\d.*$/, "");
  return (
    <span title={license} className="rounded-[2px] border border-hairline px-1.5 py-0.5 font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-2">
      {short}
    </span>
  );
}
