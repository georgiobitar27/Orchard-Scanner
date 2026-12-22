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
- **Times have no time zone.** Decide on UTC or an explicit offset before the Pi software is written. Until then the dashboard reads a time without a zone as Lebanon time and accepts one with an offset (`...+03:00` or `Z`). Recommended for the Pi: always send UTC with `Z`, because Lebanon-time is ambiguous for one hour each autumn.
- **Coordinates are where the wearer stood, not where the tree is.** The tree is a few metres to the left or right, depending on `camera` and walking direction. The UI must not claim more precision than that.
- **Size.** Measured with a simulated 28,800-photo scan of small placeholder images (187 MB): stored in about 20 s, map data in 0.6 s. Real photos are far larger, so the Pi should shrink them, or leave out `image` for confident healthy frames. The upload limit is 1000 MB by default (Settings). A 2-hour scan at 2 frames per second per camera is about 28,800 images. The samples have 210. Consider what a real scan does to upload size, database queries and the number of pins on the map.
- **Resuming.** Hotspot connections drop. The device may resend a scan, so a repeat upload must be harmless. It is: see the answers below. An interrupted upload starts again from zero; sending in pieces is not built.

## What the dashboard checks and answers
Send `Authorization: Bearer <token>`. The token comes from Settings > Devices, belongs to one `device_id`, and only
works for its owner's orchards. An orchard the server has not seen before is created and given to that owner.

| Answer | Meaning | What the device should do |
|---|---|---|
| 201 `stored` | New scan stored | Done; may delete its copy |
| 200 `already_stored` | Same scan was here already | Done; may delete its copy |
| 400 | Something in the package is wrong; `error` says what | Keep the scan, tell the user |
| 401 / 403 | Token unknown or revoked / wrong device or orchard | Keep the scan, tell the user |
| 409 | Same `session_id`, different contents | Keep the scan, tell the user |
| 410 | The user deleted this scan on the dashboard | May delete its copy |
| 413 / 507 | Too large / server disk full | Keep the scan, tell the user |
| no answer | Connection lost | Send the same file again later |

Rules beyond the example above: IDs are 1 to 64 letters, digits, `-` or `_`; every `frame_id` and every image is used
once; images are complete JPEG or PNG files of at most 15 MB and 50 megapixels; times lie between 2020 and tomorrow (so a Pi
with a wrong clock is told so); `lat` and `lon` are both given or both `null`. One mistake refuses the whole scan and nothing is stored.
