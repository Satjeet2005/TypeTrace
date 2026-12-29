import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { AnalyzeBody, DetectResponse } from "../api/types";

export type Prior = "auto" | "mac_win" | "linux";

/** One analysis session: what the user uploaded and the options chosen. Nothing engine-derived beyond /v1/detect. */
export interface Session {
  file: File | null;
  imageUrl: string | null;
  detect: DetectResponse | null;
  knownText: string;
  dpr: string; // "" = Auto
  prior: Prior;
  /** The request the Analyse route runs (built by Upload or Region select). */
  body: AnalyzeBody | null;
  /** Candidate the user chose on the proof sheet, by `${analysisId}:${region}` -> font_id (client-side only). */
  picks: Record<string, string>;
  /** "Continue anyway" on the too-small notice: include lines under min_text_px (unreliable results). */
  includeSmall: boolean;
  /** An analysis the user sent to the background ("Run in background"): the engine keeps running it; the app polls it. */
  background: { id: string; name: string; body: AnalyzeBody; status: "running" | "done" | "error"; message?: string } | null;
}

const EMPTY: Session = { file: null, imageUrl: null, detect: null, knownText: "", dpr: "", prior: "auto", body: null, picks: {}, includeSmall: false, background: null };

const Ctx = createContext<{ session: Session; set: (s: Partial<Session>) => void }>({ session: EMPTY, set: () => {} });
export const useSession = () => useContext(Ctx);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>(EMPTY);
  const value = useMemo(() => ({ session, set: (p: Partial<Session>) => setSession((s) => ({ ...s, ...p })) }), [session]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
