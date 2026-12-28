"""Per-catalog web history and operator-approved local catalog operations."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from weakref import WeakKeyDictionary

from . import web_html as html
from .application import CatalogService
from .catalog import Catalog
from .storage import _atomic_text, save_working_catalog
from .web_edit import file_mark, form_revision, post_form
from .write_guard import writing


@dataclass(frozen=True)
class Change:
    actor: bytes
    action: str
    time: str
    movies: int


def _actor(session: str) -> bytes:
    return hashlib.sha256(session.encode()).digest()


def _label(path: str, form: dict[str, str]) -> str:
    if path == "/manage/clipboard":
        return {
            "cut": "Cut Movies",
            "duplicate": "Duplicate Movies",
            "paste": "Paste Movies",
            "apply": "Paste Selected Fields",
        }.get(form.get("operation", ""), "Clipboard")
    if path == "/manage/batch-edit":
        return "Remove selection" if form.get("action") == "remove" else "Edit selection fields"
    if path == "/manage/loans":
        return {"in": "Check in selected movies", "out": "Check out"}.get(
            form.get("action", ""), "Loans"
        )
    if path == "/manage/selection":
        return {
            "check": "Check selection",
            "uncheck": "Uncheck selection",
            "duplicate": "Duplicate selection",
            "bulk": "Bulk field edit",
        }.get(form.get("action", ""), "Batch actions")
    if path.startswith("/api/"):
        return "API"
    if path == "/edit/new":
        return "Add movie"
    if re.fullmatch(r"/edit/\d+", path):
        return "Edit movie"
    return path.rsplit("/", 1)[-1].replace("-", " ").capitalize()


class History:
    """Track only descriptions of live snapshots, never extra copies or credentials."""

    def __init__(self, service: CatalogService) -> None:
        self.service = service
        self.entries: WeakKeyDictionary[Catalog, Change] = WeakKeyDictionary()
        self.settings = service.path.with_name(f".{service.path.name}.history.json")
        try:
            if self.settings.is_file() and self.settings.stat().st_size <= 1024:
                self.configure(json.loads(self.settings.read_text("utf-8")), save=False)
        except (ValueError, TypeError, OSError):
            pass

    def configure(self, form: dict[str, str], *, save: bool = True) -> None:
        if not isinstance(form, dict):
            raise ValueError("Invalid history settings.")
        depth = int(form.get("history_limit", "0"))
        backups = int(form.get("backup_limit", "-1"))
        if not 1 <= depth <= 1000 or not 0 <= backups <= 100:
            raise ValueError("Invalid history settings.")
        if save:
            with _atomic_text(self.settings) as stream:
                json.dump({"history_limit": depth, "backup_limit": backups}, stream)
        self.service.history_limit = depth
        self.service.backup_limit = backups
        del self.service._undo[:-depth]
        del self.service._redo[:-depth]

    def record(self, session: str, path: str, form: dict[str, str] | None = None) -> None:
        for snapshot in (*self.service._undo, *self.service._redo):
            if snapshot in self.entries:
                continue
            before = {m.number: m for m in snapshot}
            after = {m.number: m for m in self.service.catalog}
            count = sum(before.get(n) != after.get(n) for n in before.keys() | after.keys())
            self.entries[snapshot] = Change(
                _actor(session),
                _label(path, form or {}),
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                count,
            )

    def _change(self, action: str) -> Change | None:
        stack = self.service._undo if action == "undo" else self.service._redo
        return self.entries.get(stack[-1]) if stack else None

    def reverse(self, action: str, session: str, form: dict[str, str]) -> None:
        change = self._change(action)
        if (
            change is not None
            and change.actor != _actor(session)
            and (form.get("shared") != "1" or not form.get("catalog_revision"))
        ):
            raise ValueError("Confirm the change made in another session.")
        if action == "undo":
            self.service.undo()
            inverse = self.service._redo[-1]
        else:
            self.service.redo()
            inverse = self.service._undo[-1]
        if change:
            # Redo describes the original action, but the latest actor undid it.
            self.entries[inverse] = Change(
                _actor(session),
                change.action,
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                change.movies,
            )

    def controls(self, action: str, session: str, *, compact: bool = False) -> str:
        change = self._change(action)
        if not change:
            return ""
        revision = form_revision(self.service.file_revision)[:8]
        summary = html.shown(
            "{action} · {count} affected · {time} · revision {revision}",
            action=html.translated(change.action),
            count=change.movies,
            time=change.time,
            revision=revision,
        )
        result = f"<small>{summary}</small>"
        if compact:
            result = f"<details><summary aria-label='Change details'>ⓘ</summary><div>{result}</div></details>"
        if change.actor != _actor(session):
            result += "<label><input required type='checkbox' name='shared' value='1'> Another session</label>"
        return result


def approved(path: Path, names: str) -> dict[str, Path]:
    paths = {path.name: path}
    for item in names.split(","):
        name = item.strip()
        if not name:
            continue
        if not re.fullmatch(r"[\w][\w .-]{0,150}\.(?:amc|json)", name, re.I):
            raise ValueError("AMC_WEB_CATALOG_FILES requires comma-separated catalog filenames.")
        paths[name] = path.parent / name
    return paths


def catalog_page(service: CatalogService, paths: dict[str, Path], csrf: str) -> str:
    mark = file_mark(service.file_revision)
    body = "<h2 id='catalog-files'>Catalog files</h2>"
    for name, path in paths.items():
        if path == service.path or path.is_symlink():
            continue
        hidden = f"<input type='hidden' name='catalog_file' value='{html.escape(name)}'>"
        buttons = (
            "<button name='operation' value='open'>Open catalog</button>"
            if path.exists()
            else "<button name='operation' value='new'>Create empty catalog</button> "
            "<button name='operation' value='copy'>Save a copy and open</button>"
        )
        body += post_form(
            "/manage/backup",
            csrf,
            mark + hidden + f"<strong>{html.escape(name)}</strong> " + buttons,
        )
    body += post_form(
        "/manage/backup",
        csrf,
        mark + f"<p><strong>{html.escape(service.path.name)}</strong></p>"
        f"<label>Undo depth <input required type='number' name='history_limit' min='1' max='1000' value='{service.history_limit}'></label> "
        f"<label>Automatic backups (0 disables) <input required type='number' name='backup_limit' min='0' max='100' value='{service.backup_limit}'></label> "
        "<button name='operation' value='limits'>Save history settings</button>",
    )
    return body


def prepare(service: CatalogService, paths: dict[str, Path], form: dict[str, str]) -> Path:
    path = paths.get(form.get("catalog_file", ""))
    operation = form["operation"]
    if (
        not form.get("catalog_revision")
        or path is None
        or path == service.path
        or path.is_symlink()
    ):
        raise ValueError("Choose an approved catalog.")
    if operation == "open" and path.is_file():
        return path
    if operation not in {"new", "copy"} or path.exists():
        raise ValueError("Choose an approved catalog.")
    with writing(path, None):
        save_working_catalog(service.catalog if operation == "copy" else Catalog(), path)
    return path
