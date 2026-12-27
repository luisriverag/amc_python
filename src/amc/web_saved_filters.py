"""Named filters and recent searches for one catalog, login and browser tab."""

import json

from . import web_html as html
from .catalog import Catalog
from .title_display import shown_title
from .web_edit import ACCOUNT_SESSIONS, movie_revision
from .web_grouping import GROUP_KEYS

# Store only search controls. Display preferences, URLs and hidden form fields
# (including credentials and revision tokens) never enter a saved filter.
_FILTER_KEYS = ("q", "view", "field", "whole_field", "reverse", "expression", *GROUP_KEYS)


class RecentEdits:
    """Track only confirmed catalog changes for each editing session, in memory."""

    def __init__(self) -> None:
        self._sessions: dict[str, tuple[tuple[int, str], ...]] = {}

    def forget(self, session: str, *, everyone: bool = False) -> None:
        if everyone:
            self._sessions.clear()
        else:
            self._sessions.pop(session, None)

    def remember(self, session: str, before: Catalog, after: Catalog) -> None:
        if before is after:
            return
        previous = {movie.number: movie for movie in before}
        changed = {}
        for movie in after:
            if previous.get(movie.number) != movie:
                changed[movie.number] = movie_revision(movie)
                if len(changed) == 20:
                    break
        if not changed:
            return
        for number, revision in self._sessions.pop(session, ()):
            if len(changed) == 20:
                break
            changed.setdefault(number, revision)
        if len(self._sessions) >= ACCOUNT_SESSIONS:
            self._sessions.pop(next(iter(self._sessions)))
        self._sessions[session] = tuple(changed.items())

    def menu(self, session: str, catalog: Catalog) -> str:
        # Never relabel a previous edit with somebody else's changes or a movie
        # that inherited its number. Resolve titles only for this response.
        links = []
        for number, revision in self._sessions.get(session, ()):
            try:
                movie = catalog.get(number)
            except KeyError:
                continue
            if movie_revision(movie) == revision:
                links.append(
                    f"<li><a href='/edit/{number}'>#{number} {html.escape(shown_title(movie))}</a></li>"
                )
        if not links:
            return ""
        return (
            "<details id='recent-edits'><summary>Recently Edited</summary><ul>"
            + "".join(links)
            + "</ul></details>"
        )


def saved_filters(scope: str) -> str:
    """The opaque scope is derived from the running catalog and current session."""
    if not scope:
        return ""
    return f"""
<details id='saved-filters' data-scope='{html.escape(scope, quote=True)}' hidden>
<summary>Saved Filters and History</summary>
<p>Only in this tab for this session. Saving the same name replaces the filter.</p>
<form id='save-filter'>
<label>Filter name <input required maxlength='80' autocomplete='off'></label>
<button>Save Current Filter</button>
</form>
<div><label>Saved Filter <select id='filter-list'></select></label>
<button type='button' id='load-filter'>Apply</button>
<button type='button' id='delete-filter'>Delete</button></div>
<div><label>Recent searches <select id='search-list'></select></label>
<button type='button' id='repeat-search'>Search</button>
<button type='button' id='clear-searches'>Clear History</button></div>
<button type='button' id='clear-saved'>Clear Saved Filters and History</button>
<span role='status'></span></details>"""


FILTER_CSS = """
#recent-edits li a {display:inline-flex;align-items:center;min-height:44px;overflow-wrap:anywhere}
#recent-edits,#saved-filters {margin:.5rem 0;padding:.6rem 1rem;background:var(--paper);border:1px solid var(--line);border-radius:.6rem}
#recent-edits summary,#saved-filters summary {cursor:pointer;color:var(--accent);font-weight:600}
#saved-filters :is(form,div) {display:flex;flex-wrap:wrap;gap:.5rem;align-items:end;margin:.65rem 0}
#saved-filters label {display:grid;gap:.2rem;flex:1 1 16rem;min-width:0}
#saved-filters :is(input,select) {min-width:0;width:100%}
#saved-filters button {min-height:44px;cursor:pointer}
"""

FILTER_TEXTS = (
    "Remove all saved filters and search history?",
    "Filter saved",
    "Browser storage is unavailable.",
)

FILTER_SCRIPT = """
(() => {
  const key = "amc-saved-filters";
  document.querySelectorAll("form[action='/logout'],form[action='/revoke']").forEach(form => {
    form.addEventListener("submit", () => {
      try { sessionStorage.removeItem(key); } catch {}
    });
  });
  const panel = document.getElementById("saved-filters");
  if (!panel) return;
  const scope = panel.dataset.scope;
  const keys = FILTER_KEYS;
  const form = document.querySelector("form.catalog-filters");
  const input = form.elements.namedItem("q");
  const save = panel.querySelector("form");
  const name = save.querySelector("input");
  const saved = panel.querySelector("#filter-list");
  const recent = panel.querySelector("#search-list");
  const status = panel.querySelector("[role=status]");
  let filters = [], history = [];
  function read() {
    filters = [];
    history = [];
    try {
      const value = JSON.parse(sessionStorage.getItem(key));
      if (!value) return;
      if (value.scope !== scope) {
        sessionStorage.removeItem(key);
        return;
      }
      filters = value.filters.filter(f => typeof f?.name === "string" &&
        typeof f.query === "string").slice(0, 20);
      history = value.history.filter(q => typeof q === "string").slice(0, 20);
    } catch {}
  }
  function show() {
    saved.replaceChildren(...filters.map(f => new Option(f.name)));
    recent.replaceChildren(...history.map(q => new Option(q)));
    for (const element of [saved, panel.querySelector("#load-filter"), panel.querySelector("#delete-filter")])
      element.disabled = !filters.length;
    for (const element of [recent, panel.querySelector("#repeat-search"), panel.querySelector("#clear-searches")])
      element.disabled = !history.length;
    panel.querySelector("#clear-saved").disabled = !filters.length && !history.length;
  }
  function store(message = "") {
    status.textContent = message;
    try {
      if (filters.length || history.length)
        sessionStorage.setItem(key, JSON.stringify({scope, filters, history}));
      else sessionStorage.removeItem(key);
    } catch { status.textContent = say("Browser storage is unavailable."); }
    show();
  }
  form.addEventListener("submit", () => {
    const q = input.value.trim();
    if (q) {
      history = [q, ...history.filter(text => text !== q)].slice(0, 20);
      store();
    }
  });
  save.addEventListener("submit", event => {
    event.preventDefault();
    const label = name.value.trim();
    if (!label) { name.focus(); return; }
    const fields = new FormData(form);
    const params = new URLSearchParams();
    for (const field of keys) if (fields.has(field)) params.set(field, fields.get(field));
    const record = {name:label, query:params.toString()};
    filters = [record, ...filters.filter(f => f.name !== label)].slice(0, 20);
    name.value = "";
    store(say("Filter saved"));
  });
  panel.querySelector("#load-filter").onclick = () => {
    const values = new URLSearchParams(filters[saved.selectedIndex].query);
    const params = new URLSearchParams(new FormData(form));
    params.delete("jump");
    for (const field of keys) {
      params.delete(field);
      if (values.has(field)) params.set(field, values.get(field));
    }
    location.assign("/?" + params);
  };
  panel.querySelector("#delete-filter").onclick = () => {
    filters.splice(saved.selectedIndex, 1);
    store();
  };
  panel.querySelector("#repeat-search").onclick = () => {
    input.value = recent.value;
    form.requestSubmit();
  };
  panel.querySelector("#clear-searches").onclick = () => { history = []; store(); };
  panel.querySelector("#clear-saved").onclick = () => {
    if (confirm(say("Remove all saved filters and search history?"))) {
      filters = [];
      history = [];
      store();
    }
  };
  window.addEventListener("pageshow", event => {
    if (event.persisted) { read(); show(); }
  });
  read();
  show();
  panel.hidden = false;
})();
""".replace("FILTER_KEYS", json.dumps(_FILTER_KEYS))
