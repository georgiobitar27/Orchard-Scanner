"use strict";
// Helpers every page uses. App is the only global of our own.
const App = {
  csrf: document.querySelector('meta[name="csrf"]').content,

  data() {
    const el = document.getElementById("page-data");
    return el ? JSON.parse(el.textContent) : {};
  },

  /** fetch() that always answers with JSON or throws. error.offline tells "no connection" from "refused". */
  async request(url, body) {
    let response;
    try {
      response = await fetch(url, {
        method: body ? "POST" : "GET", body,
        headers: { "X-Requested-With": "fetch", "X-CSRF-Token": App.csrf },
      });
    } catch {
      throw Object.assign(new Error("offline"), { offline: true });
    }
    if (response.status === 401) location.reload(); // logged out: the server shows the login page
    const answer = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(answer.error || response.status);
    return answer;
  },

  toast(text) {
    const el = document.getElementById("toast");
    el.textContent = text;
    el.classList.add("show");
    clearTimeout(App.toastTimer);
    App.toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
  },

  /** el("p", {className: "x"}, "text", child): builds elements, so data is always text and never HTML. */
  el(name, props = {}, ...children) {
    const node = Object.assign(document.createElement(name), props);
    node.append(...children.filter((c) => c !== null && c !== undefined && c !== ""));
    return node;
  },

  fill: (text, values) => text.replace(/\{(\w+)\}/g, (_, key) => values[key]),
};

for (const form of document.querySelectorAll("[data-autosubmit]")) {
  form.addEventListener("change", () => form.submit());
}

const showOffline = () => { document.getElementById("offline").hidden = navigator.onLine; };
addEventListener("online", showOffline);
addEventListener("offline", showOffline);
showOffline();

// Keyboard: 1, 2, 3 answer the photo on the screen, S skips. For working through a long queue.
addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.target.closest("input, select, textarea")) return;
  const target = e.key.toLowerCase() === "s" ? document.getElementById("skip")
    : /^[123]$/.test(e.key) ? document.querySelector(`.answers [data-key="${e.key}"]`) : null;
  if (target && target.offsetParent) { e.preventDefault(); target.click(); }
});
