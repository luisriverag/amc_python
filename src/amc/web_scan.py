"""Private, read-only background previews, staged only by an authenticated request."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from contextvars import copy_context
from threading import BoundedSemaphore, Event, Thread

from . import web_html as html
from .model import Movie
from .web_edit import post_form
from .web_health import Report
from .web_maintenance import TITLES, Review
from .web_nfo import NfoPreview
from .web_workflows import ImportPreview
from .write_guard import Revision

Result = list[Movie] | Review | Report | NfoPreview | ImportPreview
IMPORT = "/manage/import"
NFO = "/manage/import-nfo"
MEDIA = "/manage/media"
HEALTH = "/manage/health"
_EXPIRED = "This preview expired. Preview the changes again."


def title(path: str) -> str:
    if path == IMPORT:
        return "Import catalog"
    if path == NFO:
        return "Import NFO folder"
    if path == MEDIA:
        return "Import media folder"
    if path == HEALTH:
        return "Catalog health check"
    return TITLES[path]


class Scan:
    def __init__(self, version: Revision, form: dict[str, str], path: str = MEDIA):
        self.version = version
        self.form = {k: v for k, v in form.items() if k != "csrf"}
        self.path = path
        self.token = secrets.token_urlsafe(24)
        self.started = time.monotonic()
        self.finished: float | None = None
        self.cancel = Event()
        self.ready = Event()
        self.progress = (0, 0, "", "")
        self.result: Result | None = None
        self.failure = ""

    def expired(self) -> bool:
        return time.monotonic() - self.started >= 600

    def checkpoint(self) -> None:
        if self.cancel.is_set() or self.expired():
            raise InterruptedError

    def update(self, done: int, total: int, name: str, phase: str = "") -> None:
        self.checkpoint()
        self.progress = done, total, name, phase

    def error_message(self) -> str:
        if self.path == MEDIA:
            return "Could not scan media. Check the folder and file settings."
        return "Could not finish the preview. Check the settings and try again."

    def page(self, csrf: str) -> str:
        done, total, name, phase = self.progress
        ready = self.ready.is_set()
        if ready:
            status = html.shown(self.failure or "Scan finished")
        elif phase == "read":
            status = html.shown("Reading catalog…") + f" {done}"
        elif phase == "query":
            status = html.shown("Reading database rows…") + f" {done}"
        elif phase == "jellyfin":
            status = html.shown("Reading Jellyfin…") + f" {done}"
        elif phase == "prepare":
            status = html.shown("Preparing movie list…") + f" {done} / {total}"
        elif phase == "compare":
            status = html.shown("Comparing movies…") + (f" {done} / {total}" if total else "")
        elif phase == "discover":
            status = html.shown("Finding media files…") + f" {done}"
        elif phase == "links":
            status = html.shown("{done} of {count} links checked.", done=done, count=total)
        elif total:
            message = (
                "{done} of {count} files processed."
                if self.path == MEDIA or phase == "files"
                else "{done} of {count} movies processed."
            )
            status = html.shown(message, done=done, count=total)
        elif self.path in {MEDIA, "/manage/rescan"}:
            status = html.shown("Finding media files…")
        elif self.path == IMPORT:
            status = html.shown("Reading catalog…")
        elif self.path == NFO:
            status = html.shown("Finding NFO files…")
        elif self.path == "/manage/rollback":
            status = html.shown("Checking the backups…")
        else:
            status = html.shown("Checking…")
        value = f" value='{done}' max='{total}'" if total else ""
        if ready and not self.failure:
            value = " value='1' max='1'"
        seconds = int((self.finished or time.monotonic()) - self.started)
        clock = "" if ready else f" data-elapsed='{seconds}'"
        attributes = f"data-done='{done}' data-total='{total}'"
        if ready:
            attributes += " data-ready='1'"
        label = "Open preview" if ready and not self.failure else "Check progress"
        return (
            f"<section class='job-status' {attributes}><p role='status' id='processed'>{status}</p>"
            f"<progress aria-labelledby='processed'{value}></progress>"
            f"<div><bdi>{html.escape(name)}</bdi><time{clock}>{seconds} s</time></div></section>"
            + post_form(
                self.path,
                csrf,
                f"<input type='hidden' name='scan' value='{self.token}'>"
                f"<button>{html.shown(label)}</button>"
                "<button name='cancel' value='1'>Cancel preview</button>",
                attributes="data-poll class='scan-controls'",
            )
            + "<p><a href='/'>← Catalog</a></p>"
        )


class MediaScans:
    """Registry accessed under the catalog lock. Workers never need that lock."""

    def __init__(self) -> None:
        self.scans: dict[str, Scan] = {}
        self.slots = BoundedSemaphore(4)

    def stop(self, owner: str, *, everyone: bool = False) -> None:
        for key, scan in list(self.scans.items()):
            if everyone or key == owner or scan.expired():
                scan.cancel.set()
                del self.scans[key]

    def current(self, owner: str) -> Scan | None:
        scan = self.scans.get(owner)
        if scan and scan.expired():
            self.stop(owner)
            return None
        return scan

    def poll(
        self, owner: str, path: str, form: dict[str, str], version: Revision
    ) -> tuple[Scan, bool]:
        """Consume a completed preview once. Tokens cannot cross routes or sessions."""
        scan = self.current(owner)
        if not scan or path != scan.path or form.get("scan") != scan.token:
            raise ValueError(_EXPIRED)
        if form.get("cancel") == "1":
            self.stop(owner)
        elif scan.version != version:
            self.stop(owner)
            raise ValueError("The catalog changed. Preview the changes again.")
        elif form.get("status_only") != "1" and scan.ready.is_set():
            self.stop(owner)
            if scan.failure:
                raise ValueError(scan.failure)
            return scan, True
        return scan, False

    def start(self, owner: str, scan: Scan, read: Callable[[], Result]) -> None:
        for key, job in list(self.scans.items()):
            if job.expired():
                self.stop(key)
        if owner in self.scans or len(self.scans) >= 4 or not self.slots.acquire(blocking=False):
            raise ValueError("A preview is already running. Finish or cancel it first.")
        self.scans[owner] = scan

        def run() -> None:
            try:
                scan.checkpoint()
                result = read()
                scan.checkpoint()
                scan.result = result
            except InterruptedError:
                scan.failure = "Preview cancelled."
            except Exception:
                # The underlying OS or parser error can include private server paths.
                scan.failure = scan.error_message()
            finally:
                scan.finished = time.monotonic()
                scan.ready.set()
                self.slots.release()

        try:
            Thread(target=copy_context().run, args=(run,), daemon=True).start()
        except RuntimeError:
            self.stop(owner)
            self.slots.release()
            raise ValueError(scan.error_message()) from None
