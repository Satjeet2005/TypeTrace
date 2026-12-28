import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../api/client";

/** Where specimen fonts come from. Default: the engine's own font file (open licences only). */
export const FontUrlContext = createContext<(fontId: string) => string>(api.fontUrl);

const loaded = new Map<string, Promise<string | null>>();

/** Load the matched font and return a CSS family name for it (``null`` until/unless loaded). */
export function useFontFace(fontId: string | undefined): string | null {
  const url = useContext(FontUrlContext);
  const [family, setFamily] = useState<string | null>(null);
  useEffect(() => {
    if (!fontId) return;
    let live = true;
    const name = `tt-${fontId.replace(/[^a-z0-9]/gi, "-")}`;
    let p = loaded.get(name);
    if (!p) {
      const face = new FontFace(name, `url(${JSON.stringify(url(fontId))})`, { weight: "100 900" });
      p = face.load().then((f) => (document.fonts.add(f), name), () => null);
      loaded.set(name, p);
    }
    void p.then((n) => live && setFamily(n));
    return () => {
      live = false;
    };
  }, [fontId, url]);
  return family;
}
