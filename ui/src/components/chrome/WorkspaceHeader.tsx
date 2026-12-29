import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";

/** Workspace bar (DESIGN 4.1 C): 48 px, sky-wash edges, active nav underline. */
export function WorkspaceHeader({ stamp, back, children, readOnly = false, resultTo }: { stamp: string; back?: { to: string; label: string }; children?: ReactNode; readOnly?: boolean; resultTo?: string }) {
  const path = useLocation().pathname;
  const inCompare = path.startsWith("/compare");
  const inDev = path.startsWith("/developers");
  return (
    <header className="relative z-30 flex h-12 w-full shrink-0 items-center justify-between overflow-hidden border-b border-hairline bg-white px-5">
      <div aria-hidden className="pointer-events-none absolute inset-0" style={{ background: "linear-gradient(90deg, var(--sky-wash) 0%, transparent 34%, transparent 66%, var(--sky-wash) 100%)" }} />
      <div className="relative z-10 flex min-w-0 items-center gap-3">
        {back && !readOnly && (
          <>
            <Link to={back.to} className="shrink-0 text-[12.5px] font-medium text-ink-2 hover:text-ink">{back.label}</Link>
            <span className="h-3.5 w-px shrink-0 bg-hairline" />
          </>
        )}
        <Link to="/upload" className="shrink-0 text-[15px] font-semibold tracking-[-0.03em] text-ink">TypeTrace</Link>
        <span className={`h-3.5 w-px shrink-0 bg-hairline ${readOnly ? "" : "hidden sm:inline-block"}`} />
        <span className={`font-mono-tab truncate text-[10.5px] uppercase tracking-[0.08em] text-ink-3 ${readOnly ? "" : "hidden sm:inline"}`}>{readOnly ? "READ-ONLY" : stamp}</span>
      </div>
      <nav aria-label="Primary" className="relative z-10 flex h-full shrink-0 items-center gap-5 text-[13px] font-medium">
        {(readOnly ? ([[resultTo ?? "/upload", "Result", !inCompare], ["/compare", "Compare", inCompare]] as const) : ([["/upload", "Analyse", !inCompare && !inDev], ["/compare", "Compare", inCompare], ["/developers", "Developers", inDev]] as const)).map(([to, label, on]) => (
          <Link key={to} to={to} aria-current={on ? "page" : undefined} className={`relative h-full items-center ${to === "/developers" || (children && !readOnly) ? "hidden sm:flex" : "flex"} ${on ? "text-ink" : "text-ink-3 hover:text-ink"}`}>
            {label}
            {on && <span className="absolute inset-x-0 bottom-0 h-[1.5px] bg-ink" />}
          </Link>
        ))}
        {children}
      </nav>
    </header>
  );
}
