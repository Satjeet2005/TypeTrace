"""The capture watchdog kills a stalled run's process group, records the page as hung and resumes."""

from __future__ import annotations

import csv
import os
import sys
import textwrap
from pathlib import Path

from bench.capture import watchdog

FAKE = textwrap.dedent(
    """
    import os, subprocess, sys, time
    urls, done, log = sys.argv[1:4]
    for u in open(urls).read().split():
        if u in open(done).read().split():
            continue
        if u == "hang":
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
            open(os.path.join(os.path.dirname(done), "child.pid"), "w").write(str(child.pid))
            time.sleep(600)
        open(done, "a").write(u + "\\n")
        print("done", u, flush=True)
    """
)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_stall_kills_group_marks_hung_and_resumes(tmp_path: Path) -> None:
    (tmp_path / "urls.txt").write_text("a\nhang\nb\n")
    done = tmp_path / "pages_done.txt"
    done.write_text("")
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    log = tmp_path / "run.log"
    hung = watchdog.run_watchdog(
        [sys.executable, str(script), str(tmp_path / "urls.txt"), str(done), str(log)],
        cwd=tmp_path,
        log=log,
        done_file=done,
        hung_file=tmp_path / "hung.txt",
        urls=["a", "hang", "b"],
        stall_s=1.5,
        poll_s=0.3,
        say=lambda _: None,
    )
    assert hung == ["hang"]
    assert (tmp_path / "hung.txt").read_text().split() == ["hang"]
    assert done.read_text().split() == ["a", "hang", "b"]
    assert not _alive(int((tmp_path / "child.pid").read_text()))  # no orphaned child


def test_approved_urls_and_pending(tmp_path: Path) -> None:
    f = tmp_path / "c.csv"
    with f.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["url", "category", "robots_ok", "notes", "approved"])
        w.writerow(["https://a.example", "x", "true", "", "yes"])
        w.writerow(["https://b.example", "x", "false", "", ""])
        w.writerow(["https://c.example", "x", "true", "", "yes"])
    urls = watchdog.approved_urls(f)
    assert urls == ["https://a.example", "https://c.example"]
    done = tmp_path / "done.txt"
    done.write_text("https://a.example\n")
    assert watchdog.pending(urls, done) == ["https://c.example"]
