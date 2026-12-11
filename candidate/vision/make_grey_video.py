"""Synthetic test: a silver (low-saturation) bar on a dark background, absent frames 110-149."""
import math
import os

import cv2
import numpy as np

W, H, FPS, N = 640, 480, 30, 240
out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, "test_grey.mp4")

vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
rng = np.random.default_rng(1)
for i in range(N):
    frame = np.full((H, W, 3), (70, 70, 70), np.uint8)               # dark grey background
    cv2.rectangle(frame, (60, 60), (140, 140), (60, 120, 200), -1)    # coloured distractor
    if not (110 <= i < 150):
        cx = 320 + 150 * math.sin(i / 40.0)
        cy = 240 + 80 * math.cos(i / 55.0)
        box = cv2.boxPoints(((cx, cy), (120, 60), i * 2.0)).astype(np.int32)
        cv2.fillPoly(frame, [box], (205, 205, 205))                   # silver
    noise = rng.normal(0, 4, frame.shape)
    frame = np.clip(frame.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    vw.write(frame)
vw.release()
print("wrote", path, "(silver bar at frame 0 centre ~ (320, 320); absent 110-149)")