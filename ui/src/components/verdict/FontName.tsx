import { useFontFace } from "../../lib/useFontFace";

/** A font name set in its own face (loaded from the engine's font file; label only, not evidence). */
export function FontName({ fontId, name, weight, className = "", style }: { fontId: string; name: string; weight?: number | null; className?: string; style?: React.CSSProperties }) {
  const family = useFontFace(fontId);
  return (
    <span className={className} style={{ fontFamily: family ? `"${family}", var(--font-sans)` : undefined, fontWeight: weight ?? undefined, ...style }}>
      {name}
    </span>
  );
}
