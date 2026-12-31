"""Run the real-eval2 capture with a stall watchdog: if the log is silent for STALL s, kill the capture's
process tree, mark the stuck page as done (logged in hung.txt, zero samples) and resume."""
import csv, os, signal, subprocess, time
from pathlib import Path
ROOT = Path("/home/satjeet/Desktop/typetrace-b"); D = ROOT / "data-b"
LOG = D / "real-eval2.log"; DONE = D / "real/real-eval2/pages_done.txt"; STALL = 420
CMD = ["uv", "run", "--no-sync", "python", "-m", "bench.capture", "capture", "--urls", "data-b/url-candidates-2.csv",
       "--name", "real-eval2", "--max-pages", "575", "--resume"]
def pending():
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    rows = [r["url"].strip() for r in csv.DictReader(open(D / "url-candidates-2.csv")) if r["approved"] == "yes"]
    return [u for u in rows if u not in done]
while True:
    todo = pending()
    if not todo:
        break
    p = subprocess.Popen(CMD, cwd=ROOT, stdout=open(LOG, "a"), stderr=subprocess.STDOUT, start_new_session=True)
    while p.poll() is None:
        time.sleep(30)
        if time.time() - LOG.stat().st_mtime > STALL:
            stuck = pending()[0]
            os.killpg(p.pid, signal.SIGKILL)
            subprocess.run(["pkill", "-f", "chrome-headless-shell.*real-eval2"], check=False)
            with open(DONE, "a") as fh: fh.write(stuck + "\n")
            with open(D / "real/real-eval2/hung.txt", "a") as fh: fh.write(stuck + "\n")
            print("stalled on", stuck, flush=True)
            break
    else:
        if p.returncode != 0 and pending() == todo:
            time.sleep(60)  # crash without progress: avoid a hot loop
print("capture complete", flush=True)
