"use strict";
// What the main map and the comparison map share: background layers, numbered tags, small pins.
const SVG = "http://www.w3.org/2000/svg";
const COLOURS = { red: "#c4122f", orange: "#f59a00" };

function svg(name, attributes = {}, ...children) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

/** A numbered tag: diamond for scab, circle for review, so colour is never the only difference. */
function tagSvg(n, pin, { done = false, extra = "" } = {}) {
  const shape = pin === "red" ? { d: "M22 2 42 22 22 42 2 22Z" } : { d: "M22 5a17 17 0 1 1 0 34 17 17 0 0 1 0-34Z" };
  const halo = pin === "red" ? { d: "M22-4 48 22 22 48-4 22Z" } : { d: "M22 0a22 22 0 1 1 0 44 22 22 0 0 1 0-44Z" };
  const text = svg("text", { x: 22, y: 27.5 });
  text.textContent = n;
  const tag = svg("svg", { class: `tag ${pin} ${extra}`, viewBox: "0 0 44 44", "aria-hidden": "true" },
    svg("path", { class: "halo", ...halo }), svg("path", { class: "shape", ...shape }), text);
  if (done) {
    tag.append(svg("circle", { class: "tick", cx: 37, cy: 9, r: 8 }), svg("path", { class: "tick-line", d: "m33.5 9.2 2.5 2.5 4.5-5" }));
  }
  return tag;
}

function tagMarker(place, options) {
  const box = document.createElement("div");
  box.append(tagSvg(place.n, place.pin, options));
  return L.marker([place.lat, place.lon], {
    icon: L.divIcon({ html: box, className: "tag-wrap", iconSize: [44, 44] }),
    title: place.title, alt: place.title, riseOnHover: true,
    zIndexOffset: 1000 - place.n, // the strongest place stays on top
  });
}

/** Leaflet's canvas only draws circles. This adds a diamond, so thousands of pins stay fast. */
const Diamond = L.CircleMarker.extend({
  _updatePath() {
    const { _ctx: ctx } = this._renderer;
    const { x, y } = this._point;
    const r = this._radius * 1.25;
    if (!this._renderer._drawing || this._empty()) return;
    ctx.beginPath();
    ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y);
    ctx.closePath();
    this._renderer._fillStroke(ctx, this);
  },
});

function smallPin(lat, lon, pin) {
  const Kind = pin === "red" ? Diamond : L.CircleMarker;
  return new Kind([lat, lon], { radius: 5, color: "#fff", weight: 1.5, fillColor: COLOURS[pin], fillOpacity: 1 });
}

function makeMap(data) {
  const note = document.getElementById("map-note");
  const map = L.map("map", { maxZoom: 21, preferCanvas: true, zoomControl: false, zoomSnap: 0.25, zoomDelta: 1 }).setView([33.9, 35.8], 9);
  map.attributionControl.setPrefix("Leaflet");
  L.control.zoom({ position: "topright" }).addTo(map);
  L.control.scale({ imperial: false, position: "bottomright" }).addTo(map);

  // Beyond maxNativeZoom, Leaflet enlarges the last real photo instead of asking for one that does not exist.
  const layers = { plan: { name: data.text["map.plan"], layer: L.layerGroup() } };
  const choices = {};
  for (const l of data.layers) {
    layers[l.id] = { name: l.name, layer: L.tileLayer(l.url, { maxZoom: 21, maxNativeZoom: l.native, attribution: l.credit }) };
    choices[l.name] = layers[l.id].layer;
  }
  choices[layers.plan.name] = layers.plan.layer;
  L.control.layers(choices, null, { position: "topright" }).addTo(map);

  const saved = localStorage.getItem("map-layer");
  const start = layers[saved] ? saved : data.layers[0].id;
  layers[start].layer.addTo(map);
  let automatic = false;
  map.on("baselayerchange", (e) => {
    note.hidden = true;
    if (automatic) return; // a lost connection is not the person's choice: do not remember it
    localStorage.setItem("map-layer", Object.keys(layers).find((id) => layers[id].layer === e.layer));
  });

  // No connection to the map server: show the walked path, which needs no pictures.
  for (const { layer } of Object.values(layers)) {
    if (!layer.getTileUrl) continue;
    let loaded = 0, failed = 0;
    layer.on("tileload", () => { loaded += 1; });
    layer.on("tileerror", () => { failed += 1; });
    // "load" means every visible tile is finished, also the failed ones. Zoomed in, that can be one single tile.
    // setTimeout: Leaflet is still busy with this layer here, so it is removed a moment later.
    layer.on("load", () => setTimeout(() => {
      if (loaded || !failed || !map.hasLayer(layer)) return;
      map.removeLayer(layer);
      automatic = true;
      layers.plan.layer.addTo(map);
      automatic = false;
      note.textContent = data.text["map.no_tiles"];
      note.hidden = false;
    }));
  }
  return map;
}

function drawTrack(map, track) {
  L.polyline(track, { color: "#10382b", weight: 7, opacity: 0.45, interactive: false }).addTo(map);
  return L.polyline(track, { color: "#d3f05c", weight: 3, dashArray: "1 8", interactive: false }).addTo(map);
}
