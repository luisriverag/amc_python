"""Bounded server diagnostics. No request values or exception messages are retained."""

from __future__ import annotations

import os
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from threading import Lock
from typing import TYPE_CHECKING

from . import __version__
from . import web_html as html
from .presentation import FolderNames
from .web_access import find_route
from .web_catalog_templates import card_source, catalog_templates

if TYPE_CHECKING:
    from .web import CatalogWebState

_HINTS = {
    400: "Invalid request",
    401: "Authentication required",
    403: "Access denied or expired form",
    404: "Route or resource unavailable",
    405: "Method unavailable",
    409: "Reload or write conflict",
    421: "Host not allowed",
    422: "Validation failed",
    429: "Rate limit reached",
    500: "Server error",
}


def _failure() -> str:
    error = sys.exc_info()[1]
    if error is None:
        return ""
    trace = error.__traceback__
    frame = ""
    while trace:
        code = trace.tb_frame.f_code
        if code.co_filename.startswith(str(Path(__file__).parent) + os.sep):
            frame = f" {Path(code.co_filename).name}:{trace.tb_lineno} {code.co_name}"
        trace = trace.tb_next
    reason = (
        f" errno={error.errno}"
        if isinstance(error, OSError) and isinstance(error.errno, int)
        else ""
    )
    return f" {type(error).__name__}{reason}{frame}"


@dataclass(frozen=True)
class RequestEntry:
    """Only public route patterns and sanitized diagnostics cross this boundary."""

    when: str
    status: int
    ms: float
    label: str
    detail: str


class RequestLog:
    def __init__(self) -> None:
        self._started = time.monotonic()
        self._lock = Lock()
        self._entries: deque[RequestEntry] = deque(maxlen=250)

    def uptime(self) -> str:
        elapsed = int(time.monotonic() - self._started)
        hours, remainder = divmod(elapsed, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}"

    def record(self, method: str, url: str, status: int, started: float) -> None:
        route = find_route(method, url.partition("?")[0])
        label = f"{route.method} {route.path}" if route else "Unknown request"
        if route and route.path == "/bugs":
            return
        when = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        ms = (time.monotonic() - started) * 1000
        detail = _HINTS.get(status, "")
        if status >= 400:
            detail += _failure()
        entry = RequestEntry(when, status, ms, label, detail)
        with self._lock:
            self._entries.append(entry)

    def entries(self, errors: bool = False) -> list[RequestEntry]:
        """Return a consistent, newest-first copy of the retained diagnostics."""
        with self._lock:
            return [item for item in reversed(self._entries) if not errors or item.status >= 400]

    def snapshot(self, errors: bool = False) -> str:
        return "\n".join(
            f"{item.when}  {item.status}  {item.ms:.1f} ms  {item.label}  {item.detail}".rstrip()
            for item in self.entries(errors)
        )


def _accessible(folder: Path) -> bool:
    try:
        return folder.is_dir() and os.access(folder, os.R_OK | os.X_OK)
    except OSError:
        return False


def checks(state: CatalogWebState) -> list[tuple[str, str]]:
    service = state.service
    path = service.path
    native = service.catalog.metadata.get("native", {})
    version = native.get("version") if isinstance(native, dict) else None
    fmt = path.suffix.upper()
    if fmt not in {".AMC", ".JSON", ".XML", ".CSV"}:
        fmt = "Other"
    if version in ("3.5", "4.0", "4.1", "4.2"):
        fmt += f" {version}"
    scripts = state.scripts_dir
    try:
        count = (
            sum(p.suffix.lower() == ".ifs" and p.is_file() for p in scripts.iterdir())
            if scripts
            else 0
        )
    except OSError:
        count = 0
    pictures = path.with_suffix(".amc_pics")
    names = FolderNames()
    checked = missing = 0
    for movie in service.catalog:
        if movie.picture and not movie.extras.get("native_picture_base64"):
            checked += 1
            if state.pictures.find(movie.picture, names) is None:
                missing += 1
            if checked >= 100:
                break
    templates = catalog_templates(path)
    usable = 0
    for template in list(templates.values())[:50]:
        try:
            card_source(template)
        except (OSError, ValueError):
            continue
        usable += 1
    roots = state.pictures.folders
    accessible = sum(_accessible(folder) for folder in roots)
    return [
        ("AMC Python", __version__),
        ("Server uptime", state.requests.uptime()),
        ("Media root", "Accessible" if _accessible(state.media_root) else "Unavailable"),
        ("Additional picture roots", f"{accessible}/{len(roots)}"),
        ("Catalog format", fmt),
        ("Movies", str(len(service.catalog))),
        ("Catalog file", "Found" if path.is_file() else "Missing"),
        (
            "Catalog folder",
            "Writable" if os.access(path.parent, os.W_OK | os.X_OK) else "Read-only",
        ),
        ("Editing", "Enabled" if service.is_writable else "Read-only"),
        ("Reload", "Failed" if state.reload_error else "OK"),
        ("Picture folder", "Found" if pictures.is_dir() else "Missing"),
        ("Poster links checked", str(checked)),
        ("Unresolved poster links", str(missing)),
        ("Catalog templates", str(len(templates))),
        ("Usable template files", f"{usable}/{min(len(templates), 50)}"),
        ("Scripts", str(count)),
    ]


def _duration(ms: float) -> str:
    value = f"{ms:.1f}"
    if html.language() in {"es", "fr"}:
        value = value.replace(".", ",")
    return f"{value} ms"


def _event(entry: RequestEntry) -> str:
    state = "error" if entry.status >= 400 else "redirect" if entry.status >= 300 else "ok"
    timestamp = entry.when
    return (
        f"<tr class='{state}' data-ms='{entry.ms:.1f}'>"
        f"<td><time datetime='{timestamp}'>{timestamp[11:23]}<small>{timestamp[:10]}</small></time></td>"
        f"<td><strong>{entry.status}</strong></td>"
        f"<td><code>{html.escape(entry.label)}</code></td>"
        f"<td>{_duration(entry.ms)}</td>"
        f"<td>{html.escape(entry.detail) or '—'}</td></tr>"
    )


def _summary(entries: list[RequestEntry]) -> str:
    timings = [entry.ms for entry in entries]
    failed = sum(entry.status >= 400 for entry in entries)
    stats = [
        ("Requests", str(len(entries))),
        ("HTTP errors", str(failed)),
        ("Median response", _duration(median(timings)) if entries else "—"),
        ("Slowest response", _duration(max(timings)) if entries else "—"),
    ]
    return (
        "<dl class='bug-stats'>"
        + "".join(
            f"<div><dt>{html.shown(label)}</dt><dd>{value}</dd></div>" for label, value in stats
        )
        + "</dl>"
    )


def _checks(state: CatalogWebState) -> str:
    rows = []
    for label, value in checks(state):
        warn = value in {"Failed", "Missing", "Unavailable"} or (
            label == "Unresolved poster links" and value != "0"
        )
        style = (
            "attention"
            if warn
            else "good"
            if value in {"Found", "Writable", "OK", "Enabled", "Accessible"}
            else ""
        )
        rows.append(
            f"<div><dt>{html.shown(label)}</dt><dd class='{style}'>{html.shown(value)}</dd></div>"
        )
    return "<dl class='bug-checks'>" + "".join(rows) + "</dl>"


def bugs_page(state: CatalogWebState, editor: bool, errors: bool) -> str:
    if not editor:
        if state.auth is None:
            return "<p>This server is read-only. Start the Docker editor to enable editing and logs.</p>"
        return "<p>Sign in as an editor to view diagnostics and manage the catalog.</p>"
    service = state.service
    body = ""
    if not service.is_writable:
        body += "<p class='warning'>This catalog format is read-only. Save a working copy as AMC 4.2 or JSON.</p>"
    else:
        body += "<p><a href='/manage'>Manage catalog</a> · <a href='/manage/health'>Catalog health check</a></p>"
    if state.reload_error:
        body += "<p class='warning'>Reload failed. The last readable copy is still displayed.</p>"
    if not os.access(service.path.parent, os.W_OK | os.X_OK):
        body += "<p class='warning'>The server needs write access to the catalog directory to save changes.</p>"
    entries = state.requests.entries()
    rows = "".join(_event(entry) for entry in entries if not errors or entry.status >= 400)
    refresh = "/bugs?errors=1" if errors else "/bugs"
    download = "/bugs?download=1" + ("&amp;errors=1" if errors else "")
    current = " aria-current='page'"
    return (
        "<section id='diagnostics'>"
        + _summary(entries)
        + "<div class='bug-layout'><aside><h2>Server checks</h2>"
        + _checks(state)
        + body
        + "</aside><section class='bug-log'><div class='bug-heading'><h2>Recent requests</h2>"
        + f"<a data-refresh href='{refresh}'>Refresh</a><a href='{download}' download>Download log</a></div>"
        + "<div class='log-tools'><div>"
        + f"<a href='/bugs'{'' if errors else current}>All requests</a>"
        + f"<a href='/bugs?errors=1'{current if errors else ''}>Errors only</a></div>"
        + f"<input type='search' hidden aria-label='{html.shown('Search log')}' placeholder='{html.shown('Search log')}'>"
        + f"<select hidden aria-label='{html.shown('Sort by')}'><option value='time'>Newest first</option>"
        + "<option value='ms'>Slowest first</option></select></div>"
        + "<div class='log-info'><output aria-live='polite'></output>"
        + "<label hidden><input type='checkbox'> Refresh automatically</label></div>"
        + f"<div class='log-scroll' tabindex='0' role='region' aria-label='{html.shown('Recent requests')}'>"
        + "<table><thead><tr><th>Time (UTC)</th><th>Status</th><th>Request</th>"
        + "<th>Duration</th><th>Details</th></tr></thead>"
        + f"<tbody>{rows}</tbody></table><p{' hidden' if rows else ''}>No matching requests.</p></div>"
        + "<p>The latest 250 requests are kept in memory until restart. Times are UTC. "
        + "Request values and exception messages are omitted.</p></section></div></section>"
    )


BUG_CSS = """
main:has(#diagnostics),body:has(#diagnostics) header.catalog-header + header {max-width:96rem}
body:has(#diagnostics) header.catalog-header + header {border-inline:0;border-radius:0}
#diagnostics {--alert:#a3371e;--alert-bg:#ffede5;font-size:.92rem}
html[data-theme=dark] #diagnostics {--alert:#ffb89b;--alert-bg:#452c26}
#diagnostics :is(dl,dt,dd,h2) {margin:0}
#diagnostics h2 {font-size:1.08rem}
.bug-layout,.bug-stats {display:grid;gap:1rem}
.bug-layout {grid-template-columns:18rem minmax(0,1fr);align-items:start}
#diagnostics .bug-stats {grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:1rem}
.bug-stats>div,.bug-layout>aside,.bug-log {background:var(--paper);border:1px solid var(--line);border-radius:.65rem;overflow:hidden}
.bug-stats>div {padding:.85rem 1rem}
.bug-stats dt {color:var(--muted);font-size:.86rem}
.bug-stats dd {font-size:1.45rem;font-weight:650;font-variant-numeric:tabular-nums}
.bug-stats>div:first-child dd {color:var(--action)}
.bug-stats>div:nth-child(2) dd {color:var(--alert)}
.bug-layout aside h2,.bug-heading {padding:.85rem 1rem;border-bottom:1px solid var(--line)}
.bug-layout aside p,.bug-log>p {font-size:.85rem;line-height:1.55;margin:.85rem 1rem;color:var(--muted)}
.bug-layout aside a {color:var(--accent)}
.bug-checks>div {display:flex;align-items:baseline;gap:.45rem;justify-content:space-between;margin:0 1rem;padding:.53rem 0;border-bottom:1px solid var(--line)}
.bug-checks dt {color:var(--muted);font-weight:450}
.bug-checks dd {text-align:right;font-weight:600}
.bug-checks .good {color:var(--action)}
.bug-checks .attention {color:var(--alert)}
.bug-heading,.log-tools,.log-info,.log-tools>div {display:flex;gap:.55rem;align-items:center;flex-wrap:wrap}
.bug-heading h2 {margin-right:auto!important}
.bug-heading a,.log-tools :is(a,input,select) {border:1px solid var(--line);border-radius:.4rem;padding:.45rem .65rem;color:var(--accent);text-decoration:none;font-size:.9rem;font-weight:550}
.bug-heading a[download] {background:var(--action);color:var(--paper);border-color:var(--action)}
.log-tools {padding:.75rem 1rem .35rem}
.log-tools input {flex:1 1 11rem;min-width:0;font-weight:400}
.log-tools select {max-width:100%}
.log-tools>div {gap:0;flex-wrap:nowrap}
.log-tools a:first-child {border-radius:.4rem 0 0 .4rem}
.log-tools a:last-child {border-radius:0 .4rem .4rem 0}
.log-tools a[aria-current] {background:var(--tint);border-color:var(--action);color:var(--action)}
.log-info {padding:.2rem 1rem .65rem;justify-content:space-between;font-size:.85rem;color:var(--muted)}
.log-info input {vertical-align:middle}
.log-scroll {overflow:auto;max-height:62vh;border-block:1px solid var(--line)}
.log-scroll:focus-visible {outline:2px solid var(--accent);outline-offset:-2px}
.log-scroll p {text-align:center;padding:1rem;color:var(--muted)}
.log-scroll thead {position:sticky;top:0;z-index:1}
.log-scroll table :is(th,td) {border:0;border-bottom:1px solid var(--line);padding:.6rem .8rem;font-size:.86rem}
.log-scroll table th {background:var(--head)}
.log-scroll tr:hover td {background:var(--soft)}
.log-scroll :is(code,time,td:nth-child(4)) {font-variant-numeric:tabular-nums}
.log-scroll td:nth-child(4),.log-scroll th:nth-child(4) {text-align:right;white-space:nowrap}
.log-scroll td:nth-child(3),.log-scroll td:last-child {overflow-wrap:anywhere}
.log-scroll td:last-child {color:var(--muted)}
.log-scroll time {white-space:nowrap}
.log-scroll small {display:block;color:var(--muted)}
.log-scroll strong {display:inline-block;background:var(--tint);color:var(--action);border-radius:.3rem;padding:.16rem .45rem}
.log-scroll .error strong {color:var(--alert);background:var(--alert-bg)}
.log-scroll .redirect strong {color:var(--accent);background:var(--head)}
@media(max-width:1050px) {
  .bug-layout {grid-template-columns:minmax(0,1fr)}
  .bug-log {grid-row:1}
  .bug-checks {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))}
}
@media(max-width:720px) {
  .bug-stats {gap:.5rem}
  #diagnostics .bug-stats {grid-template-columns:repeat(2,minmax(0,1fr))}
  .bug-stats>div {padding:.6rem .7rem}
  .bug-stats dd {font-size:1.1rem}
  .bug-heading h2 {flex-basis:100%}
  .bug-heading,.log-tools,.log-info {padding-inline:.65rem}
  .log-tools>div {flex-basis:100%}
  .log-tools input {flex-basis:7rem}
  .log-tools select {max-width:52%}
  .bug-log :is(input[type=search],select,a) {min-height:44px;align-content:center}
  .log-scroll :is(table,tbody) {display:block}
  .log-scroll thead {position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
  .log-scroll tr {display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:.35rem .5rem;border-bottom:1px solid var(--line);padding:.7rem}
  .log-scroll table td {padding:0;border:0}
  .log-scroll td:first-child {grid-column:2;grid-row:1;font-size:.78rem}
  .log-scroll small {display:none}
  .log-scroll td:nth-child(2) {grid-column:1;grid-row:1}
  .log-scroll td:nth-child(4) {grid-column:3;grid-row:1;font-size:.78rem}
  .log-scroll td:nth-child(3),.log-scroll td:last-child {grid-column:1/-1}
  .log-scroll tr:not(.error) td:last-child {display:none}
}
"""

BUG_SCRIPT = """
const diagnostics = document.getElementById("diagnostics");
if (diagnostics) {
  const search = diagnostics.querySelector("input[type=search]");
  const order = diagnostics.querySelector("select");
  const count = diagnostics.querySelector("output");
  const automatic = diagnostics.querySelector("input[type=checkbox]");
  automatic.checked = desktopPrefs.read("log-refresh",false) === true;
  automatic.onchange = () => desktopPrefs.write("log-refresh",automatic.checked);
  const refresh = diagnostics.querySelector("[data-refresh]");
  const body = diagnostics.querySelector("tbody");
  const empty = diagnostics.querySelector(".log-scroll p");
  let rows = [...body.rows];
  function filter() {
    const term = search.value.trim().toLowerCase();
    let shown = 0;
    for (const row of rows) {
      row.hidden = !row.textContent.toLowerCase().includes(term);
      if (!row.hidden) shown++;
    }
    empty.hidden = shown > 0;
    count.textContent = shown + " / " + rows.length;
  }
  function sort() {
    const sorted = order.value === "ms" ? [...rows].sort((a,b) => b.dataset.ms-a.dataset.ms) : rows;
    body.replaceChildren(...sorted);
    filter();
  }
  search.hidden = order.hidden = automatic.parentElement.hidden = false;
  search.oninput = filter;
  order.onchange = sort;
  sort();
  let controller;
  async function update() {
    if (controller) return;
    controller = new AbortController();
    diagnostics.setAttribute("aria-busy","true");
    try {
      const result = await fetch(refresh.href,{cache:"no-store",redirect:"error",signal:controller.signal});
      if (!result.ok) throw Error();
      const page = new DOMParser().parseFromString(await result.text(),"text/html");
      const next = page.getElementById("diagnostics");
      if (!next) throw Error();
      rows = [...next.querySelector("tbody").rows];
      for (const selector of [".bug-stats","aside"]) diagnostics.querySelector(selector).replaceWith(next.querySelector(selector));
      sort();
    } catch {
      automatic.checked = false;
      count.textContent = say("Log refresh stopped. Choose Refresh to retry.");
    } finally {
      controller = null;
      diagnostics.removeAttribute("aria-busy");
    }
  }
  refresh.onclick = event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    update();
  };
  setInterval(() => { if (automatic.checked && !document.hidden) update(); },10000);
}
"""
