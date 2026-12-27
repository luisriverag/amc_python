"""Edit shared movie search links. Sample addresses use no catalog values."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from . import web_html as html
from .model import Movie
from .search_sites import DEFAULT_SITES, SITE_LIMIT, SearchSite, fill_address, tag_choices
from .web_edit import post_form

PATH = "/manage/search-sites"
_SAMPLE = Movie(
    number=1, title="Night & Day", original_title="Night & Day", director="Léa Roy", year=2001
)
_INVALID = "Each search address needs a name and an address."


def lines(sites: Sequence[SearchSite]) -> str:
    return "\n".join(s.name if s.separator else f"{s.name} | {s.address}" for s in sites)


def submitted(form: Mapping[str, str]) -> list[SearchSite]:
    """The row editor preserves pipes in names. The plain editor uses the first pipe."""
    if form.get("site_action", "save") not in {"preview", "save"}:
        raise ValueError("Unknown action.")
    if "site_rows" in form:
        try:
            rows = json.loads(form["site_rows"])
        except (ValueError, RecursionError):
            raise ValueError(_INVALID) from None
        if not isinstance(rows, list) or not all(
            isinstance(row, list)
            and len(row) == 2
            and all(isinstance(item, str) and item.isprintable() for item in row)
            for row in rows
        ):
            raise ValueError(_INVALID)
        return [SearchSite(*row) for row in rows]
    if "sites" not in form:
        raise ValueError(_INVALID)
    return [
        SearchSite(name.strip(), address.strip())
        for line in form["sites"].splitlines()
        if line.strip()
        for name, _, address in [line.partition("|")]
    ]


def _data(sites: Sequence[SearchSite]) -> str:
    return html.escape(json.dumps([[s.name, s.address] for s in sites]))


def samples(sites: Sequence[SearchSite]) -> str:
    items = "".join(
        f"<li>{html.escape(s.name)}<br><code>{html.escape(fill_address(s, _SAMPLE, {}))}</code></li>"
        for s in sites
        if not s.separator
    )
    return (
        "<section class='site-samples' role='status'><h2>Sample links</h2>"
        "<p>Example movie: Night &amp; Day (2001), directed by Léa Roy. No websites were contacted.</p>"
        f"<ul>{items}</ul></section>"
    )


def editor(
    sites: Sequence[SearchSite],
    metadata: dict[str, object],
    revision: str,
    csrf: str,
    *,
    error: str = "",
    preview: bool = False,
    form: Mapping[str, str] | None = None,
) -> str:
    draft = form or {}
    text = draft.get("sites", lines(sites))
    index = draft.get("site_index", "0")
    selected = int(index) if index.isascii() and index.isdigit() and len(index) <= 3 else 0
    standard = {tag for _, tag in tag_choices({})}
    options = []
    for label, tag in tag_choices(metadata):
        title = html.shown(label) if tag in standard else html.escape(label)
        if f"[{label}]" != tag:
            title += " · " + html.escape(tag)
        options.append(f"<option value='{html.escape(tag)}'>{title}</option>")
    tags = "".join(options)
    alert = f"<p role='alert'>{html.shown(error)}</p>" if error else ""
    return (
        alert
        + (samples(sites) if preview else "")
        + post_form(
            PATH,
            csrf,
            f"<input type='hidden' name='revision' value='{html.escape(revision)}'>"
            f"<input type='hidden' name='site_index' value='{selected}'>"
            f"<input type='hidden' name='site_rows' value='{_data(sites)}' disabled>"
            "<p>Search links are shared by everyone who can view movie details.</p>"
            f"<section id='site-rows' hidden data-limit='{SITE_LIMIT}' data-defaults='{_data(DEFAULT_SITES)}'>"
            "<div class='site-actions'>"
            "<button type='button' id='site-add'>Add site</button>"
            "<button type='button' id='site-line'>Add separator</button>"
            "<button type='button' id='site-up'>Move up</button>"
            "<button type='button' id='site-down'>Move down</button>"
            "<button type='button' id='site-remove'>Remove</button></div>"
            "<div id='site-list' role='group' aria-label='Sites'></div>"
            "<fieldset><legend>Selected site</legend>"
            "<label>Name<input id='site-name' maxlength='80' autocomplete='off'></label>"
            "<label>Address<input id='site-address' maxlength='2000' spellcheck='false' autocomplete='off'></label>"
            "<label>Insert field<select id='site-insert'><option value=''>Choose a field</option>"
            f"{tags}</select></label></fieldset>"
            "<p>A name that starts with a dash (-) is a line in the menu.</p>"
            "<button type='button' id='site-standard' data-confirm='Replace this draft with the standard list?'>Use the standard list</button>"
            "</section>"
            "<div id='site-text'>"
            "<p>These links appear on each movie's detail page. "
            "One site per line: <code>Name | https://…?q=%s</code>. "
            "Use <code>%s</code> for the title, <code>[Year]</code>, "
            "<code>[Director]</code>, etc. for other fields. "
            "A line starting with <code>-</code> becomes a separator.</p>"
            f"<label>Sites<textarea name='sites' rows='12' cols='80'>{html.escape(text)}</textarea></label>"
            "</div>"
            "<div class='site-actions'><button type='button' hidden id='site-as-text'>Edit as text</button>"
            "<button type='button' hidden id='site-as-rows'>Edit as rows</button>"
            "<button name='site_action' value='preview'>Preview links</button>"
            "<button name='site_action' value='save'>Save</button><a href='/'>Cancel</a></div>",
            attributes="id='site-form' class='editor-form'"
            + (" data-plain" if "sites" in draft else ""),
        )
    )


CSS = """
#site-form .site-actions {display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin:.6rem 0}
#site-list {position:relative;overflow:auto;max-height:17rem;border:1px solid var(--line);margin:.6rem 0}
#site-list:empty {display:none}
#site-list button {display:grid;grid-template-columns:30% 1fr;width:100%;text-align:left;
  gap:.5rem;min-height:2.4rem;align-items:center;border:0;border-radius:0}
#site-list button[aria-pressed=true] {background:var(--accent);color:white}
#site-list span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
#site-rows fieldset {grid-template-columns:minmax(0,1fr) minmax(0,2fr) minmax(0,1fr)}
#site-form textarea {font-family:monospace;width:100%}
.site-samples code {overflow-wrap:anywhere;white-space:normal}
.site-samples li {margin-bottom:.55rem}
@media(max-width:750px) {
  #site-rows fieldset {grid-template-columns:minmax(0,1fr)}
  #site-list {max-height:11rem}
}
"""

SCRIPT = r"""
{
  const form = document.querySelector("#site-form");
  if (form) {
    const get = id => form.querySelector("#site-" + id);
    const list = get("list"), rows = get("rows"), raw = form.elements.sites;
    const input = form.elements.site_rows, index = form.elements.site_index;
    const name = get("name"), address = get("address"), insert = get("insert");
    let sites = JSON.parse(input.value), active = Number(index.value);
    const separator = row => row[0].trimStart().startsWith("-");
    const limit = Number(rows.dataset.limit);
    function warn(event) {
      event.preventDefault();
      event.returnValue = true;
    }
    function draft() {
      window.addEventListener("beforeunload", warn);
      input.value = JSON.stringify(sites);
      const samples = document.querySelector(".site-samples");
      if (samples) samples.hidden = true;
    }
    function rowText(button, row) {
      button.firstChild.textContent = row[0] || "…";
      button.lastChild.textContent = separator(row) ? "────────" : row[1];
    }
    function select(i, focus = false) {
      active = Math.min(Math.max(0, i), sites.length - 1);
      index.value = String(active);
      const current = sites[active];
      name.value = current?.[0] ?? "";
      address.value = current?.[1] ?? "";
      name.disabled = get("remove").disabled = !current;
      address.disabled = insert.disabled = !current || separator(current);
      get("up").disabled = active <= 0;
      get("down").disabled = active === sites.length - 1;
      get("add").disabled = get("line").disabled = sites.length >= limit;
      for (const [j, button] of Array.from(list.children).entries()) {
        button.setAttribute("aria-pressed", String(j === active));
        button.tabIndex = j === active ? 0 : -1;
        if (j === active) {
          if (focus) button.focus();
          if (button.offsetTop < list.scrollTop || button.offsetTop + button.offsetHeight > list.scrollTop + list.clientHeight)
            list.scrollTop = button.offsetTop;
        }
      }
    }
    function render(i, focus = false) {
      list.replaceChildren(...sites.map((row, j) => {
        const button = document.createElement("button");
        button.type = "button";
        button.append(document.createElement("span"), document.createElement("span"));
        rowText(button, row);
        button.onclick = () => select(j, true);
        return button;
      }));
      select(i, focus);
    }
    function edit() {
      const row = sites[active] = [name.value, address.value];
      address.disabled = insert.disabled = separator(row);
      rowText(list.children[active], row);
      draft();
    }
    name.oninput = address.oninput = edit;
    insert.onchange = () => {
      if (!insert.value) return;
      address.setRangeText(insert.value, address.selectionStart, address.selectionEnd, "end");
      insert.value = "";
      address.focus();
      edit();
    };
    function add(row) {
      if (sites.length >= limit) return;
      const i = active + 1;
      sites.splice(i, 0, row);
      render(i);
      name.focus();
      draft();
    }
    get("add").onclick = () => add(["", "https://"]);
    get("line").onclick = () => add(["-", ""]);
    get("remove").onclick = () => {
      sites.splice(active, 1);
      render(active, true);
      draft();
    };
    function move(step) {
      const next = active + step;
      if (next < 0 || next >= sites.length) return;
      sites.splice(next, 0, sites.splice(active, 1)[0]);
      render(next, true);
      draft();
    }
    get("up").onclick = () => move(-1);
    get("down").onclick = () => move(1);
    list.onkeydown = event => {
      if (event.key === "Delete") get("remove").click();
      else if (["ArrowUp", "ArrowDown"].includes(event.key)) {
        const delta = event.key === "ArrowUp" ? -1 : 1;
        if (event.altKey) move(delta);
        else select(active + delta, true);
      } else return;
      event.preventDefault();
    };
    get("standard").onclick = event => {
      if (!confirm(event.currentTarget.dataset.confirm)) return;
      sites = JSON.parse(rows.dataset.defaults);
      render(0);
      draft();
    };
    function mode(plain) {
      input.disabled = rows.hidden = get("as-text").hidden = plain;
      raw.disabled = get("text").hidden = get("as-rows").hidden = !plain;
      if (!plain) render(active);
    }
    get("as-text").onclick = () => {
      raw.value = sites.map(row => separator(row) ? row[0] : row.join(" | ")).join("\n");
      mode(true);
      raw.focus();
    };
    get("as-rows").onclick = () => {
      sites = raw.value.split(/\r?\n/).filter(line => line.trim()).map(line => {
        const split = line.indexOf("|");
        return split < 0 ? [line.trim(), ""] : [line.slice(0,split).trim(), line.slice(split+1).trim()];
      });
      mode(false);
      draft();
    };
    raw.oninput = draft;
    form.addEventListener("submit", () => window.removeEventListener("beforeunload", warn));
    mode(form.hasAttribute("data-plain"));
  }
}
"""
