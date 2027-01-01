"""Web pages that list, check, make and restore backups. Only editors can open them."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from . import web_html as html
from .application import CatalogService
from .archive_report import archive_report
from .backups import (
    KINDS,
    BackupCopy,
    check_copy,
    find_copy,
    list_copies,
    lost_places,
    new_copy,
    newest_good,
    size_text,
)
from .picture_access import PictureAccess
from .sftp_backup import SftpBackup
from .web_edit import check_file_mark, file_mark, post_form, text_input
from .web_workflows import SAFE_NAME, backup_path
from .write_guard import revision

_CHECKED_AT_ONCE = 10


def _access(service: CatalogService) -> PictureAccess:
    return PictureAccess(service.path, service.picture_folders)


def backups_page(service: CatalogService, csrf: str, query: str = "") -> str:
    copies = list_copies(service.path, nearby_only=True)
    limit = len(copies) if parse_qs(query).get("all") else _CHECKED_AT_ONCE
    copies = [check_copy(service.path, copy) for copy in copies[:limit]] + copies[limit:]
    good = newest_good(service.path, [copy for copy in copies if copy.state != "unchecked"])
    if good is not None:
        text = html.shown(
            "Last good backup: {date}, {count} movies.",
            date=f"{good.made:%Y-%m-%d %H:%M}",
            count=good.movies,
        )
        body = f"<p role='status'><strong>{text}</strong></p>"
    elif copies:
        body = "<p role='alert'>None of these backups can be read.</p>"
    else:
        body = ""
    if copies:
        body += (
            f"<p>They are beside the catalog on the server, in {html.escape(_folders(copies))}.</p>"
        )
    if lost := lost_places(service.path):
        body += f"<p>Folders with other backups that cannot be reached now: {len(lost)}.</p>"
    upload = ""
    if os.environ.get("AMC_BACKUP_SFTP"):
        upload = "<label><input type='checkbox' name='sftp' value='1'> Also upload via SFTP</label>"
    body += post_form(
        "/manage/backup",
        csrf,
        text_input("name", "Backup name (blank uses the date)")
        + upload
        + "<button>Create backup</button>",
    )
    body += "<p><a href='/manage/backup/report'>Files that a portable archive does not hold</a></p>"
    if not copies:
        return body + "<h2>Saved backups</h2><p>No backups yet.</p>"
    rows = "".join(_row(copy) for copy in copies)
    body += (
        "<h2>Saved backups</h2><div class='table-scroll'><table class='backup-list'>"
        "<caption class='sr-only'>Saved backups</caption><thead><tr><th>Date</th><th>Name</th>"
        "<th>Movies</th><th>Size</th><th>Check</th><th>Actions</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
    )
    if limit < len(copies):
        body += "<p><a href='/manage/backup?all=1'>Check all backups</a></p>"
    return body


def _folders(copies: list[BackupCopy]) -> str:
    return ", ".join(dict.fromkeys(_folder(copy.path) for copy in copies))


def _folder(path: Path) -> str:
    parent = path.parent
    if parent.parent.name == ".amc-backups":
        return f"{parent.parent.name}/{parent.name}"
    return parent.name if parent.name.startswith(".") else html.translated("the catalog folder")


def _row(copy: BackupCopy) -> str:
    link = html.escape(urlencode({"copy": copy.key}), quote=True)
    name = html.escape(copy.path.stem if copy.kind == "named" else copy.path.name)
    state = {"good": "Good", "damaged": "Cannot be read", "unchecked": "Not checked"}[copy.state]
    if copy.problem:
        state += f"<br><small>{html.shown(copy.problem)}</small>"
    movies = "" if copy.movies is None else f"{copy.movies}<span class='unit'> movies</span>"
    restore = "" if copy.state == "damaged" else f"<a href='/manage/restore?{link}'>Restore…</a> "
    return (
        f"<tr><td>{copy.made:%Y-%m-%d %H:%M}</td><td>{name}<br><small>{KINDS[copy.kind]}</small>"
        f"</td><td>{movies}</td><td>{size_text(copy.size)}</td><td>{state}</td>"
        f"<td>{restore}<a href='/manage/backup/download?{link}'>Download</a></td></tr>"
    )


def _copy(service: CatalogService, query: str) -> BackupCopy:
    return find_copy(service.path, parse_qs(query).get("copy", [""])[0])


def restore_page(service: CatalogService, csrf: str, query: str) -> str:
    """Show what a restore changes, and the two ways to do it."""
    copy = _copy(service, query)
    lines = "".join(
        f"<li>{html.escape(line)}</li>"
        for line in service.preview_restore(copy.path, access=_access(service)).lines(
            html.translated
        )
    )
    hidden = f"<input type='hidden' name='copy' value='{html.escape(copy.key, quote=True)}'>"
    return (
        f"<p>{html.escape(copy.path.name)} · {copy.made:%Y-%m-%d %H:%M}</p><ul>{lines}</ul>"
        + "<h2>Restore in place</h2>"
        + post_form(
            "/manage/restore",
            csrf,
            hidden
            # The file on the disk counts, because a restore can repair a damaged one.
            + file_mark(revision(service.path))
            + "<label><input type='checkbox' name='confirm' value='yes' required> "
            "Replace current catalog with this backup</label><button>Restore</button>",
        )
        + "<p>“Undo last change” goes back.</p><h2>Restore as a new file</h2>"
        + post_form(
            "/manage/restore/copy",
            csrf,
            hidden + text_input("name", "Name of the new catalog") + "<button>Save copy</button>",
        )
        + "<p>The new file is beside the catalog on the server. This page keeps the current "
        "catalog.</p><p><a href='/manage/backup'>Backups</a></p>"
    )


def report_page(service: CatalogService) -> str:
    report = archive_report(service.path, catalog=service.catalog, access=_access(service))
    text = report.text(html.translated)
    return (
        "<p>A portable archive takes the catalog to another computer. Make it on the server with "
        "the command <code>portable pack</code>, or with the desktop program.</p>"
        f"<pre style='white-space:pre-wrap;overflow-wrap:anywhere'>{html.escape(text)}</pre>"
        "<p><a href='/manage/backup'>Backups</a></p>"
    )


def download(service: CatalogService, query: str) -> tuple[str, str, bytes]:
    copy = _copy(service, query)
    name = "".join(
        c if c.isascii() and (c.isalnum() or c in "._-") else "_" for c in copy.path.name
    )
    return name, "application/octet-stream", copy.path.read_bytes()


def make_backup(service: CatalogService, form: dict[str, str]) -> None:
    name = form.get("name", "").strip()
    remote = SftpBackup.configured() if form.get("sftp") == "1" else None
    if not name:
        target = service.back_up_now()
    else:
        target = backup_path(service, name)
        if target.exists():
            raise ValueError("That backup name already exists.")
        service.backup(target)
    if remote:
        remote.send(target)


def restore_backup(service: CatalogService, form: dict[str, str]) -> None:
    """Restore in place. A form from the preview is refused after any other change."""
    if form.get("confirm") != "yes":
        raise ValueError("Confirm the restore before continuing.")
    if "catalog_revision" not in form:
        raise ValueError("Open the preview of the backup first.")
    check_file_mark(form, revision(service.path))
    source = find_copy(service.path, form.get("copy", "")).path
    service.restore(source, seen=service.preview_restore(source, access=_access(service)))


def restore_copy(service: CatalogService, form: dict[str, str]) -> str:
    """Save a backup as a new catalog beside the current one, and say its name."""
    name = form.get("name", "").strip()
    if not SAFE_NAME.fullmatch(name):
        raise ValueError(
            "Use a catalog name containing letters, digits, dots, underscores or hyphens."
        )
    copy = find_copy(service.path, form.get("copy", ""))
    target = service.path.parent / f"{name}{service.path.suffix}"
    new_copy(copy.path, target)
    return f"<p role='status'>Saved {html.escape(target.name)} beside the catalog.</p>"
