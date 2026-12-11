"""Fast local segmentation + tracking by color model, with LOST/REACQUIRING logic."""
import math

import cv2
import numpy as np

from mask_geometry import clean_mask, mask_geometry

TRACKING, REACQUIRING, LOST = "TRACKING", "REACQUIRING", "LOST"


class SegmenterTracker:
    def __init__(self, work_width=640, min_area_px=150, max_jump_frac=0.25,
                 miss_to_reacquire=3, miss_to_lost=15, search_margin=1.5):
        self.work_width = work_width
        self.min_area_px = min_area_px
        self.max_jump_frac = max_jump_frac      # max centroid jump, as fraction of frame diagonal
        self.miss_to_reacquire = miss_to_reacquire
        self.miss_to_lost = miss_to_lost
        self.search_margin = search_margin      # search window = bbox * this factor
        self.hist = None
        self.mode = "color"      # "color" (hue/sat histogram) or "grey" (brightness histogram)
        self.grey_hist = None
        self.status = LOST
        self.misses = 0
        self.last_centroid = None
        self.last_bbox = None
        self.last_area = None
        self.prev_ts = None
        self.velocity = None

    # ---------- setup ----------
    def _prep(self, frame):
        h, w = frame.shape[:2]
        scale = self.work_width / float(w) if w > self.work_width else 1.0
        small = cv2.resize(frame, None, fx=scale, fy=scale) if scale != 1.0 else frame
        return cv2.cvtColor(small, cv2.COLOR_BGR2HSV), scale

    def has_model(self):
        return self.hist is not None

    def init(self, frame, bbox):
        """Build the model from a rough [x, y, w, h] box (full-frame pixels)."""
        hsv, s = self._prep(frame)
        x, y, w, h = [int(v * s) for v in bbox]
        x, y = max(x, 0), max(y, 0)
        roi = hsv[y:y + max(h, 1), x:x + max(w, 1)]
        if roi.size == 0:
            return False
        m = cv2.inRange(roi, (0, 40, 40), (180, 255, 255))
        colored = cv2.countNonZero(m)
        if colored >= max(20, 0.15 * roi.shape[0] * roi.shape[1]):
            hist = cv2.calcHist([roi], [0, 1], m, [30, 32], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 255, cv2.NORM_MINMAX)
            self.hist, self.mode = hist, "color"
        else:
            # low-saturation object: model brightness, but only if it differs from the ring around the box
            H_, W_ = hsv.shape[:2]
            pad = max(int(0.5 * max(w, h)), 10)
            x0, y0 = max(x - pad, 0), max(y - pad, 0)
            x1, y1 = min(x + w + pad, W_), min(y + h + pad, H_)
            outer = hsv[y0:y1, x0:x1, 2].astype(np.float32)
            ring = np.ones(outer.shape, bool)
            ring[y - y0:y - y0 + roi.shape[0], x - x0:x - x0 + roi.shape[1]] = False
            if ring.sum() < 50:
                return False
            inner_v = float(np.median(roi[:, :, 2]))
            ring_v = float(np.median(outer[ring]))
            if abs(inner_v - ring_v) < 25:
                return False  # box looks like background, not an object
            hist = cv2.calcHist([roi], [2], None, [32], [0, 256])
            cv2.normalize(hist, hist, 0, 255, cv2.NORM_MINMAX)
            self.hist, self.mode = hist, "grey"
        self.status = TRACKING
        self.misses = 0
        self.last_bbox = [x, y, w, h]
        self.last_centroid = [x + w / 2.0, y + h / 2.0]
        self.last_area = None
        return True

    # ---------- per frame ----------
    def _candidate_mask(self, hsv, window):
        if self.mode == "grey":
            back = cv2.calcBackProject([hsv], [2], self.hist, [0, 256], 1)
        else:
            back = cv2.calcBackProject([hsv], [0, 1], self.hist, [0, 180, 0, 256], 1)
        back = cv2.GaussianBlur(back, (5, 5), 0)
        _, mask = cv2.threshold(back, 60, 255, cv2.THRESH_BINARY)
        if window is not None:
            wx, wy, ww, wh = window
            gated = np.zeros_like(mask)
            gated[wy:wy + wh, wx:wx + ww] = mask[wy:wy + wh, wx:wx + ww]
            mask = gated
        return mask

    def _search_window(self, shape):
        h, w = shape[:2]
        if self.status != TRACKING or self.last_bbox is None:
            return None  # whole frame
        bx, by, bw, bh = self.last_bbox
        cx, cy = bx + bw / 2.0, by + bh / 2.0
        ww = max(bw * self.search_margin * 2, 80)
        wh = max(bh * self.search_margin * 2, 80)
        x0, y0 = int(max(cx - ww / 2, 0)), int(max(cy - wh / 2, 0))
        x1, y1 = int(min(cx + ww / 2, w)), int(min(cy + wh / 2, h))
        return (x0, y0, x1 - x0, y1 - y0)

    def update(self, frame, timestamp_ms):
        """Process one frame. Returns a dict with status + geometry (full-frame pixels)."""
        fh, fw = frame.shape[:2]
        if not self.has_model():
            return self._result(frame, None, np.zeros((fh, fw), np.uint8), timestamp_ms)

        hsv, s = self._prep(frame)
        window = self._search_window(hsv.shape)
        raw = self._candidate_mask(hsv, window)
        mask = clean_mask(raw)
        if self.status == TRACKING and self.last_centroid is not None:
            n, labels, stats, cents = cv2.connectedComponentsWithStats(
                (raw > 0).astype(np.uint8), connectivity=8)
            best, best_d = None, 1e9
            for k in range(1, n):
                if stats[k, cv2.CC_STAT_AREA] < self.min_area_px:
                    continue
                d = math.dist(cents[k], self.last_centroid)
                if d < best_d:
                    best, best_d = k, d
            if best is not None:
                mask = clean_mask((labels == best).astype(np.uint8) * 255)
        geo = mask_geometry(mask)
        if self.status != TRACKING:
            self.last_area = None
        good = geo["area_px"] >= self.min_area_px
        if good and self.last_area:
            ratio = geo["area_px"] / float(self.last_area)
            if ratio < 0.4 or ratio > 2.5:
                good = False  # size changed implausibly: probably background leakage
        if good and self.last_centroid is not None and self.status == TRACKING:
            diag = math.hypot(*mask.shape[::-1])
            jump = math.dist(geo["centroid_px"], self.last_centroid)
            if jump > self.max_jump_frac * diag:
                good = False  # impossible teleport / noise spike

        if good:
            if self.status != TRACKING and self.misses > 0:
                pass  # re-acquired
            self.status = TRACKING
            self.misses = 0
            self.last_centroid = list(geo["centroid_px"])
            self.last_bbox = list(geo["bbox"])
            self.last_area = geo["area_px"]
        else:
            self.misses += 1
            if self.misses >= self.miss_to_lost:
                self.status = LOST
            elif self.misses >= self.miss_to_reacquire:
                self.status = REACQUIRING
            mask = np.zeros_like(mask)
            geo = mask_geometry(mask)

        # back to full-frame coordinates
        if s != 1.0:
            mask = cv2.resize(mask, (fw, fh), interpolation=cv2.INTER_NEAREST)
            geo = mask_geometry(mask)
        return self._result(frame, geo, mask, timestamp_ms)

    def _result(self, frame, geo, mask, timestamp_ms):
        if geo is None:
            geo = mask_geometry(mask)
        vel = None
        if geo["centroid_px"] is not None and self.prev_ts is not None and self._prev_c is not None:
            dt = max(timestamp_ms - self.prev_ts, 1e-3) / 1000.0
            dx = geo["centroid_px"][0] - self._prev_c[0]
            dy = geo["centroid_px"][1] - self._prev_c[1]
            vel = {"dx_px": dx, "dy_px": dy, "speed_px_s": math.hypot(dx, dy) / dt}
        if geo["centroid_px"] is not None:
            self._prev_c = list(geo["centroid_px"])
        else:
            self._prev_c = None
        self.prev_ts = timestamp_ms
        out = dict(geo)
        out["status"] = self.status
        out["velocity"] = vel
        out["mask"] = mask
        return out

    _prev_c = None