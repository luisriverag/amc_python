"""Small table edits reuse the existing movie form and its revision checks."""

from __future__ import annotations

from . import web_html as html
from .model import Movie
from .web_edit import DECIMAL_FIELDS, GROUPS, INTEGER_FIELDS

_FIELDS = {name for group in GROUPS.values() for name in group} - {"color_tag"}


def cell_attributes(movie: Movie, column: str) -> str:
    """Supply the real field value, which can differ from the displayed title."""
    if column not in _FIELDS:
        return ""
    value = getattr(movie, column)
    text = "" if value is None else str(value)
    # Long notes already have a dedicated editor. Never edit a truncated preview.
    if len(text) > 200 or "\n" in text or "\r" in text:
        return ""
    mode = ""
    if column in INTEGER_FIELDS:
        mode = " data-keyboard='numeric'"
    elif column in DECIMAL_FIELDS:
        mode = " data-keyboard='decimal'"
    return f" data-cell='{column}' data-value='{html.escape(text)}'{mode}"


INLINE_TEXTS = (
    "Edit cell",
    "Save",
    "Cancel",
    "Could not save changes",
    "Poster size",
    "Reset size",
)

INLINE_CSS = """
#catalog-keyboard td[data-cell] {overflow-wrap:anywhere}
#catalog-keyboard .edit-cell {width:1.75rem;height:1.75rem;line-height:1;padding:0;
  vertical-align:middle;flex:none;margin-inline-start:.25rem;
  border-radius:.4rem;border:1px solid var(--line);background:var(--paper);color:var(--accent)}
/* Reserve room even before hover. Fixed-width columns and touch layouts
   let the pencil wrap with the cell content instead of covering the link. */
@media(min-width:1050px) and (hover:hover) and (pointer:fine) {
  #catalog-keyboard .table-scroll table:not(.sized-columns) td[data-cell]:has(>.edit-cell) {
    position:relative;padding-inline-end:2.25rem
  }
  #catalog-keyboard .table-scroll table:not(.sized-columns) td[data-cell]>.edit-cell {
    position:absolute;inset-inline-end:.25rem;top:50%;transform:translateY(-50%);margin:0
  }
  #catalog-keyboard .edit-cell {opacity:0}
  #catalog-keyboard tr:is(:focus-within,:hover) .edit-cell:focus-visible {outline-offset:-2px}
  #catalog-keyboard tr:is(:focus-within,:hover) .edit-cell {opacity:1}
}
@media(pointer:coarse) {
  #catalog-keyboard .table-scroll td>.edit-cell {min-height:44px;min-width:44px;margin:0}
}
#catalog-keyboard .cell-form {display:flex;align-items:center;gap:.2rem;max-width:100%;
  flex-wrap:wrap}
.cell-form label {min-width:0;width:100%;font-size:.85rem;font-weight:600}
.cell-form input {width:100%;min-width:0;display:block;font:1rem system-ui;padding:.3rem}
.cell-form button {min-width:2rem;min-height:2rem;padding:.2rem;border:1px solid var(--line);
  border-radius:.35rem;background:var(--paper);color:var(--accent)}
.cell-form button[type=submit] {background:var(--accent);color:white}
.cell-form [role=alert] {color:#991b1b;font-weight:600;overflow-wrap:anywhere}
.poster-sizing {display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;margin:.6rem 0}
.poster-sizing input {width:min(14rem,40vw);padding:0;accent-color:var(--accent);min-height:44px}
.poster-sizing button {border-radius:.4rem;border:1px solid var(--line);
  color:var(--accent);background:var(--paper);min-height:44px}
#catalog-keyboard .poster-grid.adjusted {grid-template-columns:repeat(auto-fill,minmax(min(100%,var(--poster-width)),1fr))}
.poster-grid .card {min-width:0;overflow-wrap:anywhere}
.poster-grid .group-heading {grid-column:1/-1}
"""


INLINE_SCRIPT = """
function editCatalogCell(row, cell = row?.querySelector("td[data-cell=title]") || row?.querySelector("td[data-cell]")) {
  if (!row || !cell) return;
  const existing = document.querySelector(".cell-form");
  if (existing) {
    existing.querySelector("input").focus();
    return;
  }
  const batchForm = document.getElementById("batch-selection");
  const opener = cell.querySelector(".edit-cell");
  if (!batchForm || !opener) return;
  const number = row.dataset.dropNumber;
  const field = cell.dataset.cell;
  const form = document.createElement("form");
  form.className = "cell-form";
  const label = document.createElement("label");
  label.textContent = opener.dataset.label;
  const input = document.createElement("input");
  input.name = field;
  input.autocomplete = "off";
  if (cell.dataset.keyboard) input.inputMode = cell.dataset.keyboard;
  input.value = cell.dataset.value;
  label.append(input);
  const issue = document.createElement("span");
  issue.setAttribute("role", "alert");
  function action(text, icon, type) {
    const button = document.createElement("button");
    button.type = type;
    button.title = say(text);
    button.setAttribute("aria-label", say(text));
    button.textContent = icon;
    return button;
  }
  const save = action("Save", "✓", "submit");
  const cancel = action("Cancel", "×", "button");
  const previous = document.createElement("div");
  previous.hidden = true;
  previous.append(...cell.childNodes);
  form.append(label, save, cancel, issue);
  cell.append(previous, form);
  const warn = event => {
    if (input.value !== cell.dataset.value) {
      event.preventDefault();
      event.returnValue = true;
    }
  };
  window.addEventListener("beforeunload", warn);
  function close() {
    window.removeEventListener("beforeunload", warn);
    cell.replaceChildren(...previous.childNodes);
    opener.focus();
  }
  cancel.onclick = close;
  form.onkeydown = event => {
    if (event.isComposing) return;
    if (event.key === "Escape" && !cancel.disabled) {
      event.preventDefault();
      close();
    } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      if (!save.disabled) form.requestSubmit();
    }
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    if (input.value === cell.dataset.value) { close(); return; }
    save.disabled = cancel.disabled = input.readOnly = true;
    issue.textContent = "";
    try {
      const response = await fetch("/edit/" + number, {
        method:"POST", headers:{"X-AMC-Inline":"1"}, redirect:"error",
        body:new URLSearchParams({csrf:batchForm.elements.csrf.value,
          revision:row.dataset.dropRevision, [field]:input.value})
      });
      if (response.ok && response.headers.get("content-type")?.startsWith("application/json")) {
        const result = await response.json();
        if (result.saved !== true || !result.revision) throw Error();
        batchForm.refreshMovie(number,result.revision);
        window.removeEventListener("beforeunload", warn);
        const url = new URL(location.href);
        url.hash = row.querySelector("a[id^=movie-]")?.id || "movie-" + number;
        history.replaceState(history.state, "", url);
        location.reload();
        return;
      }
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      showMovieConflict(page,()=>window.removeEventListener("beforeunload",warn));
      issue.textContent = page.querySelector("[role=alert]")?.textContent || say("Could not save changes");
    } catch { issue.textContent = say("Could not save changes"); }
    save.disabled = cancel.disabled = input.readOnly = false;
    input.focus();
  };
  input.focus();
  input.select();
}
function zoomCatalogPosters(step) {
  const size = document.getElementById("poster-size");
  if (!size) return;
  if (!step) size.value = size.defaultValue;
  else size.value = Number(size.value) + step * 16;
  size.dispatchEvent(new Event(step ? "input" : "reset"));
}
{
  const catalogArea = document.getElementById("catalog-keyboard");
  const table = catalogArea?.querySelector(".table-scroll table");
  if (table) {
    for (const cell of table.querySelectorAll("td[data-cell]")) {
      const row = cell.parentElement;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "edit-cell";
      button.textContent = "✎";
      const head = table.tHead.rows[0].cells[cell.cellIndex];
      button.dataset.label = (head.querySelector("a") || head).textContent.replace(/[▼▲]/g, "").trim();
      button.title = say("Edit cell") + " · " + button.dataset.label;
      button.setAttribute("aria-label", button.title + " · #" + row.dataset.dropNumber);
      button.onclick = () => editCatalogCell(row, cell);
      cell.append(button);
      cell.ondblclick = event => {
        if ((!catalogArea.dataset.doubleClick || catalogArea.dataset.doubleClick==="cell") && !event.target.closest("a,button,input,label,form")) editCatalogCell(row, cell);
      };
    }
    table.addEventListener("keydown", event => {
      if (!event.target.matches("a[id^=movie-]") || event.key !== "F2" || !event.shiftKey ||
          event.ctrlKey || event.altKey || event.metaKey) return;
      const row = event.target.closest("tr[data-drop-number]");
      const title = event.target.closest("td[data-cell=title]");
      if (row && title) { event.preventDefault(); editCatalogCell(row, title); }
    });
  }
  const grid = catalogArea?.querySelector(".poster-grid");
  if (grid) {
    const bar = document.createElement("div");
    bar.className = "poster-sizing";
    const label = document.createElement("label");
    label.htmlFor = "poster-size";
    label.textContent = say("Poster size");
    const size = document.createElement("input");
    size.type = "range";
    size.id = label.htmlFor;
    size.min = 96;
    size.max = 336;
    size.step = 8;
    size.defaultValue = document.body.classList.contains("posters-small") ? 96 :
      document.body.classList.contains("posters-large") ? 208 : 136;
    const reset = document.createElement("button");
    reset.type = "button";
    reset.textContent = say("Reset size");
    reset.onclick = () => zoomCatalogPosters(0);
    bar.append(label, size, reset);
    grid.before(bar);
    const key = "amc-poster-width";
    function adjust(custom) {
      grid.classList.toggle("adjusted", custom);
      grid.style.setProperty("--poster-width", size.value + "px");
      reset.disabled = !custom;
    }
    size.oninput = () => {
      adjust(true);
      try { localStorage.setItem(key, size.value); } catch {}
    };
    size.addEventListener("reset", () => {
      adjust(false);
      try { localStorage.removeItem(key); } catch {}
    });
    let saved;
    try { saved = localStorage.getItem(key); } catch {}
    if (saved && Number(saved) >= Number(size.min) && Number(saved) <= Number(size.max)) {
      size.value = saved;
      adjust(true);
    } else adjust(false);
  }
}
"""
