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
short_description: Font, weight, size and CSS from a UI screenshot, verified by re-rendering
---

# TypeTrace

Upload a screenshot of UI text and get the font, weight, size, letter spacing and the CSS to reproduce it,
verified by re-rendering the text with the real font file. Source, results and limitations:
**https://github.com/Satjeet2005/TypeTrace**

* **Free Space, CPU only.** It sleeps when idle; the first request after a sleep is slow (the container
  restarts and loads the model and index, tens of seconds). An analysis takes a few seconds once warm.
* **Public-demo limits:** uploads up to 5 MB and 4096 px per side, a per-IP rate limit, uploads are deleted
  after 20 minutes and nothing is stored. URL mode is switched off.
* The index holds 298 open-licence (OFL / Apache / UFL) families, so fonts outside it, such as SF Pro or
  Segoe, correctly come back as `unknown` with the closest open alternative. Latin text only.
* The interface font Switzer is loaded from Fontshare; no font file of it is in this Space.
* This Space runs the engine's REST API and the static UI (the Gradio SDK is only the free-tier runtime;
  there is no Gradio interface).
