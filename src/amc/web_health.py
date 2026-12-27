"""Read-only web health checks. Render repair controls only in the editor request."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass, field

from . import web_html as html
from .catalog import Catalog
from .model import Movie
from .picture_access import PictureAccess
from .presentation import FolderNames
from .title_display import shown_title
from .web_edit import post_form, text_input


@dataclass
class Report:
    duplicates: list[Movie] = field(default_factory=list)
    corrupt: list[Movie] = field(default_factory=list)
    broken: list[Movie] = field(default_factory=list)


def inspect(
    catalog: Catalog,
    pictures: PictureAccess,
    progress: Callable[[int, int, str], None] | None = None,
) -> Report:
    report = Report()
    folder_names = FolderNames()
    seen: set[int] = set()
    for done, movie in enumerate(catalog):
        if progress:
            progress(done, len(catalog), movie.display_title())
        if movie.number in seen:
            report.duplicates.append(movie)
        seen.add(movie.number)
        embedded = movie.extras.get("native_picture_base64")
        if movie.picture and not embedded and pictures.find(movie.picture, folder_names) is None:
            report.broken.append(movie)
        if isinstance(embedded, str) and embedded:
            try:
                base64.b64decode(embedded, validate=True)
            except (ValueError, binascii.Error):
                report.corrupt.append(movie)
    if progress:
        progress(len(catalog), len(catalog), "")
    return report


def page(report: Report, csrf: str, mark: str) -> str:
    def label(movie: Movie) -> str:
        return f"#{movie.number} {html.escape(shown_title(movie))}"

    total = len(report.duplicates) + len(report.corrupt) + len(report.broken)
    if not total:
        return "<p>No issues found. The catalog looks healthy.</p>"
    body = f"<p>{total} issue{'s' if total != 1 else ''} found:</p>"
    if report.duplicates or report.corrupt:
        body += "<ul>"
        body += "".join(f"<li>Duplicate number: {label(m)}</li>" for m in report.duplicates)
        body += "".join(f"<li>Corrupt embedded picture: {label(m)}</li>" for m in report.corrupt)
        body += "</ul>"
    rows = []
    for movie in report.broken:
        rows.append(
            post_form(
                "/manage/health",
                csrf,
                mark
                + f"<input type='hidden' name='repair_number' value='{movie.number}'>"
                + f"<p>Broken link: <b>{label(movie)}</b> — "
                + f"<code>{html.escape(movie.picture)}</code></p>"
                + text_input(
                    "new_picture",
                    "Replacement path (relative to catalog folder or absolute)",
                    "",
                )
                + "<label>Or upload a replacement to embed"
                + "<input type='file' name='picture' accept='image/*'></label>"
                + "<button>Fix link</button>"
                + " <button name='clear_picture' value='1'>Clear picture</button>",
                attributes="enctype='multipart/form-data'",
            )
        )
    return body + "".join(rows)
