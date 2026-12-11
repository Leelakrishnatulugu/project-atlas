"""Geometry test on synthetic rotated rectangles with exact ground truth."""
import math

import cv2
import numpy as np

from mask_geometry import clean_mask, mask_geometry

W, H = 640, 480
CX, CY = 320.0, 240.0
RECT_W, RECT_H = 200.0, 60.0  # long side 200, short side 60


def draw_rect(angle_deg):
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    corners = []
    for dx, dy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
        px, py = dx * RECT_W / 2, dy * RECT_H / 2
        corners.append([CX + c * px - s * py, CY + s * px + c * py])
    img = np.zeros((H, W), np.uint8)
    cv2.fillPoly(img, [np.round(np.array(corners)).astype(np.int32)], 255)
    return img


def angle_diff(a, b):
    return abs((a - b + 90.0) % 180.0 - 90.0)


failures = 0
for angle in [0, 30, 45, 90, 135]:
    img = draw_rect(angle)
    # add salt noise far from the shape
    for (x, y) in [(20, 20), (600, 30), (40, 450), (610, 440)]:
        img[y:y + 3, x:x + 3] = 255
    g = mask_geometry(clean_mask(img))
    exp_area = RECT_W * RECT_H
    ok_c = math.hypot(g["centroid_px"][0] - CX, g["centroid_px"][1] - CY) < 1.0
       # Rasterizing a filled shape also colors boundary pixels (about half the
    # perimeter, ~2.2% here), so allow 3% instead of an exact match.
    ok_a = abs(g["area_px"] - exp_area) / exp_area < 0.03
    ok_t = angle_diff(g["orientation_deg"], angle) < 1.5
    status = "OK " if (ok_c and ok_a and ok_t) else "BAD"
    failures += 0 if status == "OK " else 1
    print(f"{status} angle={angle:3d}  got angle={g['orientation_deg']:6.2f}  "
          f"area={g['area_px']} (exp {exp_area:.0f})  "
          f"centroid=({g['centroid_px'][0]:.2f}, {g['centroid_px'][1]:.2f})")

empty = mask_geometry(np.zeros((H, W), np.uint8))
assert empty["area_px"] == 0 and empty["centroid_px"] is None, "empty mask must report area 0"
print("OK  empty mask reports area 0 (needed for LOST status)")

print("\nALL PASSED" if failures == 0 else f"\n{failures} FAILED")