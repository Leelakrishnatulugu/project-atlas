"""One-command verification: geometry test, end-to-end status cycle, FPS benchmark."""
import json
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "out")
fails = 0


def run(args):
    r = subprocess.run([sys.executable] + args, cwd=here, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip())
    return r.returncode == 0


print("== 1. Mask geometry vs exact ground truth ==")
fails += 0 if run(["test_geometry.py"]) else 1

print("\n== 2. Tracker latency / FPS benchmark ==")
fails += 0 if run(["test_tracker.py"]) else 1

print("\n== 3. End-to-end runner on synthetic video (absence frames 110-149) ==")
ok = run(["runner.py", "--prompt", "the red bar", "--video",
          os.path.join("out", "test.mp4"), "--mock-bbox", "auto"])
rows = [json.loads(l) for l in open(os.path.join(out, "tracks.jsonl"), encoding="utf-8")]
st = [r["status"] for r in rows]
seq = [s for i, s in enumerate(st) if i == 0 or s != st[i - 1]]
print("status sequence:", " -> ".join(seq))
lost_ok = all(r["area_px"] == 0 for r in rows if r["status"] == "LOST")
cycle = any(seq[i:i + 3] == ["TRACKING", "REACQUIRING", "LOST"] for i in range(len(seq)))
back = seq[-1] == "TRACKING"
print(("OK  " if cycle else "BAD ") + "TRACKING -> REACQUIRING -> LOST during absence")
print(("OK  " if back else "BAD ") + "re-acquired to TRACKING after return")
print(("OK  " if lost_ok else "BAD ") + "LOST frames report area_px = 0")
fails += 0 if (ok and cycle and back and lost_ok) else 1

print("\nALL VERIFICATION PASSED" if fails == 0 else f"\n{fails} CHECK(S) FAILED")
sys.exit(1 if fails else 0)
