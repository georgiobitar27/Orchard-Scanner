"use strict";
// The main screen: the list of places, the map, the walk strip and the open photo.
{
  const page = App.data();
  const text = page.text;
  const $ = (id) => document.getElementById(id);
  const rtl = document.documentElement.dir === "rtl";
  const phone = matchMedia("(max-width: 860px)");
  const view = $("mapview");

  const map = makeMap(page);
  const pinLayer = L.layerGroup().addTo(map);
  const tagLayer = L.layerGroup().addTo(map);
  const shown = { red: true, orange: true };
  const markers = new Map();
  let scan = null;       // what the server sent
  let open = null;       // {n, ids, index, title} of the open place
  let stale = false;     // an answer was given: refresh the list when the place is closed
  let trackDrawn = false;
  let me = null;         // own position, never sent to the server
  let nearestFirst = false;
  const BATCH = 60;      // a two-hour scan can have 1,000 places: number the strongest, show the rest as small pins
  let limit = BATCH;

  // ---------------------------------------------------------------- loading
  async function load(first) {
    try {
      scan = await App.request(page.url);
    } catch {
      if (first) showFailure();
      return;
    }
    $("state").replaceChildren();
    $("n-red").textContent = scan.red;
    $("n-orange").textContent = scan.orange;
    $("sub-text").textContent = scan.sub;
    const forms = text["n.places"];
    const n = scan.places.length;
    const names = forms.length === 3 ? ["zero", "one", "other"] : ["zero", "one", "two", "few", "many", "other"];
    const form = n === 0 ? "zero" : new Intl.PluralRules(document.documentElement.lang).select(n);
    $("headline").textContent = App.fill(forms[names.indexOf(form)], { n });

    if (!trackDrawn && scan.track.length > 1) { drawTrack(map, scan.track); trackDrawn = true; }
    if (first) {
      const points = scan.places.length ? scan.places.map((p) => [p.lat, p.lon]) : scan.track;
      if (points.length) map.fitBounds(L.latLngBounds(points).pad(0.12), { maxZoom: 20 });
    }
    render();
  }

  function showFailure() {
    $("headline").textContent = text["map.failed"];
    const retry = App.el("button", { type: "button", textContent: text["map.retry"], onclick: () => load(true) });
    $("state").replaceChildren(retry);
  }

  // ---------------------------------------------------------------- list and tags
  function visiblePlaces() {
    const places = scan.places
      .filter((p) => (shown.red && p.red) || (shown.orange && p.orange))
      // A place holds both kinds: with scab switched off it is shown as a place to review.
      .map((p) => ({ ...p, pin: shown.red && p.red ? "red" : "orange", away: me ? me.distanceTo([p.lat, p.lon]) : null }));
    return nearestFirst && me ? places.sort((a, b) => a.away - b.away) : places;
  }

  function awayText(metres) {
    return metres < 1000 ? App.fill(text["map.away"], { m: Math.round(metres) })
      : App.fill(text["map.away_km"], { km: (metres / 1000).toFixed(1) });
  }

  function kind(pin, count) {
    if (!count || !shown[pin]) return null;
    const mark = svg("svg", { class: `mark ${pin}`, viewBox: "0 0 20 20", "aria-hidden": "true" },
      pin === "red" ? svg("path", { d: "M10 1 19 10 10 19 1 10Z" }) : svg("circle", { cx: 10, cy: 10, r: 8 }));
    return App.el("span", {}, mark, `${count} ${text["pin." + pin]}`);
  }

  function render() {
    const all = visiblePlaces();
    const places = all.slice(0, limit);
    tagLayer.clearLayers();
    pinLayer.clearLayers();
    markers.clear();
    for (const [, lat, lon, pin, n] of scan.pins) {
      if (shown[pin]) smallPin(lat, lon, pin).on("click", () => go(n)).addTo(pinLayer);
    }
    const rows = [];
    for (const p of places) {
      const marker = tagMarker(p, { done: p.done }).on("click", () => go(p.n)).addTo(tagLayer);
      markers.set(p.n, marker);
      const picture = p.img ? App.el("img", { src: p.img, alt: "", loading: "lazy" }) : App.el("span", { className: "no-photo" }, "–");
      const words = App.el("span", {}, App.el("b", {}, p.title),
        App.el("span", { className: "kinds" }, kind("red", p.red), kind("orange", p.orange)),
        App.el("small", {}, p.answered ? `${p.why} · ${p.answered}` : p.why),
        me ? App.el("small", { className: "away" }, awayText(p.away)) : null);
      const button = App.el("button", { type: "button", className: "place", onclick: () => go(p.n) }, tagSvg(p.n, p.pin, { done: p.done }), words, picture);
      rows.push(App.el("li", {}, button));
    }
    if (all.length > limit) {
      const more = App.el("button", { type: "button", onclick: () => { limit += BATCH; render(); } },
        App.fill(text["map.more"], { n: Math.min(BATCH, all.length - limit), left: all.length - limit }));
      rows.push(App.el("li", { className: "more" }, more));
    }
    $("places").replaceChildren(...rows);

    const notes = [];
    if (!scan.red && !scan.orange) notes.push(App.el("p", { className: "note" }, text["map.all_clear"]));
    else if (!shown.red && !shown.orange) notes.push(App.el("p", { className: "note" }, text["map.filtered"]));
    if (scan.no_gps) {
      notes.push(App.el("p", { className: "note" }, scan.no_gps + " ", App.el("a", { href: page.no_gps_url }, text["map.nogps_link"])));
    }
    $("notes").replaceChildren(...notes);
    drawStrip();
    highlight();
  }

  function highlight() {
    for (const [n, marker] of markers) marker.getElement()?.classList.toggle("chosen", open?.n === n);
  }

  for (const chip of document.querySelectorAll(".chip[data-kind]")) {
    chip.addEventListener("click", () => {
      shown[chip.dataset.kind] = !shown[chip.dataset.kind];
      chip.setAttribute("aria-pressed", shown[chip.dataset.kind]);
      if (scan) render();
    });
  }

  // ---------------------------------------------------------------- walk strip
  // Two rows of trees with the path between them, in walking order. It needs neither GPS nor map pictures.
  function drawStrip() {
    const box = $("strip");
    const { steps, lanes } = scan.strip;
    const width = box.clientWidth;
    if (!steps || width < 50) return;
    const label = 52;
    const cells = Math.min(steps, Math.floor((width - label) / 9));
    const step = (width - label) / cells;
    const r = Math.min(step * 0.44, 6.5);
    const laneHeight = 24;
    const x = (i) => (rtl ? width - label - (i + 0.5) * step : label + (i + 0.5) * step);
    const names = ["chest_left", "chest_right", "head"].filter((c) => lanes[c]);
    const height = names.length * laneHeight + 24;
    const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, height, role: "img", "aria-label": scan.sub });

    names.forEach((name, row) => {
      const y = row * laneHeight + (row > 0 ? 6 : 0) + 11;
      // SVG text follows the page direction, so "start" is the right-hand end in Arabic.
      const title = svg("text", { x: rtl ? width : 0, y: y + 4 });
      title.textContent = text["lane." + name];
      root.append(title);
      if (row === 0 && names.length > 1) {
        root.append(svg("path", { class: "way", d: `M${x(0)} ${y + 15}H${x(cells - 1)}` }));
      }
      const merged = Array.from({ length: cells }, () => [0, 0, 0, 0, 0]);
      lanes[name].forEach((c, i) => {
        const cell = merged[Math.floor((i * cells) / steps)];
        if (c[4] && (!cell[4] || (c[0] && !cell[0]))) { cell[3] = c[3]; cell[4] = c[4]; }
        cell[0] += c[0]; cell[1] += c[1]; cell[2] += c[2];
      });
      merged.forEach(([red, orange, other, place, id], i) => {
        const isRed = shown.red && red;
        const isOrange = shown.orange && orange;
        const cx = x(i);
        if (!isRed && !isOrange) {
          if (red + orange + other) root.append(svg("circle", { class: "tree", cx, cy: y, r: r * 0.8 }));
          return;
        }
        if (open && open.ids.includes(id)) root.append(svg("circle", { class: "now", cx, cy: y, r: r + 4 }));
        const d = r + 1.5;
        root.append(isRed ? svg("path", { class: "red", d: `M${cx} ${y - d}L${cx + d} ${y}L${cx} ${y + d}L${cx - d} ${y}Z` })
          : svg("circle", { class: "orange", cx, cy: y, r }));
        const hit = svg("rect", { class: "hit", x: cx - Math.max(step, 14) / 2, y: y - 12, width: Math.max(step, 14), height: 24 });
        const tip = svg("title");
        tip.textContent = `${text[isRed ? "pin.red" : "pin.orange"]}${place ? " · " + App.fill(text["place.n"], { n: place }) : ""}`;
        hit.append(tip);
        hit.addEventListener("click", () => go(place, id));
        root.append(hit);
      });
    });
    const y = height - 3;
    const from = svg("text", { x: x(0), y, "text-anchor": "middle" });
    const to = svg("text", { x: x(cells - 1), y, "text-anchor": "end" });
    [from.textContent, to.textContent] = scan.strip_ends;
    root.append(from, to);
    box.replaceChildren(root);
  }

  // ---------------------------------------------------------------- one open place
  // The address holds what is open (#place=3 or #photo=17), so the phone's back button closes it.
  let openedHere = false;

  function go(n, id) {
    openedHere = true;
    location.hash = n ? `place=${n}${id ? "&photo=" + id : ""}` : `photo=${id}`;
  }

  async function follow() {
    if (!scan) return;
    const wanted = new URLSearchParams(location.hash.slice(1));
    const id = Number(wanted.get("photo"));
    const place = scan.places.find((p) => p.n === Number(wanted.get("place")));
    if (!place && !id) { close(); return; }
    const ids = place ? place.ids : [id];
    open = { n: place?.n, ids, index: Math.max(0, ids.indexOf(id)), title: place ? place.title : "" };
    const wasOpen = !$("place-view").hidden;
    $("place-view").hidden = false;
    view.classList.add("open");
    $("place-title").textContent = open.title;
    if (!wasOpen) map.invalidateSize();
    if (place && !phone.matches) map.setView([place.lat, place.lon], Math.max(map.getZoom(), 19));
    highlight();
    drawStrip();
    await showPhoto();
    if (!wasOpen) $("close-place").focus({ preventScroll: true });
  }

  async function close() {
    if ($("place-view").hidden) return;
    const back = open?.n;
    open = null;
    $("place-view").hidden = true;
    view.classList.remove("open");
    map.invalidateSize();
    if (stale) { stale = false; await load(false); } else { highlight(); drawStrip(); }
    if (back) $("places").children[back - 1]?.querySelector("button").focus({ preventScroll: phone.matches });
  }

  async function showPhoto() {
    const { ids, index } = open;
    $("stepper").hidden = ids.length < 2;
    $("photo-count").textContent = App.fill(text["place.photo_of"], { a: index + 1, b: ids.length });
    const leaf = $("leaf");
    leaf.setAttribute("aria-busy", "true");
    try {
      const url = page.detection.replace(/0$/, ids[index]) + "?partial=1";
      const response = await fetch(url, { headers: { "X-Requested-With": "fetch" } });
      if (response.status === 401) location.reload();
      if (!response.ok) throw new Error(response.status);
      const html = await response.text();
      if (open?.ids[open.index] !== ids[index]) return; // someone tapped on while this was loading
      leaf.innerHTML = html; // our own server's page, with every value escaped by its template
      $("place-view").scrollTop = 0;
      $("panel").scrollTop = 0;
    } catch {
      const retry = App.el("button", { type: "button", textContent: text["map.retry"], onclick: showPhoto });
      leaf.replaceChildren(App.el("p", { className: "note" }, text["photo.failed"]), retry);
    } finally {
      leaf.removeAttribute("aria-busy");
    }
  }

  function step(by) {
    open.index = (open.index + by + open.ids.length) % open.ids.length;
    history.replaceState(null, "", `#place=${open.n}&photo=${open.ids[open.index]}`);
    drawStrip();
    showPhoto();
  }

  $("prev-photo").addEventListener("click", () => step(-1));
  $("next-photo").addEventListener("click", () => step(1));
  $("close-place").addEventListener("click", () => {
    if (openedHere) { openedHere = false; history.back(); } else { history.replaceState(null, "", location.pathname + location.search); close(); }
  });
  addEventListener("hashchange", follow);
  addEventListener("keydown", (e) => { if (e.key === "Escape" && open) $("close-place").click(); });

  // Answers and photo deletion are ordinary forms. Here they are sent without leaving the map.
  $("leaf").addEventListener("submit", async (e) => {
    if (!e.target.matches("[data-answer], [data-delete-photo]")) return;
    e.preventDefault();
    const body = new FormData(e.target, e.submitter);
    e.submitter.disabled = true;
    try {
      const answer = await App.request(e.target.action, body);
      stale = true;
      $("leaf").innerHTML = answer.html;
      App.toast(answer.message);
    } catch (error) {
      App.toast(error.offline ? text["answer.lost"] : error.message);
      e.submitter.disabled = false;
    }
  });

  // ---------------------------------------------------------------- own position
  let watch = null;
  let dot = null;
  $("locate").addEventListener("click", () => {
    if (watch !== null) { stopLocating(); return; }
    if (!navigator.geolocation) { App.toast(text["map.no_position"]); return; }
    let first = true;
    watch = navigator.geolocation.watchPosition((position) => {
      const { latitude, longitude, accuracy } = position.coords;
      me = L.latLng(latitude, longitude);
      dot?.remove();
      dot = L.featureGroup([
        L.circle(me, { radius: accuracy, color: "#0b62c4", weight: 1, fillOpacity: 0.12, interactive: false }),
        L.circleMarker(me, { radius: 8, color: "#fff", weight: 3, fillColor: "#0b62c4", fillOpacity: 1 })
          .bindTooltip(App.fill(text["map.accuracy"], { m: Math.round(accuracy) })),
      ]).addTo(map);
      $("sort").hidden = false;
      // Only move the map if the person is near this orchard, not when looking at it from home.
      if (first && scan?.track.length && L.latLngBounds(scan.track).pad(1).contains(me)) map.panTo(me);
      first = false;
      if (scan && !open) render();
    }, () => { stopLocating(); App.toast(text["map.no_position"]); }, { enableHighAccuracy: true, maximumAge: 3000, timeout: 20000 });
    $("locate").setAttribute("aria-pressed", "true");
  });

  function stopLocating() {
    navigator.geolocation.clearWatch(watch);
    watch = null; me = null; nearestFirst = false;
    dot?.remove();
    $("locate").setAttribute("aria-pressed", "false");
    $("sort").hidden = true;
    $("sort").setAttribute("aria-pressed", "false");
    if (scan) render();
  }
  $("sort").addEventListener("click", () => {
    nearestFirst = !nearestFirst;
    $("sort").setAttribute("aria-pressed", nearestFirst);
    render();
  });

  // ---------------------------------------------------------------- start
  new ResizeObserver(() => { map.invalidateSize(); }).observe($("map"));
  new ResizeObserver(() => { if (scan) drawStrip(); }).observe($("strip"));
  load(true).then(follow);
}
