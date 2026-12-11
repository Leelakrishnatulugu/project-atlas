import os
import cv2

here = os.path.dirname(os.path.abspath(__file__))
d = os.path.join(here, "out", "frames")
os.makedirs(d, exist_ok=True)
c = cv2.VideoCapture(os.path.join(here, "out", "test.mp4"))
i = 0
while True:
    ok, f = c.read()
    if not ok:
        break
    cv2.imwrite(os.path.join(d, f"f{i:04d}.png"), f)
    i += 1
print(i, "frames written")