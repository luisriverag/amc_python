"""List what a portable archive holds, and which files must be copied separately."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import Catalog
from .model import Movie
from .picture_access import PictureAccess, leaves_folder
from .presentation import FolderNames, linked_picture_path
from .storage import load
from .supplementary import extra_picture, supplementary_rows

_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}

_NOTES = {False: "not found", None: "outside the folders of this server"}


@dataclass(frozen=True)
class OutsideFile:
    movie: int
    title: str
    path: str
    found: bool | None  # None when a server does not look there.

    @property
    def text(self) -> str:
        return f"#{self.movie} {self.title}: {self.path}"


@dataclass
class ArchiveReport:
    movies: int = 0
    stored_pictures: int = 0
    linked_pictures: int = 0
    missing_pictures: list[OutsideFile] = field(default_factory=list)
    media: list[OutsideFile] = field(default_factory=list)
    templates: int = 0
    scripts: int = 0

    def summary(self, say: Callable[[str], str] = str) -> list[str]:
        """Return short lines for a window."""
        lines = [
            say("In the archive: {movies} movies with their loans, fields and history.").format(
                movies=self.movies
            ),
            say("Pictures: {linked} linked, {stored} stored in the catalog.").format(
                linked=self.linked_pictures, stored=self.stored_pictures
            ),
            say("HTML templates: {templates}. Scripts: {scripts}.").format(
                templates=self.templates, scripts=self.scripts
            ),
        ]
        if self.missing_pictures:
            lines.append(
                say("Pictures that were not found or cannot be read: {count}.").format(
                    count=len(self.missing_pictures)
                )
            )
        if self.media:
            lines.append(
                say("Media files to copy yourself: {count}.").format(count=len(self.media))
            )
        lines.append(say("Not in the archive: preferences, the Undo list and automatic backups."))
        return lines

    def text(self, say: Callable[[str], str] = str) -> str:
        """Return the summary and every file by name."""
        lines = self.summary(say)
        for title, files in (
            ("Pictures that are not in the archive", self.missing_pictures),
            ("Media files that are not in the archive", self.media),
        ):
            if files:
                lines += ["", say(title)]
                lines += [
                    f"- {item.text}" + (f" ({say(_NOTES[item.found])})" if not item.found else "")
                    for item in files
                ]
        return "\n".join(lines)


def archive_report(
    source: Path,
    templates: tuple[Path, ...] = (),
    scripts: tuple[Path, ...] = (),
    *,
    catalog: Catalog | None = None,
    access: PictureAccess | None = None,
) -> ArchiveReport:
    """Describe an archive. With *access*, nothing outside the allowed folders is looked for."""
    catalog = load(source) if catalog is None else catalog
    report = ArchiveReport(len(catalog), templates=len(templates), scripts=len(scripts))
    names = FolderNames()
    for movie in catalog:
        if movie.extras.get("native_picture_base64"):
            report.stored_pictures += 1
        elif movie.picture:
            _picture(report, movie, movie.picture, source, names, access)
        for row in supplementary_rows(movie):
            if extra_picture(movie, row).extras.get("native_picture_base64"):
                report.stored_pictures += 1
            elif row.picture:
                _picture(report, movie, row.picture, source, names, access)
        if link := movie.file_path.strip():
            path = Path(link.replace("\\", "/"))
            path = path if path.is_absolute() else source.parent / path
            found: bool | None
            try:
                found = path.exists() if access is None or access.allows(path) else None
            except (OSError, ValueError):
                found = False
            report.media.append(OutsideFile(movie.number, movie.display_title(), link, found))
    return report


def _picture(
    report: ArchiveReport,
    movie: Movie,
    link: str,
    source: Path,
    names: FolderNames,
    access: PictureAccess | None,
) -> None:
    path = linked_picture_path(link, source, names, None if access is None else access.allows)
    try:
        if path is not None:
            archived_suffix(path)
            report.linked_pictures += 1
            return
    except (OSError, ValueError):
        pass
    found: bool | None = path is not None
    if path is None and access is not None and leaves_folder(link):
        found = None
    item = OutsideFile(movie.number, movie.display_title(), link, found)
    report.missing_pictures.append(item)


def archived_suffix(path: Path) -> str:
    """Return the ending for a picture, from its content when its name has another ending."""
    suffix = path.suffix.casefold()
    if suffix in _SUFFIXES:
        return suffix
    from .picture_tools import picture_suffix

    return picture_suffix(path.read_bytes())
