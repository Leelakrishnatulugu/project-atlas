"""Single entry point: --prompt "<english>" with --video FILE or --live CAM|DIR."""
import argparse
import glob
import json
import math
import os
import time

import cv2
import numpy as np

from grounder import VisionGrounder
from segmenter_tracker import SegmenterTracker, TRACKING, REACQUIRING, LOST

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
REGROUND_LOST_MS = 1500     # min gap between grounding requests when not tracking
REFRESH_MS = 5000           # periodic keyframe refresh while tracking


class Pipeline:
    def __init__(self, description, mock_bbox=None):
        self.description = description
        self.tracker = SegmenterTracker()
        self.grounder = VisionGrounder(description, mock_bbox=mock_bbox)
        self.last_request_ms = -1e9
        self.last_sync_ms = None
        self.idx = 0

    def process_frame(self, frame, timestamp_ms, description=None):
        """Core API shared by video and live modes. Never blocks on the VLM."""
        t0 = time.perf_counter()
        if description and description != self.description:
            self.description = description
            self.grounder.description = description
            self.tracker.hist = None
            self.tracker.status = LOST
            self.last_request_ms = -1e9

        # 1) apply any finished grounding result
        polled = self.grounder.poll()
        if polled is not None:
            _, res = polled
            if res and res.get("found") and res.get("bbox"):
                if self.tracker.status != TRACKING or not self.tracker.has_model():
                    self.tracker.init(frame, res["bbox"])
                self.last_sync_ms = timestamp_ms

        # 2) decide whether to ask again (non-blocking)
        st = self.tracker.status
        since = timestamp_ms - self.last_request_ms
        need = (not self.tracker.has_model()) or st in (REACQUIRING, LOST)
        if (need and since >= REGROUND_LOST_MS) or (st == TRACKING and since >= REFRESH_MS):
            if self.grounder.request(frame, timestamp_ms):
                self.last_request_ms = timestamp_ms

        # 3) fast local tracking
        r = self.tracker.update(frame, timestamp_ms)

        dt = time.perf_counter() - t0
        fps = 1.0 / dt if dt > 0 else 0.0
        out = {
            "frame_idx": self.idx,
            "timestamp_ms": round(timestamp_ms, 1),
            "status": r["status"],
            "centroid_px": r["centroid_px"],
            "centroid_norm": r["centroid_norm"],
            "bbox": r["bbox"],
            "orientation_deg": r["orientation_deg"],
            "area_px": r["area_px"],
            "area_pct": r["area_pct"],
            "velocity": r.get("velocity"),
            "fps_instant": round(fps, 1),
            "vlm_sync_age_ms": None if self.last_sync_ms is None
            else round(timestamp_ms - self.last_sync_ms, 1),
        }
        self.idx += 1
        return out, r["mask"]


def annotate(frame, out, mask):
    vis = frame.copy()
    if out["area_px"] > 0:
        green = np.zeros_like(vis)
        green[:] = (0, 255, 0)
        blend = cv2.addWeighted(vis, 0.5, green, 0.5, 0)
        m3 = mask > 0
        vis[m3] = blend[m3]
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(vis, cnts, -1, (0, 255, 255), 2)
        cx, cy = [int(v) for v in out["centroid_px"]]
        cv2.drawMarker(vis, (cx, cy), (0, 0, 255), cv2.MARKER_CROSS, 24, 2)
        a = math.radians(out["orientation_deg"])
        cv2.arrowedLine(vis, (cx, cy), (int(cx + 60 * math.cos(a)), int(cy + 60 * math.sin(a))),
                        (255, 0, 0), 2, tipLength=0.25)
    badge = {"TRACKING": (0, 160, 0), "REACQUIRING": (0, 140, 255), "LOST": (0, 0, 200)}[out["status"]]
    cv2.rectangle(vis, (8, 8), (190, 40), badge, -1)
    cv2.putText(vis, out["status"], (14, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.putText(vis, f"{out['fps_instant']:.0f} FPS", (200, 32), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2)
    return vis


def frame_source(args):
    """Yield (frame, timestamp_ms) from a video file, camera index, or frame directory."""
    if args.video:
        cap = cv2.VideoCapture(args.video)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        i = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            yield f, i * 1000.0 / fps
            i += 1
        cap.release()
    elif os.path.isdir(args.live):
        files = sorted(glob.glob(os.path.join(args.live, "*.[jp][pn]g")))
        if not files:
            raise SystemExit(f"No .png/.jpg frames found in {args.live}")
        for i, p in enumerate(files):
            yield cv2.imread(p), i * 1000.0 / 30.0
    else:
        cap = cv2.VideoCapture(int(args.live) if args.live.isdigit() else args.live)
        t0 = time.perf_counter()
        while True:
            ok, f = cap.read()
            if not ok:
                break
            yield f, (time.perf_counter() - t0) * 1000.0
        cap.release()


def parse_mock(s):
    if not s:
        return None
    if s == "auto":
        return (260, 285, 120, 70)  # matches frame 0 of the synthetic test video
    return tuple(int(v) for v in s.split(","))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--video")
    g.add_argument("--live", help="camera index, frame directory, or stream URL")
    ap.add_argument("--mock-bbox", help="offline mode: x,y,w,h or 'auto'")
    ap.add_argument("--show", action="store_true", help="live preview window")
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    pipe = Pipeline(args.prompt, parse_mock(args.mock_bbox))
    writer = None
    n = 0
    with open(os.path.join(OUT, "tracks.jsonl"), "w", encoding="utf-8") as jf:
        for frame, ts in frame_source(args):
            out, mask = pipe.process_frame(frame, ts)
            jf.write(json.dumps(out) + "\n")
            vis = annotate(frame, out, mask)
            if writer is None:
                h, w = vis.shape[:2]
                writer = cv2.VideoWriter(os.path.join(OUT, "annotated.mp4"),
                                         cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
            writer.write(vis)
            if args.show:
                cv2.imshow("atlas-vision", vis)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
            n += 1
    if writer:
        writer.release()
    cv2.destroyAllWindows()
    print(f"processed {n} frames -> {OUT}\\tracks.jsonl and annotated.mp4")


if __name__ == "__main__":
    main()