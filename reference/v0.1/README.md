# Orchard Scanner Dashboard (Part 2, version 0.1)

The web dashboard for the wearable apple scab scanner. It receives scan packages,
stores them in SQLite and shows the results on a satellite map:

- **Red pin:** confidently predicted apple scab
- **Orange pin:** "other disease", or any result below the confidence threshold (default 0.90)
- **No pin:** confidently healthy. These are still stored and counted.

The pin rule and threshold come from section 9.3 of the Part 1 report.

## 1. Set up (Windows, once)

Open a terminal in this folder (the one with `app.py`):

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

To test with real predictions from Model B, also run `pip install ultralytics`, or
use the environment you trained in.

## 2. Run the dashboard

```
.venv\Scripts\activate
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The map tiles and the Leaflet library
load from the internet, so the laptop needs a connection.

The first run creates `orchard.db` (the database) and `uploads/` (the images). To start
over, stop the server and delete both.

## 3. Make a test scan

Open a second terminal (with the venv activated) and pick one of three options:

```
REM a) No data needed: placeholder images, made-up predictions
python tools\make_fake_scan.py

REM b) Real leaf images, labels taken from the folder names
python tools\make_fake_scan.py --images "C:\DataSets\Apple DataSets\openset\test"

REM c) Real images AND real Model B predictions (the best demo)
python tools\make_fake_scan.py --images "C:\DataSets\Apple DataSets\openset\test" --model "runs\classify\train2\weights\best.pt"
```

Change the two paths to wherever your split folders and `best.pt` really are. The images
folder needs one sub-folder per class (`healthy`, `scab`, and any others, which count
as "other disease").

Each run writes `scans\scan-<date>-<time>-<id>.zip`. It simulates a person walking between
8 tree rows with two chest cameras, adds about 1–2 m of GPS noise, and puts 2–3 disease
hotspots in the orchard. Use `--lat` and `--lon` to move the orchard, and `--rows` and
`--trees` to change its size.

## 4. Upload it

Use either the **Upload scan** button on the dashboard, or:

```
python tools\upload_scan.py scans\*.zip
```

## Sharper satellite maps (optional)

The default Esri imagery runs out of detail in rural Lebanon, so you can add other
providers and compare them over your orchard:

1. Copy `map_keys.example.json` to `map_keys.json`, in the same folder as `app.py`.
2. Paste your key(s) between the quotes. Leave a provider empty to skip it.
3. Reload the page (Ctrl+F5). The new layers appear in the layer button at the top
   right of the map, and the dashboard remembers the last one you picked.

- **MapTiler:** sign up at maptiler.com. The key is on your account page. The free plan
  is for non-commercial use and needs no credit card.
- **Mapbox:** sign up at mapbox.com. Use the default *public* token from the Access
  Tokens page.

Keys used in the browser are visible to anyone who opens the page. That's normal for
these public keys, but restrict each key to `http://127.0.0.1:5000` in the provider's
settings, and never commit `map_keys.json` to Git (it's in `.gitignore`).

If a layer shows grey or empty tiles when zoomed in, lower its `maxNativeZoom` in
`static/app.js`, as with Esri.

## What the dashboard does now

- Map with satellite and street layers, and pins coloured by the rule above
- Orchard and scan pickers, with "All scans" to see every scan of an orchard together
- Filters to show or hide red and orange pins
- Summary of scab pins, needs-review pins, images scanned, and no-pin results
- A pin list sorted by type and confidence; click an item to zoom to it
- A pop-up with the leaf image, the class, confidence, camera, time, GPS, and general advice
- Confirm or reject buttons (FR-19). Rejected pins leave the map, and the feedback is saved
  so it can later become new training labels.
- An editable threshold (FR-06). Changing it re-pins every scan straight away.

## The scan package (what the Raspberry Pi must send)

A zip with `scan.json` plus an `images/` folder:

```json
{
  "format_version": 1,
  "session": {
    "session_id": "scan-20270410-091500-a1b2",
    "orchard_id": "orchard-01",
    "orchard_name": "North terraces",
    "device_id": "wearable-01",
    "started_at": "2027-04-10T09:15:00",
    "ended_at": "2027-04-10T10:02:00",
    "model": "modelB_best.pt",
    "threshold": 0.90
  },
  "frames": [
    {
      "frame_id": "f00001",
      "camera": "chest_left",
      "time": "2027-04-10T09:15:03",
      "lat": 34.1385081,
      "lon": 35.8960061,
      "image": "images/f00001.jpg",
      "blurred": false,
      "prediction": { "class": "scab", "confidence": 0.9731 }
    }
  ]
}
```

- `camera` is one of `chest_left`, `chest_right`, `head`.
- `class` is one of `healthy`, `scab`, `other_disease`.
- `confidence` is the top-1 probability, from 0 to 1.
- IDs may use only letters, digits, `_`, `-` and `.`.
- Image names must look like `images/<name>.jpg` (or `.png`).

The server checks the whole package before saving anything. It refuses duplicate
sessions, unsafe file names (such as `../`) and oversized zips.

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/api/scans` | Upload a scan zip (form field `file`) |
| GET | `/api/orchards` | List orchards |
| GET | `/api/sessions?orchard_id=` | List the scans of an orchard |
| GET | `/api/detections?session_id=` or `?orchard_id=` | Pins and summary |
| GET | `/api/detections/<id>` | One detection with its advice |
| POST | `/api/detections/<id>/feedback` | `{"feedback": "confirmed" \| "rejected" \| null}` |
| GET/POST | `/api/settings` | Read or set `{"threshold": 0.9}` |

## Files

```
app.py                  Flask server, database and API
schema.sql              Tables from report section 6.7
templates/index.html    The page
static/app.js           Map, list, filters, upload, feedback
static/style.css        Styling
tools/make_fake_scan.py Fake scans for testing
tools/upload_scan.py    Uploads scans (the Pi will use the same request)
```

## Next steps

1. Run option (c) with your real Model B for a realistic demo.
2. Add login (FR-18) before the dashboard is put on any network.
3. Add the Arabic interface and advice (NFR-12, FR-17); the `title_ar` and `advice_ar` columns are already there.
4. Add scan history and comparison over time (FR-21).
5. In February, make the Pi's capture script write this same `scan.json` format.

Note: `python app.py` runs Flask's debug server, which is for your own laptop only.
Do not expose it on a network.
