# Self-hosted fonts

Everything is self-hosted except Switzer, which is loaded from the Fontshare CSS API (a font request only; no screenshot or page data is sent).

| Font | Role | File | Licence |
|---|---|---|---|
| Switzer 400/500/600/700 | UI | **not bundled**: loaded from the Fontshare CSS API (`ui/index.html`) | ITF Free Font License: the files may not be redistributed, so they are not in the repository. Fallback stack: Inter (OFL), then the system UI font |
| Commit Mono 400/700 | values, code | `@fontsource/commit-mono` (npm) | OFL-1.1 |
| Inter (variable, wght, latin) | landing specimen headline | `inter-latin-wght.woff2` (from `@fontsource-variable/inter`) | OFL-1.1 |
| IBM Plex Mono | fallback mono | `@fontsource/ibm-plex-mono` (npm) | OFL-1.1 |
| Instrument Serif | editorial accent | `@fontsource/instrument-serif` (npm) | OFL-1.1 |

Specimen fonts (the matched font in the Result header) are not bundled: the app loads the engine's
own font file from `GET /v1/fonts/{font_id}/file` (open-licence families only).
