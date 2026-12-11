"""Pluggable async grounding: plain-English description + frame -> rough bbox."""
import base64
import json
import os
import re
import threading
import urllib.request

import cv2

PROMPT = (
    "You are an object localizer. Image size is {w}x{h} pixels. Find: \"{desc}\". "
    "Reply with ONLY JSON: {{\"found\": true/false, \"bbox\": [x, y, w, h]}} in pixel "
    "coordinates (top-left origin). If the object is not visible, reply "
    "{{\"found\": false}}. Never guess."
)


def load_dotenv(path=".env"):
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def parse_grounding(text):
    """Extract {"found", "bbox"} from a model reply; None if unusable."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not d.get("found"):
        return {"found": False, "bbox": None}
    b = d.get("bbox")
    if isinstance(b, list) and len(b) == 4 and b[2] > 0 and b[3] > 0:
        return {"found": True, "bbox": [int(v) for v in b]}
    return None


class VisionGrounder:
    def __init__(self, description, mock_bbox=None):
        load_dotenv()
        self.description = description
        self.mock = mock_bbox  # offline mode: fixed bbox, or "auto" for color guess
        self.url = os.environ.get("VISION_API_URL")
        self.key = os.environ.get("VISION_API_KEY")
        self.model = os.environ.get("VISION_MODEL")
        self._lock = threading.Lock()
        self._busy = False
        self._result = None      # (frame_ts_ms, result dict)
        self.last_ms = None

    @property
    def live(self):
        return bool(self.url and self.key and self.model) and self.mock is None

    def request(self, frame, ts_ms):
        """Non-blocking: start a background call unless one is running."""
        with self._lock:
            if self._busy:
                return False
            self._busy = True
        threading.Thread(target=self._work, args=(frame.copy(), ts_ms), daemon=True).start()
        return True

    def poll(self):
        """Return (ts_ms, result) once, or None."""
        with self._lock:
            r, self._result = self._result, None
        return r

    def _work(self, frame, ts_ms):
        try:
            res = self._call(frame)
        except Exception as e:  # network/parse errors must never kill the loop
            print("grounder error:", e)
            res = None
        with self._lock:
            if res is not None:
                self._result = (ts_ms, res)
            self._busy = False

    def _call(self, frame):
        if self.mock is not None:
            return {"found": True, "bbox": list(self.mock)}
        if not self.live:
            raise RuntimeError("VISION_API_URL / KEY / MODEL not set")
        h, w = frame.shape[:2]
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        b64 = base64.b64encode(buf.tobytes()).decode()
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": PROMPT.format(w=w, h=h, desc=self.description)},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
            ]}],
            "temperature": 0,
        }
        req = urllib.request.Request(
            self.url, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        text = data["choices"][0]["message"]["content"]
        return parse_grounding(text)