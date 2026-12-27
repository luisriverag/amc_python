"""Editor maintenance previews. Only server-staged values can be applied."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

from . import web_html as html
from .application import CatalogService
from .backups import find_copy, list_copies
from .catalog import Catalog
from .maintenance import (
    TEXT_FIELDS,
    apply_differences,
    clean_values,
    differences,
    uncertain_number_matches,
)
from .rescan import Link, media_scan
from .storage import load
from .web_api import MAX_BATCH_MOVIES
from .web_edit import file_mark, post_form, text_input
from .web_tools import movie_numbers
from .write_guard import Revision, revision

if TYPE_CHECKING:
    from .web_scan import Scan

TITLES = {
    "/manage/clean": "Clean Selection",
    "/manage/rescan": "Rescan Media",
    "/manage/rollback": "Selective Rollback",
}
_MODES = ("Trim spaces", "Title case", "Replace", "Regular expression", "Copy from first")
_LIMIT = 500
Row = tuple[int, str, object, object]
Preset = tuple[list[str], str, str, str]


@dataclass
class Review:
    path: str
    rows: list[Row] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    warnings: dict[int, str] = field(default_factory=dict)
    backup: str = ""
    version: Revision = None
    limited: bool = False


def settings(form: dict[str, str]) -> Preset:
    fields = [name for name in TEXT_FIELDS if form.get("field_" + name) == "1"]
    mode = form.get("mode", "")
    if not fields or mode not in _MODES:
        raise ValueError("Select one or more text fields.")
    return fields, mode, form.get("find", ""), form.get("replacement", "")


def read_preset(data: bytes) -> Preset:
    try:
        if len(data) > 65536:
            raise ValueError
        values = json.loads(data)
        if not isinstance(values, list) or len(values) != 4:
            raise ValueError
        fields, mode, find, replacement = values
        if (
            not isinstance(fields, list)
            or not fields
            or not all(name in TEXT_FIELDS for name in fields)
            or mode not in _MODES
            or not all(isinstance(v, str) for v in (find, replacement))
        ):
            raise ValueError
        (find + replacement).encode()
        return fields, mode, find, replacement
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid preset") from error


def page(
    path: str, service: CatalogService, csrf: str, numbers: str = "", preset: Preset | None = None
) -> str:
    body = file_mark(service.file_revision)
    attributes = "class='workflow-form'"
    preview_button = (
        "<label><input type='checkbox' name='background' value='1' checked> "
        "Preview in background</label><button>Preview</button>"
    )
    if path == "/manage/clean":
        names, mode, find, replacement = preset or ([], _MODES[0], "", "")
        attributes += " enctype='multipart/form-data'"
        body += text_input("numbers", "Movie numbers", numbers)
        body += (
            "<fieldset><legend>Fields</legend>"
            + "".join(
                f"<label><input type='checkbox' name='field_{name}' value='1'{' checked' if name in names else ''}> {html.shown(name.replace('_', ' ').capitalize())}</label>"
                for name in TEXT_FIELDS
            )
            + "</fieldset><label>Operation <select name='mode'>"
        )
        body += (
            "".join(
                f"<option value='{action}'{' selected' if mode == action else ''}>{html.shown(action)}</option>"
                for action in _MODES
            )
            + "</select></label>"
        )
        body += text_input("find", "Find", find) + text_input(
            "replacement", "Replace with", replacement
        )
        body += (
            preview_button
            + "<details><summary>Cleanup preset</summary><label>Cleanup preset <input type='file' name='preset' accept='.cleanup'></label><button name='action' value='load'>Load preset</button><button name='action' value='save'>Save preset</button></details>"
        )
    elif path == "/manage/rescan":
        body += "<p>Scan the configured media folder or a subfolder. Only select links you recognize.</p>"
        body += (
            text_input("folder", "Subfolder")
            + text_input("old", "Previous media folder")
            + preview_button
        )
    else:
        copies = list_copies(service.path, nearby_only=True)
        if not copies:
            return "<p>No backups available.</p><a href='/manage/backup'>Backups</a>"
        body += (
            "<label>Backup <select name='backup'>"
            + "".join(
                f"<option value='{html.escape(copy.key)}'>{html.escape(copy.path.name)} · {copy.made:%Y-%m-%d %H:%M}</option>"
                for copy in copies
            )
            + "</select></label>"
            + text_input("numbers", "Movie numbers (optional)", numbers)
            + preview_button
        )
    return post_form(path, csrf, body, attributes=attributes)


@dataclass(frozen=True)
class Snapshot:
    """The service publishes a new catalog on every write. Hold only the original view."""

    path: Path
    catalog: Catalog


def _backup(service: CatalogService | Snapshot, key: str) -> Path:
    source = find_copy(service.path, key).path
    if not source.resolve(strict=True).is_relative_to(service.path.parent.resolve()):
        raise ValueError("Invalid backup.")
    return source


def preview(
    path: str,
    service: CatalogService | Snapshot,
    form: dict[str, str],
    media_root: Path,
    *,
    job: Scan | None = None,
) -> Review:
    result = Review(path)
    progress = job.update if job else None
    checkpoint = job.checkpoint if job else None
    catalog = service.catalog
    if path == "/manage/rescan":
        root = media_root.resolve(strict=True)
        folder = Path(form.get("folder", ""))
        if folder.is_absolute() or ".." in folder.parts:
            raise ValueError("Choose a folder inside the media folder.")
        try:
            scan = (root / folder).resolve()
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError("Choose a folder inside the media folder.") from error
        if not scan.is_relative_to(root) or not scan.is_dir():
            raise ValueError("Choose a folder inside the media folder.")
        links = media_scan(
            catalog,
            service.path,
            scan,
            form.get("old", ""),
            job.cancel if job else Event(),
            lambda _: None,
            allowed_root=root,
            detail=progress,
            checkpoint=checkpoint,
        )
        if checkpoint:
            checkpoint()
        links.sort(key=lambda link: link.action in ("Missing", "Ambiguous"))
        result.links = links[:_LIMIT]
        result.limited = len(links) > _LIMIT
        return result
    if path == "/manage/clean":
        numbers = movie_numbers(form.get("numbers", ""))
        if len(numbers) > MAX_BATCH_MOVIES:
            raise ValueError("Select one or more movies on the current page.")
        config = settings(form)
        for movie in clean_values([catalog.get(n) for n in numbers], *config, progress=progress):
            original = catalog.get(movie.number)
            for name in config[0]:
                before, after = getattr(original, name), getattr(movie, name)
                if before != after:
                    result.rows.append((movie.number, name, before, after))
    else:
        result.backup = form.get("backup", "")
        source = _backup(service, result.backup)
        result.version = revision(source)
        previous = load(source)
        if checkpoint:
            checkpoint()
        result.rows = differences(catalog, previous, progress=progress)
        if checkpoint:
            checkpoint()
        if form.get("numbers", "").strip():
            selected = set(movie_numbers(form["numbers"]))
            result.rows = [row for row in result.rows if row[0] in selected]
        result.warnings = {
            n: other.display_title()
            for n, (_, other) in uncertain_number_matches(catalog, previous).items()
        }
    result.limited = len(result.rows) > _LIMIT
    result.rows = result.rows[:_LIMIT]
    return result


def confirmation(catalog: Catalog, review: Review, csrf: str, token: str) -> str:
    if not review.rows and not review.links:
        return "<p>No changes.</p>"
    body = f"<input type='hidden' name='preview' value='{token}'>"
    if review.limited:
        body += "<p>Showing the first 500 results. Narrow the selection or preview again after applying.</p>"
    body += "<div class='table-scroll'><table><thead><tr><th>Apply</th><th>Movie</th><th>Field</th><th>Before</th><th>After</th></tr></thead><tbody>"
    rows = []
    for i in range(len(review.rows) or len(review.links)):
        before: object
        after: object
        enabled = True
        if review.links:
            link = review.links[i]
            n, name, after = link.number, link.action, link.path
            before = ""
            enabled = name not in ("Missing", "Ambiguous")
            if n:
                movie = catalog.get(n)
                before = (
                    movie.extras["media_parts"][link.part]
                    if link.part is not None
                    else movie.file_path or movie.extras.get("media_path", "")
                )
        else:
            n, name, before, after = review.rows[i]
            name = name.replace("_", " ").capitalize()
        title = (
            f"{n} · {html.escape(catalog.get(n).display_title())}"
            if n
            else html.escape(review.links[i].path.stem)
        )
        if n in review.warnings:
            title += (
                f"<br><strong>Check movie identity</strong> · {html.escape(review.warnings[n])}"
            )
        checked = " checked" if review.path == "/manage/clean" else ""
        box = (
            f"<input type='checkbox' name='pick_{i}' value='1' aria-label='Apply'{checked}>"
            if enabled
            else ""
        )
        rows.append(
            f"<tr><td>{box}</td><td>{title}</td><td>{html.shown(name)}</td><td style='white-space:pre-wrap'>{html.escape(str(before))}</td><td style='white-space:pre-wrap'>{html.escape(str(after))}</td></tr>"
        )
    body += "".join(rows) + "</tbody></table></div>"
    if review.rows or any(link.action not in ("Missing", "Ambiguous") for link in review.links):
        body += "<label><input type='checkbox' name='confirm' value='1' required> Confirm changes</label><button>Apply changes</button>"
    return post_form("/manage/apply", csrf, body, attributes="class='workflow-form'")


def apply(
    service: CatalogService,
    baseline: Catalog,
    review: Review,
    form: dict[str, str],
    media_root: Path,
) -> None:
    indices = [
        i for i in range(len(review.rows) or len(review.links)) if form.get(f"pick_{i}") == "1"
    ]
    if not indices or form.get("confirm") != "1":
        raise ValueError("Select changes and confirm.")
    if review.links:
        links = [review.links[i] for i in indices]
        root = media_root.resolve(strict=True)
        if any(
            link.action not in ("Relink", "Same size", "Add")
            or not link.path.is_relative_to(root)
            or link.path.resolve() != link.path
            for link in links
        ):
            raise ValueError("Review fresh scan results before applying changes.")
        service.apply_media_scan(baseline, links)
    else:
        if review.backup and revision(_backup(service, review.backup)) != review.version:
            raise ValueError("The backup changed. Preview the changes again.")
        service.replace_many(apply_differences(service.catalog, [review.rows[i] for i in indices]))
