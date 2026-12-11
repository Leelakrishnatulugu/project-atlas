"""Mask cleaning and spatial geometry, computed directly from a binary mask."""
import math

import cv2
import numpy as np


def clean_mask(mask, kernel_size=5):
    """Binarize, remove specks (open), fill small holes (close), keep the largest blob."""
    m = (mask > 0).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return np.zeros_like(m)
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return ((labels == largest) * 255).astype(np.uint8)


def mask_geometry(mask):
    """Centroid, bbox, orientation and area from a binary mask.

    Image coordinates: x to the right, y down. orientation_deg is the angle of
    the principal (long) axis from the +x axis, in [0, 180).
    """
    h, w = mask.shape[:2]
    area = int(np.count_nonzero(mask))
    if area == 0:
        return {
            "area_px": 0,
            "area_pct": 0.0,
            "centroid_px": None,
            "centroid_norm": None,
            "bbox": None,
            "orientation_deg": None,
        }
    m = cv2.moments(mask, binaryImage=True)
    cx = m["m10"] / m["m00"]
    cy = m["m01"] / m["m00"]
    theta = 0.5 * math.degrees(math.atan2(2.0 * m["mu11"], m["mu20"] - m["mu02"]))
    theta = round(theta % 180.0, 2)
    if theta >= 180.0:  # 180 is the same axis as 0
        theta = 0.0
    x, y, bw, bh = cv2.boundingRect(mask)
    return {
        "area_px": area,
        "area_pct": 100.0 * area / float(w * h),
        "centroid_px": [cx, cy],
        "centroid_norm": [cx / w, cy / h],
        "bbox": [int(x), int(y), int(bw), int(bh)],
        "orientation_deg": theta,
    }