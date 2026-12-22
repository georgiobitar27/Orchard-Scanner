# Orchard Scanner: dashboard

## What this is
Georgio Bitar's Computer Science graduation project (Arab Open University, Lebanon). A grower walks between apple rows wearing two chest cameras. A Raspberry Pi 5 in a waist bag classifies each image offline, tags it with GPS, and later uploads the scan. **This repo is the web dashboard** that receives scans and shows the grower which trees to check.

Part 1 (research, design, model experiments) is finished. This is Part 2: due as a working demo with field tests in June 2027. The Pi hardware has not arrived, so everything is tested with simulated scans.

**The dashboard has been rebuilt** (December 2026) and replaces the first draft, v0.1. The old code was removed; it is still in the first commit, `83f4808`, under `reference/v0.1/`.

## Read before planning
- `docs/requirements.md`: what the dashboard must do, with IDs and priorities
- `docs/scan-format.md`: the upload contract with the Pi
- `docs/design-brief.md`: who uses it, where, and the screens
- `docs/lessons-from-v0.1.md`: known bugs and map lessons; do not repeat them
- `docs/images/`: architecture, use cases, scan activity, wearable layout

## Fixed decisions
- **Pin rule.** Rejected by a user: no pin. Otherwise `other_disease`, or any class below the threshold: orange, "needs review". Otherwise `scab`: red. Otherwise healthy: orange if a person confirmed a problem on it (added December 2026, not in the Part 1 report), else no pin, but stored and counted. A low-confidence *healthy* image is therefore orange.
- **Threshold** is 0.90 by default and configurable. It was measured: a disease the model never saw was missed 11.8% of the time at 0.90, against 22.8% at 0.70, for 5.8% false alarms on healthy leaves.
- **Classes** are `healthy`, `scab`, `other_disease`. There are no mite or worm classes: no training data exists, so they should surface as "needs review".
- **Screening aid, never a diagnosis.** Every result shows its confidence and says an expert must confirm it. Never name a pesticide or a dose. Never invent agronomic advice, in either language; leave a marked placeholder for an agronomist to fill.
- **Arabic (right-to-left) and English** are both first-class. Build for both from the start.
- **Python back end** with SQLite and image files on disk, as the submitted report states. Images and locations stay on storage the owner controls.

## Defaults, open to a better argument
Flask, Leaflet, server-rendered pages with plain JavaScript, no build step. Georgio knows Python and must explain every part to a jury, so extra frameworks need a real reason. Raise it in the plan if you disagree.

## Working environment
- Windows, PowerShell, Python 3.15, HP laptop (i7-12700H, 16 GB RAM, no dedicated GPU). Give PowerShell commands.
- Keep the repo outside OneDrive: syncing `.venv` caused file-lock errors.
- `map_keys.json` (git-ignored) may hold a MapTiler key. Never print, log or commit it.
- Test data: `samples/*.zip` are two scans of one orchard, two weeks apart. Make more with `python tools/make_fake_scan.py` (needs Pillow). `python tools/upload_scan.py <zip>` uploads the way the Pi will; update it if uploads start needing authentication.

## How to work
- Plan first, then build in small milestones that each run. Commit after each one.
- Write tests for the pin rule, upload validation and access control. Run them before saying something works.
- Look at the real page in a browser, at phone and laptop width, in both languages, before calling UI work done.
- Explain non-obvious choices briefly: Georgio defends this code in front of a jury.
- Security matters here (he plans a cybersecurity master's). Treat every upload as hostile, even from the Pi.
- Say plainly what is untested or simulated. Never present simulated results as field results.
- Do not commit personal data: no grower's name, no real orchard coordinates.

## Commands
Setup, once:
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe manage.py demo          # demo accounts + both samples; logins land in instance/demo-logins.txt
```
- Run: `.\.venv\Scripts\python.exe manage.py run` (http://127.0.0.1:5000), or `run --lan` for phones and the Pi (HTTPS, port 5443)
- Test: `.\.venv\Scripts\python.exe -m pytest`, or `powershell -ExecutionPolicy Bypass -File tools\run_tests.ps1` (all files at once, about 5 s)
- First real account: `.\.venv\Scripts\python.exe manage.py create-admin`
- Start over: stop the server, delete `instance/` (database, photos, keys), run `demo` or `create-admin` again
- Code map and decisions: `README.md`, `docs/plan.md`. New text goes in `orchard/i18n.py`, always in both languages.
