"""Generate a synthetic test video: a red rotated rectangle that moves,
vanishes for a while, then re-enters. Writes candidate/vision/out/test.mp4."""
import math
import os

import cv2
import numpy as np

W, H, FPS, N = 640, 480, 30, 240
out_dir = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, "test.mp4")

vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
rng = np.random.default_rng(0)
for i in range(N):
    frame = np.full((H, W, 3), (200, 200, 200), np.uint8)
    # distractor: a blue square that never goes away
    cv2.rectangle(frame, (60, 60), (140, 140), (200, 60, 30), -1)
    visible = not (110 <= i < 150)  # target absent for 40 frames
    if visible:
        cx = 320 + 150 * math.sin(i / 40.0)
        cy = 240 + 80 * math.cos(i / 55.0)
        ang = i * 2.0
        rect = ((cx, cy), (120, 60), ang)
        box = cv2.boxPoints(rect).astype(np.int32)
        cv2.fillPoly(frame, [box], (30, 30, 220))  # BGR red
    noise = rng.normal(0, 4, frame.shape)
    frame = np.clip(frame.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    vw.write(frame)
vw.release()
print("wrote", path, f"({N} frames, target absent frames 110-149)")
