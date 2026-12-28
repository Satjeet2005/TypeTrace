# TypeTrace — Production Design System & Screen Specification (`DESIGN.md` v4)

> **Aesthetic Concept:** **Atmospheric Specimen Lab** *(Archival Light Foundry — Strictly White/Light Theme)*  
> **Formula:** 35% *Kobayakawa Studio* (sculpted volumetric cumulus sky, prismatic optical flares, machined loupe rim, glossy beveled primary CTAs) + 65% *Pangram Pangram / Swiss Foundry Proof Sheet* (edge-pinned pixel rulers, `8px` subpixel drafting grid, `1px` hairline tables, unboxed specimen headers, architectural corner crop marks `┌ ┐ └ ┘`).  
> **Scope:** Complete, audit-verified blueprint to reproduce the **Optical Loupe Landing Page** and **Screens 1–6** pixel-for-pixel in production.

---

## 1. Core Aesthetic & Strict "Anti-AI Chrome" Rules

TypeTrace must feel like a **precision Swiss optical instrument** (Leica/Zeiss + Dinamo/Pangram Pangram), never like a generated SaaS template. Enforce these rules across every component:

1. **Zero Circular Status Dots:** Never use colored `rounded-full` status dots (`h-2 w-2 rounded-full`) in headers, stamps, summaries, or toasts. Replace them with Swiss typographic or drafting marks:
   * `✓` (`#0E9F6E`) — Verified / Match / Converged
   * `▪` (`#0062E6`) — Active / Running
   * `×` (`#D97706`) — Stopped / Cancelled
   * `§` (`#B45309`) — Proofreader / OCR / DPR marginalia notice
   * `4×4px` square Bézier tick (`rounded-none`) — Active pipeline stage
2. **Zero Pill-ification:** Never wrap toggles, mode switches, delta badges, or breadcrumbs in `rounded-full` chips. Use flat `1px` underline tabs (`.hairline-tab`) and flush `1px`-divided grids.
3. **Reserve `.pill-glossy` Strictly for Primary CTAs:** The Kobayakawa glossy beveled pill is used **only** for primary conversion or commit actions (`Drop a screenshot`, `Choose screenshot`, `Analyse screenshot →`, `Analyse selected →`, `Open Result & CSS →`, `Copy`, `Keep Inter 600`, `Copy all fixes`).
4. **Zero Middot or Pipe Telemetry Strings:** Avoid mechanical strings like `Current best fit · err 0.031` or `| COMPARE MODE`. Use spatial column alignment, `1px` dividers, or clean hairline `/` stamps (`LOCKED / INTER 600 / Δ 0.018`).
5. **No `3px` Left-Stripe Callout Cards:** Never wrap verdicts or notices in rounded `#FAFAFA` cards with a `3px` colored left bar. Use unboxed Swiss specimen headers (`border-y border-[#E4E6EB]`) or flush hairline notices.
6. **No Boxed `<code>` Pills or Bordered Row `Copy` Buttons in Tables:** Render inline CSS declarations directly on the table grid with syntax coloring (`--syn-prop`, `--syn-str`, `--syn-val`) and quiet borderless typographic `Copy` links (`text-[#0062E6] hover:text-[#111317]`).

---

## 2. Typography System — Pairing C (Editorial Twist)

### 2.1 Font Loading

```html
<!-- UI & Display Sans: Switzer (Fontshare) -->
<link rel="preconnect" href="https://api.fontshare.com" crossorigin />
<link href="https://api.fontshare.com/v2/css?f[]=switzer@400,500,600,700&display=swap" rel="stylesheet" />

<!-- Monospace Metrics, Coordinates & Code: Commit Mono (+ IBM Plex Mono fallback) -->
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/commit-mono@5.0.8/400.css" />
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/commit-mono@5.0.8/700.css" />

<!-- Editorial Italic Accent + Specimen-Only Fonts -->
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link
  href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,600&family=IBM+Plex+Mono:wght@400;500;600&family=Instrument+Serif:ital@0;1&family=Inter:wght@100..900&family=Manrope:wght@600&family=Plus+Jakarta+Sans:wght@600&display=swap"
  rel="stylesheet"
/>
```

### 2.2 Font Role Assignments

| Role | Font Family | Weights | Usage |
| :--- | :--- | :--- | :--- |
| **UI & Headings** | `'Switzer', -apple-system, BlinkMacSystemFont, sans-serif` | `400, 500, 600, 700` | All navigation, headings, buttons, labels, body copy |
| **Editorial Accent** | `'Instrument Serif', Georgia, serif` | `400` (`italic` + `normal`) | Selective single-word italic accents (*exact*, *lines*, *candidates*, *vs.*, *pixel-exact*) at `1.14em–1.20em`, plus the top-left tilted `'a'` blueprint |
| **Metrics & Code** | `'Commit Mono', 'IBM Plex Mono', ui-monospace, monospace` | `400, 600, 700` | Pixel rulers, plate stamps, residual scores, parameters, code blocks (`tabular-nums` mandatory) |
| **Specimens Only** | `'Inter'`, `'Manrope'`, `'Plus Jakarta Sans'`, `'DM Sans'` | Dynamic (`100..900`) | **Strictly** for rendered type specimens and keycap glyphs—never for app chrome |

### 2.3 Typographic Scale & Micro-Typography Rules

| Token / Role | Size / Line-Height | Weight | Letter-Spacing | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Landing Hero H1** | `clamp(44px, 5.4vw, 68px) / 1.02` | `600` | `-0.03em` | White text with `text-shadow: 0 10px 34px rgba(0, 42, 120, 0.28)` |
| **Upload Hero H1** | `clamp(36px, 4.4vw, 52px) / 1.03` | `600` | `-0.03em` | White text with `text-shadow: 0 10px 32px rgba(0, 42, 120, 0.28)` |
| **Editorial H2** | `28px–34px / 1.08` | `600` | `-0.03em` | Paired with `Instrument Serif` italic emphasis |
| **Specimen Match Title** | `28px / 1.0` | `600` | `-0.03em` | Rendered in the matched typeface itself (`Inter`) |
| **Panel Heading** | `18px / 1.2` | `600` | `-0.025em` | Right inspector titles (`Select lines to inspect`) |
| **UI Body / Row** | `13px–14px / 1.5` | `400 / 500` | `-0.01em` | Table rows, inspector items, descriptions |
| **Code & Values** | `11.5px–12.5px / 1.6` | `400 / 600` | `0em` | `font-variant-numeric: tabular-nums` |
| **Micro-Stamps & Rulers** | `8.5px–10px / 1.0` | `400 / 600` | `+0.06em–0.08em` | Uppercase monospace plate labels (`PLATE 01`, `1000 UPM`) |

* **True Unicode Minus (`−`, `U+2212`):** Always use `−` for negative tracking and degrees in UI readouts (`−0.029 em`, `−15°`). Keep ASCII `-` inside copyable CSS/JSON code payloads.
* **Font Readiness Guard:** Any layout calculation that measures glyph bounding boxes (`getGlyphMetrics`) or phrase advance widths (`updateWidthReadouts`) **must** re-run after `document.fonts.ready` resolves so fallback metrics never poison zoom centering or pixel-width deltas.

---

## 3. Complete Design Tokens, Radii & Materials (CSS)

```css
:root {
  /* 1. Atmospheric Sky Layer (Landing & Upload) */
  --sky-zenith: #0057C2;
  --sky-mid: #1684F0;
  --sky-lower: #7BCBFF;
  --sky-horizon: #FFFFFF;
  --sky-wash: rgba(46, 164, 255, 0.08);

  /* 2. Specimen Lab Neutrals (Workspace) */
  --bg-page: #FFFFFF;
  --bg-panel: #FAFAFA;
  --bg-bench: #F7F8FA;
  --bg-canvas: #EBEEF2;
  --bg-canvas-dark: #181A1F;
  --border-hairline: #E4E6EB;
  --border-subtle: #F0F1F4;
  --border-strong: #CBD0D8;

  /* 3. Ink Hierarchy */
  --ink-primary: #111317;
  --ink-secondary: #5C626E;
  --ink-tertiary: #8A919E;
  --ink-on-dark-canvas: #F3F5F8;

  /* 4. Evidence & Semantic Accents */
  --accent-cobalt: #0062E6;
  --accent-cobalt-deep: #0052CC;
  --evidence-original: #111317;
  --evidence-reconstruct: #0066FF;
  --evidence-mismatch: #FF6B00;
  --evidence-mismatch-text: #E65C00;
  --verdict-match: #0E9F6E;
  --warning-amber: #D97706;
  --warning-amber-text: #B45309;
  --warning-amber-bg: #FFFBEB;
  --content-neutral: #6B7280;

  /* 5. Style Cluster Colors (Screen 2 Region Select) */
  --style-a: #0062E6; /* Heading */
  --style-b: #0D9488; /* Body / Subhead */
  --style-c: #D97706; /* UI / Button / Badge */

  /* 6. Syntax Highlighting (Swiss Light — Unboxed) */
  --syn-prop: #0052CC;
  --syn-val: #111317;
  --syn-str: #0E7C56;
  --syn-punct: #8A919E;

  /* 7. Frosted Optical Glass */
  --glass-bg: rgba(255, 255, 255, 0.84);
  --glass-border: rgba(255, 255, 255, 0.95);
  --glass-shadow:
    0 8px 28px rgba(0, 35, 95, 0.08),
    inset 0 1px 0 rgba(255, 255, 255, 0.96);

  /* 8. Kobayakawa Glossy Beveled Pill (Primary CTAs ONLY) */
  --pill-bg: linear-gradient(180deg, #FFFFFF 0%, #DDEAFF 100%);
  --pill-bg-workspace: linear-gradient(180deg, #FFFFFF 0%, #E6F1FF 100%);
  --pill-text: #004EC2;
  --pill-border: rgba(255, 255, 255, 0.96);
  --pill-shadow:
    inset 0 1.5px 1px #FFFFFF,
    inset 0 -2px 4px rgba(0, 78, 194, 0.16),
    0 8px 24px rgba(0, 52, 145, 0.24);
  --pill-shadow-hover:
    inset 0 1.5px 1px #FFFFFF,
    inset 0 -2px 5px rgba(0, 78, 194, 0.22),
    0 10px 28px rgba(0, 52, 145, 0.30);
}
```

### 3.1 Deliberate Border-Radius Scale (Foundry Geometry)

| Radius | Exact Usage |
| :--- | :--- |
| `0px` | Flush Swiss grids, Stage Tracker cells, Specimen Sheet cells, Leaderboard rows, Table rows |
| `2px` | Proof stamps (`#lockBadge`), framed index stamps (`01`–`05`), `OFL` tags, `15×15px` architectural checkboxes, `§` slow notice |
| `3px`–`4px` | Inline OCR/text inputs, DPR segment buttons, `Skip animation`, `Reset 1×`, canvas bounding boxes |
| `5px`–`6px` | Tactile **Foundry Keycaps** (`5px`), Code Card (`6px`), Modal/Error dialogs (`6px`), Toast (`6px`) |
| `8px`–`14px` | Capture plates (`8px`), Drop Plate inner aperture (`9px`) / outer plate (`14px`), Ghost SaaS card (`12px`) |
| `9999px` | **Strictly** `.pill-glossy` primary CTAs, circular optical loupe (`184px`), `14px` canvas BG swatches, `32px` slider handle, floating glass canvas toolbars (Screens 2 & 4) |

### 3.2 Core Surface, Drafting & Evidence Classes

```css
/* Atmospheric Sky */
.sky-gradient {
  background: linear-gradient(180deg, #0057C2 0%, #1684F0 44%, #7BCBFF 78%, #FFFFFF 100%);
}

/* 8px Subpixel Drafting Grid (Screens 2, 3, 4 & Landing Beats 2-4) */
.subpixel-grid {
  background-color: #EBEEF2;
  background-image:
    linear-gradient(to right, rgba(17, 19, 23, 0.055) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(17, 19, 23, 0.055) 1px, transparent 1px);
  background-size: 8px 8px;
}

/* 16px Proof Bench Grid (Screen 1 Drop Aperture, Screen 5 Proof Bench, Screen 6 Plates) */
.proof-grid {
  background-color: #F7F8FA;
  background-image:
    linear-gradient(to right, rgba(17, 19, 23, 0.032) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(17, 19, 23, 0.032) 1px, transparent 1px);
  background-size: 16px 16px;
}

/* Screen 4 Canvas Background Swatches */
.canvas-bg-grey { background-color: #EBEEF2; /* + 8px subpixel grid */ }
.canvas-bg-light { background-color: #FFFFFF; }
.canvas-bg-dark { background-color: #181A1F; /* switches original specimen ink to #F3F5F8 */ }
.canvas-bg-checker {
  background-color: #E5E7EB;
  background-image:
    linear-gradient(45deg, #D1D5DB 25%, transparent 25%),
    linear-gradient(-45deg, #D1D5DB 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #D1D5DB 75%),
    linear-gradient(-45deg, transparent 75%, #D1D5DB 75%);
  background-size: 16px 16px;
  background-position: 0 0, 0 8px, 8px -8px, -8px 0;
}

/* Edge-Pinned Coordinate Pixel Rulers (100px major / 20px minor; corner cell 28×24px) */
.ruler-top-ticks {
  background-image:
    repeating-linear-gradient(to right, rgba(17, 19, 23, 0.24) 0 1px, transparent 1px 100px),
    repeating-linear-gradient(to right, rgba(17, 19, 23, 0.12) 0 1px, transparent 1px 20px);
  background-size: 100% 9px, 100% 4px;
  background-position: bottom left;
  background-repeat: no-repeat;
}

.ruler-left-ticks {
  background-image:
    repeating-linear-gradient(to bottom, rgba(17, 19, 23, 0.24) 0 1px, transparent 1px 100px),
    repeating-linear-gradient(to bottom, rgba(17, 19, 23, 0.12) 0 1px, transparent 1px 20px);
  background-size: 9px 100%, 4px 100%;
  background-position: top right;
  background-repeat: no-repeat;
}

/* Machined Optical Loupe Rim (Landing Beat 1-2) */
.loupe-portal-ring {
  border-radius: 9999px;
  border: 2px solid rgba(255, 255, 255, 0.97);
  box-shadow:
    0 22px 54px rgba(0, 40, 118, 0.30),
    0 0 0 1px rgba(0, 98, 230, 0.28),
    inset 0 2.5px 4px rgba(255, 255, 255, 1),
    inset 0 -3px 7px rgba(0, 82, 204, 0.20),
    inset 2.5px 0 5px rgba(56, 232, 255, 0.30),
    inset -2.5px 0 5px rgba(255, 107, 0, 0.20);
}

/* Flat Swiss Hairline Tabs */
.hairline-tab {
  position: relative;
  padding: 10px 0;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink-tertiary);
}
.hairline-tab.is-active { color: var(--ink-primary); }
.hairline-tab.is-active::after {
  content: '';
  position: absolute;
  left: 0; right: 0; bottom: -1px;
  height: 1.5px;
  background-color: var(--ink-primary);
}

/* Proofreader Wavy Underline for Uncertain OCR (Screen 2) */
.ocr-uncertain {
  text-decoration: underline wavy #D97706 1.25px;
  text-underline-offset: 3px;
}

/* Sweeping Vertical Optical Scan Line (Landing Beat 3 & Screen 3) */
.optical-scan-line {
  background: linear-gradient(90deg, rgba(0, 102, 255, 0) 0%, rgba(0, 102, 255, 0.14) 82%, rgba(0, 102, 255, 0.85) 100%);
  border-right: 1px solid #0066FF;
}

/* Screen 4 Difference Mode Residual Heatmap Tiers */
.diff-high { color: #FF6B00; text-shadow: 0.6px 0 0 rgba(255, 107, 0, 0.85), -0.5px 0 4px rgba(255, 107, 0, 0.45); } /* err >= 0.07 */
.diff-med  { color: #FF6B00; opacity: 0.72; text-shadow: 0.3px 0 2px rgba(255, 107, 0, 0.35); }                        /* err >= 0.04 */
.diff-low  { color: #FF6B00; opacity: 0.16; }                                                                          /* err < 0.04 */
```

---

## 4. Shared Chrome, Components & Atmospheric Primitives

### 4.1 Global Header Variants (`h-12` / `48px` Fixed Height)

| Variant | Screens | Background & Border | Text & Active Indicator |
| :--- | :--- | :--- | :--- |
| **A. Sky Transparent** | Landing (`p <= 0.34`), Screen 1 Upload | `bg-transparent`, no border | `#FFFFFF` wordmark, `white/80` → `#FFFFFF` links, `1.5px` white bottom underline |
| **B. Condensing Glass Pill** | Landing (`p > 0.34`, over Specimen Lab) | Inner wrapper transitions to `max-w-[560px] px-4 py-1.5 glass-surface rounded-full` | Wordmark flips to `#111317`, nav links `#5C626E` → `#111317`, Focus-Ring Ruler flips to `text-[#111317]` |
| **C. Workspace Bar** | Screens 2, 3, 4, 5, 6 | `bg-white border-b border-[#E4E6EB]` with horizontal `.sky-wash` edge gradient (`0%` & `100%` `rgba(46,164,255,0.08)`, transparent `32%–68%`) | `#111317` wordmark, `1.5px` `#111317` bottom underline on active nav tab |

### 4.2 Unified Toast Component (Zero Circular Dots)
* **Position:** `fixed bottom-5 left-1/2 -translate-x-1/2 z-50`
* **Visual:** `px-4 py-2 rounded-[6px] border border-[#262C36] bg-[#111317] text-white text-[12.5px] font-medium shadow-lg whitespace-nowrap`
* **Behavior:** `role="status" aria-live="polite"`, `150ms` enter/exit (`translateY(10px) → 0`), auto-dismiss `2200–2400ms`. **Strictly no leading colored dot.**

### 4.3 Tactile Swiss Foundry Keycap Anatomy (Screen 4)
* **Dimensions:** `width: 34px; height: 42px; padding: 5px 4px; border-radius: 5px;`
* **Resting:** `border: 1px solid #E4E6EB; background: #FFFFFF; box-shadow: 0 1px 0 #E4E6EB;` sitting over a continuous dashed baseline (`bottom-[13px] border-b border-dashed border-[#E4E6EB]`).
* **Outlier (`err >= 0.06`):** `border-color: rgba(255, 107, 0, 0.48); background: rgba(255, 107, 0, 0.03);`
* **Hover:** `transform: translateY(-2px); border-color: #111317; box-shadow: 0 3px 8px rgba(17,19,23,0.08);` reveals `6×6px` cobalt top viewfinder corners (`border-[#0062E6]`) and highlights the matching character span on the specimen above (`rgba(0,98,230,0.12)`).
* **Selected:** `background: #111317; border-color: #111317; color: #FFFFFF; transform: translateY(-2px);` with `#60A5FA` viewfinder corners.
* **Proportional Error Bar:** `h-[2.5px] w-full rounded-[1px]`, width `clamp(18%, 100%, Math.round((err / 0.1) * 100)%)`, color `#FF6B00` (`>= 0.06`), `#0066FF` (`>= 0.04`), `#0E9F6E` (`< 0.04`).

### 4.4 Sculpted Cumulus Clouds, Prismatic Flares & Sky Blueprints (Landing & Upload)
* **Cumulus SVG Filter (`#cumulusFilter`):** `feTurbulence` (`fractalNoise`, `baseFrequency="0.011 0.016"`, `numOctaves="4"`, `seed="7"`) → `feDisplacementMap` (`scale="42"`) → `feGaussianBlur` (`stdDeviation="6"`). Anchored strictly to the **bottom 35%** of the `1440×900` viewBox for `>= 4.5:1` white hero text contrast. Left bank drifts `translate3d(18px, -4px, 0)` (`46s`); right bank drifts `translate3d(-18px, -5px, 0)` (`52s`).
* **Film Grain:** Full-bleed `2.5%` opacity SVG `fractalNoise` (`baseFrequency="0.82"`, `numOctaves="3"`, `mix-blend-overlay`).
* **3 Diagonal Prismatic Flares:** `rotate(-16deg)`, `mix-blend-screen`, `opacity: 0.30–0.40`, mouse parallax `±9–16px`.
* **Top-Left Tilted `'a'` Blueprint (`-15deg`):** `520px` `Instrument Serif` `'a'` (`fill: rgba(255,255,255,0.035)`, `stroke: rgba(255,255,255,0.28)` `1.25px`), construction circles (`r=84/54` upper, `r=76/44` lower), `5×5px` `#0066FF` Bézier anchor squares with tangent circles, vertical UPM ruler (`500 UPM / 250 / 0`), and `OPTICAL SCALE 3.0×` stamp.
* **Upper-Right Cropped Vernier Aperture Dial:** Concentric rings at `(310, 240)` (`r=218/206/190/142/88`), `15°` radial degree ticks (`30° → −30°`), `#0066FF` West index needle, `3×3` Subpixel LCD Matrix (cyan left / orange right RGB fringe ticks) intersected by a Bézier spline (`SUBPIXEL → SPLINE · 2× DPR · ±0.001 EM`). Counter-parallaxes and rotates `±2.5°` on mousemove.

### 4.5 Razor-Sharp Glyph Microscope Math & SVG Geometry (Landing Beat 4A & Screen 4)
1. **Unscaled Local Coordinates (`getGlyphMetrics(idx)`):** Always read layout metrics (`offsetLeft`, `offsetTop`, `offsetWidth`, `offsetHeight`) on the character `<span>` inside the unscaled wrapper `#specimenTextWrap`:
   ```js
   const dx = (el.offsetLeft + el.offsetWidth / 2) - (wrap.offsetWidth / 2);
   const dy = (el.offsetTop + el.offsetHeight / 2) - (wrap.offsetHeight / 2);
   // Camera transform centers exact glyph:
   stage.style.transform = `scale(${zoomScale}) translate3d(${-dx}px, ${-dy}px, 0)`;
   ```
   *(Desktop `zoomScale = 3.4`; mobile `< 640px` `zoomScale = 2.4–2.5`.)*
2. **Non-Scaling-Stroke SVG (`#glyphInspectGeo`):** Positioned at `(el.offsetLeft, el.offsetTop, w, h)` with `viewBox="0 0 w h"` and `vector-effect="non-scaling-stroke"` on every primitive:
   * **All Glyphs:** Advance-width verticals (`x=0`, `x=w`), x-height (`0.30 * h`, cobalt dashed), baseline (`0.85 * h`, ink solid), 4 corner viewfinder ticks (`pad=6px`, `5px` arms, `#FF6B00` if `err >= 0.06` else `#0062E6`).
   * **Round bowls (`a d e o`):** Concentric outer (`min(w*0.48, (baseY-xhY)*0.48)`) & inner (`0.56×`) circles + baseline tangent handle bar.
   * **Vertical stems (`I l i t`):** Dual stem caliper rails (`cx ± max(2.2, w*0.18)`) + cap-height span (`0.14 * h`) + emerald `#0E9F6E` anchor.
   * **Arches / shoulders (`r n s y`):** Shoulder circle (`r = min(w*0.44, 14)`) + upper tangent handle bar + diagnostic ear anchor.
   * **Space / punctuation:** Lower advance-width caliper bracket.

---

## 5. Screen-by-Screen Production Specification

### Screen 0: Optical Loupe Landing Page (`/`)
* **Scroll Track & Loop:** `#scrollTrack` (`height: 640vh`) with `sticky top-0 h-screen overflow-hidden`. Driven by a 60fps `requestAnimationFrame` lerp (`lerp = 0.12`; `1` under `prefers-reduced-motion`). Math helpers: `clamp`, `rangeMap(v, a, b)`, `easeOutCubic(t) = 1 - (1 - t)^3`, `easeInOutCubic`.
* **Focus-Ring Ruler (`hidden sm:flex`, `right-4 top-1/2 -translate-y-1/2`):** 4 beats (`01 SKY`, `02 LOUPE`, `03 FIT`, `04 CSS`); active beat has `opacity: 1` and `20px` tick; inactive `opacity: 0.45` and `10px` tick; click scrolls smoothly to `[0, 0.34, 0.58, 0.96]`. Flips color from `text-white` to `text-[#111317]` at `p > 0.34`.
* **Machined Loupe Ring SVG (`184×184` at `50% 87%`):** Upper-left diagonal `#loupeGlassSheen` arc, `360°` focus-ring reticle (`r=85`, `stroke-dasharray="1 4.34"`), inner `0.75px` white ring (`r=81`), and 4 `#0062E6` cardinal ticks (N/E/S/W).

| Beat | Scroll Range `p` | Exact Interpolation & Visual Specification |
| :--- | :---: | :--- |
| **01 SKY** | `0.00 → 0.18` | Sky, clouds, `'a'` blueprint, Vernier dial, hero H1, `.pill-glossy` CTA, `"Scroll to focus"` cue (`fades 0.01 → 0.09`). Resting loupe `clip-path: circle(92px at 50% 87%)` reveals `3×` `'re'` with cyan (`−0.8px`) / orange (`+0.8px`) subpixel fringe, `1.4px` `#0066FF` outline, and `3× · INTER 600` stamp. |
| **02 LOUPE** | `0.18 → 0.44` | Hero copy & corner blueprints drift out (`0.12 → 0.30`). Loupe expands `radiusPx = 92 + (vmax * 1.45 - 92) * expandT`, `centerY = 87 - 37 * expandT`. Portal ring fades (`0.25 → 0.42`). Navbar condenses to glass pill & flips to dark ink at `p > 0.34`. Reveals `#EBEEF2` `8px` grid, pixel rulers, ghosted SaaS card (`740×420px`, `bg-white/92`, `opacity: 0.22` chrome), corner crop marks (`REGION 01 · 44×580 px`), and `"Ideas into reality."`. |
| **03 FIT** | `0.44 → 0.68` | Optimiser scrub (`fitT = easeOutCubic(rangeMap(p, 0.44, 0.68))`): `wght: 460 → 600`, `tracking: +0.018em → −0.029em`, `translateX: 10px → 0px`, target ink muted to `0.28` (`restores 0.66 → 0.74`). Live drafting guides: Cap/x-Height bracket (`44.0 px / 31.8 x-h / 0`), Stem Caliper (`4.6 px → 5.4 px`), Tracking Ticks (`gap: 18px → 10px`), `.optical-scan-line` (`0% → 96%`), and diagnostic Bézier nodes (`#bezierNodeA`, `#bezierNodeR`) snapping `#0066FF → #0E9F6E` at `fitT > 0.94`. Zero floating telemetry pills. |
| **04A SCAN** | `0.68 → 0.84` | Full-screen `100vw × 100vh` graph. Camera zooms onto `'r'` (`idx 11`, `0.68 → 0.73`) at `3.4×`, then pans right across `r → e → a → l` (`[11, 12, 13, 14]`, `0.73 → 0.84`). Non-focused glyphs dim to `0.14`, heatmap opacity scales with glyph error (`min(0.82, err * 7.8)`), and `#glyphInspectGeo` locks onto each glyph. |
| **04B FINALE** | `0.84 → 1.00` | **Camera Pull-Back → Architectural CSS Callouts:** `pullbackT` (`0.84 → 0.93`) pulls scale `3.4× → 1×`, lifts headline `−72px`, restores all glyphs to `1.0`, dissolves `#EBEEF2` (`rgb(235,238,242)`) → `#FFFFFF` (`rgb(255,255,255)`), and fades grid/drafting lines to `0`. At `0.88 → 0.96`: baseline rule expands (`scaleX: 0 → 1`), 3 vertical `1px` leader lines drop (`scaleY: 0 → 1`), and unboxed 3-column spec row (`01 · Typeface`, `02 · Metrics`, `03 · Exact CSS` + `Copy CSS`) fades in and dwells through `1.00`. |

* **Below-the-Fold Editorial Strip (`#editorial-strip`):** Pure `#FFFFFF`, `max-w-6xl`, `grid-cols-1 lg:grid-cols-12`, 4-row `1px`-divided plate (`01 CLI`, `02 REST API`, `03 MCP Server`, `04 Drop your own screenshot` interactive drag/click row) + minimal footer.

---

### Screen 1: Upload (`/upload`)
* **Background:** Full-bleed `.sky-gradient`, sculpted cumulus clouds, 3 diagonal flares, `1px` white drafting grid, top-left `'a'` blueprint, upper-right Vernier dial (`hidden md:block`).
* **Architectural Drop Plate (`max-w-[720px]`, `min-h-[296px]`):** `.optical-plate` (`rounded-[14px] p-2.5`) wrapping a `16px` grid `.optical-aperture` (`rounded-[9px]`) with `14×14px` corner crop marks (`┌ ┐ └ ┘`) that translate `±2px` outward and turn `#0066FF` on `dragover`.
  * **Micro-Stamps:** `PLATE 01 · READY` → `PLATE 01 · LOADED` (`#0062E6`) top-left; `PNG / JPEG / WEBP` top-right.
  * **Validation & Edge States:** Allowed MIME `image/png, image/jpeg, image/webp`; max `10 MB`; `< 40px` image height triggers inline amber alert (`#FFFBEB`, `border-[#D97706]/35`, `text-[#92400E]`). Supports file picker, drag/drop (with drag-depth counter), and global `⌘V` paste.
  * **Handoff:** Preview shows thumbnail (`max-h-36`), `name / W × H px / size`, `Replace`, and `.pill-glossy` `Analyse screenshot →` triggering a `1.2s` `#0062E6` progress bar (`→ /analyse` if `knownText` is set, else `→ /regions`).
* **Collapsible Options Bar:** `.glass-bar` (`rounded-[10px]`) collapsing `Known text`, `DPR` (`Auto | 1× | 2× | 3×`), and `Hinting` (`Auto | macOS / Win | Linux`).
* **Swiss Hairline Specimen Index:** `grid-cols-2 sm:grid-cols-4` unified `1px`-divided bar (`01 SaaS Hero` → `04 Pricing Table`) generating high-DPI offscreen canvas PNGs onto Plate 01.

---

### Screen 2: Region Select (`/regions`)
* **Layout:** Locked `h-screen` (`flex-col lg:flex-row`). Left fluid `.canvas-stage` (`8px` grid + `28×24px` edge-pinned rulers, `pt-6 pl-7`); Right `w-full lg:w-[360px]` (`max-h-[45vh] lg:max-h-none`).
* **Canvas Controls (inside rulers, `top-9 left-10 right-4`):** Floating glass `Select (V)` / `Draw box (B)` pill left; Zoom (`50%–200%`, `25%` button step, `10%` wheel step, `Space + Drag` pan) right.
* **Capture Plate:** `680×440px` screenshot framed by `12×12px` corner crop marks + `PLATE 01 · CAPTURE 1440×900` stamp.
  * Bounding boxes color-coded by cluster (`#0062E6` Heading, `#0D9488` Body, `#D97706` UI); fill alpha `1F` selected, `10` hovered, `00` idle; `Shift+Click` multi-select; custom drawn boxes require `w > 12px && h > 12px` and auto-focus their OCR input.
  * **Empty State:** If all boxes are removed, display centered frosted prompt directing the user to `Draw box (B)` or `Reset`.
* **Right Inspector (`360px`):**
  * Header: `DETECTED REGIONS · N`, `Reset`, Pairing C title (*"Select lines to inspect"*), `3 style clusters`.
  * Rows: `2px` left cluster hairline (`opacity: 1` selected / `0.35` unselected), `15×15px` architectural checkbox (`rounded-[2px]`), framed `01`–`05` stamp, inline editable OCR input, `W×H px`.
  * **Proofreader OCR Flag:** `< 85%` confidence applies `.ocr-uncertain` wavy underline + `§ 78% · verify OCR` marginalia note; editing the typo raises confidence to `100%` and clears the flag automatically.
  * Sticky Footer: `.pill-glossy` `Analyse selected (N) →` (disabled when `N === 0`) + secondary `Analyse all lines (N)`.

---

### Screen 3: Analysis Progress (`/analyse`)
* **Header (`48px`):** `TypeTrace` | live status mark (`▪` cobalt running, `✓` emerald `CONVERGED`, `×` amber `STOPPED`) left; Demo state tester (`Normal | Slow >8s | Error`) + `Cancel` right.
* **8-Stage Hairline Tracker:** `grid-cols-4 lg:grid-cols-8 divide-x divide-[#E4E6EB]` (`01 Preprocess` → `08 Output`) with live ms timings, `2px` cobalt bottom indicator + `4×4px` square tick when active, emerald `✓` when done.
* **Solver Pacing & Math:** Throttled to `~28 fps` (`34ms`) for authentic streamed-trace cadence (`2.8s` normal, `5.2s` slow). Stage allocation: `0.00–0.14` (Stages 1–5), `0.14–0.92` (`Fit`), `0.92–0.96` (`Verdict`), `0.96–1.00` (`Output`). `Inter` (`eased^0.92`) overtakes `Manrope` (`eased^1.35`) mid-fit (`p ≈ 0.38`).
* **Left Optimiser Stage:** `8px` subpixel grid + rulers + `660×270px` white specimen plate with corner crop marks, live Cap/x-Height/Stem/Tracking calipers, `.optical-scan-line`, and emerald Bézier lock-in.
  * Top-left `2px`-radius Swiss Proof Stamp (`✓ LOCKED / INTER 600 / Δ 0.018`); top-right `Skip animation →` / `↺ Replay fit`.
  * **Edge Overlays:** Slow run (`> 8s`) shows bottom hairline stamp (`§ Still fitting: candidate 6 of 10…`); Error shows `2px` `#D97706` top-bar modal with copyable Error ID (`err_fit_94a2c8`); Cancelled shows `2px` `#6B7280` top-bar modal with `Back to regions` + `Retry fit`.
* **Right `360px` Swiss Tabular Leaderboard:** Header houses `SOLVER LEADERBOARD`, `ITER X/40`, *"Ranking candidates"*, live `err`. 5 dynamically re-sorting rows with framed `01`–`05` stamps, `OFL`, tabular score, and `2px` residual bars. Sticky footer reveals `.pill-glossy` `Open Result & CSS →` on convergence.

---

### Screen 4: Result (`/result`)
* **Layout:** Locked `h-screen` (`flex-col lg:flex-row`). Left Evidence Stage + Right `w-full lg:w-[380px]` Answer Column.
* **Left Evidence Canvas:** Edge-pinned rulers + floating frosted toolbar (`Slider [1]` / `Overlay [2]` with `0–100%` opacity + `Normal/Difference` blend / `Difference [3]` heatmap) + 4 BG swatches (`Grey | Light | Dark | Checker`) + `Zoom` cycler (`100% / 200% / 340%`).
  * Clicking any bottom **Foundry Keycap** activates the `3.4×` Glyph Microscope (`460ms cubic-bezier(0.16, 1, 0.3, 1)`), hides the slider divider, dims surrounding glyphs to `0.14`, displays `#glyphInspectGeo`, and enables `←` / `→` stepping + `Esc` / `Reset 1×`.
* **Right `380px` Unboxed Swiss Specimen Column:**
  1. **Specimen Header:** `SPECIMEN MATCH` / `OFL`, `Inter` at `28px` beside `SemiBold 600`, 3-column `border-y` metric plate (`Match ✓ 97.4%` | `Residual 0.031` | `Margin +0.018`).
  2. **Code Card (`rounded-[6px]`):** `CSS | rem | Tailwind | JSON` tabs + `.pill-glossy` `Copy` button + syntax-highlighted `Commit Mono` output recalculated live from DPR (`px = Math.round(96 / dpr)` → `96px`, `48px`, `32px`).
  3. **Parameters:** `Weight (600)`, `Size (48 px)`, `Letter spacing (−0.029 em)`, `Line height (one line only)` with `2px` confidence bars (`96%`, `94%`, `88%`).
  4. **Candidates:** Top 3 rows with framed `01`–`03` stamps; hovering/focusing reveals `Compare →` navigating directly to Screen 5 (`/compare-candidates`).
  5. **DPR Calibration Strip:** `§ DPR assumed 2×` (updates to `set to N×` on click) + `1× | 2× | 3×` control.

---

### Screen 5: Candidate Compare (`/compare-candidates`)
* **Layout:** **Asymmetric Foundry Proof Sheet** — `grid-cols-1 lg:grid-cols-[1fr_340px]`. Fits desktop cleanly without vertical scrolling.
* **Header (`48px`):** `← Result` | `TypeTrace` left; quiet editorial matchup (`Inter vs. Manrope`) right. Zero pills or uppercase badges.
* **Left Proof Bench:**
  * Flush hairline control bar: `.hairline-tab` (`Stacked` | `Superimpose`), flat `Outline diff` checkbox (`D`, disabled at `opacity-40` in Superimpose mode), `"Click phrase to edit"`.
  * *Stacked Mode (Default):* Shared `0px` vertical left origin hairline, live `contenteditable` sync across both lines, measured `getBoundingClientRect().width` readouts (`+14 px wider` / `−8 px tighter` / `same width`), optional `#E65C00` `0.85px` Inter silhouette outline on runner-up.
  * *Superimpose Mode:* Same-baseline `#111317` Inter + `#0066FF` at `70%` runner-up.
  * *Decisive Characters (`a G R t 1`):* Flush `grid-cols-2 sm:grid-cols-5` hairline grid, `Side by side` / `Overlay all (S)` hairline tabs, click any cell to flip individually (`flippedCards` Set), Unicode codepoint (`U+0061`), and foundry cue (`tighter bowl`, `no spur`, `straight leg`, `angled top`, `flat beak`).
* **Right `340px` Sticky Decision Ledger (`#FAFAFA`):** 1-click runner-up switcher (`02 Manrope +0.018`, `03 Plus Jakarta Sans +0.033`, `04 DM Sans +0.041`), 6-row measured specs table, and decision footer (`.pill-glossy` `Keep Inter 600` + secondary `Switch to [Runner]`).

---

### Screen 6: Compare Mode (`/compare`)
* **Layout:** Locked `h-screen` vertical split — Top Synchronized Dual-Plate Stage (`h-[46vh] min-h-[290px] max-h-[420px]`) + Summary Bar + Scrollable Ranked CSS Fix Table.
* **Header (`48px`):** `TypeTrace` left; `Analyse` / `Compare` (active) / `Benchmark` center; flush `.hairline-tab` state switcher (`Mismatches`, `Identical`, `Content diff`, `Unpaired`) + `Replace pair` right.
* **Flush Bench Control Bar:** Integrated `Sync zoom` (`75%–200%`, `25%` step, `+/−/0`, `Space + Drag` synchronized pan) — zero floating rounded sync pill.
* **Synchronized Dual Plates (`16px` `.proof-grid`):** `PLATE A / REFERENCE` (`figma-export@2x.png`) and `PLATE B / IMPLEMENTATION` (`prod-build@2x.png`), framed by `1px` corner crop marks (`┌ ┐ └ ┘`). Region border color semantics: `#FF6B00` mismatch, `#0E9F6E` match, `#6B7280` content diff, dashed `#D97706` unpaired (`?` badge).
* **Summary Bar:** `3 regions checked` / typographic mismatch & match counts (zero circular dots) + `.pill-glossy` `Copy all fixes (N)` (disabled when `N === 0`; copies comment-annotated CSS blocks).
* **State Notices (Unboxed Hairline — zero `3px` left stripes):**
  * `Identical`: `✓ VERIFIED · All typography matches within sub-pixel tolerance.` (hides fix table)
  * `Content diff`: `§ REGION 02 · Text copy changed; flagged separately from style mismatches.`
  * `Unpaired`: `§ UNPAIRED · 1 region could not be paired automatically.` + `Pair manually` button (resolves Region 3 and appends its fix row).
* **Ranked CSS Fix Table:** `Property | Expected | Found | CSS fix | Action` sorted by visual impact.
  * Framed `01` / `03` region tags, unboxed syntax-colored CSS (`--syn-prop` / `--syn-val`), borderless typographic `Copy` link (turns emerald `Copied ✓`) beside hover `Inspect →` (opens region on Screen 4). Hovering any row highlights its region on both plates simultaneously.

---

## 6. Shared State, Responsive Breakpoints & Keyboard Matrix

### 6.1 Shared Application State Schema

```ts
export interface TypeTraceAppState {
  fileName: string;              // default: "saas-hero.png"
  imageUrl: string | null;       // ObjectURL (revoke on replace/unmount)
  imageWidth: number;            // default: 1440
  imageHeight: number;           // default: 900
  knownText: string;             // if non-empty, Upload skips Region Select -> Progress
  dpr: 'Auto' | 1 | 2 | 3;       // default numeric: 2
  dprUserSet: boolean;
  hinting: 'Auto' | 'macOS / Win' | 'Linux';
  specimenText: string;          // default: "Ideas into reality."
  selectedRegionIds: string[];
  primaryFont: 'Inter' | 'Manrope' | 'Plus Jakarta Sans' | 'DM Sans';
  runnerFont: 'Manrope' | 'Plus Jakarta Sans' | 'DM Sans';
}
```

### 6.2 Responsive Breakpoint Map

| Breakpoint | Behavior |
| :--- | :--- |
| **`< 640px` (Mobile)** | Landing Focus-Ring Ruler & Beat 2–3 Calipers hidden; Glyph Microscope zoom `2.4×–2.5×`; Sample Strip `2×2`; Stage Tracker `4×2`; Screen 5 Glyphs `2-col`. |
| **`640px–1023px` (`sm`/`md`)** | Focus-Ring Ruler & Calipers visible; Sample Strip `4-col`; Screen 5 Glyphs `5-col`; Sky blueprints (`'a'` + Vernier) visible at `>= 768px`; Split workspaces remain stacked vertically (`max-h-[42–45vh]` inspector). |
| **`>= 1024px` (`lg`)** | Full locked `h-screen` horizontal splits: Screens 2 & 3 (`1fr + 360px`), Screen 4 (`1fr + 380px`), Screen 5 (`1fr + 340px`), Stage Tracker `8-col`, Editorial Strip `5 + 7 col`. |

### 6.3 Scoped Keyboard Shortcut Matrix
*(Must only fire for the active route and never when focused inside `<input>`, `<textarea>`, `<select>`, or `contenteditable`)*

| Screen | Shortcuts |
| :--- | :--- |
| **Landing (`/`)** | `←` / `→` step glyph in Beat 4A, `Esc` reset to `1×` overview |
| **Upload (`/upload`)** | `⌘V` / `Ctrl+V` global clipboard image paste |
| **Region Select (`/regions`)** | `V` Select tool, `B` Draw box tool, `Space + Drag` pan, Wheel zoom |
| **Analysis Progress (`/analyse`)** | `Esc` cancel active run, `Space` / `R` replay when converged |
| **Result (`/result`)** | `1` Slider, `2` Overlay, `3` Difference, `C` Copy snippet, `←` / `→` move slider (`1%`, `Shift` `10%`) or step microscope glyph, `Esc` exit microscope |
| **Candidate Compare (`/compare-candidates`)** | `D` toggle outline diff, `S` toggle glyph overlay mode |
| **Compare Mode (`/compare`)** | `C` copy all fixes, `+` / `−` / `0` synchronized zoom, `Space + Drag` synchronized pan |

---

## 7. Motion, Accessibility, Performance & Prototype Cleanup Deltas

### 7.1 Motion, Layering & Accessibility
* **Motion Curves:** Micro-interactions `140–180ms ease-out` (zero bounce); microscope zoom `460–540ms cubic-bezier(0.16, 1, 0.3, 1)`; scroll lerp `0.12` at 60fps.
* **Reduced Motion:** `@media (prefers-reduced-motion: reduce)` disables cloud drift, status pulses, mouse parallax, and scroll lerp (`lerp = 1`), and jumps Screen 3 straight to its converged frame.
* **Performance Hygiene:** Pause Landing `requestAnimationFrame` & `mousemove` listeners whenever off `/` or `document.hidden`; call `URL.revokeObjectURL()` when replacing uploaded images.
* **ARIA & Focus:** Universal `2px solid #0062E6` (`outline-offset: 2px`) `:focus-visible` ring; `role="tablist"`/`"tab"`, `role="listbox"`/`"option"`, `role="dialog" aria-modal="true"`, `aria-pressed`, `aria-expanded`, and `aria-live="polite"` toasts.
* **Z-Index Scale:** `0` Canvas base → `10` Rulers & evidence overlays → `20` Floating toolbars & slider divider → `30` `48px` header & sidebars → `40` Landing focus-ring ruler & condensing nav → `50` Dialogs & toasts.

### 7.2 Mandatory Prototype-to-Production Cleanup Deltas
When porting from the downloaded standalone HTML files into production, apply these 5 fixes:
1. **Landing (`/`):** Restore the `p > 0.34` contrast flip in `renderScrollFrame` so `#navInner` condenses into `.glass-surface` with `#111317` text and `#focusRuler` switches from `text-white` to `text-[#111317]` over the light Specimen Lab.
2. **Toasts (Screens 1, 2, 6):** Strip the leftover `<span class="h-1.5 w-1.5 rounded-full bg-[#34D399]"></span>` green dot from toast markup to match Section 4.2.
3. **Region Select (`/regions`):** Close the unclosed `<p>` and `<div>` tags inside `#emptyCanvasPrompt` so the bottom-left interaction hint renders as a sibling rather than nested inside the hidden empty prompt.
4. **Result (`/result`):** Wire Candidate `Compare →` buttons directly to `/compare-candidates` (Screen 5) rather than opening the standalone inline `#compareModal`.
5. **Compare Mode (`/compare`):** Apply the full Pairing C + Anti-AI Chrome normalization documented in Screen 6 above (remove `JetBrains Mono`, pipe badge, rounded sync pill, circular dots, `3px` stripe banners, boxed `<code>` pills, and bordered `Copy` buttons).