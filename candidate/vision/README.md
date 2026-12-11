# Level 3: Prompt-Driven Object Segmentation and Localization

Finds an object described in plain English and tracks a pixel-level mask of it
through a video file or a live frame stream, at well over 15 FPS on a CPU.

## Setup (about 1 minute)

```
pip install -r candidate/vision/requirements.txt
```

Python 3.10+ is needed. Only OpenCV and NumPy are used.

## Run

Video file:
```
python candidate/vision/runner.py --prompt "the red coffee mug" --video path/to/video.mp4
```

Live sources (same pipeline):
```
python candidate/vision/runner.py --prompt "the silver wrench" --live 0              # webcam index
python candidate/vision/runner.py --prompt "the silver wrench" --live path/to/frames  # folder of .png/.jpg
python candidate/vision/runner.py --prompt "..." --video clip.mp4 --show             # preview window, Esc quits
```

## Plugging in the live API (evaluator)

1. Copy `candidate/vision/.env.example` to `.env` (project root or current directory).
2. Fill in `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODEL`. The grounder uses the
   OpenAI-compatible chat-completions format with an image attached.
3. Run any command above. No code edits are needed.

The API is called in a background thread: at startup, when the object is lost or being
re-acquired (at most every 1.5 s), and every 5 s as a refresh. The frame loop never waits for it.
Without credentials, use offline mode: `--mock-bbox x,y,w,h` (a fixed box standing in for the VLM).

## Outputs (candidate/vision/out/)

- `tracks.jsonl`: one JSON object per frame with `frame_idx`, `timestamp_ms`, `status`
  (TRACKING / REACQUIRING / LOST), `centroid_px`, `centroid_norm`, `bbox`, `orientation_deg`,
  `area_px`, `area_pct`, `velocity`, `fps_instant`, `vlm_sync_age_ms`.
- `annotated.mp4`: mask overlay, contour, centroid crosshair, orientation arrow, status badge, FPS.

## Tests and benchmark

```
python candidate/vision/make_test_video.py   # creates out/test.mp4 (target absent frames 110-149)
python candidate/vision/verify.py            # geometry test + FPS benchmark + LOST/REACQUIRING/TRACKING cycle
```

## Files

- `grounder.py`: async plain-English grounding adapter plus its prompt
- `segmenter_tracker.py`: colour-model segmentation, tracking, LOST/REACQUIRING logic
- `mask_geometry.py`: morphological cleaning, centroid, bbox, orientation, area from the mask
- `runner.py`: CLI and `Pipeline.process_frame(frame, timestamp_ms, description)`

## Known limitations

- Tracking is colour-based. Grey, white, black or silver objects are currently rejected
  at initialisation, and a second object of the same colour can pull the mask away.
- The live API path has not been tested against a real endpoint. Only the OpenAI-compatible format is supported.