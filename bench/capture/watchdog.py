"""Stall watchdog for long captures: kill a hung run, mark its page ``failed: hung``, resume.

A page can hang the browser driver (no Playwright timeout fires). The watchdog runs the capture command in
its own process group and, when the log has been silent for ``stall_s`` seconds, kills the whole group
(capture, Playwright driver and every Chromium child, so nothing is orphaned), appends the first page that
is not yet done to ``pages_done.txt`` (so the resumed run skips it) and to ``hung.txt`` (reported as
``failed: hung``), and restarts with ``--resume``. It ends when every approved page is done.

    python -m bench.capture.watchdog --urls data-b/url-candidates-2.csv --name real-eval2 \
        --log data-b/real-eval2.log --max-pages 575
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

DEFAULT_STALL_S = 420.0
DEFAULT_POLL_S = 30.0


def approved_urls(urls_csv: Path) -> list[str]:
    """Approved URLs in file order (the order the capture visits them)."""
    with urls_csv.open(newline="") as fh:
        return [
            r["url"].strip() for r in csv.DictReader(fh) if r.get("approved", "").strip() == "yes"
        ]


def pending(urls: Sequence[str], done_file: Path) -> list[str]:
    done = set(done_file.read_text().split()) if done_file.exists() else set()
    return [u for u in urls if u not in done]


def mark_hung(url: str, done_file: Path, hung_file: Path) -> None:
    """Record ``url`` as finished (skipped on resume) and as ``failed: hung``."""
    for f in (done_file, hung_file):
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a") as fh:
            fh.write(url + "\n")


def kill_group(proc: subprocess.Popen[bytes]) -> None:
    """SIGKILL the capture's whole process group (it was started with ``start_new_session``)."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def run_watchdog(
    cmd: Sequence[str],
    *,
    cwd: Path,
    log: Path,
    done_file: Path,
    hung_file: Path,
    urls: Sequence[str],
    stall_s: float = DEFAULT_STALL_S,
    poll_s: float = DEFAULT_POLL_S,
    say: Callable[[str], None] = print,
) -> list[str]:
    """Run ``cmd`` until every URL is done; returns the URLs killed as hung."""
    hung: list[str] = []
    log.parent.mkdir(parents=True, exist_ok=True)
    while todo := pending(urls, done_file):
        with log.open("a") as out:
            proc = subprocess.Popen(
                list(cmd), cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
            )
        stalled = False
        while proc.poll() is None:
            time.sleep(poll_s)
            if proc.poll() is None and time.time() - log.stat().st_mtime > stall_s:
                stuck = pending(urls, done_file)[0]
                kill_group(proc)
                mark_hung(stuck, done_file, hung_file)
                hung.append(stuck)
                say(f"stalled on {stuck}: failed: hung")
                stalled = True
        if not stalled and proc.returncode != 0 and pending(urls, done_file) == todo:
            time.sleep(max(poll_s, 1.0))  # crashed without progress: do not spin
    say("capture complete")
    return hung


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--urls", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--max-pages", type=int, default=500)
    ap.add_argument("--data", type=Path, default=Path("data-b/real"))
    ap.add_argument("--stall-s", type=float, default=DEFAULT_STALL_S)
    ap.add_argument("--poll-s", type=float, default=DEFAULT_POLL_S)
    a = ap.parse_args()
    d = a.data / a.name
    cmd = [
        sys.executable, "-m", "bench.capture", "capture", "--urls", str(a.urls), "--name", a.name,
        "--max-pages", str(a.max_pages), "--resume",
    ]  # fmt: skip
    run_watchdog(
        cmd, cwd=Path.cwd(), log=a.log, done_file=d / "pages_done.txt", hung_file=d / "hung.txt",
        urls=approved_urls(a.urls), stall_s=a.stall_s, poll_s=a.poll_s,
    )  # fmt: skip


if __name__ == "__main__":
    main()
