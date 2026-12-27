"""Progressive enhancement for the movie form. All fields submit together."""

MOVIE_EDITOR_CSS = """
.movie-tabs {display:flex;flex-wrap:wrap;gap:.3rem;align-items:stretch}
.movie-tabs button {min-height:44px;background:var(--paper);color:var(--accent);border:1px solid var(--line);border-radius:.45rem}
.movie-tabs button[aria-selected=true] {background:var(--accent);color:white;font-weight:650;border-bottom:4px solid currentColor}
.movie-tabs button:focus-visible {outline-offset:2px}
.editor-form [aria-invalid=true] {outline:2px solid #ad2020;outline-offset:1px}
.editor-form [role=tabpanel] label:has(textarea) {grid-column:1/-1}
.editor-form [role=tabpanel] textarea {min-height:8rem}
.editor-actions kbd {font:inherit;font-size:.8rem;opacity:.9}
@media(max-width:650px) {
  .movie-tabs {display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
  .movie-tabs button {width:100%;font-size:.92rem;padding:.3rem}
  .editor-actions kbd {display:none}
}
"""

# Runs inside the field finder's block in catalog-keys.js.
MOVIE_EDITOR_SCRIPT = """
  const sections = [...form.querySelectorAll(":scope > fieldset")];
  const strip = document.createElement("div");
  strip.className = "movie-tabs";
  strip.setAttribute("role", "tablist");
  strip.setAttribute("aria-label", document.querySelector("h1").textContent);
  const tabs = sections.map((section, index) => {
    const tab = document.createElement("button");
    tab.type = "button";
    tab.id = "movie-tab-" + index;
    tab.textContent = section.querySelector("legend").textContent;
    tab.setAttribute("role", "tab");
    section.id = "movie-panel-" + index;
    section.setAttribute("role", "tabpanel");
    section.setAttribute("aria-labelledby", tab.id);
    tab.setAttribute("aria-controls", section.id);
    tab.addEventListener("click", () => activate(index));
    tab.addEventListener("keydown", event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const next = {ArrowLeft: (index + sections.length - 1) % sections.length,
        ArrowRight: (index + 1) % sections.length, Home: 0, End: sections.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      activate(next);
      tabs[next].focus();
    });
    strip.append(tab);
    return tab;
  });
  function activate(index) {
    for (const [i, tab] of tabs.entries()) {
      tab.setAttribute("aria-selected", String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      sections[i].hidden = i !== index;
    }
  }
  function reveal(control) {
    const index = sections.indexOf(control.closest("fieldset"));
    if (index >= 0) activate(index);
  }
  sections[0].before(strip);
  activate(0);
  const rejected = form.elements.namedItem(form.dataset.invalidField || "");
  if (rejected) {
    reveal(rejected);
    rejected.setAttribute("aria-invalid", "true");
    rejected.setAttribute("aria-describedby", "movie-error");
    rejected.focus();
    rejected.addEventListener("input", () => {
      rejected.removeAttribute("aria-invalid");
      rejected.removeAttribute("aria-describedby");
    }, {once:true});
  }
  form.addEventListener("invalid", event => {
    if (event.target === form.querySelector(":invalid:not(fieldset)")) reveal(event.target);
  }, true);
  const save = form.querySelector(".editor-actions button:not([type=button])");
  save.setAttribute("aria-keyshortcuts", "Control+S Meta+S");
  const hint = document.createElement("kbd");
  hint.textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? " ⌘S" : " Ctrl+S";
  save.append(hint);
  form.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey &&
        !event.isComposing && event.key.toLowerCase() === "s") {
      event.preventDefault();
      if (!event.repeat) form.requestSubmit(save);
    }
  });
"""
