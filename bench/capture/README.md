# Real-capture tooling (`bench/capture/`)

Evaluation-only capture of public pages with Playwright Chromium: element screenshots, computed typography
and the face that actually loaded. Polite (user agent `TypeTraceEval`, robots.txt, a delay between pages,
one page per host, a ToS denylist) and never redistributed. Fonts and images stay under `data-b/` (gitignored);
only manifests (hashes, labels, no images or text) are committed in `manifests/`.

```bash
python -m bench.capture candidates  [--tranco N --out PATH]        # draft URL list for human approval
python -m bench.capture candidates2                                # second batch, hosts disjoint from batch 1
python -m bench.capture capture --urls CSV --name NAME [--max-pages N] [--resume]
python -m bench.capture freeze [--verify]                          # real-eval2: gate-only manifest hash
python -m bench.capture.yield_report --name NAME --urls CSV --log LOG --out MD   # why pages gave no samples
```

## Long captures: the stall watchdog

A page can hang the browser driver without any Playwright timeout firing, which stalls a multi-hour run.
Run long captures through the watchdog instead of `capture` directly (in `tmux`, it survives disconnects):

```bash
python -m bench.capture.watchdog --urls data-b/url-candidates-2.csv --name real-eval2 \
    --log data-b/real-eval2.log --max-pages 575
```

It starts `capture ... --resume` in its own process group. If the log is silent for `--stall-s` seconds
(default 420) it kills the whole group (capture, driver and all Chromium children, so no orphans), appends the
first page not yet done to `pages_done.txt` (the resumed run skips it) and to `hung.txt`, and restarts. Report
the pages in `hung.txt` as **failed: hung**. It stops when every approved page is done and prints
`capture complete`. `real-eval2` was captured with an earlier, equivalent script (`data-b/watch_capture.py`, untracked; its text is
kept in `docs/reports/real-eval2-watchdog-original.py.txt`). `bench/capture/watchdog.py` is the cleaned-up, tested
version of the same logic. The run had one hung page, `about.gitlab.com`.
