"use strict";
// Settings: moving the slider shows how many pins the new limit would give, before saving it.
{
  const slider = document.getElementById("threshold");
  let timer;
  slider.addEventListener("input", () => {
    document.getElementById("thr-out").textContent = `${slider.value}%`;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const n = await App.request(`${slider.dataset.preview}?percent=${slider.value}`);
        document.getElementById("p-red").textContent = n.red;
        document.getElementById("p-orange").textContent = n.orange;
      } catch { /* the preview is a convenience: saving still works */ }
    }, 150);
  });
}
