"""
Make a fake scan package, exactly like the wearable will send, to test the dashboard.

It simulates a person walking between tree rows with two chest cameras (left and
right), adds GPS noise, and attaches one leaf image per frame.

Three ways to run it:

1. No data at all (placeholder images, made-up predictions):
       python tools/make_fake_scan.py

2. Real leaf images, predictions guessed from the folder names:
       python tools/make_fake_scan.py --images "C:\\DataSets\\openset\\test"

3. Real leaf images AND real predictions from your trained Model B (best):
       python tools/make_fake_scan.py --images "C:\\DataSets\\openset\\test" --model "runs\\classify\\train2\\weights\\best.pt"

The images folder must contain one sub-folder per class, e.g. healthy/, scab/,
other_disease/ (any folder other than healthy and scab counts as "other").

Output: scans/<session_id>.zip  -> upload it on the dashboard or with tools/upload_scan.py
"""
import argparse
import io
import json
import math
import os
import random
import uuid
import zipfile
from datetime import datetime, timedelta

IMG_EXT = (".jpg", ".jpeg", ".png")
M_PER_DEG_LAT = 111_320.0


def offset(lat, lon, north_m, east_m):
    """Move a lat/lon point by a number of metres north and east."""
    return (lat + north_m / M_PER_DEG_LAT,
            lon + east_m / (M_PER_DEG_LAT * math.cos(math.radians(lat))))


def load_pools(images_dir):
    pools = {"healthy": [], "scab": [], "other_disease": []}
    for name in sorted(os.listdir(images_dir)):
        folder = os.path.join(images_dir, name)
        if not os.path.isdir(folder):
            continue
        key = name if name in ("healthy", "scab") else "other_disease"
        pools[key] += [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(IMG_EXT)]
    empty = [k for k, v in pools.items() if not v]
    if empty:
        print(f"Note: no images found for {empty}; those classes will be skipped.")
    return pools


def placeholder_image(label, colour, seed):
    """A small coloured square with the label on it, so the pipeline can be tested without data."""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", (320, 240), (70, 120, 60))
    d = ImageDraw.Draw(img)
    for _ in range(25):  # a few "leaves"
        x, y = rnd.randint(0, 300), rnd.randint(0, 220)
        d.ellipse([x, y, x + rnd.randint(25, 60), y + rnd.randint(15, 35)], fill=(60 + rnd.randint(0, 40), 140, 60))
    if colour:
        for _ in range(6):
            x, y = rnd.randint(20, 280), rnd.randint(20, 200)
            d.ellipse([x, y, x + 14, y + 12], fill=colour)
    d.rectangle([0, 0, 320, 26], fill=(0, 0, 0))
    d.text((8, 7), f"PLACEHOLDER - {label}", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", help="folder with class sub-folders (healthy/, scab/, ...)")
    ap.add_argument("--model", help="path to a trained YOLO classification model (best.pt)")
    ap.add_argument("--orchard-id", default="demo-orchard")
    ap.add_argument("--orchard-name", default="Demo orchard")
    ap.add_argument("--lat", type=float, default=34.1385, help="south-west corner of the orchard")
    ap.add_argument("--lon", type=float, default=35.8960)
    ap.add_argument("--rows", type=int, default=8, help="number of tree rows")
    ap.add_argument("--trees", type=int, default=15, help="trees per row")
    ap.add_argument("--threshold", type=float, default=0.90)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--days-ago", type=float, default=0, help="date the scan in the past, to test scan history")
    ap.add_argument("--hotspot-seed", type=int, default=None,
                    help="same number = same disease hotspots, so two scans can be compared")
    ap.add_argument("--out", default="scans")
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    model = None
    if args.model:
        if not args.images:
            ap.error("--model needs --images")
        from ultralytics import YOLO
        model = YOLO(args.model)
    pools = load_pools(args.images) if args.images else None

    row_gap, tree_gap = 5.0, 4.0  # metres
    # Two or three disease hotspots, so the map looks like a real orchard
    hrnd = random.Random(args.hotspot_seed) if args.hotspot_seed is not None else rnd
    hotspots = [(hrnd.uniform(0, args.rows * row_gap), hrnd.uniform(0, args.trees * tree_gap)) for _ in range(hrnd.randint(2, 3))]

    start = datetime.now().replace(microsecond=0) - timedelta(hours=1, days=args.days_ago)
    session_id = start.strftime("scan-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    t = start
    frames, files = [], {}
    n = 0
    # The walker goes up one alley and down the next (between row r and r+1).
    for alley in range(args.rows - 1):
        alley_north = (alley + 0.5) * row_gap
        order = range(args.trees) if alley % 2 == 0 else reversed(range(args.trees))
        for tree in order:
            east = tree * tree_gap
            for camera, side in (("chest_left", -1), ("chest_right", +1)):
                # Left camera sees the row on one side, right camera the other.
                tree_north = alley_north + side * (row_gap / 2) * (1 if alley % 2 == 0 else -1)
                dist = min(math.hypot(tree_north - hn, east - he) for hn, he in hotspots)
                p_sick = 0.75 * math.exp(-(dist / 7.0) ** 2) + 0.04
                if rnd.random() < p_sick:
                    true_cls = "scab" if rnd.random() < 0.75 else "other_disease"
                else:
                    true_cls = "healthy"

                n += 1
                fid = f"f{n:05d}"
                name = f"{fid}.jpg"
                if pools:
                    pool = pools[true_cls] or pools["healthy"] or pools["scab"] or pools["other_disease"]
                    src = rnd.choice(pool)
                    with open(src, "rb") as fh:
                        files[f"images/{name}"] = fh.read()
                    if model:
                        r = model(src, verbose=False)[0]
                        cls = r.names[r.probs.top1]
                        cls = cls if cls in ("healthy", "scab") else "other_disease"
                        conf = float(r.probs.top1conf)
                    else:
                        cls, conf = true_cls, 1 - rnd.betavariate(1, 25)
                else:
                    cls = true_cls
                    conf = 1 - rnd.betavariate(1, 25)  # ~7% fall under 0.90, like Model B
                    colour = {"scab": (60, 50, 30), "other_disease": (230, 230, 220), "healthy": None}[cls]
                    files[f"images/{name}"] = placeholder_image(cls, colour, n)

                # GPS under trees is accurate to ~2-3 m (report, section 7)
                lat, lon = offset(args.lat, args.lon,
                                  alley_north + side * 1.0 + rnd.gauss(0, 1.2),
                                  east + rnd.gauss(0, 1.2))
                frames.append({
                    "frame_id": fid, "camera": camera, "time": t.isoformat(),
                    "lat": round(lat, 7), "lon": round(lon, 7),
                    "image": f"images/{name}", "blurred": False,
                    "prediction": {"class": cls, "confidence": round(conf, 4)},
                })
            t += timedelta(seconds=3)

    scan = {
        "format_version": 1,
        "session": {
            "session_id": session_id, "orchard_id": args.orchard_id, "orchard_name": args.orchard_name,
            "device_id": "fake-generator", "started_at": start.isoformat(), "ended_at": t.isoformat(),
            "model": os.path.basename(args.model) if args.model else ("folder-labels" if pools else "placeholder"),
            "threshold": args.threshold,
        },
        "frames": frames,
    }
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, f"{session_id}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("scan.json", json.dumps(scan, indent=2))
        for arcname, data in files.items():
            zf.writestr(arcname, data)
    counts = {}
    for f in frames:
        counts[f["prediction"]["class"]] = counts.get(f["prediction"]["class"], 0) + 1
    print(f"Wrote {path}: {len(frames)} frames {counts}")


if __name__ == "__main__":
    main()
