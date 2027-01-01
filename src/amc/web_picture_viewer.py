"""Accessible local viewer for posters and pictures of Extras."""

PICTURE_VIEWER_TEXTS = (
    "View picture",
    "Fit to window",
    "Actual size",
    "Picture details",
    "Zoom in",
    "Zoom out",
    "Download picture",
    "Close",
    "Picture unavailable",
    "Copy picture",
    "Picture copied in this tab. Choose Paste picture at the destination.",
    "Picture preview",
    "Paste picture",
    "Picture copied",
    "Use the picture’s context menu to copy it, or download the picture.",
    "Press Ctrl+V or ⌘V to paste a picture here.",
    "Copy one image to the system clipboard first.",
)

PICTURE_VIEWER_CSS = """
[data-picture-settings] {margin:.75rem 0}
[data-picture-settings] summary {font-weight:600;cursor:pointer}
[data-picture-fit] {display:flex;flex-wrap:wrap;gap:.5rem 1rem;min-width:0;margin:.5rem 0}
[data-picture-fit] label {display:grid;gap:.25rem;flex:1 1 11rem;min-width:0}
[data-picture-fit] :is(input,select) {width:100%;min-width:0}
button.open-picture {display:block;padding:0;border:0;background:transparent;cursor:zoom-in;
  align-self:start;max-width:100%;margin-inline:auto}
button.open-picture img {display:block}
button.open-picture.cover {width:100%;background:#dce6ef}
#picture-viewer {width:96vw;height:94vh;height:94dvh;max-width:96vw;max-height:96dvh;
  background:#13212c;color:white;border:1px solid #536e82;padding:0}
#picture-viewer[open] {display:grid;grid-template-rows:auto minmax(0,1fr)}
#picture-viewer::backdrop {background:#081017cf}
#picture-viewer .picture-tools {display:flex;align-items:center;justify-content:center;
  gap:.4rem;flex-wrap:wrap;padding:.55rem;background:#1f3648}
#picture-viewer :is(button,a) {display:inline-flex;align-items:center;justify-content:center;
  min-width:44px;min-height:44px;color:white;background:#2e506a;border:1px solid #8da7bd;
  border-radius:.4rem;padding:.45rem .7rem;overflow-wrap:anywhere}
#picture-viewer :is(button,a):hover {background:#416785}
#picture-viewer :focus-visible {outline:3px solid white;outline-offset:-4px}
#picture-viewer output {min-width:4rem;text-align:center;font-variant-numeric:tabular-nums}
#picture-viewer .picture-viewport {overflow:auto;overscroll-behavior:contain;display:flex}
#picture-viewer img {flex:none;margin:auto;max-width:none;max-height:none;height:auto}
#picture-viewer p {margin:auto}
#picture-viewer .picture-info {flex-basis:100%;text-align:center;overflow-wrap:anywhere}
#picture-viewer button[aria-pressed=true] {outline:2px solid white;outline-offset:-4px}
"""

PICTURE_VIEWER_SCRIPT = r"""
// Keep only a local route when clipboard access is unavailable on LAN HTTP.
// Paste must fetch the image again with the current session's permissions.
const pictureClipboard = "amc-picture-source";
const picturePath = /^\/poster\/\d+(?:\/extra\/\d+)?$/;
async function copyCatalogPicture(img) {
  const path = img.getAttribute("src");
  if (!picturePath.test(path)) return;
  try { sessionStorage.removeItem(pictureClipboard); } catch {}
  try {
    if (!navigator.clipboard?.write || !window.ClipboardItem) throw new Error();
    const png = async () => {
      await img.decode();
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      canvas.getContext("2d").drawImage(img, 0, 0);
      return new Promise((resolve, reject) => canvas.toBlob(
        blob => blob ? resolve(blob) : reject(new Error()), "image/png"));
    };
    await navigator.clipboard.write([new ClipboardItem({"image/png": png()})]);
    window.alert(say("Picture copied"));
  } catch {
    try {
      sessionStorage.setItem(pictureClipboard, path);
      window.alert(say("Picture copied in this tab. Choose Paste picture at the destination."));
    } catch {
      window.alert(say("Use the picture’s context menu to copy it, or download the picture."));
    }
  }
}
async function pasteCatalogPicture(zone) {
  if (!zone) return;
  let source;
  try { source = sessionStorage.getItem(pictureClipboard); } catch {}
  if (picturePath.test(source)) {
    try {
      const response = await fetch(source, {redirect:"error", cache:"no-store"});
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (!blob.type.startsWith("image/")) throw new Error();
      const name = source.slice(1).replaceAll("/", "-") + "." + blob.type.split("/")[1];
      stageCatalogPicture(zone, new File([blob], name, {type:blob.type}));
    } catch {
      window.alert(say("Picture unavailable"));
    }
    return;
  }
  try {
    if (!navigator.clipboard?.read) throw new Error();
    for (const item of await navigator.clipboard.read()) {
      const type = item.types.find(value => value.startsWith("image/"));
      if (!type) continue;
      const blob = await item.getType(type);
      const file = new File([blob], "picture." + type.split("/")[1], {type});
      stageCatalogPicture(zone, file);
      return;
    }
    window.alert(say("Copy one image to the system clipboard first."));
  } catch {
    window.alert(say("Press Ctrl+V or ⌘V to paste a picture here."));
    const target = zone.querySelector("a[id^='movie-']") || zone.querySelector("input[type=file], button");
    target?.focus();
  }
}
function stageCatalogPicture(zone, file) {
  if (!file?.type.startsWith("image/")) return;
  const dialog = document.getElementById("picture-drop");
  const onMovie = zone.hasAttribute("data-drop-number");
  const input = (onMovie ? dialog : zone)?.querySelector("input[type=file]");
  if (!input || document.querySelector("dialog[open]")) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  input.files = transfer.files;
  if (!onMovie) {
    input.dispatchEvent(new Event("change", {bubbles:true}));
    return;
  }
  showCatalogPictureDrop(dialog, zone, file, true);
}
function showCatalogPictureDrop(dialog, zone, file, pasted) {
  const form = dialog.querySelector("form");
  form.action = "/edit/" + zone.dataset.dropNumber + "/picture";
  form.elements.revision.value = zone.dataset.dropRevision;
  const name = dialog.querySelector("[data-drop-name]");
  name.textContent = zone.dataset.dropTitle + ": " + file.name;
  if (!pasted && dialog.dataset.storage) {
    form.submit();
    return;
  }
  form.elements.remember.closest("label").hidden = pasted;
  if (pasted) form.elements.remember.checked = false;
  const preview = new Image();
  preview.alt = "";
  preview.style.cssText = "display:block;max-height:30vh;max-width:100%;margin:auto";
  preview.src = URL.createObjectURL(file);
  name.after(preview);
  dialog.addEventListener("close", () => {
    URL.revokeObjectURL(preview.src);
    preview.remove();
    form.elements.picture.value = "";
  }, {once:true});
  dialog.showModal();
}
document.addEventListener("paste", event => {
  if (event.defaultPrevented || event.target.closest("textarea, [contenteditable], input:not([type=checkbox],[type=file])")) return;
  const zone = event.target.closest("[data-drop-number], [data-picture-form]") ||
    document.querySelector("[data-extra-upload]");
  const image = [...(event.clipboardData?.files || [])].find(file => file.type.startsWith("image/"));
  if (!zone || !image) return;
  event.preventDefault();
  stageCatalogPicture(zone, image);
});
for (const group of document.querySelectorAll("[data-picture-fit]")) {
  const key = "picture-" + group.dataset.pictureFit;
  const saved = desktopPrefs.read(key, {}) || {};
  const inputs = group.querySelectorAll("input,select");
  for (const input of inputs) {
    const value = saved[input.name];
    if (input.type === "number" ? /^\d{1,5}$/.test(value) && +value >= 1 && +value <= 20000 : value === "1") {
      input.value = value;
      group.closest("details").open = true;
    }
  }
  group.form.addEventListener("submit", () => {
    desktopPrefs.write(key, Object.fromEntries([...inputs].map(input => [input.name, input.value])));
  });
}
for (const form of document.querySelectorAll("[data-picture-form], [data-extra-upload]")) {
  const options = form.querySelector("[data-upload-options]");
  if (options) {
    const key = form.hasAttribute("data-extra-upload") ? "extra-upload" : "movie-upload";
    const saved = desktopPrefs.read(key, {});
    for (const input of options.querySelectorAll("input")) {
      if (input.type === "checkbox") input.checked = saved[input.name] === true;
      else if (/^\d{1,5}$/.test(saved[input.name])) input.value = saved[input.name];
      if (input.checked || (input.type === "number" && input.value)) options.open = true;
    }
    form.addEventListener("submit", () => {
      const values = {};
      for (const input of options.querySelectorAll("input")) {
        values[input.name] = input.type === "checkbox" ? input.checked : input.value;
      }
      desktopPrefs.write(key, values);
    });
  }
  const paste = document.createElement("button");
  paste.type = "button";
  paste.textContent = say("Paste picture");
  paste.onclick = () => pasteCatalogPicture(form);
  const picker = form.querySelector("input[type=file]");
  picker.closest("label").after(paste);
  if (!form.hasAttribute("data-extra-upload")) continue;
  const preview = new Image();
  preview.alt = say("Picture preview");
  preview.hidden = true;
  preview.style.cssText = "max-height:12rem;max-width:100%;object-fit:contain";
  const clear = document.createElement("button");
  clear.type = "button";
  clear.textContent = say("Cancel");
  clear.hidden = true;
  clear.onclick = () => {
    picker.value = "";
    picker.dispatchEvent(new Event("change"));
  };
  paste.after(preview, clear);
  picker.addEventListener("change", () => {
    if (preview.src) URL.revokeObjectURL(preview.src);
    preview.removeAttribute("src");
    const file = picker.files[0];
    clear.hidden = !file;
    preview.hidden = !file || !file.type.startsWith("image/");
    if (!preview.hidden) preview.src = URL.createObjectURL(file);
  });
  for (const img of document.querySelectorAll("main a[href^='/poster/'] img")) {
    if (!picturePath.test(img.getAttribute("src"))) continue;
    const copy = document.createElement("button");
    copy.type = "button";
    copy.textContent = say("Copy picture");
    copy.onclick = () => copyCatalogPicture(img);
    img.closest("a").after(copy);
  }
}
function openCatalogPicture(img) {
  const path = img?.getAttribute("src");
  if (!picturePath.test(path) || document.getElementById("picture-viewer")) return;
  const dialog = document.createElement("dialog");
  dialog.id = "picture-viewer";
  dialog.setAttribute("aria-label", say("View picture"));
  const bar = document.createElement("div");
  bar.className = "picture-tools";
  const viewport = document.createElement("div");
  viewport.className = "picture-viewport";
  viewport.tabIndex = 0;
  const picture = new Image();
  picture.alt = img.alt || img.closest("[aria-label]")?.getAttribute("aria-label") || say("View picture");
  viewport.append(picture);
  dialog.append(bar, viewport);
  const control = (label, action, symbol) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = symbol || say(label);
    button.title = say(label);
    button.setAttribute("aria-label", say(label));
    button.onclick = action;
    bar.append(button);
    return button;
  };
  let scale = 1;
  let fitting = true;
  const minus = control("Zoom out", () => zoom(1 / 1.25), "−");
  const percent = document.createElement("output");
  bar.append(percent);
  const plus = control("Zoom in", () => zoom(1.25), "+");
  const fit = control("Fit to window", () => {
    desktopPrefs.write("fit-picture", true);
    zoom(0);
  });
  const actual = control("Actual size", () => {
    desktopPrefs.write("fit-picture", false);
    zoom(1 / scale);
  }, "1:1");
  const info = document.createElement("div");
  info.className = "picture-info";
  info.hidden = desktopPrefs.read("picture-info", false) !== true;
  let inspected = false;
  async function describe() {
    if (inspected || info.hidden || !picture.naturalWidth) return;
    inspected = true;
    info.textContent = picture.naturalWidth + " × " + picture.naturalHeight + " px · " + path;
    try {
      const response = await fetch(path, {redirect:"error"});
      const type = response.headers.get("Content-Type") || "";
      const size = response.headers.get("Content-Length");
      if (response.ok && type.startsWith("image/")) {
        info.textContent += " · " + type.slice(6).toUpperCase() + (size ? " · " + size + " B" : "");
      }
      await response.body?.cancel();
    } catch { /* The decoded dimensions are still available offline. */ }
  }
  const details = control("Picture details", () => {
    info.hidden = !info.hidden;
    details.setAttribute("aria-pressed", String(!info.hidden));
    desktopPrefs.write("picture-info", !info.hidden);
    describe();
  });
  details.setAttribute("aria-pressed", String(!info.hidden));
  const copy = control("Copy picture", () => copyCatalogPicture(picture));
  const download = document.createElement("a");
  download.href = path.includes("/extra/") ? path : path + "?download=1";
  download.download = path.includes("/extra/") ? path.slice(1).replaceAll("/", "-") : "";
  download.textContent = say("Download picture");
  bar.append(download);
  const close = control("Close", () => dialog.close(), "×");
  bar.append(info);
  close.autofocus = true;
  function zoom(factor) {
    if (!picture.naturalWidth || !dialog.open) return;
    const x = (viewport.scrollLeft + viewport.clientWidth / 2) / Math.max(1, viewport.scrollWidth);
    const y = (viewport.scrollTop + viewport.clientHeight / 2) / Math.max(1, viewport.scrollHeight);
    fitting = factor === 0;
    const ratio = Math.min(1, viewport.clientWidth / picture.naturalWidth,
      viewport.clientHeight / picture.naturalHeight);
    const minimum = Math.min(.1, ratio);
    scale = fitting ? ratio : Math.max(minimum, Math.min(8, scale * factor));
    picture.style.width = (picture.naturalWidth * scale) + "px";
    percent.textContent = Math.round(scale * 100) + "%";
    minus.disabled = scale <= minimum;
    plus.disabled = scale >= 8;
    viewport.scrollLeft = viewport.scrollWidth * x - viewport.clientWidth / 2;
    viewport.scrollTop = viewport.scrollHeight * y - viewport.clientHeight / 2;
  }
  dialog.addEventListener("keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (["+","=","-","0"].includes(event.key)) {
      event.preventDefault();
      zoom(event.key === "0" ? 0 : event.key === "-" ? 1 / 1.25 : 1.25);
    }
  });
  const resize = new ResizeObserver(() => { if (fitting) zoom(0); });
  dialog.addEventListener("close", () => {
    resize.disconnect();
    dialog.remove();
  });
  picture.onload = () => {
    zoom(desktopPrefs.read("fit-picture", true) === false ? 1 : 0);
    describe();
    resize.observe(viewport);
  };
  picture.onerror = () => {
    const message = document.createElement("p");
    message.setAttribute("role", "alert");
    message.textContent = say("Picture unavailable");
    viewport.replaceChildren(message);
    for (const item of [minus, plus, fit, actual, details, copy, download]) item.hidden = true;
  };
  document.body.append(dialog);
  dialog.showModal();
  picture.src = path;
}
function enhancePictures(panel) {
  if (typeof HTMLDialogElement === "undefined" || !HTMLDialogElement.prototype.showModal) return;
  for (const img of panel.querySelectorAll("img[src^='/poster/']")) {
    if (img.closest("button, a[aria-haspopup=dialog]")) continue;
    const link = img.closest("a");
    const cover = img.closest(".cover");
    let opener;
    if (link && link.getAttribute("href") === img.getAttribute("src")) {
      opener = link;
    } else {
      if (link && !cover) continue;
      opener = document.createElement("button");
      opener.type = "button";
      opener.className = "open-picture";
      if (link && cover) {
        link.before(opener);
        opener.classList.add("cover");
        cover.remove();
      } else img.before(opener);
      opener.append(img);
    }
    const title = img.closest("tr,article")?.querySelector("a[id^='movie-']")?.textContent.trim();
    const label = img.alt || title;
    opener.setAttribute("aria-haspopup", "dialog");
    opener.setAttribute("aria-label", say("View picture") + (label ? " · " + label : ""));
    opener.onclick = event => {
      if (event.ctrlKey || event.shiftKey || event.altKey || event.metaKey) return;
      event.preventDefault();
      openCatalogPicture(img);
    };
  }
}
document.querySelectorAll("#catalog-keyboard, main.details").forEach(enhancePictures);
"""
