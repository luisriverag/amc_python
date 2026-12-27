"""Private, read-only media scans. Only an authenticated request can stage the results."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from threading import BoundedSemaphore, Event, Thread

from . import web_html as html
from .model import Movie
from .web_edit import post_form
from .write_guard import Revision


class Scan:
    def __init__(self, version: Revision, form: dict[str, str]):
        self.version = version
        self.form = form
        self.token = secrets.token_urlsafe(24)
        self.started = time.monotonic()
        self.cancel = Event()
        self.ready = Event()
        self.progress = (0, 0, "")
        self.movies: list[Movie] = []
        self.failure = ""

    def expired(self) -> bool:
        return time.monotonic() - self.started >= 600

    def checkpoint(self) -> None:
        if self.cancel.is_set() or self.expired():
            raise InterruptedError

    def update(self, done: int, total: int, name: str) -> None:
        self.checkpoint()
        self.progress = done, total, name

    def page(self, csrf: str) -> str:
        done, total, name = self.progress
        if self.ready.is_set():
            status = html.shown("Scan finished")
        elif total:
            status = html.shown("{done} of {count} files processed.", done=done, count=total)
        else:
            status = html.shown("Finding media files…")
        value = f" value='{done}' max='{total}'" if total else ""
        seconds = int(time.monotonic() - self.started)
        return (
            f"<section class='job-status'><p id='processed'>{status}</p>"
            f"<progress aria-labelledby='processed'{value}></progress>"
            f"<div><bdi>{html.escape(name)}</bdi><time>{seconds} s</time></div></section>"
            + post_form(
                "/manage/media",
                csrf,
                f"<input type='hidden' name='scan' value='{self.token}'>"
                "<button>Check progress</button>"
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

    def start(self, owner: str, scan: Scan, read: Callable[[], list[Movie]]) -> None:
        for key, job in list(self.scans.items()):
            if job.expired():
                self.stop(key)
        if owner in self.scans or len(self.scans) >= 4 or not self.slots.acquire(blocking=False):
            raise ValueError("A preview is already running. Finish or cancel it first.")
        self.scans[owner] = scan

        def run() -> None:
            try:
                scan.movies = read()
            except InterruptedError:
                scan.failure = "Preview cancelled."
            except Exception:
                # The underlying OS or parser error can include private server paths.
                scan.failure = "Could not scan media. Check the folder and file settings."
            finally:
                scan.ready.set()
                self.slots.release()

        try:
            Thread(target=run, daemon=True).start()
        except RuntimeError:
            self.stop(owner)
            self.slots.release()
            raise ValueError("Could not scan media. Check the folder and file settings.") from None
