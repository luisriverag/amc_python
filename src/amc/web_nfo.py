"""Read-only previews of NFO and foreign XML files under authorized folders."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING

from . import web_html as html
from .catalog import Catalog
from .import_xml import XML_LIMIT, XML_SUFFIXES, foreign_catalog, read_document
from .media import MAX_MEDIA_FILES
from .model import Movie
from .web_edit import post_form, text_input

if TYPE_CHECKING:
    from .web_scan import Scan

PATH = "/manage/import-nfo"
_FOLDER_ERROR = "Choose a folder inside the media or catalog folder."


@dataclass(frozen=True)
class NfoPreview:
    incoming: Catalog
    file_count: int
    skipped: list[str]


def page(csrf: str, mark: str) -> str:
    return post_form(
        PATH,
        csrf,
        mark
        + "<p>Read Kodi, DVD Profiler and GCstar files from the media or catalog folder.</p>"
        + text_input("folder", "Folder relative to the configured media root", ".")
        + "<label><input type='checkbox' name='recursive' value='1'> Include subfolders</label>"
        + "<label><input type='checkbox' name='background' value='1' checked> Preview in background</label>"
        + "<button name='action' value='preview'>Preview</button>"
        + "<button name='action' value='import'>Import all</button>",
        attributes="class='workflow-form'",
    )


def folder_for(text: str, media_root: Path, catalog: Path) -> Path:
    """Resolve relative names under the media root, never the server working directory."""
    if not text.strip():
        raise ValueError(_FOLDER_ERROR)
    try:
        roots = media_root.resolve(), catalog.resolve().parent
        directory = roots[0] / text.strip()
        if ".." not in directory.parts and any(directory.is_relative_to(root) for root in roots):
            resolved = directory.resolve(strict=True)
            if any(resolved.is_relative_to(root) for root in roots) and resolved.is_dir():
                return resolved
    except (OSError, RuntimeError, ValueError):
        pass
    raise ValueError(_FOLDER_ERROR)


def _paths(folder: Path, recursive: bool, job: Scan | None) -> list[Path]:
    pending, found = [folder], []
    while pending:
        parent = pending.pop()
        if job:
            job.checkpoint()
        if parent.resolve(strict=True) != parent:
            raise ValueError(_FOLDER_ERROR)
        for path in parent.iterdir():
            if job:
                job.checkpoint()
            if path.is_symlink():
                continue
            if recursive and path.is_dir():
                pending.append(path)
            elif path.suffix.casefold() in XML_SUFFIXES and path.is_file():
                found.append(path)
                if len(found) > MAX_MEDIA_FILES:
                    raise ValueError("Too many media files. Select a smaller folder.")
    # Compare case-sensitive path components on every host. WindowsPath
    # otherwise folds case and changes the review and subsequent import order.
    return sorted(found, key=lambda path: path.parts)


def _read(path: Path, metadata: dict[str, object], job: Scan | None) -> Catalog | None:
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > XML_LIMIT:
        return None
    data = bytearray()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if job:
                job.checkpoint()
            if len(data) + len(chunk) > XML_LIMIT:
                return None
            data.extend(chunk)
    document = read_document(bytes(data))
    if job:
        job.checkpoint()
    return foreign_catalog(document, path, metadata)


def scan(
    folder: Path, recursive: bool, metadata: dict[str, object], job: Scan | None = None
) -> NfoPreview:
    try:
        paths = _paths(folder, recursive, job)
    except InterruptedError:
        raise
    except (OSError, RuntimeError) as error:
        raise ValueError(_FOLDER_ERROR) from error
    movies: list[Movie] = []
    skipped = []
    for done, path in enumerate(paths):
        if job:
            job.update(done, len(paths), path.name, "files")
        try:
            incoming = _read(path, metadata, job)
        except InterruptedError:
            raise
        except (OSError, ValueError, LookupError, TypeError, RecursionError, OverflowError):
            # Parser and OS exceptions can contain private paths or file contents.
            incoming = None
        if not incoming:
            skipped.append(path.name)
        else:
            movies.extend(incoming)
    if job:
        job.update(len(paths), len(paths), "", "files")
    return NfoPreview(Catalog(movies), len(paths), skipped)


def _skipped(result: NfoPreview) -> str:
    if not result.skipped:
        return ""
    status = html.shown("Skipped files: {count}", count=len(result.skipped))
    rows = "".join(f"<li>{html.escape(name)}</li>" for name in result.skipped[:50])
    return f"<p>{status}</p><ul>{rows}</ul>"


def review(result: NfoPreview, csrf: str, token: str) -> str:
    if not result.incoming:
        return (
            "<p role='alert'>No movies could be read from those files.</p>"
            + _skipped(result)
            + f"<p><a href='{PATH}'>Import more</a></p>"
        )
    count = len(result.incoming)
    status = html.shown(
        "Found {count} movie(s) in {total} file(s).", count=count, total=result.file_count
    )
    rows = "".join(
        f"<li>#{movie.number} {html.escape(movie.display_title())}</li>"
        for movie in islice(result.incoming, 200)
    )
    if count > 200:
        status += " " + html.shown(
            "The preview shows {shown} of {count} movies.", shown=200, count=count
        )
    return (
        f"<p>{status}</p><ul>{rows}</ul>"
        + _skipped(result)
        + post_form(
            PATH,
            csrf,
            f"<input type='hidden' name='preview' value='{token}'>"
            "<button name='action' value='import'>Import all</button>"
            "<button name='action' value='cancel'>Cancel preview</button>",
        )
    )


def summary(count: int, result: NfoPreview) -> str:
    status = html.shown(
        "Imported {count} movie(s) from {total} file(s).", count=count, total=result.file_count
    )
    return (
        f"<p role='status'>{status}</p>"
        + _skipped(result)
        + f"<p><a href='{PATH}'>Import more</a></p>"
    )
