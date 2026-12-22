"use strict";
// Upload with a progress bar. XMLHttpRequest, because fetch() cannot report upload progress.
{
  const { text, map } = App.data();
  const $ = (id) => document.getElementById(id);
  const form = $("upload");
  const maxBytes = Number(form.dataset.maxMb) * 1024 * 1024;
  const say = (words, detail = "") => {
    // Technical details from the server are English, so they get their own direction.
    $("upload-state").replaceChildren(words, detail ? App.el("bdi", { dir: "ltr", lang: "en", textContent: " " + detail }) : "");
  };

  function chosen() {
    const file = $("file").files[0];
    if (!file) return;
    $("file-name").textContent = file.name;
    const tooBig = file.size > maxBytes;
    $("send").disabled = tooBig;
    say(tooBig ? text.big : "");
  }
  $("file").addEventListener("change", chosen);

  for (const [event, over] of [["dragover", true], ["dragleave", false], ["drop", false]]) {
    $("drop").addEventListener(event, (e) => {
      e.preventDefault();
      $("drop").classList.toggle("over", over);
      if (event === "drop" && e.dataTransfer.files.length) { $("file").files = e.dataTransfer.files; chosen(); }
    });
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const body = new FormData();
    body.append("file", $("file").files[0]);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", form.getAttribute("action"));
    xhr.setRequestHeader("X-CSRF-Token", App.csrf);
    xhr.responseType = "json";
    xhr.upload.onprogress = (p) => {
      $("bar").value = (100 * p.loaded) / p.total;
      say(p.loaded === p.total ? text.checking : text.sending);
    };
    const stop = (words, detail) => { $("bar").hidden = true; $("send").disabled = false; say(words, detail); };
    xhr.onerror = () => stop(text.lost);
    xhr.onload = () => {
      if (xhr.status === 201 || xhr.status === 200) {
        say(xhr.status === 201 ? text.stored : text.again);
        location.assign(xhr.response?.url || map);
      } else stop(text.refused, xhr.response?.error);
    };
    $("bar").hidden = false;
    $("send").disabled = true;
    say(text.sending);
    xhr.send(body);
  });
}
