"""Check keyboard use, windows and web pages on an isolated local collection.

Without options it measures a keyboard edit. ``--web`` reads the web pages, as a visitor
and as an editor. ``--layout`` also measures them in Chromium at 390 and 1280 pixels, and
needs Node with Playwright.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import tempfile
import threading
import tkinter as tk
from dataclasses import replace
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from tkinter import ttk
from urllib.parse import urlencode

from amc import Catalog, Movie, __version__
from amc.getting_started import create_sample
from amc.gui import CatalogWindow
from amc.portable import restore_archive
from amc.preferences import GuiPreferences, save_preferences
from amc.storage import load, save
from amc.web import CatalogWebState, handler_for
from amc.web_edit import EditorAuth


def measure() -> dict[str, object]:
    """Exercise the actual bindings and check both persisted states."""
    with tempfile.TemporaryDirectory() as directory:
        path = create_sample(Path(directory) / "Playground")
        start = perf_counter()
        root = tk.Tk()
        try:
            window = CatalogWindow(root, path, preferences_path=path.parent / "prefs.json")
            root.update()
            window.table.focus_force()
            root.update()
            opened = perf_counter()
            timings: list[float] = []

            def press(key: str) -> None:
                widget = root.focus_get()
                if widget is None:
                    raise RuntimeError(f"No keyboard focus before {key}")
                before = perf_counter()
                widget.event_generate(f"<{key}>")
                root.update()
                timings.append(round(1000 * (perf_counter() - before), 2))

            press("Command-f" if root.tk.call("tk", "windowingsystem") == "aqua" else "Control-f")
            for letter in "glass":
                press(letter)
            press("Return")
            if window.table.selection() != ("5",):
                raise RuntimeError("Search did not select the expected movie")
            press("Return")
            editor = root.focus_get()
            if not isinstance(editor, ttk.Entry) or editor.get() != "Glass Archipelago":
                raise RuntimeError("The title field did not receive focus")
            press("End")
            press("x")
            press("Return")
            if load(path).get(5).title != "Glass Archipelagox":
                raise RuntimeError("Save did not persist the draft")
            press("Escape")
            press("Control-z")
            if load(path).get(5).title != "Glass Archipelago":
                raise RuntimeError("Undo did not restore the title")
            elapsed = perf_counter() - start
            # Keep the original timing comparable and exercise recovery separately.
            window._preferences = replace(window._preferences, remember_views=True)
            window.search_text.set("glass")
            window.table.selection_set("5")
            window.details_tabs.select(1)
            restored = restore_archive(path.parent / "Reset.zip", Path(directory) / "Restored")
            window._open_catalog_path(str(restored))
            root.update()
            if window.search_text.get() or len(window.table.get_children()) != 5:
                raise RuntimeError("The restored catalog inherited a search")
            for before in load(path):
                after = window.service.catalog.get(before.number)
                if replace(after, picture=before.picture) != before:
                    raise RuntimeError("Restored sample metadata or embedded artwork differs")
                if before.picture and not before.extras.get("native_picture_base64"):
                    if (path.parent / before.picture).read_bytes() != (
                        restored.parent / after.picture
                    ).read_bytes():
                        raise RuntimeError("Restored linked artwork differs")
            window._open_catalog_path(str(path))
            root.update()
            if (
                window.search_text.get(),
                window.table.selection(),
                window.details_tabs.index("current"),
            ) != ("glass", ("5",), 1):
                raise RuntimeError("Failed to return to the previous catalog view")
            return {
                "recovery_and_view_restore": True,
                "version": __version__,
                "platform": platform.system(),
                "tk": str(root.tk.call("info", "patchlevel")),
                "task": "search-edit-save-undo",
                "movies": len(window.service.catalog),
                "keyboard_actions": len(timings),
                "pointer_actions": 0,
                "open_ms": round(1000 * (opened - start), 2),
                "action_ms": timings,
                "total_ms": round(1000 * elapsed, 2),
            }
        finally:
            root.destroy()


def measure_restore(size: int) -> dict[str, object]:
    """Exercise full desktop restoration with an identified, poster-free collection."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "Large.json"
        other = path.with_name("Other.json")
        prefs = path.with_name("prefs.json")
        save_preferences(GuiPreferences(remember_views=True), prefs)
        catalog = Catalog(Movie(number=n, title=f"Film {n}") for n in range(1, size + 1))
        catalog.enable_identities()
        start = int(size * 0.79)
        selection = (str(start + 1), str(start + 2))
        expected = [catalog.movie_id(int(n)) for n in selection]
        save(catalog, path)
        del catalog
        save(Catalog([Movie(number=1, title="Other")]), other)
        root = tk.Tk()
        try:
            before = perf_counter()
            window = CatalogWindow(root, path, preferences_path=prefs)
            root.update()
            opened = perf_counter()
            window.table.selection_set(selection)
            window.table.focus(selection[1])
            window.details_tabs.select(1)
            window.table.yview_moveto(0.79)
            root.update()
            scroll = window.table.yview()[0]
            window._open_catalog_path(str(other))
            root.update()
            if window.table.selection() or window.path != other:
                raise RuntimeError("Could not switch to a clean selection")
            switched = perf_counter()
            window._open_catalog_path(str(path))
            root.update()
            returned = perf_counter()
            actual = [window.service.catalog.movie_id(int(n)) for n in window.table.selection()]
            if (
                actual != expected
                or window.table.focus() != selection[1]
                or len(window.table.get_children()) != size
                or window.details_tabs.index("current") != 1
                or abs(window.table.yview()[0] - scroll) > 1 / size
            ):
                raise RuntimeError("Catalog position or movie identities changed")
            return {
                "movies": size,
                "selected": len(actual),
                "scroll": scroll,
                "open_s": round(opened - before, 3),
                "restore_s": round(returned - switched, 3),
            }
        finally:
            root.destroy()


VISITOR_PAGES = (
    *("/", "/?q=glass", "/?layout=Details", "/?layout=Posters", "/?q=nothing"),
    *("/?layout=HTML", "/?group=Director", "/?q=year%3E%3D1950", "/movie/1", "/movie/3"),
    *("/statistics", "/loans", "/loan-history", "/reports"),
    *("/preferences", "/help", "/shortcuts", "/login"),
)
EDITOR_PAGES = (
    *("/", "/movie/1", "/loans", "/about", "/edit/new", "/edit/1", "/edit/1/extras"),
    "/edit/1/extras/1",
    *("/manage", "/manage/import", "/manage/media", "/manage/template", "/manage/export"),
    *("/manage/backup", "/manage/pictures", "/manage/convert-pictures?numbers=1"),
    *("/manage/assign-pictures?numbers=1", "/manage/duplicates", "/manage/custom-fields"),
    *("/manage/defaults", "/manage/lists", "/manage/name-rules", "/manage/properties"),
    *("/manage/renumber", "/manage/sort-extras?numbers=1", "/manage/scripts"),
    "/manage/readers",
)
_FIELDS = {"input", "select", "textarea"}


class _Page(HTMLParser):
    """Collect what a screen reader needs from one page."""

    def __init__(self) -> None:
        super().__init__()
        self.headings: list[int] = []
        self.ids: list[str] = []
        self.label_for: set[str] = set()
        self.fields: list[tuple[str, str]] = []  # The id and name of each field without a label.
        self.language = ""
        self.pictures = 0
        self._labels = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "html":
            self.language = values.get("lang") or ""
        if "id" in values:
            self.ids.append(values["id"] or "")
        if re.fullmatch("h[1-6]", tag):
            self.headings.append(int(tag[1]))
        elif tag == "label":
            self._labels += 1
            self.label_for.add(values.get("for") or "")
        elif tag == "img" and "alt" not in values:
            self.pictures += 1
        elif tag in _FIELDS and values.get("type") not in {"hidden", "submit"}:
            if "hidden" in values:
                return
            if not self._labels and not values.get("aria-label"):
                if not values.get("aria-labelledby"):
                    self.fields.append((values.get("id") or "", values.get("name") or tag))

    def handle_endtag(self, tag: str) -> None:
        self._labels -= tag == "label"

    def problems(self) -> list[str]:
        found = [
            f"no label for {name}"
            for identity, name in self.fields
            if not identity or identity not in self.label_for
        ]
        if self.headings.count(1) != 1:
            found.append(f"{self.headings.count(1)} main headings")
        for before, after in zip(self.headings, self.headings[1:]):
            if after > before + 1:
                found.append(f"heading {after} follows heading {before}")
        found += [f"id {item} is used twice" for item in {*self.ids} if self.ids.count(item) > 1]
        if self.pictures:
            found.append(f"{self.pictures} pictures without alt text")
        if not self.language:
            found.append("no page language")
        return found


def _quiet_handler(state: CatalogWebState) -> type:
    return type("QuietHandler", (handler_for(state),), {"log_message": lambda *_args: None})


def check_web(language: str = "en", layout: bool = False, shots: str = "") -> dict[str, object]:
    """Check every page as a visitor and as an editor."""
    with tempfile.TemporaryDirectory() as directory:
        path = create_sample(Path(directory) / "Playground")
        media = Path(directory) / "Media"
        scripts = Path(directory) / "Scripts"
        media.mkdir()
        scripts.mkdir()
        (media / "A film.mkv").write_bytes(b"film")
        script = {
            "format": "amc-python",
            "version": 1,
            "name": "Example",
            "changes": {"category": "Drama"},
        }
        (scripts / "Example.json").write_text(json.dumps(script), encoding="utf-8")
        secret = "local-check-only"
        state = CatalogWebState(
            path, auth=EditorAuth(secret), media_root=media, scripts_dir=scripts, lists=None
        )
        problems: list[str] = []
        checked = 0
        with ThreadingHTTPServer(("127.0.0.1", 0), _quiet_handler(state)) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
                connection.request(
                    "POST",
                    "/login",
                    urlencode({"secret": secret}),
                    {"Content-Type": "application/x-www-form-urlencoded"},
                )
                answer = connection.getresponse()
                answer.read()
                sent = answer.headers.get_all("Set-Cookie") or [""]
                cookie = next((i.split(";")[0] for i in sent if i.startswith("amc_editor=")), "")
                for who, pages, header in (
                    ("visitor", VISITOR_PAGES, ""),
                    ("editor", EDITOR_PAGES, cookie),
                ):
                    for page in pages:
                        connection.request(
                            "GET", page, headers={"Cookie": header, "Accept-Language": language}
                        )
                        answer = connection.getresponse()
                        text = answer.read().decode("utf-8")
                        checked += 1
                        if answer.status != 200:
                            problems.append(f"{who} {page}: status {answer.status}")
                            continue
                        reader = _Page()
                        reader.feed(text)
                        problems += [f"{who} {page}: {item}" for item in reader.problems()]
                    if layout:
                        job = {
                            "base": f"http://127.0.0.1:{server.server_port}",
                            "cookies": [header.split("=", 1)] if header else [],
                            "pages": pages,
                            "lang": language,
                            "shots": f"{shots}/{who}" if shots else "",
                        }
                        result = subprocess.run(
                            ["node", str(Path(__file__).with_name("ux_layout.mjs"))],
                            input=json.dumps(job),
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            check=False,
                        )
                        if result.returncode and not result.stdout.strip():
                            raise RuntimeError(result.stderr.strip()[-2000:])
                        lines = result.stdout.splitlines()
                        problems += [f"{who} {line}" for line in lines[:-1]]
                connection.close()
            finally:
                server.shutdown()
                thread.join()
        return {"pages": checked, "language": language, "layout": layout, "problems": problems}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--restore",
        type=int,
        choices=(100, 10000, 50000, 100000),
        help="verify saved views and time a catalog switch",
    )
    parser.add_argument("--web", action="store_true", help="check labels and headings of web pages")
    parser.add_argument("--layout", action="store_true", help="also measure them in Chromium")
    parser.add_argument("--language", choices=("en", "es", "fr"), default="en")
    parser.add_argument("--screenshots", default="", help="save pictures of the pages here")
    options = parser.parse_args()
    if options.web or options.layout:
        report = check_web(options.language, options.layout, options.screenshots)
        print(json.dumps(report, indent=1, ensure_ascii=False))
        raise SystemExit(1 if report["problems"] else 0)
    count = options.restore
    print(json.dumps(measure_restore(count) if count else measure()))
