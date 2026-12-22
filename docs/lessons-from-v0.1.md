# Lessons from v0.1

The old code was removed after the rebuild. It is still in the first commit: `git show 83f4808:reference/v0.1/app.py`. Its two scripts moved to `tools/`.

## Worth keeping
- Validating the whole package before writing anything
- The pin rule in one small function, applied when reading, so a new threshold re-colours old scans
- Escaping all text, and parameterised SQL

## Bugs confirmed by testing
1. **Path escape.** The ID pattern accepts `..`, so a `session_id` of `..` is accepted and its images are written outside the uploads folder.
2. **Duplicate `frame_id` in one scan** returns a 500 error and leaves image files behind.
3. **Images are not checked.** Any bytes named `.jpg` are stored and served.
4. **Dates are not checked.** `"garbage"` is accepted as a time.
5. **Detections without GPS vanish.** They are counted in the summary but appear neither on the map nor in the list.

## Missing
- Login, roles, device authentication, CSRF protection, TLS. It ran on Flask's debug server.
- Arabic, any phone layout, scan history, advice editing, export, tests
- Blurred frames are stored but never shown or filtered

## Map lessons
- **Esri satellite photos stop at zoom 17 in rural Lebanon.** Beyond that Esri sends a grey "Map data not yet available" tile. Fix: `maxNativeZoom: 17` with `maxZoom: 21`, so Leaflet enlarges the last real photo. This was tested on Georgio's laptop.
- **MapTiler looked better** in his comparison but is still blurry close up. Its layer used `maxNativeZoom: 18`. No free satellite source shows single trees clearly, so do not spend more time on imagery.
- **MapTiler's allowed-origins field** takes a bare host, `127.0.0.1`, without `http://` or a port.
- The key reaches the browser by design, so restrict it by origin.
- GPS under trees is accurate to about 2 to 3 m and trees stand about 4 m apart, so a pin can land on the neighbouring tree.
