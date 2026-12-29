/** Ruler ticks in image pixels: a "nice" step so labels sit >= 60 screen px apart; `pos` is in ruler pixels. */
export function ticks(lengthPx: number, scale: number, offset: number, span: number): { v: number; pos: number }[] {
  if (lengthPx <= 0 || scale <= 0) return [];
  const raw = 60 / scale;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((x) => x >= raw) ?? raw;
  const out: { v: number; pos: number }[] = [];
  for (let v = 0; v <= lengthPx; v += step) {
    const pos = offset + v * scale;
    if (pos >= 0 && pos <= span) out.push({ v: Math.round(v), pos });
  }
  return out;
}
