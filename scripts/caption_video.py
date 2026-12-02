"""OPTIONAL: turn a real video into a frames JSON using a real VLM (BLIP image captioning).

    pip install -r requirements-vlm.txt
    python scripts/caption_video.py my_clip.mp4 data/real_clip.json --every 2 --location "main gate"
    python -m drone_agent --scenario data/real_clip.json report

The captions ("a blue truck parked in front of a house") flow through exactly the same extractor ->
context -> alerts -> index pipeline as the simulated text. NOTE: this path downloads ~1 GB of model
weights from Hugging Face on first run and was NOT exercised in the automated tests (they run offline).
BLIP gives generic captions, so expect fewer attributes (make/model, activity) than the simulated data.
"""
import argparse
import json
from datetime import datetime, timedelta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("out")
    ap.add_argument("--every", type=float, default=2.0, help="seconds between sampled frames")
    ap.add_argument("--start", default="2026-12-02T00:00:00", help="wall-clock time of video start")
    ap.add_argument("--location", default="main gate")
    ap.add_argument("--model", default="Salesforce/blip-image-captioning-base")
    a = ap.parse_args()

    import cv2
    from PIL import Image
    from transformers import BlipForConditionalGeneration, BlipProcessor

    proc = BlipProcessor.from_pretrained(a.model)
    model = BlipForConditionalGeneration.from_pretrained(a.model)
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(int(fps * a.every), 1)
    t0 = datetime.fromisoformat(a.start)
    frames, idx, fid = [], 0, 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if idx % step == 0:
            pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            ids = model.generate(**proc(pil, return_tensors="pt"), max_new_tokens=30)
            fid += 1
            frames.append({"frame_id": fid, "timestamp": (t0 + timedelta(seconds=idx / fps)).isoformat(),
                           "description": proc.decode(ids[0], skip_special_tokens=True),
                           "telemetry": {"location": a.location, "altitude": 20, "battery": 100}})
        idx += 1
    json.dump(frames, open(a.out, "w"), indent=2)
    print(f"wrote {len(frames)} captioned frames -> {a.out}")


if __name__ == "__main__":
    main()
