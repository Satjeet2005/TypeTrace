---
title: TypeTrace
emoji: 🔠
colorFrom: gray
colorTo: blue
sdk: gradio
sdk_version: 6.34.0
python_version: "3.12"
app_file: app.py
pinned: false
license: mit
short_description: Font, weight, size and CSS from a UI screenshot
---

# TypeTrace

Upload a screenshot of UI text and get the font, weight, size, letter spacing and the CSS to reproduce it,
verified by re-rendering the text with the real font file. Source, results and limitations:
**https://github.com/Satjeet2005/TypeTrace**

* **ZeroGPU Space.** The two neural steps (DINOv2 line embedding, glyph CNN) run on a GPU slot; everything else
  runs on CPU, and if the GPU quota is used up the same models run on CPU (response header
  `X-TypeTrace-Compute`). The Space sleeps when idle; the first request after a sleep takes about 30-40 s
  (container restart, model and index load). An analysis takes about 6 s once warm.
* **No signup needed, but rate limited.** There is also a static gallery with recorded results:
  [satjeetsingh/TypeTrace-gallery](https://huggingface.co/spaces/satjeetsingh/TypeTrace-gallery).
* **Public-demo limits:** uploads up to 5 MB and 4096 px per side, a per-IP rate limit, uploads are deleted
  after 20 minutes and nothing is stored. URL mode is switched off.
* The index holds 298 open-licence (OFL / Apache / UFL) families, so fonts outside it, such as SF Pro or
  Segoe, correctly come back as `unknown` with the closest open alternative. Latin text only.
* The interface font Switzer is loaded from Fontshare; no font file of it is in this Space.
* This Space runs the engine's REST API and the React UI. The Gradio SDK is the ZeroGPU runtime; its only
  page is a GPU self-test at `/gradio`.
