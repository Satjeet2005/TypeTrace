# Self-hosted fonts

The app makes no third-party font requests (it is local-first and shows the user's screenshots).

| Font | Role | File | Licence |
|---|---|---|---|
| Switzer 400/500/600/700 | UI | `switzer-*.woff2` (Fontshare) | Fontshare / ITF Free Font License: free for personal and commercial use, web embedding allowed. Re-check the licence at https://www.fontshare.com/fonts/switzer before shipping |
| Commit Mono 400/700 | values, code | `@fontsource/commit-mono` (npm) | OFL-1.1 |
| Inter (variable, wght, latin) | landing specimen headline | `inter-latin-wght.woff2` (from `@fontsource-variable/inter`) | OFL-1.1 |
| IBM Plex Mono | fallback mono | `@fontsource/ibm-plex-mono` (npm) | OFL-1.1 |
| Instrument Serif | editorial accent | `@fontsource/instrument-serif` (npm) | OFL-1.1 |

Specimen fonts (the matched font in the Result header) are not bundled: the app loads the engine's
own font file from `GET /v1/fonts/{font_id}/file` (open-licence families only).
