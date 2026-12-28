"""Editor maintenance previews. Only server-staged values can be applied."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

from . import web_html as html
from .application import CatalogService
from .backups import find_copy, list_copies
from .catalog import Catalog
from .identity import KEY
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
    from .web_workflows import Upload

TITLES = {
    "/manage/clean": "Clean Selection",
    "/manage/rescan": "Rescan Media",
    "/manage/rollback": "Selective Rollback",
}
_MODES = ("Trim spaces", "Title case", "Replace", "Regular expression", "Copy from first")
REVIEW_CSS = """
.maintenance-review {align-items:center}
.maintenance-review .table-scroll {width:100%;max-height:58vh;overflow:auto;scroll-padding-top:4rem}
.maintenance-review thead {position:sticky;top:0;z-index:1}
.maintenance-review td {vertical-align:top}
.maintenance-review td:first-child {text-align:center}
.maintenance-review td input {width:1.25rem;height:1.25rem;accent-color:var(--action)}
.maintenance-review tbody tr:has(td:first-child input:checked) {background:var(--tint)}
.maintenance-review nav {padding:.25rem 0;gap:.45rem;flex-wrap:wrap}
.maintenance-review nav input {width:5.5rem}
.maintenance-review p {margin:0}
"""
_PAGE_SIZE = 100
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
    number_match: bool = False
    page: int = 1
    selected: set[int] = field(default_factory=set)

    @property
    def total(self) -> int:
        return len(self.rows) or len(self.links)

    @property
    def pages(self) -> int:
        return (self.total + _PAGE_SIZE - 1) // _PAGE_SIZE

    @property
    def visible(self) -> range:
        start = (self.page - 1) * _PAGE_SIZE
        return range(start, min(start + _PAGE_SIZE, self.total))

    def picks(self, form: dict[str, str]) -> set[int]:
        """Only accept choices for visible rows. Other pages stay server-side."""
        available = {f"pick_{i}": i for i in self.visible}
        selected = self.selected.difference(self.visible)
        for key in form:
            if key.startswith("pick_"):
                if key not in available or form[key] != "1":
                    raise ValueError("Select changes and confirm.")
                index = available[key]
                if self.links and self.links[index].action not in ("Relink", "Same size", "Add"):
                    raise ValueError("Review fresh scan results before applying changes.")
                if self.warnings:
                    number = self.rows[index][0]
                    if number in self.warnings and form.get(f"identity_{number}") != "1":
                        raise ValueError("Check movie identity")
                selected.add(index)
        return selected

    def turn(self, form: dict[str, str]) -> Review:
        page = int(
            form.get("destination", "0") if form["review_page"] == "jump" else form["review_page"]
        )
        if not 1 <= page <= self.pages:
            raise ValueError("Select changes and confirm.")
        return replace(self, page=page, selected=self.picks(form))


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
        # Separate forms keep a chosen file out of backup and history requests.
        subset = text_input("numbers", "Movie numbers (optional)", numbers)
        output = post_form(
            path,
            csrf,
            body
            + "<fieldset id='compare-catalog'><legend>Sync from Catalog</legend>"
            + "<p>Compare matching movies and choose individual fields to copy.</p>"
            + "<input type='hidden' name='source' value='upload'>"
            + "<label>Catalog <input type='file' name='catalog' accept='.amc,.json' required></label>"
            + subset
            + preview_button
            + "</fieldset>",
            attributes=attributes + " enctype='multipart/form-data'",
        )
        history = "<p>No changes in this session.</p>"
        if service.history_count:
            label = html.shown(
                "Steps back (1 = latest, up to {history_count})",
                history_count=service.history_count,
            )
            history = (
                "<input type='hidden' name='source' value='history'>"
                f"<label>{label} <input type='number' name='steps' value='1' min='1' max='{service.history_count}' required></label>"
                + subset
                + "<button>Preview</button>"
            )
        output += post_form(
            path,
            csrf,
            body
            + "<fieldset><legend>Catalog history</legend>"
            + "<p>History includes changes from all editors. Later field edits are preserved.</p>"
            + history
            + "</fieldset>",
            attributes=attributes,
        )
        copies = list_copies(service.path, nearby_only=True)
        if not copies:
            return output + "<p>No backups available.</p><a href='/manage/backup'>Backups</a>"
        body += (
            "<fieldset><legend>Backups</legend><label>Backup <select name='backup'>"
            + "".join(
                f"<option value='{html.escape(copy.key)}'>{html.escape(copy.path.name)} · {copy.made:%Y-%m-%d %H:%M}</option>"
                for copy in copies
            )
            + "</select></label>"
            + subset
            + preview_button
            + "</fieldset>"
        )
        return output + post_form(path, csrf, body, attributes=attributes)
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
    upload: Upload | None = None,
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
        result.links = links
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
        # Unseen pages must never be applied by default.
        result.selected.update(result.visible)
    else:
        source_kind = form.get("source", "backup")
        if source_kind == "history":
            if not isinstance(service, CatalogService):
                raise ValueError("Select an available history step")
            result.rows = service.history_changes(int(form.get("steps", "0")))
        else:
            if source_kind == "upload":
                from .web_workflows import read_catalog

                if (
                    not upload
                    or not upload.data
                    or Path(upload.name).suffix.lower() not in {".amc", ".json"}
                ):
                    raise ValueError("Choose a nonempty AMC or JSON catalog.")
                previous = read_catalog(upload, {})
            elif source_kind == "backup":
                result.backup = form.get("backup", "")
                source = _backup(service, result.backup)
                result.version = revision(source)
                previous = load(source)
            else:
                raise ValueError("Invalid backup.")
            if checkpoint:
                checkpoint()
            result.number_match = KEY not in catalog.metadata or KEY not in previous.metadata
            result.rows = differences(catalog, previous, progress=progress)
            if checkpoint:
                checkpoint()
            result.warnings = {
                n: f"{other.display_title()} ({other.year or '—'})"
                for n, (_, other) in uncertain_number_matches(catalog, previous).items()
            }
        if form.get("numbers", "").strip():
            selected = set(movie_numbers(form["numbers"]))
            result.rows = [row for row in result.rows if row[0] in selected]
    return result


def confirmation(catalog: Catalog, review: Review, csrf: str, token: str) -> str:
    if not review.rows and not review.links:
        return "<p>No changes.</p>"
    body = f"<input type='hidden' name='preview' value='{token}'>"
    if review.number_match:
        body += f"<p><strong>{html.shown('matched by movie number')}</strong></p>"
    if review.pages > 1:
        counts = html.shown(
            "Rows {first}–{last} of {total} · Selected on other pages {other}",
            first=review.visible.start + 1,
            last=review.visible.stop,
            total=review.total,
            other=len(review.selected.difference(review.visible)),
        )
        body += f"<p role='status'>{counts}</p>"

    body += "<div class='table-scroll'><table><thead><tr><th>Apply</th><th>Movie</th><th>Field</th><th>Before</th><th>After</th></tr></thead><tbody>"
    rows = []
    seen: set[int] = set()
    for i in review.visible:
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
            title += f" ({catalog.get(n).year or '—'})<br><strong>Check movie identity</strong> · {html.escape(review.warnings[n])}"
            if n not in seen:
                seen.add(n)
                accepted = (
                    " checked"
                    if any(review.rows[j][0] == n for j in review.visible if j in review.selected)
                    else ""
                )
                title += f"<label><input type='checkbox' name='identity_{n}' value='1'{accepted}> Same movie</label>"
        checked = " checked" if i in review.selected else ""
        box = (
            f"<input type='checkbox' name='pick_{i}' value='1' aria-label='Apply'{checked}>"
            if enabled
            else ""
        )
        rows.append(
            f"<tr><td>{box}</td><td>{title}</td><td>{html.shown(name)}</td><td style='white-space:pre-wrap'>{html.escape(str(before))}</td><td style='white-space:pre-wrap'>{html.escape(str(after))}</td></tr>"
        )
    body += "".join(rows) + "</tbody></table></div>"
    if review.pages > 1:
        caption = html.shown("Page {page} of {pages}", page=review.page, pages=review.pages)
        body += f"<nav><strong>{caption}</strong>"
        if review.page > 1:
            body += f"<button formnovalidate name='review_page' value='{review.page - 1}'>Previous page</button>"
        if review.page < review.pages:
            body += f"<button formnovalidate name='review_page' value='{review.page + 1}'>Next page</button>"
        body += (
            f"<input type='number' name='destination' min='1' max='{review.pages}' value='{review.page}' aria-label='Go to page'>"
            "<button name='review_page' value='jump' formnovalidate>Go to page</button></nav>"
        )
        body += "<p>Page buttons keep your choices. Apply changes saves selected rows from every page.</p>"
    if review.rows or any(link.action not in ("Missing", "Ambiguous") for link in review.links):
        body += "<label><input type='checkbox' name='confirm' value='1' required> Confirm changes</label><button>Apply changes</button>"
    return post_form(
        "/manage/apply", csrf, body, attributes="class='workflow-form maintenance-review'"
    )


def apply(
    service: CatalogService,
    baseline: Catalog,
    review: Review,
    form: dict[str, str],
    media_root: Path,
) -> None:
    indices = sorted(review.picks(form))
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
