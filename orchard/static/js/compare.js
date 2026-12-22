"use strict";
// History page: the places of two scans on one map. The lists beside it are made by the server.
{
  const page = App.data();
  const map = makeMap(page);
  if (page.track.length > 1) drawTrack(map, page.track);
  for (const c of page.changes) {
    const old = c.state === "gone" || c.state === "not_rescanned";
    const fresh = c.state === "new" || c.state === "not_scanned_before";
    tagMarker(c, { extra: old ? "gone" : fresh ? "new" : "" }).bindTooltip(c.title).addTo(map);
  }
  const points = page.changes.length ? page.changes.map((c) => [c.lat, c.lon]) : page.track;
  if (points.length) map.fitBounds(L.latLngBounds(points).pad(0.12), { maxZoom: 20 });
}
