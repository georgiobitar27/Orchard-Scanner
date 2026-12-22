// Orchard Scanner dashboard: map, pin list, filters, upload, feedback.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CLASS_NAMES = { scab: "Apple scab", other_disease: "Other disease", healthy: "Healthy" };
const COLORS = { red: "#c0392b", orange: "#e08e2b" };

// ---- map
// Highest zoom level that has real satellite photos for the orchard. Beyond it,
// Esri sends "Map data not yet available" tiles, so Leaflet instead enlarges the
// last real photos. Rural Lebanon usually has imagery up to 17 or 18: if 18 shows
// the grey message in your orchard, keep 17.
const SATELLITE_MAX_NATIVE_ZOOM = 17;
const MAX_ZOOM = 21; // how far you can zoom in (enlarged, so slightly blurry)

const street = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: MAX_ZOOM, maxNativeZoom: 19, attribution: "&copy; OpenStreetMap contributors",
});
const satellite = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
  maxZoom: MAX_ZOOM, maxNativeZoom: SATELLITE_MAX_NATIVE_ZOOM, attribution: "Imagery &copy; Esri",
});
// Extra satellite layers, added only when a key is in map_keys.json.
// Compare them over your orchard with the layer button (top right of the map).
const KEYS = window.MAP_KEYS || {};
const baseLayers = { "Satellite (Esri)": satellite };
if (KEYS.maptiler) {
  baseLayers["Satellite (MapTiler)"] = L.tileLayer(
    `https://api.maptiler.com/maps/satellite/256/{z}/{x}/{y}.jpg?key=${encodeURIComponent(KEYS.maptiler)}`, {
      maxZoom: MAX_ZOOM, maxNativeZoom: 18,
      attribution: '&copy; <a href="https://www.maptiler.com/copyright/">MapTiler</a> &copy; OpenStreetMap contributors',
    });
}
if (KEYS.mapbox) {
  baseLayers["Satellite (Mapbox)"] = L.tileLayer(
    `https://api.mapbox.com/v4/mapbox.satellite/{z}/{x}/{y}@2x.jpg90?access_token=${encodeURIComponent(KEYS.mapbox)}`, {
      maxZoom: MAX_ZOOM, maxNativeZoom: 19,
      attribution: '&copy; <a href="https://www.mapbox.com/about/maps/">Mapbox</a> &copy; Maxar',
    });
}
baseLayers.Street = street;

// Start on the last satellite layer you picked (remembered in this browser).
let startLayer = satellite;
try {
  const saved = localStorage.getItem("baseLayer");
  if (saved && baseLayers[saved]) startLayer = baseLayers[saved];
} catch (e) { /* storage unavailable: use Esri */ }

const map = L.map("map", { layers: [startLayer], maxZoom: MAX_ZOOM }).setView([33.9, 35.8], 9);
L.control.layers(baseLayers).addTo(map);
L.control.scale({ metric: true, imperial: false }).addTo(map);
map.on("baselayerchange", (e) => { try { localStorage.setItem("baseLayer", e.name); } catch (err) { /* ignore */ } });
const pinLayer = L.layerGroup().addTo(map);

let current = { pins: [] };
const markers = new Map();

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2500);
}

async function api(url, options) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

// ---- dropdowns
async function loadOrchards(selectId) {
  const orchards = await api("/api/orchards");
  const sel = $("orchard");
  sel.innerHTML = orchards.map((o) => `<option value="${esc(o.orchard_id)}">${esc(o.name)}</option>`).join("");
  if (selectId) sel.value = selectId;
  if (!orchards.length) {
    $("summary").innerHTML = '<p>No scans yet. Click <b>Upload scan</b> to add one.</p>';
    return;
  }
  await loadSessions();
}

async function loadSessions(selectId) {
  const sessions = await api(`/api/sessions?orchard_id=${encodeURIComponent($("orchard").value)}`);
  const sel = $("session");
  sel.innerHTML = '<option value="">All scans</option>' + sessions.map((s) =>
    `<option value="${esc(s.session_id)}">${esc(s.started_at.replace("T", " ").slice(0, 16))} · ${s.frames} frames</option>`).join("");
  sel.value = selectId || (sessions[0] ? sessions[0].session_id : "");
  await loadPins(true);
}

// ---- pins
async function loadPins(fit) {
  const sid = $("session").value;
  const q = sid ? `session_id=${encodeURIComponent(sid)}` : `orchard_id=${encodeURIComponent($("orchard").value)}`;
  current = await api(`/api/detections?${q}`);
  $("threshold").value = current.threshold;
  renderSummary();
  renderPins(fit);
}

function renderSummary() {
  const s = current.summary;
  $("summary").innerHTML = `
    <div class="stat red"><b>${s.red}</b><span>scab pins</span></div>
    <div class="stat orange"><b>${s.orange}</b><span>need review</span></div>
    <div class="stat"><b>${s.frames}</b><span>images scanned</span></div>
    <div class="stat"><b>${s.no_pin}</b><span>no pin (healthy or rejected)</span></div>`;
}

function visible(p) {
  return (p.pin === "red" && $("show-red").checked) || (p.pin === "orange" && $("show-orange").checked);
}

function renderPins(fit) {
  pinLayer.clearLayers();
  markers.clear();
  const list = $("pin-list");
  list.innerHTML = "";
  const shown = current.pins.filter(visible)
    .sort((a, b) => (a.pin === b.pin ? b.confidence - a.confidence : a.pin === "red" ? -1 : 1));
  for (const p of shown) {
    const m = L.circleMarker([p.lat, p.lon], {
      radius: 8, color: "#fff", weight: 2, fillColor: COLORS[p.pin], fillOpacity: 0.95,
    }).addTo(pinLayer);
    m.bindPopup(() => popupFor(p), { maxWidth: 280 });
    markers.set(p.detection_id, m);

    const li = document.createElement("li");
    li.innerHTML = `<span class="dot ${p.pin}"></span>
      <div>${p.pin === "orange" ? "Review: " : ""}${esc(CLASS_NAMES[p.class] || p.class)} · ${(p.confidence * 100).toFixed(0)}%
      <small>${esc(p.camera.replace("_", " "))} · ${esc(p.captured_at.slice(11, 19))}${p.feedback ? " · " + esc(p.feedback) : ""}</small></div>`;
    li.onclick = () => { map.setView([p.lat, p.lon], Math.max(map.getZoom(), 19)); m.openPopup(); };
    list.appendChild(li);
  }
  if (fit && current.pins.length) {
    map.fitBounds(L.latLngBounds(current.pins.map((p) => [p.lat, p.lon])).pad(0.2));
  }
}

function popupFor(p) {
  const div = document.createElement("div");
  div.className = "popup";
  div.innerHTML = `
    ${p.image_url ? `<img src="${esc(p.image_url)}" alt="Leaf image">` : ""}
    <h3 style="color:${COLORS[p.pin]}">${p.pin === "red" ? "Apple scab" : "Needs review"}</h3>
    <p>Model says <b>${esc(CLASS_NAMES[p.class] || p.class)}</b> at <b>${(p.confidence * 100).toFixed(1)}%</b></p>
    <p class="meta">${esc(p.camera.replace("_", " "))} · ${esc(p.captured_at.replace("T", " ").slice(0, 19))}<br>
      ${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}</p>
    <p class="advice">Loading advice…</p>
    <div class="actions">
      <button data-v="confirmed" class="${p.feedback === "confirmed" ? "active" : ""}">Confirm</button>
      <button data-v="rejected" class="${p.feedback === "rejected" ? "active" : ""}">Reject</button>
    </div>`;
  api(`/api/detections/${p.detection_id}`).then((d) => {
    div.querySelector(".advice").textContent = d.info ? d.info.advice_en : "";
  }).catch(() => { div.querySelector(".advice").textContent = ""; });
  div.querySelectorAll("button").forEach((b) => {
    b.onclick = async () => {
      const value = p.feedback === b.dataset.v ? null : b.dataset.v;
      await api(`/api/detections/${p.detection_id}/feedback`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ feedback: value }),
      });
      toast(value ? `Marked as ${value}` : "Feedback cleared");
      map.closePopup();
      await loadPins(false);
    };
  });
  return div;
}

// ---- controls
$("orchard").onchange = () => loadSessions();
$("session").onchange = () => loadPins(true);
$("show-red").onchange = () => renderPins(false);
$("show-orange").onchange = () => renderPins(false);
$("threshold").onchange = async (e) => {
  try {
    await api("/api/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threshold: Number(e.target.value) }),
    });
    toast(`Threshold set to ${Number(e.target.value).toFixed(2)}`);
    await loadPins(false);
  } catch (err) { toast(err.message); }
};
$("upload-file").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    const r = await api("/api/scans", { method: "POST", body: form });
    toast(`Uploaded ${r.frames} frames`);
    await loadOrchards();
    await refreshForSession(r.session_id);
  } catch (err) { toast(err.message); }
  e.target.value = "";
};

async function refreshForSession(sessionId) {
  // Find the orchard that owns the new session, then select it.
  for (const opt of $("orchard").options) {
    const sessions = await api(`/api/sessions?orchard_id=${encodeURIComponent(opt.value)}`);
    if (sessions.some((s) => s.session_id === sessionId)) {
      $("orchard").value = opt.value;
      await loadSessions(sessionId);
      return;
    }
  }
}

loadOrchards().catch((err) => toast(err.message));
