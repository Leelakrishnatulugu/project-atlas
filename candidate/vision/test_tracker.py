"""End-to-end tracker test on the synthetic video (absence segment 110-149)."""
import math
import os
import time

import cv2

from segmenter_tracker import SegmenterTracker

path = os.path.join(os.path.dirname(__file__), "out", "test.mp4")
cap = cv2.VideoCapture(path)
ok, first = cap.read()
assert ok, "run make_test_video.py first"

# Stand-in for the grounder: rough box around the red target on frame 0.
cx, cy = 320 + 150 * math.sin(0), 240 + 80 * math.cos(0)
tr = SegmenterTracker()
assert tr.init(first, [int(cx - 60), int(cy - 35), 120, 70])

statuses, lat = [], []
i = 0
frame = first
while ok:
    t0 = time.perf_counter()
    r = tr.update(frame, i * 1000.0 / 30.0)
    lat.append((time.perf_counter() - t0) * 1000)
    statuses.append(r["status"])
    if i in (50, 100, 200):
        print(f"frame {i}: {r['status']} area={r['area_px']} "
              f"centroid={None if r['centroid_px'] is None else [round(v, 1) for v in r['centroid_px']]}")
    ok, frame = cap.read()
    i += 1

absent = statuses[110:150]
failures = 0

def check(name, cond):
    global failures
    print(("OK  " if cond else "BAD ") + name)
    failures += 0 if cond else 1

check("tracking before absence", all(s == "TRACKING" for s in statuses[:105]))
check("goes REACQUIRING during absence", "REACQUIRING" in absent)
check("goes LOST during absence", "LOST" in absent)
check("TRACKING again after return", all(s == "TRACKING" for s in statuses[170:]))
lat.sort()
avg = sum(lat) / len(lat)
p95 = lat[int(0.95 * len(lat))]
print(f"latency avg={avg:.2f} ms  p95={p95:.2f} ms  -> {1000/avg:.0f} FPS avg")
check("sustains >= 15 FPS", 1000 / avg >= 15)
print("\nALL PASSED" if failures == 0 else f"\n{failures} FAILED")