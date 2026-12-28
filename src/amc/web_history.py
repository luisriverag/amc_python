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
from .new_catalogs import with_fields_of
from .storage import _atomic_text, save_working_catalog
from .web_edit import _cookie, file_mark, form_revision, post_form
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


def _key(path: Path) -> str:
    return hashlib.sha256(str(path.absolute()).encode()).hexdigest()[:24]


@dataclass(frozen=True)
class FileChoices:
    startup: str = "default"
    recent: tuple[Path, ...] = ()

    @classmethod
    def read(cls, paths: dict[str, Path], header: str) -> FileChoices:
        keys = {_key(p): p for p in paths.values() if not p.is_symlink() and p.is_file()}
        start, *recent = _cookie(header, "amc_files").split(".")
        return cls(
            start if start in keys or start == "last" else "default",
            tuple(dict.fromkeys(keys[key] for key in recent[:8] if key in keys)),
        )

    def initial(self, paths: dict[str, Path]) -> Path | None:
        if self.startup == "last" and self.recent:
            return self.recent[0]
        return next((p for p in paths.values() if _key(p) == self.startup), None)

    def cookie(
        self,
        paths: dict[str, Path],
        current: Path,
        form: dict[str, str],
        secure: bool,
        *,
        previous: Path | None = None,
    ) -> str:
        start = self.startup
        recent = (previous, *self.recent) if previous else self.recent
        if form["operation"] == "startup":
            choice = form.get("startup", "")
            if choice not in {"default", "last"} and choice not in {
                _key(p) for p in paths.values()
            }:
                raise ValueError("Choose an approved catalog.")
            start = choice
        if form["operation"] == "clear":
            recent = ()
        else:
            recent = tuple(dict.fromkeys((current, *recent)))[:8]
        value = ".".join([start, *map(_key, recent)])
        return f"amc_files={value}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict" + (
            "; Secure" if secure else ""
        )

    def menu(self, service: CatalogService, paths: dict[str, Path], csrf: str) -> str:
        links = "<div hidden id='catalog-file-menu'><a href='/manage/backup#catalog-files'>Catalog files</a>"
        if len(paths) > 1:
            links += "<a href='/manage/backup#file-startup'>Startup catalog</a>"
            if any(not p.exists() and not p.is_symlink() for p in paths.values()):
                links += "<a href='/manage/backup#file-new'>Create empty catalog</a>"
            if self.recent:
                links += "<a href='/manage/backup#file-recent'>Recent Catalogs</a>"
            for path in dict.fromkeys((*self.recent, *paths.values())):
                if path == service.path or path.is_symlink() or not path.is_file():
                    continue
                links += post_form(
                    "/manage/backup",
                    csrf,
                    file_mark(service.file_revision)
                    + "<input type='hidden' name='operation' value='open'>"
                    f"<input type='hidden' name='catalog_file' value='{html.escape(path.name)}'>"
                    f"<button data-file='{_key(path)}'>Open catalog · {html.escape(path.name)}</button>",
                )
        return links + "</div>"


def catalog_page(
    service: CatalogService, paths: dict[str, Path], csrf: str, choices: FileChoices = FileChoices()
) -> str:
    mark = file_mark(service.file_revision)
    body = "<h2 id='catalog-files'>Catalog files</h2>"
    if len(paths) > 1:
        available = [p for p in paths.values() if not p.is_symlink()]
        existing = [p for p in available if p.is_file()]
        options = [("default", "Server default"), ("last", "Last opened catalog")]
        options += [(_key(p), html.escape(p.name)) for p in existing]
        menu = "".join(
            f"<option value='{key}'{' selected' if choices.startup == key else ''}>{name}</option>"
            for key, name in options
        )
        body += post_form(
            "/manage/backup",
            csrf,
            mark
            + f"<label id='file-startup'>Startup catalog <select name='startup'>{menu}</select></label>"
            "<button name='operation' value='startup'>Save startup choice</button>",
        )
        for heading, group in (
            ("Recent Catalogs", choices.recent),
            ("Open catalog", tuple(existing)),
        ):
            files = [p for p in group if p != service.path]
            if heading == "Open catalog":
                files = [p for p in files if p not in choices.recent]
            if not files and not (heading == "Recent Catalogs" and choices.recent):
                continue
            anchor = "file-recent" if heading == "Recent Catalogs" else "file-open"
            body += f"<h3 id='{anchor}'>{heading}</h3>"
            for item in files:
                body += post_form(
                    "/manage/backup",
                    csrf,
                    mark
                    + f"<input type='hidden' name='catalog_file' value='{html.escape(item.name)}'>"
                    f"<button name='operation' value='open'>{html.escape(item.name)}</button>",
                )
            if heading == "Recent Catalogs":
                body += post_form(
                    "/manage/backup",
                    csrf,
                    mark + "<button name='operation' value='clear'>Clear Recent Catalogs</button>",
                )
        targets = [p for p in available if not p.exists() and p != service.path]
        if targets:
            body += "<h3 id='file-new'>New catalogs</h3>"
        for path in targets:
            body += post_form(
                "/manage/backup",
                csrf,
                mark + f"<input type='hidden' name='catalog_file' value='{html.escape(path.name)}'>"
                f"<strong>{html.escape(path.name)}</strong> "
                "<button name='operation' value='new'>Create empty catalog</button> "
                "<button name='operation' value='fields'>Create with current field definitions</button> "
                "<button name='operation' value='copy'>Save a copy and open</button>",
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
    if operation not in {"new", "copy", "fields"} or path.exists():
        raise ValueError("Choose an approved catalog.")
    catalog = service.catalog if operation == "copy" else Catalog()
    if operation == "fields":
        catalog = with_fields_of(service.path, path)
    with writing(path, None):
        save_working_catalog(catalog, path)
    return path
