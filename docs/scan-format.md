# Scan package: the contract with the Raspberry Pi

One zip per scan: `scan.json` plus an `images/` folder. Sent as `POST /api/scans`, multipart field `file`. The capture software is not written yet, so the format may still change, but change it deliberately: raise `format_version`, and update this file, `tools/make_fake_scan.py` and the samples together.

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

- `camera`: `chest_left`, `chest_right` or `head`
- `class`: `healthy`, `scab` or `other_disease`; `confidence`: top-1 probability, 0 to 1
- `lat` and `lon` may be `null` when GPS has no fix; `image` may be missing
- `session.threshold` records what the device used. The dashboard's own setting decides the pins.
- Healthy frames are included, so the dashboard can count them.

## Open points
- **Times have no time zone.** Decide on UTC or an explicit offset before the Pi software is written.
- **Coordinates are where the wearer stood, not where the tree is.** The tree is a few metres to the left or right, depending on `camera` and walking direction. The UI must not claim more precision than that.
- **Size.** A 2-hour scan at 2 frames per second per camera is about 28,800 images. The samples have 210. Consider what a real scan does to upload size, database queries and the number of pins on the map.
- **Resuming.** Hotspot connections drop. The device may resend a scan, so a repeat upload must be harmless.
