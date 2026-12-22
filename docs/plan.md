# Rebuild plan

Written before the code. Georgio asked for the full build in one go, so this
records the decisions instead of waiting for approval.

## Stack
| Part | Choice | Why |
|---|---|---|
| Web framework | Flask, server-rendered pages, plain JavaScript | The default in `CLAUDE.md`; every line can be explained |
| Database | SQLite in WAL mode, plain SQL | One file, no server to run; WAL lets people read while a scan uploads |
| Images | Files under `instance/uploads/<number>/` | Named by the server, never by the uploader |
| Map | Leaflet 1.9.4, stored in the repo | No CDN: works on a hotspot, and no third party can change the script |
| Web server | cheroot | Pure Python, runs on Windows, and speaks TLS itself (Waitress does not) |
| Certificate | cryptography | Makes a self-signed certificate for a home network; the Pi trusts exactly that file |
| Font | Readex Pro, stored in the repo | One family drawn for both Arabic and Latin, made for legibility |

There is no JavaScript build step, no ORM and no form library.

## Modules (NFR-15)
`rules.py` pin rule · `scan_import.py` upload checks and storage · `places.py` grouping and
comparison · `auth.py` login, roles, CSRF, device tokens · `queries.py` reading ·
`pages.py`, `api.py`, `admin.py` routes · `export.py` labels and results · `i18n.py` both languages

## Design directions considered for the main screen
1. **Map first.** The map fills the screen and pins open popups. Familiar, but it depends on the
   weakest part of the system (blurry photos, 3 m GPS), and popups are too small for the photo.
2. **Inspection list.** A ranked list with a small map. Easy to read outdoors, but hard to walk with.
3. **Places plus the walk (chosen).** Nearby photos are grouped into numbered *places to check*, shown
   on the map and in a ranked list. Under the map, the **walk strip** shows the whole scan as two rows of
   trees with the path between them, in walking order. The strip needs no GPS and no map photos, so
   it still works when both fail, and a numbered tree map can replace it later.

Opening a place gives the leaf photo most of the screen, on a phone and on a laptop.

## Milestones
1. Upload, storage, validation, tests
2. Login, roles, device tokens, CSRF
3. Map, places, photo detail, confirm and reject
4. History and comparison, advice, export
5. Settings, users, devices, activity log, deleting photos
6. TLS server, demo command, browser checks in both languages

## Decisions the documents left open
- **What "reject" means.** For a low-confidence *healthy* photo, "the model is wrong" would mean the
  leaf *is* sick, yet the pin rule removes rejected pins. So the user judges the leaf, not the model:
  *confirm* = there is a problem (scab or something else), *reject* = the leaf is healthy. The pin
  rule then always does the safe thing, and every answer gives a clear label for retraining.
- **Confirming does not change the colour.** The fixed rule colours by class and confidence. A
  confirmed orange pin stays orange, gains a tick, and leaves the review queue.
- **A problem the model missed gets an orange pin.** Georgio's decision, December 2026, and an addition to the rule
  in the Part 1 report: if the model is confident a leaf is healthy but a person sees a problem, the map shows it.
  Orange, not red, because red means the model itself is confident it is scab.
- **Times without a zone** are read as Lebanon time and stored as UTC. Times with an offset are also accepted.
- **Repeat uploads** of the same scan return 200 and change nothing. The same ID with different
  contents is refused (409). A scan the user deleted is not accepted again (410).
- **Who sees what.** Growers and agronomists see only the orchards they were given. An orchard someone
  may not see returns 404, so its existence is not revealed.
- **A device belongs to a user** and can only add scans to that user's orchards, so a stolen token
  cannot write into someone else's.
