/**
 * Imperative scroll scene of the landing page, ported from the prototype's `renderScrollFrame`
 * (docs/ui/typetrace-prototype.html, view module "landing"). The numbers (ranges, easings, lerp
 * 0.12) are the prototype's; the only behavioural additions are the DESIGN.md 7.2 contrast flip,
 * reduced-motion handling, pausing while the page is hidden, cleanup on unmount, and engine-driven
 * values for the fit and scan beats (see `SceneParams`).
 */

export interface Glyph {
  char: string;
  /** Per-glyph L1 error from the engine (`evidence.per_glyph_error`); spaces get a small constant. */
  err: number;
}

export interface SceneParams {
  glyphs: Glyph[];
  /** Index of the glyph the microscope zooms on, followed by the three it pans across. */
  scanPath: number[];
  wghtEnd: number;
  trackEmEnd: number;
  strokePxEnd: number;
  cssText: string;
}

export interface SceneHooks {
  navigate: (path: string) => void;
  toast: (message: string) => void;
  onFile: (file: File) => void;
}

const clamp = (v: number, min = 0, max = 1) => Math.max(min, Math.min(max, v));
const rangeMap = (v: number, a: number, b: number) => clamp((v - a) / (b - a));
const easeOutCubic = (t: number) => 1 - Math.pow(1 - t, 3);
const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

function formatTracking(val: number): string {
  const abs = Math.abs(val).toFixed(3);
  if (val < -0.0005) return `−${abs} em`;
  if (val > 0.0005) return `+${abs} em`;
  return "0.000 em";
}

/** Mounts the scene inside `root` (the `.tt-landing` element). Returns the cleanup function. */
export function mountScene(root: HTMLElement, params: SceneParams, hooks: SceneHooks): () => void {
  const { glyphs, scanPath } = params;
  const defaultIdx = scanPath[0] ?? 0;
  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");

  const state = {
    targetP: 0,
    smoothP: 0,
    userGlyphMode: "auto" as "auto" | "manual" | "overview",
    selectedGlyphIdx: null as number | null,
    autoLocked: false,
    autoActiveIdx: defaultIdx,
    renderedGeoIdx: null as number | null,
    reducedMotion: mq.matches,
    light: false,
    raf: 0,
  };
  const timers = new Set<number>();
  const later = (fn: () => void, ms: number) => {
    const id = window.setTimeout(() => {
      timers.delete(id);
      fn();
    }, ms);
    timers.add(id);
  };

  const $ = <T extends Element = HTMLElement>(id: string): T => {
    const el = root.querySelector(`#${id}`);
    if (!el) throw new Error(`landing: #${id} missing`);
    return el as unknown as T;
  };
  const all = <T extends Element = HTMLElement>(sel: string) => [...root.querySelectorAll<T>(sel)];

  const scrollTrack = $("scrollTrack");
  const topNav = $("topNav");
  const focusRuler = $("focusRuler");
  const beatBtns = all<HTMLButtonElement>(".beat-btn");
  const heroCopy = $("heroCopy");
  const heroGiantA = $("heroGiantA");
  const heroGiantAInner = $("heroGiantAInner");
  const heroRightVernier = $("heroRightVernier");
  const heroRightVernierInner = $("heroRightVernierInner");
  const scrollCue = $("scrollCue");
  const flare1 = $("flare1");
  const flare2 = $("flare2");
  const flare3 = $("flare3");
  const loupePortal = $("loupePortal");
  const portalRing = $("portalRing");
  const aperturePreview = $("aperturePreview");
  const subpixelGrid = $("subpixelGrid");
  const labDraftingBg = $("labDraftingBg");
  const pixelRulers = $("pixelRulers");
  const rulerTop = $("rulerTop");
  const rulerLeft = $("rulerLeft");
  const finaleCallout = $("finaleCallout");
  const finaleBaselineRule = $("finaleBaselineRule");
  const finaleLeaders = all(".finale-leader");
  const finaleSpecRow = $("finaleSpecRow");
  const finaleCopyCssBtn = $("finaleCopyCssBtn");
  const stemCaliperLabel = $("stemCaliperLabel");
  const trackingTicks = $("trackingTicks");
  const trackingTickLabel = $("trackingTickLabel");
  const opticalScanLine = $("opticalScanLine");
  const bezierLockSvg = $("bezierLockSvg");
  const bezierNodeA = $("bezierNodeA");
  const bezierNodeR = $("bezierNodeR");
  const labTargetInk = $("labTargetInk");
  const labHeatmap = $("labHeatmap");
  const labCobalt = $("labCobalt");
  const glyphInspectGeo = $<SVGSVGElement>("glyphInspectGeo");
  const specimenStage = $("specimenStage");
  const specimenTextWrap = $("specimenTextWrap");
  const ghostContext = $("ghostContext");
  const cropMarks = $("cropMarks");
  const draftingGuides = $("draftingGuides");

  const layers = [labTargetInk, labHeatmap, labCobalt];
  const setLayerOpacity = (fn: (i: number) => string) =>
    layers.forEach((layer) => layer.querySelectorAll<HTMLElement>(".glyph-ch").forEach((sp, i) => (sp.style.opacity = fn(i))));

  function buildSpecimenChars() {
    const html = glyphs
      .map((g, i) => `<span class="glyph-ch" data-idx="${i}">${g.char === " " ? "&nbsp;" : g.char}</span>`)
      .join("");
    layers.forEach((l) => (l.innerHTML = html));
  }

  function buildPixelRulers() {
    let top = "";
    for (let x = 0; x <= 1800; x += 100)
      top += `<span class="absolute top-0.5 font-mono-tab text-[8.5px] text-[#5C626E]" style="left:${x + 4}px;">${x}</span>`;
    rulerTop.innerHTML = top;
    let left = "";
    for (let y = 0; y <= 1100; y += 100)
      left += `<span class="absolute left-0.5 font-mono-tab text-[8.5px] text-[#5C626E]" style="top:${y + 3}px;">${y}</span>`;
    rulerLeft.innerHTML = left;
  }

  function scrollToBeat(targetP: number) {
    const maxScroll = scrollTrack.offsetHeight - window.innerHeight;
    window.scrollTo({ top: Math.round(maxScroll * targetP), behavior: state.reducedMotion ? "auto" : "smooth" });
  }

  function getGlyphMetrics(idx: number) {
    const el = labTargetInk.querySelectorAll<HTMLElement>(".glyph-ch")[idx];
    if (!el) return null;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const left = el.offsetLeft;
    const top = el.offsetTop;
    const dx = left + w / 2 - specimenTextWrap.offsetWidth / 2;
    const dy = top + h / 2 - specimenTextWrap.offsetHeight / 2;
    return { left, top, w, h, dx, dy };
  }

  function buildGlyphGeoSVG(ch: string, w: number, h: number, err: number): string {
    const accent = err >= 0.06 ? "#FF6B00" : "#0062E6";
    const pad = 6;
    const x0 = -pad;
    const y0 = -pad;
    const x1 = w + pad;
    const y1 = h + pad;
    const cx = w / 2;
    const xhY = h * 0.3;
    const baseY = h * 0.85;
    const capY = h * 0.14;
    const f = (n: number) => n.toFixed(1);

    let specific = "";
    if ("adeo".includes(ch)) {
      const rOuter = Math.min(w * 0.48, (baseY - xhY) * 0.48);
      const rInner = rOuter * 0.56;
      const cy = (xhY + baseY) / 2 + 1;
      specific = `
          <circle cx="${f(cx)}" cy="${f(cy)}" r="${f(rOuter)}" stroke="${accent}" stroke-width="1" stroke-dasharray="2.5 2.5" vector-effect="non-scaling-stroke" opacity="0.72" />
          <circle cx="${f(cx)}" cy="${f(cy)}" r="${f(rInner)}" stroke="#111317" stroke-width="0.9" stroke-dasharray="2 3" vector-effect="non-scaling-stroke" opacity="0.35" />
          <line x1="${f(cx - rOuter - 5)}" y1="${f(baseY)}" x2="${f(cx + rOuter + 5)}" y2="${f(baseY)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <circle cx="${f(cx - rOuter - 5)}" cy="${f(baseY)}" r="1.4" fill="#FFFFFF" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <circle cx="${f(cx + rOuter + 5)}" cy="${f(baseY)}" r="1.4" fill="#FFFFFF" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <rect x="${f(cx - 1.5)}" y="${f(baseY - 1.5)}" width="3" height="3" fill="${accent}" stroke="#FFFFFF" stroke-width="0.8" vector-effect="non-scaling-stroke" />
        `;
    } else if ("Ilit".includes(ch)) {
      const sLeft = cx - Math.max(2.2, w * 0.18);
      const sRight = cx + Math.max(2.2, w * 0.18);
      specific = `
          <line x1="${f(sLeft)}" y1="${f(capY - 5)}" x2="${f(sLeft)}" y2="${f(baseY + 4)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" opacity="0.75" />
          <line x1="${f(sRight)}" y1="${f(capY - 5)}" x2="${f(sRight)}" y2="${f(baseY + 4)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" opacity="0.75" />
          <line x1="${f(sLeft - 3)}" y1="${f(capY - 3)}" x2="${f(sRight + 3)}" y2="${f(capY - 3)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <rect x="${f(cx - 1.5)}" y="${f(capY - 1.5)}" width="3" height="3" fill="#0E9F6E" stroke="#FFFFFF" stroke-width="0.8" vector-effect="non-scaling-stroke" />
        `;
    } else if ("rnsy".includes(ch)) {
      const archR = Math.min(w * 0.44, 14);
      const shoulderY = xhY + 2;
      specific = `
          <circle cx="${f(cx + 1)}" cy="${f(shoulderY + archR * 0.55)}" r="${f(archR)}" stroke="${accent}" stroke-width="1" stroke-dasharray="2.5 2.5" vector-effect="non-scaling-stroke" opacity="0.72" />
          <line x1="${f(cx - 8)}" y1="${f(shoulderY)}" x2="${f(cx + 10)}" y2="${f(shoulderY)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <circle cx="${f(cx - 8)}" cy="${f(shoulderY)}" r="1.4" fill="#FFFFFF" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <circle cx="${f(cx + 10)}" cy="${f(shoulderY)}" r="1.4" fill="#FFFFFF" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <rect x="${f(cx + 0.5)}" y="${f(shoulderY - 1.5)}" width="3" height="3" fill="${accent}" stroke="#FFFFFF" stroke-width="0.8" vector-effect="non-scaling-stroke" />
        `;
    } else {
      specific = `
          <line x1="0" y1="${f(baseY + 4)}" x2="${f(w)}" y2="${f(baseY + 4)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <line x1="0" y1="${f(baseY + 1)}" x2="0" y2="${f(baseY + 7)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
          <line x1="${f(w)}" y1="${f(baseY + 1)}" x2="${f(w)}" y2="${f(baseY + 7)}" stroke="${accent}" stroke-width="1" vector-effect="non-scaling-stroke" />
        `;
    }

    return `
        <line x1="0" y1="${y0}" x2="0" y2="${y1}" stroke="rgba(17,19,23,0.22)" stroke-width="1" stroke-dasharray="2 3" vector-effect="non-scaling-stroke" />
        <line x1="${f(w)}" y1="${y0}" x2="${f(w)}" y2="${y1}" stroke="rgba(17,19,23,0.22)" stroke-width="1" stroke-dasharray="2 3" vector-effect="non-scaling-stroke" />
        <line x1="${f(x0 - 8)}" y1="${f(xhY)}" x2="${f(x1 + 8)}" y2="${f(xhY)}" stroke="rgba(0,98,230,0.32)" stroke-width="1" stroke-dasharray="2 3" vector-effect="non-scaling-stroke" />
        <line x1="${f(x0 - 8)}" y1="${f(baseY)}" x2="${f(x1 + 8)}" y2="${f(baseY)}" stroke="rgba(17,19,23,0.30)" stroke-width="1" vector-effect="non-scaling-stroke" />
        <path d="M ${x0} ${y0 + 5} V ${y0} H ${x0 + 5}" stroke="${accent}" stroke-width="1.2" vector-effect="non-scaling-stroke" />
        <path d="M ${x1 - 5} ${y0} H ${x1} V ${y0 + 5}" stroke="${accent}" stroke-width="1.2" vector-effect="non-scaling-stroke" />
        <path d="M ${x0} ${y1 - 5} V ${y1} H ${x0 + 5}" stroke="${accent}" stroke-width="1.2" vector-effect="non-scaling-stroke" />
        <path d="M ${x1 - 5} ${y1} H ${x1} V ${y1 - 5}" stroke="${accent}" stroke-width="1.2" vector-effect="non-scaling-stroke" />
        ${specific}
      `;
  }

  function prepareGlyphOverlay(idx: number) {
    const m = getGlyphMetrics(idx);
    const g = glyphs[idx];
    if (!m || !g) return null;
    const zoomScale = window.innerWidth < 640 ? 2.5 : 3.4;
    glyphInspectGeo.style.left = `${m.left.toFixed(2)}px`;
    glyphInspectGeo.style.top = `${m.top.toFixed(2)}px`;
    glyphInspectGeo.style.width = `${m.w.toFixed(2)}px`;
    glyphInspectGeo.style.height = `${m.h.toFixed(2)}px`;
    glyphInspectGeo.setAttribute("viewBox", `0 0 ${Math.max(1, m.w).toFixed(2)} ${Math.max(1, m.h).toFixed(2)}`);
    glyphInspectGeo.innerHTML = buildGlyphGeoSVG(g.char, m.w, m.h, g.err);
    state.renderedGeoIdx = idx;
    return { ...m, zoomScale };
  }

  function selectGlyph(idx: number) {
    if (state.smoothP < 0.72) {
      scrollToBeat(0.94);
      return;
    }
    const activeIdx = state.userGlyphMode === "auto" && state.autoLocked ? state.autoActiveIdx : state.selectedGlyphIdx;
    if (activeIdx === idx) {
      clearGlyphSelection(true);
      return;
    }
    state.userGlyphMode = "manual";
    state.selectedGlyphIdx = idx;
    state.autoLocked = false;
    const info = prepareGlyphOverlay(idx);
    if (!info) return;
    specimenStage.classList.remove("glyph-resetting");
    specimenStage.classList.add("glyph-zooming");
    specimenStage.style.transform = `scale(${info.zoomScale}) translate3d(${(-info.dx).toFixed(2)}px, ${(-info.dy).toFixed(2)}px, 0)`;
    setLayerOpacity((i) => (i === idx ? "1" : "0.14"));
    const gErr = glyphs[idx]?.err ?? 0;
    subpixelGrid.style.opacity = "0.55";
    labCobalt.style.clipPath = "none";
    labCobalt.style.opacity = "0.32";
    labHeatmap.style.opacity = gErr > 0.015 ? Math.min(0.82, gErr * 7.8).toFixed(3) : "0";
    glyphInspectGeo.classList.add("geo-active");
  }

  function clearGlyphSelection(toOverview = false) {
    state.selectedGlyphIdx = null;
    state.autoLocked = false;
    state.userGlyphMode = toOverview ? "overview" : "auto";
    specimenStage.classList.remove("glyph-zooming");
    specimenStage.classList.add("glyph-resetting");
    setLayerOpacity(() => "1");
    glyphInspectGeo.classList.remove("geo-active");
    renderScrollFrame(state.smoothP);
  }

  function setFlip(light: boolean) {
    if (light === state.light) return;
    state.light = light;
    topNav.toggleAttribute("data-light", light);
    focusRuler.toggleAttribute("data-light", light);
  }

  function renderScrollFrame(p: number) {
    // DESIGN.md 7.2 delta 1: contrast flip over the light specimen lab.
    setFlip(p > 0.34);

    // 1. Hero copy & oversized tilted 'a' blueprint fade as Beat 2 starts (0.12 -> 0.30)
    const heroOut = easeOutCubic(rangeMap(p, 0.12, 0.3));
    heroCopy.style.opacity = (1 - heroOut).toFixed(3);
    heroCopy.style.transform = `translateY(${(-heroOut * 34).toFixed(1)}px)`;
    heroCopy.style.pointerEvents = heroOut > 0.7 ? "none" : "auto";
    heroGiantA.style.opacity = (1 - heroOut).toFixed(3);
    heroGiantA.style.transform = `translate3d(${(-heroOut * 24).toFixed(1)}px, ${(-heroOut * 20).toFixed(1)}px, 0) scale(${(1 + heroOut * 0.08).toFixed(3)})`;
    heroRightVernier.style.opacity = (1 - heroOut).toFixed(3);
    heroRightVernier.style.transform = `translate3d(${(heroOut * 26).toFixed(1)}px, ${(-heroOut * 16).toFixed(1)}px, 0) rotate(${(heroOut * 10).toFixed(1)}deg)`;
    scrollCue.style.opacity = (1 - rangeMap(p, 0.01, 0.09)).toFixed(3);

    // 2. Beat 2: optical loupe portal expansion (0.18 -> 0.44)
    const expandT = easeInOutCubic(rangeMap(p, 0.18, 0.44));
    const vmax = Math.max(window.innerWidth, window.innerHeight);
    const radiusPx = 92 + (vmax * 1.45 - 92) * expandT;
    const centerY = 87 - 37 * expandT;
    loupePortal.style.clipPath = `circle(${radiusPx.toFixed(1)}px at 50% ${centerY.toFixed(2)}%)`;
    portalRing.style.opacity = (1 - rangeMap(p, 0.25, 0.42)).toFixed(3);
    portalRing.style.top = `${centerY.toFixed(2)}%`;
    portalRing.style.width = `${(radiusPx * 2).toFixed(1)}px`;
    portalRing.style.height = `${(radiusPx * 2).toFixed(1)}px`;

    const apertureOut = rangeMap(p, 0.2, 0.34);
    aperturePreview.style.opacity = (1 - apertureOut).toFixed(3);
    aperturePreview.style.transform = `translate(-50%, -50%) scale(${(1 + apertureOut * 0.35).toFixed(3)})`;

    specimenStage.style.opacity = easeOutCubic(rangeMap(p, 0.28, 0.42)).toFixed(3);
    const activeBeat = p < 0.18 ? 0 : p < 0.44 ? 1 : p < 0.68 ? 2 : 3;
    beatBtns.forEach((btn, idx) => {
      const isActive = idx === activeBeat;
      btn.style.opacity = isActive ? "1" : "0.45";
      const tick = btn.querySelector<HTMLElement>(".beat-tick");
      if (tick) tick.style.width = isActive ? "20px" : "10px";
    });

    // 4. Beats 2-3 drafting guides
    const labGuidesIn = easeOutCubic(rangeMap(p, 0.32, 0.46));
    const labGuidesOut = easeOutCubic(rangeMap(p, 0.68, 0.78));
    const labGuidesAlpha = labGuidesIn * (1 - labGuidesOut);
    pixelRulers.style.opacity = labGuidesAlpha.toFixed(3);
    ghostContext.style.opacity = labGuidesAlpha.toFixed(3);
    cropMarks.style.opacity = labGuidesAlpha.toFixed(3);
    draftingGuides.style.opacity = (easeOutCubic(rangeMap(p, 0.4, 0.48)) * (1 - labGuidesOut)).toFixed(3);

    // 5. Beat 3: scroll-scrubbed optimiser convergence (0.44 -> 0.68). Starting values are
    // illustrative; the scrub ends at the engine's fitted weight, tracking and stem width.
    const fitT = easeOutCubic(rangeMap(p, 0.44, 0.68));
    const wght = 460 + (params.wghtEnd - 460) * fitT;
    const track = 0.018 + (params.trackEmEnd - 0.018) * fitT;
    const xOff = 10 * (1 - fitT);
    const strokePx = 4.6 + (params.strokePxEnd - 4.6) * fitT;

    labCobalt.style.fontVariationSettings = `'wght' ${wght.toFixed(1)}`;
    labCobalt.style.fontWeight = String(Math.round(wght));
    labCobalt.style.letterSpacing = `${track.toFixed(4)}em`;
    labCobalt.style.transform = `translateX(${xOff.toFixed(2)}px)`;
    labHeatmap.style.fontVariationSettings = `'wght' ${wght.toFixed(1)}`;
    labHeatmap.style.fontWeight = String(Math.round(wght));
    labHeatmap.style.letterSpacing = `${track.toFixed(4)}em`;
    labHeatmap.style.transform = `translateX(${(xOff * 1.1).toFixed(2)}px)`;

    const inkRestore = easeOutCubic(rangeMap(p, 0.66, 0.74));
    const inkMuteIn = easeOutCubic(rangeMap(p, 0.42, 0.48));
    labTargetInk.style.opacity = (1 - 0.72 * inkMuteIn * (1 - inkRestore)).toFixed(3);

    stemCaliperLabel.textContent = `${strokePx.toFixed(1)} px / ${Math.round(wght)}`;
    trackingTicks.style.gap = `${(18 - 8 * fitT).toFixed(1)}px`;
    trackingTickLabel.textContent = `tracking ${formatTracking(track)}`;

    const scanT = rangeMap(p, 0.45, 0.67);
    opticalScanLine.style.opacity = (Math.sin(scanT * Math.PI) * 0.9).toFixed(3);
    opticalScanLine.style.left = `${(scanT * 96).toFixed(2)}%`;

    const bezIn = rangeMap(p, 0.54, 0.61);
    const bezOut = rangeMap(p, 0.67, 0.74);
    bezierLockSvg.style.opacity = (bezIn * (1 - bezOut)).toFixed(3);
    const snapX = (1 - fitT) * 8;
    bezierNodeA.setAttribute("transform", `translate(${snapX.toFixed(1)}, 0)`);
    bezierNodeR.setAttribute("transform", `translate(${(snapX * 1.1).toFixed(1)}, 0)`);
    const bezColor = fitT > 0.94 ? "#0E9F6E" : "#0066FF";
    bezierLockSvg.querySelectorAll(".bez-stroke").forEach((el) => el.setAttribute("stroke", bezColor));
    bezierLockSvg.querySelectorAll(".bez-anchor").forEach((el) => el.setAttribute("fill", bezColor));

    // 6. Beat 4: glyph scan (0.68 -> 0.84) + pull-back to the CSS callouts (0.84 -> 1.00)
    const revealT = easeOutCubic(rangeMap(p, 0.68, 0.78));
    const pullbackT = easeInOutCubic(rangeMap(p, 0.84, 0.93));
    const calloutT = easeOutCubic(rangeMap(p, 0.88, 0.95));

    const bgR = Math.round(235 + (255 - 235) * pullbackT);
    const bgG = Math.round(238 + (255 - 238) * pullbackT);
    const bgB = Math.round(242 + (255 - 242) * pullbackT);
    loupePortal.style.backgroundColor = `rgb(${bgR}, ${bgG}, ${bgB})`;
    labDraftingBg.style.opacity = (0.07 * (1 - pullbackT)).toFixed(3);

    finaleCallout.style.opacity = calloutT.toFixed(3);
    finaleCallout.style.pointerEvents = calloutT > 0.5 ? "auto" : "none";
    finaleBaselineRule.style.transform = `scaleX(${calloutT.toFixed(3)})`;
    const leaderT = easeOutCubic(rangeMap(p, 0.89, 0.95));
    finaleLeaders.forEach((line) => (line.style.transform = `scaleY(${leaderT.toFixed(3)})`));
    const specT = easeOutCubic(rangeMap(p, 0.91, 0.96));
    finaleSpecRow.style.opacity = specT.toFixed(3);
    finaleSpecRow.style.transform = `translateY(${((1 - specT) * 10).toFixed(1)}px)`;

    if (p < 0.66) {
      if (state.userGlyphMode !== "auto" || state.autoLocked) {
        state.userGlyphMode = "auto";
        state.selectedGlyphIdx = null;
        state.autoLocked = false;
        glyphInspectGeo.classList.remove("geo-active");
        setLayerOpacity(() => "1");
      }
      specimenStage.classList.remove("glyph-zooming", "glyph-resetting");
      specimenStage.style.transform = "scale(1.18)";
      subpixelGrid.style.opacity = "0.9";
      labCobalt.style.clipPath = "none";
      labCobalt.style.opacity = "0.84";
      labHeatmap.style.opacity = ((1 - fitT) * 0.85).toFixed(3);
    } else if (state.userGlyphMode === "auto") {
      specimenStage.classList.remove("glyph-zooming", "glyph-resetting");
      const zoomScale = window.innerWidth < 640 ? 2.5 : 3.4;
      const zoomInT = easeOutCubic(rangeMap(p, 0.68, 0.73));
      const panT = rangeMap(p, 0.73, 0.84);
      const activeZoomBlend = zoomInT * (1 - pullbackT);

      const segCount = scanPath.length - 1;
      const scaledSeg = panT * segCount;
      const segIdx = Math.min(segCount - 1, Math.floor(scaledSeg));
      const segFrac = easeInOutCubic(scaledSeg - segIdx);
      const fromIdx = scanPath[segIdx] ?? defaultIdx;
      const toIdx = scanPath[segIdx + 1] ?? fromIdx;
      const mFrom = getGlyphMetrics(fromIdx);
      const mTo = getGlyphMetrics(toIdx);

      let curTx = 0;
      let curTy = 0;
      if (mFrom && mTo) {
        curTx = -(mFrom.dx + (mTo.dx - mFrom.dx) * segFrac) * activeZoomBlend;
        curTy = -(mFrom.dy + (mTo.dy - mFrom.dy) * segFrac) * activeZoomBlend;
      }

      const finaleLiftY = -72 * pullbackT;
      const baseScale = 1.18 - 0.18 * pullbackT;
      const curScale = baseScale + (zoomScale - baseScale) * activeZoomBlend;
      specimenStage.style.transform = `translate3d(0px, ${finaleLiftY.toFixed(1)}px, 0) scale(${curScale.toFixed(3)}) translate3d(${curTx.toFixed(2)}px, ${curTy.toFixed(2)}px, 0)`;

      const activeIdx = segFrac >= 0.5 ? toIdx : fromIdx;
      const focusIdx = zoomInT < 0.5 ? defaultIdx : activeIdx;
      state.autoActiveIdx = focusIdx;

      const otherAlpha = (1 - 0.86 * activeZoomBlend).toFixed(3);
      setLayerOpacity((i) => (i === focusIdx ? "1" : otherAlpha));

      const focusErr = glyphs[focusIdx]?.err ?? 0;
      subpixelGrid.style.opacity = ((0.9 - 0.35 * zoomInT) * (1 - pullbackT)).toFixed(3);
      labCobalt.style.clipPath = "none";
      labCobalt.style.opacity = ((0.84 - 0.52 * zoomInT) * (1 - pullbackT)).toFixed(3);
      labHeatmap.style.opacity = (focusErr > 0.015 ? Math.min(0.82, focusErr * 7.8) * activeZoomBlend : 0).toFixed(3);

      const shouldLock = zoomInT > 0.65 && pullbackT < 0.25;
      if (shouldLock) {
        state.autoLocked = true;
        if (state.renderedGeoIdx !== focusIdx) prepareGlyphOverlay(focusIdx);
        glyphInspectGeo.classList.add("geo-active");
      } else if (state.autoLocked) {
        state.autoLocked = false;
        glyphInspectGeo.classList.remove("geo-active");
      }
    } else if (state.userGlyphMode === "overview") {
      specimenStage.style.transform = `translate3d(0px, ${(-72 * pullbackT).toFixed(1)}px, 0) scale(${(1.18 - 0.18 * revealT).toFixed(3)})`;
      subpixelGrid.style.opacity = (0.9 * (1 - rangeMap(p, 0.68, 0.8)) * (1 - pullbackT)).toFixed(3);
      labCobalt.style.clipPath = "none";
      labCobalt.style.opacity = (0.28 * (1 - pullbackT)).toFixed(3);
      labHeatmap.style.opacity = "0";
    }
  }

  function updateTargetScroll() {
    const rect = scrollTrack.getBoundingClientRect();
    const maxScroll = scrollTrack.offsetHeight - window.innerHeight;
    state.targetP = maxScroll > 0 ? clamp(-rect.top / maxScroll, 0, 1) : 0;
  }

  function animateLoop() {
    const lerp = state.reducedMotion ? 1 : 0.12;
    if (Math.abs(state.targetP - state.smoothP) > 0.0001) {
      state.smoothP += (state.targetP - state.smoothP) * lerp;
      renderScrollFrame(state.smoothP);
    }
    state.raf = requestAnimationFrame(animateLoop);
  }
  const startLoop = () => {
    cancelAnimationFrame(state.raf);
    updateTargetScroll();
    state.raf = requestAnimationFrame(animateLoop);
  };

  // ---- listeners (all removed on cleanup) ----
  const off: Array<() => void> = [];
  const on = <K extends keyof WindowEventMap>(t: Window, ev: K, fn: (e: WindowEventMap[K]) => void, opts?: AddEventListenerOptions) => {
    t.addEventListener(ev, fn, opts);
    off.push(() => t.removeEventListener(ev, fn, opts));
  };

  on(window, "scroll", updateTargetScroll, { passive: true });
  on(window, "resize", () => {
    state.renderedGeoIdx = null;
    updateTargetScroll();
    if (state.userGlyphMode === "manual" && state.selectedGlyphIdx !== null) {
      const info = prepareGlyphOverlay(state.selectedGlyphIdx);
      if (info) specimenStage.style.transform = `scale(${info.zoomScale}) translate3d(${(-info.dx).toFixed(2)}px, ${(-info.dy).toFixed(2)}px, 0)`;
    } else if (state.autoLocked) {
      prepareGlyphOverlay(state.autoActiveIdx);
    }
    renderScrollFrame(state.smoothP);
  });
  on(window, "mousemove", (e) => {
    if (state.reducedMotion || document.hidden || state.smoothP > 0.32) return;
    const nx = (e.clientX / window.innerWidth - 0.5) * 2;
    const ny = (e.clientY / window.innerHeight - 0.5) * 2;
    flare1.style.transform = `translate(${(-nx * 14).toFixed(1)}px, ${(-ny * 10).toFixed(1)}px) rotate(-16deg)`;
    flare2.style.transform = `translate(${(nx * 16).toFixed(1)}px, ${(ny * 12).toFixed(1)}px) rotate(-16deg)`;
    flare3.style.transform = `translate(${(-nx * 10).toFixed(1)}px, ${(ny * 8).toFixed(1)}px) rotate(-16deg)`;
    heroGiantAInner.style.transform = `translate3d(${(nx * 8).toFixed(1)}px, ${(ny * 6).toFixed(1)}px, 0) rotate(-15deg)`;
    heroRightVernierInner.style.transform = `translate3d(${(-nx * 8).toFixed(1)}px, ${(-ny * 6).toFixed(1)}px, 0) rotate(${(nx * 2.5).toFixed(2)}deg)`;
  });

  const onVisibility = () => {
    if (document.hidden) cancelAnimationFrame(state.raf);
    else startLoop();
  };
  document.addEventListener("visibilitychange", onVisibility);
  off.push(() => document.removeEventListener("visibilitychange", onVisibility));
  const onMotion = () => (state.reducedMotion = mq.matches);
  mq.addEventListener("change", onMotion);
  off.push(() => mq.removeEventListener("change", onMotion));

  beatBtns.forEach((btn) => {
    const stops = [0, 0.34, 0.58, 0.96];
    const h = () => scrollToBeat(stops[Number(btn.dataset.beat)] ?? 0);
    btn.addEventListener("click", h);
    off.push(() => btn.removeEventListener("click", h));
  });

  const copyText = (text: string) => void navigator.clipboard?.writeText(text).catch(() => {});
  const onFinaleCopy = () => {
    copyText(params.cssText);
    finaleCopyCssBtn.textContent = "Copied ✓";
    hooks.toast("Verified CSS copied to clipboard");
    later(() => (finaleCopyCssBtn.textContent = "Copy CSS"), 1500);
  };
  finaleCopyCssBtn.addEventListener("click", onFinaleCopy);
  off.push(() => finaleCopyCssBtn.removeEventListener("click", onFinaleCopy));

  const getActiveGlyphIdx = () => {
    if (state.userGlyphMode === "manual" && state.selectedGlyphIdx !== null) return state.selectedGlyphIdx;
    if (state.userGlyphMode === "auto" && state.autoLocked) return state.autoActiveIdx;
    return null;
  };
  on(window, "keydown", (e) => {
    const cur = getActiveGlyphIdx();
    if (cur === null) return;
    if (e.key === "Escape") clearGlyphSelection(true);
    else if (e.key === "ArrowLeft") {
      e.preventDefault();
      selectGlyph((cur - 1 + glyphs.length) % glyphs.length);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      selectGlyph((cur + 1) % glyphs.length);
    }
  });

  all<HTMLButtonElement>(".cmd-copy-btn").forEach((btn) => {
    const h = () => {
      copyText(btn.dataset.copyCmd ?? "");
      btn.textContent = "Copied ✓";
      hooks.toast("Command copied to clipboard");
      later(() => (btn.textContent = "Copy"), 1400);
    };
    btn.addEventListener("click", h);
    off.push(() => btn.removeEventListener("click", h));
  });

  // Navigation: elements carrying data-nav go to routes; the strip link scrolls.
  const routes: Record<string, string> = { upload: "/upload", compare: "/compare", "compare-candidates": "/compare-candidates" };
  const onNav = (e: Event) => {
    const el = (e.target as Element).closest<HTMLElement>("[data-nav]");
    if (!el || !root.contains(el)) return;
    const key = el.dataset.nav ?? "";
    e.preventDefault();
    if (routes[key]) hooks.navigate(routes[key]);
    else if (key === "benchmark") document.getElementById("editorial-strip")?.scrollIntoView({ behavior: state.reducedMotion ? "auto" : "smooth" });
    else if (key === "landing") window.scrollTo({ top: 0, behavior: state.reducedMotion ? "auto" : "smooth" });
  };
  root.addEventListener("click", onNav);
  off.push(() => root.removeEventListener("click", onNav));

  const heroFileInput = $<HTMLInputElement>("heroFileInput");
  const editorialDropRow = $("editorialDropRow");
  const pick = () => heroFileInput.click();
  for (const el of [$("heroCtaBtn"), $("bottomDropBtn"), editorialDropRow]) {
    el.addEventListener("click", pick);
    off.push(() => el.removeEventListener("click", pick));
  }
  const rowKey = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      pick();
    }
  };
  editorialDropRow.addEventListener("keydown", rowKey);
  off.push(() => editorialDropRow.removeEventListener("keydown", rowKey));
  const rowOver = (e: DragEvent) => {
    e.preventDefault();
    editorialDropRow.style.backgroundColor = "#EBF5FF";
  };
  const rowLeave = () => (editorialDropRow.style.backgroundColor = "");
  editorialDropRow.addEventListener("dragover", rowOver);
  editorialDropRow.addEventListener("dragleave", rowLeave);
  off.push(() => {
    editorialDropRow.removeEventListener("dragover", rowOver);
    editorialDropRow.removeEventListener("dragleave", rowLeave);
  });
  const rowDrop = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    rowLeave();
    const f = e.dataTransfer?.files?.[0];
    if (f) hooks.onFile(f);
  };
  editorialDropRow.addEventListener("drop", rowDrop);
  off.push(() => editorialDropRow.removeEventListener("drop", rowDrop));
  const onPicked = () => {
    const f = heroFileInput.files?.[0];
    if (f) hooks.onFile(f);
  };
  heroFileInput.addEventListener("change", onPicked);
  off.push(() => heroFileInput.removeEventListener("change", onPicked));
  // a screenshot dropped anywhere on the landing page is analysed too
  on(window, "dragover", (e) => e.preventDefault());
  on(window, "drop", (e) => {
    e.preventDefault();
    const f = e.dataTransfer?.files?.[0];
    if (f) hooks.onFile(f);
  });

  buildSpecimenChars();
  buildPixelRulers();
  updateTargetScroll();
  renderScrollFrame(state.smoothP);
  startLoop();
  void document.fonts?.ready.then(() => {
    state.renderedGeoIdx = null;
    renderScrollFrame(state.smoothP);
  });

  return () => {
    cancelAnimationFrame(state.raf);
    timers.forEach((t) => window.clearTimeout(t));
    off.forEach((f) => f());
  };
}
