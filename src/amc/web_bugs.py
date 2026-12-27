"""Bounded server diagnostics. No request values or exception messages are retained."""

from __future__ import annotations

import os
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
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


class RequestLog:
    def __init__(self) -> None:
        self._lock = Lock()
        self._lines: deque[tuple[int, str]] = deque(maxlen=250)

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
        line = f"{when}  {status}  {ms:.1f} ms  {label}  {detail}".rstrip()
        with self._lock:
            self._lines.append((status, line))

    def snapshot(self, errors: bool = False) -> str:
        with self._lock:
            return "\n".join(
                line for code, line in reversed(self._lines) if not errors or code >= 400
            )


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
    return [
        ("AMC Python", __version__),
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


def bugs_page(state: CatalogWebState, editor: bool, errors: bool) -> str:
    if not editor:
        if state.auth is None:
            return "<p>This server is read-only. Start the Docker editor to enable editing and logs.</p>"
        return "<p>Sign in as an editor to view diagnostics and manage the catalog.</p>"
    service = state.service
    items = "".join(
        f"<dt>{html.shown(label)}</dt><dd>{html.shown(value)}</dd>"
        for label, value in checks(state)
    )
    body = f"<h2>Server checks</h2><dl>{items}</dl>"
    if not service.is_writable:
        body += "<p class='warning'>This catalog format is read-only. Save a working copy as AMC 4.2 or JSON.</p>"
    else:
        body += "<p><a href='/manage'>Manage catalog</a> · <a href='/manage/health'>Catalog health check</a></p>"
    if state.reload_error:
        body += "<p class='warning'>Reload failed. The last readable copy is still displayed.</p>"
    if not os.access(service.path.parent, os.W_OK | os.X_OK):
        body += "<p class='warning'>The server needs write access to the catalog directory to save changes.</p>"
    lines = state.requests.snapshot(errors)
    return (
        body + "<h2>Recent requests</h2>"
        "<p>The latest 250 requests are kept in memory until restart. Times are UTC. "
        "Request values and exception messages are omitted.</p>"
        "<p><a href='/bugs'>Refresh</a> · <a href='/bugs?errors=1'>Errors only</a> · "
        "<a href='/bugs?download=1' download>Download log</a></p>"
        + (
            f"<pre style='white-space:pre-wrap;overflow-wrap:anywhere'><code>{html.escape(lines)}</code></pre>"
            if lines
            else "<p>No matching requests.</p>"
        )
    )
