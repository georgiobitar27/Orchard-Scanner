# Orchard Scanner dashboard

Receives scans from the wearable and shows the grower which trees to check, in Arabic and English.
It is a **screening aid, never a diagnosis**.

## Start
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py demo
.\.venv\Scripts\python.exe manage.py run
```
Open http://127.0.0.1:5000. The demo user names and passwords are in `instance\demo-logins.txt`, made at random for your computer.
For real use, run `manage.py create-admin` instead of `demo`.

**On a phone, or with the Pi:** `manage.py run --lan`, then open the printed `https://` address on the same Wi-Fi.
Windows may ask to allow Python through the firewall (private networks only). The phone warns once, because the
certificate is home-made. Give the Pi a copy of `instance\certs\server.pem`.

**MapTiler (optional):** put `map_keys.json` with `{"maptiler": "your key"}` next to `manage.py`.

**Upload like the wearable:**
```powershell
$env:ORCHARD_TOKEN = "the token from Settings > Devices"
.\.venv\Scripts\python.exe tools\make_fake_scan.py
.\.venv\Scripts\python.exe tools\upload_scan.py scans\*.zip
```

## How it is built
| File | Job |
|---|---|
| `orchard/rules.py` | The pin rule, in one function. SQL queries call the same function |
| `orchard/scan_import.py` | Checks a package completely, then stores all of it or nothing |
| `orchard/places.py` | Groups photos into places, draws the walk, compares two scans |
| `orchard/auth.py` | Logins, roles, CSRF, device tokens. Every page is closed unless listed as public |
| `orchard/queries.py` | Reads scans; every function checks what the current user may see |
| `orchard/pages.py`, `api.py`, `admin.py`, `export.py` | The addresses of the application |
| `orchard/i18n.py` | Every sentence in both languages |
| `orchard/schema.sql`, `db.py` | The database |
| `orchard/static/js/` | `map.js` main screen, `mapbase.js` layers and tags, small files for the other pages |
| `manage.py` | Set up, demo, run, TLS certificate |

Everything the running dashboard stores is in `instance/` (not in git). To back it up, stop the server and copy that folder.

## Requirements
| ID | Where to see it | State |
|---|---|---|
| FR-06 threshold | Settings > Detection and upload | Tested |
| FR-09 upload | `tools/upload_scan.py`, Upload page | Tested with simulated scans, over TLS on one computer |
| FR-10 map | Map | Tested; diamond for scab, circle for review |
| FR-11 detail | Any pin, place or photo | Tested |
| FR-12 disclaimer | Every result | Tested |
| FR-17 advice | Advice | Page and editor work; **the text is a placeholder** until an agronomist writes it |
| FR-18 login, encryption | Login, `run --lan` | Tested |
| FR-19 confirm, reject | Any photo, Review, History > export | Tested |
| FR-21 comparison | History | Tested with simulated scans |
| NFR-03 5 m accuracy, NFR-11 first-time users | | **Not tested**: need field tests and growers |
| NFR-12 Arabic, English | Language button | Works; the Arabic needs a proofreader |
| NFR-13, NFR-14 security, privacy | Tests in `tests/test_access.py`, `test_accounts.py` | Tested |

## Known limits
- Satellite and street map pictures come from Esri, OpenStreetMap or MapTiler. Their servers therefore learn roughly which area
  is viewed. Scans and photos never leave this computer. The layer "Walked path only" asks nobody.
- "Where am I?" works on `http://127.0.0.1` and over HTTPS. It has not been tried in an orchard.
- An interrupted upload starts again from zero.
- Offline, the page keeps what is on the screen, but cannot be opened anew.
