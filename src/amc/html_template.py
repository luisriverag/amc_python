"""Ant Movie Catalog's upstream `$$TAG_NAME` HTML export template syntax.

`export.pas`'s HTML exporter lets a user author their own templates using
`$$TAG_NAME` placeholders that `ReplaceTagsGeneral`/`ReplaceTagsMovie`
substitute per catalog/per movie. This module renders the *same* placeholder
syntax against AMC Python's own `Movie`/`Catalog` model, so templates users
already have — written for real Ant Movie Catalog — keep working without the
original Windows application. It loads upstream's template *format*; it does
not execute IFPS or reproduce AMC's report designer.

Tag values are computed directly from `Movie`/`Catalog`, not cross-checked
against upstream output (no verified-upstream-parity claim is made — see
`docs/compatibility.md`). A few upstream behaviors are intentionally out of
scope and documented at the point they would apply:

- `$$ITEM_FORMATTEDTITLE1`/`$$ITEM_FORMATTEDTITLE2` reproduce two of
  upstream's title-display patterns ("Original (Translated)" and
  "Translated (Original)") directly from `original_title`/`translated_title`.
  The plain `$$ITEM_FORMATTEDTITLE` uses an explicit `Movie.title`
  (including a retained XML FormattedTitle), then falls back to AMC's
  default "Original (Translated)" pattern. Native catalogs store the
  source titles and AMC's desktop preferences determine other patterns.
- `$$ITEM_COLORHTML` uses AMC Python's fixed color-tag palette. The original
  lets users change these colors.
- `$$ITEM_DATEWATCHED`/`$$LABEL_DATEWATCHED` read `movie.date_watched`
  — a first-class typed field on Movie; real AMC catalog values are mapped
  directly into this field on load.
- Picture tags can optionally copy linked or embedded movie pictures beside
  the export. The `apprN.gif`/`appr10_N.gif` rating icons are still template
  assets and are not copied automatically.
- Extra loops support text fields, category, checked state and inclusive
  ranges. Direct lookup of an Extra by tag remains outside this renderer.
"""

from __future__ import annotations

import base64
import html
import os
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PureWindowsPath

from .catalog import Catalog
from .custom_fields import shown_custom_fields
from .model import Movie
from .picture_access import OUTSIDE, PictureAccess, leaves_folder
from .picture_tools import check_picture_size, picture_suffix, shrink_picture
from .presentation import (
    COLOR_TAGS,
    PICTURE_STATUS,
    FolderNames,
    linked_picture_path,
    picture_status,
    poster_source,
)
from .storage import _atomic_binary, _atomic_text, check_export_target
from .supplementary import extra_picture, supplementary_rows
from .title_display import current_style, shown_title
from .xml_text import read_fragment

_ITEM_BEGIN = "$$ITEM_BEGIN"
_ITEM_END = "$$ITEM_END"
_ITEM_EXTRA_BEGIN = "$$ITEM_EXTRA_BEGIN"
_ITEM_EXTRA_END = "$$ITEM_EXTRA_END"


def render_movie_card(movie: Movie) -> str:
    """Render the built-in HTML template with escaped catalog values."""
    fields = (("Year", movie.year), ("Director", movie.director), ("Category", movie.category))
    details = "".join(
        f"<dt>{label}</dt><dd>{escape(str(value))}</dd>" for label, value in fields if value
    )
    sections = "".join(
        f"<h3>{label}</h3><p style='white-space:pre-wrap'>{escape(value)}</p>"
        for label, value in (("Description", movie.description), ("Cast", movie.actors))
        if value
    )
    return (
        "<article style='font-family:sans-serif;line-height:1.5'>"
        f"<h2>{escape(shown_title(movie))}</h2><dl>{details}</dl>{sections}</article>"
    )


_LABELS = {
    "$$LABEL_NUMBER": "Number",
    "$$LABEL_CHECKED": "Checked",
    "$$LABEL_MEDIA": "Media",
    "$$LABEL_TYPE": "Type",
    "$$LABEL_SOURCE": "Source",
    "$$LABEL_DATEADD": "Date added",
    "$$LABEL_BORROWER": "Borrower",
    "$$LABEL_RATING": "Rating",
    "$$LABEL_ORIGINALTITLE": "Original title",
    "$$LABEL_TRANSLATEDTITLE": "Translated title",
    "$$LABEL_FORMATTEDTITLE": "Title",
    "$$LABEL_DIRECTOR": "Director",
    "$$LABEL_PRODUCER": "Producer",
    "$$LABEL_WRITER": "Writer",
    "$$LABEL_COMPOSER": "Composer",
    "$$LABEL_ACTORS": "Actors",
    "$$LABEL_COUNTRY": "Country",
    "$$LABEL_YEAR": "Year",
    "$$LABEL_LENGTH": "Length",
    "$$LABEL_CATEGORY": "Category",
    "$$LABEL_CERTIFICATION": "Certification",
    "$$LABEL_URL": "URL",
    "$$LABEL_DESCRIPTION": "Description",
    "$$LABEL_COMMENTS": "Comments",
    "$$LABEL_FILEPATH": "File path",
    "$$LABEL_VIDEOFORMAT": "Video format",
    "$$LABEL_VIDEOBITRATE": "Video bitrate",
    "$$LABEL_AUDIOFORMAT": "Audio format",
    "$$LABEL_AUDIOBITRATE": "Audio bitrate",
    "$$LABEL_RESOLUTION": "Resolution",
    "$$LABEL_FRAMERATE": "Framerate",
    "$$LABEL_LANGUAGES": "Languages",
    "$$LABEL_SUBTITLES": "Subtitles",
    "$$LABEL_SIZE": "Size",
    "$$LABEL_DISKS": "Disks",
    "$$LABEL_COLORTAG": "Color tag",
    "$$LABEL_PICTURE": "Picture",
    "$$LABEL_AUDIOKBPS": "Kbps",
    "$$LABEL_VIDEOKBPS": "Kbps",
    "$$LABEL_UNIT": "MB",
    "$$LABEL_FPS": "fps",
    "$$LABEL_DATEWATCHED": "Date watched",
    "$$LABEL_USERRATING": "My rating",
    "$$LABEL_NBEXTRAS": "Extras",
    "$$LABEL_PICTURESTATUS": "Picture status",
}
_EXTRA_LABELS = {
    "$$LABEL_EXTRA_NUMBER": "Number",
    "$$LABEL_EXTRA_CHECKED": "Checked",
    "$$LABEL_EXTRA_TAG": "Tag",
    "$$LABEL_EXTRA_TITLE": "Title",
    "$$LABEL_EXTRA_CATEGORY": "Category",
    "$$LABEL_EXTRA_URL": "URL",
    "$$LABEL_EXTRA_DESCRIPTION": "Description",
    "$$LABEL_EXTRA_COMMENTS": "Comments",
    "$$LABEL_EXTRA_CREATEDBY": "Created by",
    "$$LABEL_EXTRA_PICSTATUS": "Picture status",
    "$$LABEL_EXTRA_PICTURE": "Picture",
}
_UNIT_LABELS = {"$$LABEL_AUDIOKBPS", "$$LABEL_VIDEOKBPS", "$$LABEL_UNIT", "$$LABEL_FPS"}
# Tags that a print layout can render as text besides those that have a label.
_LAYOUT_TEXT_TAGS = {
    "$$ITEM_FORMATTEDTITLE1",
    "$$ITEM_FORMATTEDTITLE2",
    "$$ITEM_RATING4",
    "$$ITEM_RATING10",
    "$$ITEM_USERRATING4",
    "$$ITEM_USERRATING10",
    "$$ITEM_COLORHTML",
}
# Tags that name files next to an HTML export. A print layout has no such files.
_LAYOUT_FILE_TAGS = {"$$ITEM_FILEINDIV", "$$ITEM_PICTUREFILENAME", "$$ITEM_PICTUREFILENAME_NP"}

_RATING_IMAGE_ROW = ("appr0.gif", "appr1.gif", "appr2.gif", "appr3.gif", "appr4.gif")


def render_full_template(
    catalog: Catalog,
    template: str,
    *,
    source_name: str = "",
    line_break: str = "<br>",
    individual_filename: str = "{number}.html",
    picture_directory: str = "",
    picture_filenames: dict[int, str] | None = None,
    extra_filenames: dict[int, dict[int, str]] | None = None,
) -> str:
    """Render the "full catalog" document: one page listing every movie.

    Everything outside a `$$ITEM_BEGIN`/`$$ITEM_END` pair is emitted once;
    everything inside is repeated once per movie, matching upstream's own
    `ExportToHTML`. `$$ITEM_BEGIN` may appear at most once (upstream also
    only supports one repeated block per document).
    """
    page = _replace_general_tags(template, catalog, source_name, line_break)
    return _expand_item_loop(
        page,
        catalog,
        line_break,
        individual_filename,
        picture_directory,
        picture_filenames,
        source_name,
        extra_filenames,
    )


def render_individual_template(
    movie: Movie,
    catalog: Catalog,
    template: str,
    *,
    source_name: str = "",
    line_break: str = "<br>",
    record_number: int = 1,
    individual_filename: str = "{number}.html",
    picture_directory: str = "",
    picture_filename: str | None = None,
    extra_filenames: dict[int, str] | None = None,
) -> str:
    """Render one movie's own page from the "individual" template."""
    page = _replace_general_tags(template, catalog, source_name, line_break)
    return _replace_movie_tags(
        page,
        movie,
        metadata=catalog.metadata,
        line_break=line_break,
        record_number=record_number,
        individual_filename=individual_filename,
        picture_directory=picture_directory,
        picture_filename=picture_filename,
        source_name=source_name,
        extra_filenames=extra_filenames,
    )


class FilesExistError(ValueError):
    """An export would replace files that a person may still need."""

    def __init__(self, paths: list[Path]) -> None:
        self.paths = paths
        names = ", ".join(path.name for path in paths[:5]) + (", …" if len(paths) > 5 else "")
        super().__init__(f"This export would replace {len(paths)} existing file(s): {names}")


@dataclass(frozen=True)
class TemplateDraft:
    """Unsaved source, optionally edited from an existing file."""

    text: str
    path: Path | None = None


def _template_text(source: str | Path | TemplateDraft, limit: int) -> str:
    if isinstance(source, TemplateDraft):
        if len(source.text.encode()) > limit:
            raise ValueError("Templates are limited to 1 MiB.")
        return source.text
    return _read_template(Path(source), limit)


def export_html_template(
    catalog: Catalog,
    destination: str | Path,
    *,
    full_template: str | Path | TemplateDraft | None = None,
    individual_template: str | Path | TemplateDraft | None = None,
    individual_dir: str | Path | None = None,
    individual_filename: str = "{number}.html",
    source_name: str = "",
    line_break: str = "<br>",
    max_template_bytes: int = 1024 * 1024,
    copy_pictures: bool = False,
    picture_directory: str = "pictures",
    pictures_only_if_missing: bool = False,
    extra_pictures: bool = False,
    picture_problems: list[str] | None = None,
    picture_folders: tuple[Path, ...] = (),
    catalog_path: str | Path | None = None,
    max_width: int | None = None,
    max_height: int | None = None,
    extra_limits: tuple[int | None, int | None] | None = None,
    unresized: list[str] | None = None,
    all_movies: Iterable[Movie] | None = None,
    replace_files: bool = True,
) -> list[Path]:
    """Render a full-catalog page and/or one page per movie, atomically.

    At least one of *full_template*/*individual_template* is required.
    *destination* is the full-catalog page's path; *individual_dir* (default:
    *destination*'s own directory) holds one file per movie, named by
    *individual_filename* (a `str.format` pattern taking `number`). Returns
    every path written. Nothing is written until every template has rendered
    successfully — a partially-written export is worse than none.

    With *picture_problems*, only verified pictures from the catalog's folder and
    *picture_folders* are copied. The others are skipped and described in that list. The web server
    uses this, because an editor there can link any path.

    *max_width* and *max_height* limit the size of the copies. A picture that
    cannot be resized is copied as it is and described in *unresized*. The
    catalog's own picture files are never replaced. Give *all_movies* when
    *catalog* holds only some of the movies, so that every file is protected.

    Without *replace_files*, existing files with other content raise FilesExistError
    before anything is written.
    """
    if full_template is None and individual_template is None:
        raise ValueError("at least one of full_template or individual_template is required")
    destination = Path(destination)
    picture_writes: list[tuple[Path, bytes]] = []
    picture_targets: dict[int, Path] = {}
    extra_targets: dict[int, dict[int, Path]] = {}
    if extra_pictures and not copy_pictures:
        raise ValueError("Extra pictures are only copied together with movie pictures.")
    if extra_limits is not None:
        check_picture_size(*extra_limits)
        if not extra_pictures:
            raise ValueError("Choose movie and Extra pictures to set a separate Extra size.")
    if max_width is not None or max_height is not None:
        check_picture_size(max_width, max_height)
        if not copy_pictures:
            raise ValueError("Pictures are only resized when they are copied.")
    if copy_pictures:
        folder = destination.parent / _picture_subdirectory(picture_directory)
        if catalog_path is None:
            raise ValueError("catalog_path is required when copying pictures")
        seen: dict[str, tuple[Path, bytes]] = {}
        names = FolderNames()

        def add(holder: Movie, fallback: str, *, extra: bool) -> Path | None:
            if picture_problems is None:
                poster = poster_source(holder, Path(catalog_path))
            else:
                access = PictureAccess(Path(catalog_path), picture_folders)
                poster = access.source(holder, names)
                if poster is None and leaves_folder(holder.picture):
                    picture_problems.append(f"{fallback}: {OUTSIDE}")
            if poster is None:
                return None
            data = _picture_data(poster, fallback, picture_problems)
            if data is None:
                return None
            limits = extra_limits if extra and extra_limits is not None else (max_width, max_height)
            if any(limits):
                try:
                    data = shrink_picture(data, *limits)
                except ValueError as error:
                    if unresized is not None:
                        unresized.append(f"{fallback}: Copied at its own size. {error}")
            name = Path(holder.picture.replace("\\", "/")).name
            if not name or (extra and name.startswith(".")):
                name = f"{fallback}{_picture_suffix(data)}"
            previous = seen.get(_portable_path_key(folder / name))
            if (extra or picture_problems is not None) and previous and previous[1] != data:
                # Extras often share a file name, such as cover.jpg.
                name = f"{fallback}-{name}"
                previous = seen.get(_portable_path_key(folder / name))
            if previous is not None and previous[1] != data:
                raise ValueError(f"picture filename collision: {name}")
            if previous is None:
                previous = seen[_portable_path_key(folder / name)] = (folder / name, data)
            return previous[0]

        for movie in catalog:
            if target := add(movie, f"movie-{movie.number}", extra=False):
                picture_targets[movie.number] = target
        for movie in catalog if extra_pictures else ():
            for index, row in enumerate(supplementary_rows(movie)):
                fallback = f"movie-{movie.number}-extra-{index + 1}"
                if target := add(extra_picture(movie, row), fallback, extra=True):
                    extra_targets.setdefault(movie.number, {})[index] = target
        picture_writes = list(seen.values())

    def extra_names(number: int, folder: Path) -> dict[int, str]:
        return {
            index: Path(os.path.relpath(target, folder)).as_posix()
            for index, target in extra_targets.get(number, {}).items()
        }

    writes: list[tuple[Path, str]] = []
    if full_template is not None:
        source = _template_text(full_template, max_template_bytes)
        full_picture_names = {
            number: Path(os.path.relpath(target, destination.parent)).as_posix()
            for number, target in picture_targets.items()
        }
        writes.append(
            (
                destination,
                render_full_template(
                    catalog,
                    source,
                    source_name=source_name,
                    line_break=line_break,
                    individual_filename=individual_filename,
                    # Explicit names avoid rewriting an unresolved linked
                    # picture to a destination at which nothing was copied.
                    picture_directory="",
                    picture_filenames=full_picture_names,
                    extra_filenames={
                        number: extra_names(number, destination.parent) for number in extra_targets
                    },
                ),
            )
        )
    if individual_template is not None:
        source = _template_text(individual_template, max_template_bytes)
        out_dir = Path(individual_dir) if individual_dir is not None else destination.parent
        for number, movie in enumerate(catalog, start=1):
            output_path = out_dir / individual_filename.format(number=movie.number)
            picture_target = picture_targets.get(movie.number)
            picture_reference = (
                Path(os.path.relpath(picture_target, output_path.parent)).as_posix()
                if picture_target is not None
                else None
            )
            writes.append(
                (
                    output_path,
                    render_individual_template(
                        movie,
                        catalog,
                        source,
                        source_name=source_name,
                        line_break=line_break,
                        record_number=number,
                        individual_filename=individual_filename,
                        picture_filename=picture_reference,
                        extra_filenames=extra_names(movie.number, output_path.parent),
                    ),
                )
            )
    output_keys: dict[str, Path] = {}
    for path, _document in writes:
        key = _portable_path_key(path)
        if key in output_keys:
            raise ValueError(f"HTML output path collision: {path} and {output_keys[key]}")
        output_keys[key] = path
    for path, _data in picture_writes:
        key = _portable_path_key(path)
        if key in output_keys:
            raise ValueError(f"picture path collides with HTML output: {path}")
    if picture_writes and not pictures_only_if_missing:
        movies = catalog if all_movies is None else all_movies
        _protect_catalog_pictures(picture_writes, movies, Path(catalog_path or destination))

    for template in (full_template, individual_template):
        original = template.path if isinstance(template, TemplateDraft) else template
        if original and _portable_path_key(Path(original)) in output_keys:
            raise ValueError("Choose a separate file for the printable page.")
    if catalog_path is not None:
        for path in (*output_keys.values(), *(item for item, _ in picture_writes)):
            check_export_target(path, catalog_path)
    if not replace_files:
        existing = [path for path, document in writes if not _free(path, document.encode())]
        if not pictures_only_if_missing:
            existing += [path for path, data in picture_writes if not _free(path, data)]
        if existing:
            raise FilesExistError(existing)
    written: list[Path] = []
    for path, document in writes:
        with _atomic_text(path) as stream:
            stream.write(document)
        written.append(path)
    for path, data in picture_writes:
        if pictures_only_if_missing and path.exists():
            continue
        with _atomic_binary(path) as stream:
            stream.write(data)
        written.append(path)
    return written


def _protect_catalog_pictures(
    writes: list[tuple[Path, bytes]], movies: Iterable[Movie], catalog_path: Path
) -> None:
    """Stop when a copy would change a picture file that the catalog uses."""
    changed = {
        _portable_path_key(path): path
        for path, data in writes
        if path.exists() and not _same_content(path, data)
    }
    names = {path.name.casefold() for path in changed.values()}
    if not names:
        return
    for movie in movies:
        links = [movie.picture, *(row.picture for row in supplementary_rows(movie))]
        for link in links:
            # Looking up a link can search folders, so skip names that cannot match.
            if link.replace("\\", "/").rpartition("/")[2].strip(' "').casefold() not in names:
                continue
            found = linked_picture_path(link, catalog_path)
            if found is not None and _portable_path_key(found) in changed:
                raise ValueError(
                    f"The export would change the catalog's own picture {found.name}. "
                    "Choose another picture folder."
                )


def _free(path: Path, data: bytes) -> bool:
    """Tell whether writing these data loses nothing."""
    if not os.path.lexists(path):
        return True
    try:
        # Text files get the line ends of the system.
        return _same_content(path, data) or path.read_bytes().replace(b"\r\n", b"\n") == data
    except OSError:
        return False


def _same_content(path: Path, data: bytes) -> bool:
    try:
        return path.stat().st_size == len(data) and path.read_bytes() == data
    except OSError:
        return False


def _picture_data(source: tuple[str, str], label: str, problems: list[str] | None) -> bytes | None:
    """Read a picture. With *problems*, note and skip one that is damaged."""
    kind, value = source
    if problems is None:
        return base64.b64decode(value) if kind == "data" else Path(value).read_bytes()
    try:
        data = base64.b64decode(value) if kind == "data" else Path(value).read_bytes()
        picture_suffix(data)
    except (OSError, ValueError) as error:
        reason = "The file could not be read." if isinstance(error, OSError) else error
        problems.append(f"{label}: {reason}")
        return None
    return data


def _read_template(path: Path, max_bytes: int) -> str:
    if path.stat().st_size > max_bytes:
        raise ValueError(f"HTML template exceeds size limit: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"HTML template is not UTF-8 text: {path}") from error


def _picture_subdirectory(value: str) -> Path:
    """Normalize a portable relative picture directory and reject escapes."""
    windows_path = PureWindowsPath(value)
    native_path = Path(value)
    if (
        not value.strip()
        or value in (".", "./", ".\\")
        or native_path.is_absolute()
        or windows_path.root
        or windows_path.drive
        or ".." in native_path.parts
        or ".." in windows_path.parts
    ):
        raise ValueError("picture_directory must be a non-empty relative subdirectory")
    # Treat both slash styles as separators on every host. CLI arguments and
    # catalog exports are expected to remain portable between Windows/Linux.
    parts = tuple(part for part in windows_path.parts if part not in ("", "."))
    if not parts:
        raise ValueError("picture_directory must be a non-empty relative subdirectory")
    return Path(*parts)


def _portable_path_key(path: Path) -> str:
    """Return a comparison key that also catches Windows case collisions."""
    return path.resolve(strict=False).as_posix().casefold()


def _picture_suffix(data: bytes) -> str:
    """Return a conservative extension for an embedded image without a name."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    return ".img"


def _replace_tags(page: str, values: dict[str, str]) -> str:
    """Replace longer tags first, because some tags begin with the name of another."""
    for tag in sorted(values, key=len, reverse=True):
        page = page.replace(tag, values[tag])
    return page


def _general_values(catalog: Catalog, source_name: str, line_break: str) -> dict[str, str]:
    properties = catalog.properties
    now = datetime.now()
    return {
        "$$DATE": now.strftime("%Y-%m-%d"),
        "$$TIME": now.strftime("%H:%M:%S"),
        "$$FILENAME": PureWindowsPath(source_name).name,
        "$$FILEPATH": source_name,
        "$$TOTALMOVIES": str(len(catalog)),
        "$$TOTALDISKS": str(sum(movie.media_count or 0 for movie in catalog)),
        "$$OWNER_NAME": properties.owner,
        "$$OWNER_MAIL": properties.mail,
        "$$OWNER_SITE": properties.site,
        "$$DESCRIPTION": _with_line_breaks(properties.description, line_break),
        **_LABELS,
        **_EXTRA_LABELS,
    }


def _replace_general_tags(page: str, catalog: Catalog, source_name: str, line_break: str) -> str:
    values = _general_values(catalog, source_name, line_break)
    for tag in ("$$FILENAME", "$$FILEPATH"):
        values[tag] = html.escape(values[tag])
    return _replace_tags(page, values)


def _expand_item_loop(
    page: str,
    catalog: Catalog,
    line_break: str,
    individual_filename: str,
    picture_directory: str,
    picture_filenames: dict[int, str] | None = None,
    source_name: str = "",
    extra_filenames: dict[int, dict[int, str]] | None = None,
) -> str:
    start = page.find(_ITEM_BEGIN)
    if start == -1:
        return page
    end = page.find(_ITEM_END, start)
    body_start = start + len(_ITEM_BEGIN)
    body_end = end if end != -1 else len(page)
    body = page[body_start:body_end]
    after = page[body_end + len(_ITEM_END) :] if end != -1 else ""
    rendered = "".join(
        _replace_movie_tags(
            body,
            movie,
            metadata=catalog.metadata,
            line_break=line_break,
            record_number=index,
            individual_filename=individual_filename,
            picture_directory=picture_directory,
            picture_filename=(picture_filenames or {}).get(movie.number),
            source_name=source_name,
            extra_filenames=(extra_filenames or {}).get(movie.number),
        )
        for index, movie in enumerate(catalog, start=1)
    )
    return page[:start] + rendered + after


def _extra_rows(movie: Movie) -> list[dict[str, str]]:
    rows = []
    records = movie.extras.get("native_supplementary_records", [])
    if isinstance(records, list):
        for record in records:
            if isinstance(record, dict):
                rows.append(
                    {
                        k.replace("_", "").upper(): str(v)
                        for k, v in record.items()
                        if k
                        in {
                            "title",
                            "category",
                            "tag",
                            "description",
                            "url",
                            "comments",
                            "created_by",
                            "checked",
                        }
                    }
                )
    fragments = movie.extras.get("xml_movie_sections", [])
    if isinstance(fragments, list):
        for fragment in fragments:
            if not isinstance(fragment, str):
                continue
            try:
                section = read_fragment(fragment)
            except ET.ParseError:
                continue
            if section.tag == "Extras":
                for node in section.findall("Extra"):
                    rows.append(
                        {k[1:].upper(): v for k, v in node.attrib.items() if k.startswith("E")}
                    )
    return rows


def _extra_picture_values(
    movie: Movie, filenames: dict[int, str] | None, source_name: str
) -> list[dict[str, str]]:
    """Describe the picture of each Extra. Embedded pictures need a copied file."""
    result = []
    for index, row in enumerate(supplementary_rows(movie)):
        name = Path(row.picture.replace("\\", "/")).name
        reference = (filenames or {}).get(index) or ("" if name.startswith(".") else name)
        embedded = extra_picture(movie, row).extras.get("native_picture_base64")
        status = picture_status(embedded, row.picture, Path(source_name).stem)
        image = (
            f'<img src="{escape(reference, quote=True)}" '
            f'alt="pic_extra_{movie.number}_{index + 1}" />'
            if reference
            else ""
        )
        result.append(
            {
                "PICFILENAME": reference,
                "PICFILENAME_NP": reference,
                "PICSTATUS": PICTURE_STATUS[status],
                "PICTURE": image,
                "PICTURE_NP": image,
            }
        )
    return result


def expand_extra_blocks(
    page: str,
    movie: Movie,
    picture_filenames: dict[int, str] | None = None,
    source_name: str = "",
    extra_image: Callable[[int], str] | None = None,
    extra_filename: Callable[[int], str] | None = None,
) -> str:
    """Filter first, then apply one-based inclusive limits to the matched Extras.

    *extra_image* returns the safe HTML of an Extra's picture, by position. Without
    it, the picture tags name a file next to the page.
    """
    if _ITEM_EXTRA_BEGIN not in page:
        return page
    markers = re.findall(r"\$\$ITEM_EXTRA_(BEGIN|END)", page)
    if len(markers) > 128 or markers != ["BEGIN", "END"] * (len(markers) // 2):
        raise ValueError("Use up to 64 separate Extra loops with matching end markers.")
    rows = _extra_rows(movie)
    if "$$ITEM_EXTRA_PIC" in page:
        pictures = _extra_picture_values(movie, picture_filenames, source_name)
        rows = [{**row, **values} for row, values in zip(rows, pictures, strict=True)]
    remaining = 32 * 1024 * 1024

    def expand(match: re.Match[str]) -> str:
        nonlocal remaining
        args = (match[1] or "").split(",")
        if len(args) > 4:
            raise ValueError("Expected category, checked, first and last in Extra loop.")
        category, checked, start, end = [v.strip() for v in args + [""] * (4 - len(args))]
        try:
            first, last = int(start or "1"), int(end or str(len(rows)))
        except ValueError as error:
            raise ValueError("The first and last Extra must be whole numbers.") from error
        index = 0
        parts = []
        for number, row in enumerate(rows, 1):
            if category and category.casefold() not in {
                v.strip().casefold() for v in re.split("[,;]", row.get("CATEGORY", ""))
            }:
                continue
            flag = row.get("CHECKED", "").lower() in {"true", "1", "yes"}
            if checked and flag != (checked[0].lower() not in {"0", "f"}):
                continue
            index += 1
            if not first <= index <= last:
                continue
            values = {
                **row,
                "NUMBER": str(number),
                "RECNR": str(index),
                "CHECKED": "x" if flag else "",
            }

            def substitute(token: re.Match[str], fields=values) -> str:
                nonlocal remaining
                if token[1] in {"PICFILENAME", "PICFILENAME_NP"} and extra_filename is not None:
                    value = html.escape(extra_filename(int(fields["NUMBER"]) - 1))
                elif token[1] not in {"PICTURE", "PICTURE_NP"}:
                    value = html.escape(fields.get(token[1], ""))
                elif extra_image is not None:
                    value = extra_image(int(fields["NUMBER"]) - 1)
                else:
                    value = fields.get(token[1], "")
                value = value.replace("$", "&#36;")
                remaining -= len(value.encode()) - len(token[0])
                if remaining < 0:
                    raise ValueError("Extra loop exceeds 32 MiB.")
                return value

            remaining -= len(match[2].encode())
            if remaining < 0:
                raise ValueError("Extra loop exceeds 32 MiB.")
            parts.append(re.sub(r"\$\$ITEM_EXTRA_([A-Z_0-9]+)", substitute, match[2]))
        return "".join(parts)

    output = re.sub(
        r"\$\$ITEM_EXTRA_BEGIN(?:\(([^)]*)\))?(.*?)\$\$ITEM_EXTRA_END",
        expand,
        page,
        flags=re.DOTALL,
    )
    if _ITEM_EXTRA_BEGIN in output or _ITEM_EXTRA_END in output:
        raise ValueError("Check that Extra loops have matching begin and end markers.")
    return output


def _color_tag_html(movie: Movie) -> str:
    tag = movie.color_tag or 0
    return COLOR_TAGS[tag][1] if 0 < tag < len(COLOR_TAGS) else ""


def _replace_movie_tags(
    page: str,
    movie: Movie,
    *,
    metadata: dict[str, object],
    line_break: str,
    record_number: int,
    individual_filename: str,
    picture_directory: str = "",
    picture_filename: str | None = None,
    source_name: str = "",
    extra_filenames: dict[int, str] | None = None,
) -> str:
    page = expand_extra_blocks(page, movie, extra_filenames, source_name)
    replacements = {
        "$$ITEM_RECNR": str(record_number),
        "$$ITEM_NUMBER": str(movie.number),
        "$$ITEM_CHECKED": "x" if movie.checked else " ",
        "$$ITEM_COLORTAG": str(movie.color_tag or 0),
        "$$ITEM_COLORHTML": _color_tag_html(movie),
        "$$ITEM_TYPE": movie.media_type,
        "$$ITEM_MEDIA": movie.media_label,
        "$$ITEM_SOURCE": movie.source,
        "$$ITEM_DATEADD": movie.date,
        "$$ITEM_BORROWER": movie.borrower,
        "$$ITEM_DATEWATCHED": movie.date_watched,
        "$$ITEM_ORIGINALTITLE": movie.original_title,
        "$$ITEM_TRANSLATEDTITLE": movie.translated_title,
        "$$ITEM_FORMATTEDTITLE1": _combine_titles(movie.original_title, movie.translated_title),
        "$$ITEM_FORMATTEDTITLE2": _combine_titles(movie.translated_title, movie.original_title),
        "$$ITEM_FORMATTEDTITLE": (
            (movie.title or _combine_titles(movie.original_title, movie.translated_title))
            if current_style().standard
            else shown_title(movie)
        ),
        "$$ITEM_DIRECTOR": movie.director,
        "$$ITEM_PRODUCER": movie.producer,
        "$$ITEM_WRITER": movie.writer,
        "$$ITEM_COMPOSER": movie.composer,
        "$$ITEM_ACTORS": _with_line_breaks(movie.actors, line_break),
        "$$ITEM_COUNTRY": movie.country,
        "$$ITEM_YEAR": "" if movie.year is None else str(movie.year),
        "$$ITEM_LENGTH": "" if movie.length is None else str(movie.length),
        "$$ITEM_CATEGORY": movie.category,
        "$$ITEM_CERTIFICATION": movie.certification,
        "$$ITEM_URL": movie.url,
        "$$ITEM_COMMENTS": _with_line_breaks(movie.comments, line_break),
        "$$ITEM_DESCRIPTION": _with_line_breaks(movie.description, line_break),
        "$$ITEM_FILEPATH": movie.file_path,
        "$$ITEM_FORMAT": movie.video_format,
        "$$ITEM_VIDEOFORMAT": movie.video_format,
        "$$ITEM_AUDIOFORMAT": movie.audio_format,
        "$$ITEM_VIDEOBITRATE": "" if movie.video_bitrate is None else str(movie.video_bitrate),
        "$$ITEM_AUDIOBITRATE": "" if movie.audio_bitrate is None else str(movie.audio_bitrate),
        "$$ITEM_RESOLUTION": movie.resolution,
        "$$ITEM_FRAMERATE": "" if movie.framerate is None else _trim_float(movie.framerate),
        "$$ITEM_SIZE": _size_text(movie),
        "$$ITEM_LANGUAGES": movie.languages,
        "$$ITEM_SUBTITLES": movie.subtitles,
        "$$ITEM_DISKS": "" if movie.media_count is None else str(movie.media_count),
        "$$ITEM_NBEXTRAS": str(len(_extra_rows(movie))) if "$$ITEM_NBEXTRAS" in page else "0",
        "$$ITEM_FILEINDIV": individual_filename.format(number=movie.number),
    }
    replacements.update(_rating_tags("USERRATING", "USERAPPR", movie.user_rating))
    replacements.update(_rating_tags("RATING", "APPR", movie.rating, appreciation_alias=True))
    replacements.update(_picture_tags(movie, picture_directory, picture_filename))
    embedded = movie.extras.get("native_picture_base64")
    replacements["$$ITEM_PICTURESTATUS"] = PICTURE_STATUS[
        picture_status(embedded, movie.picture, Path(source_name).stem)
    ]
    custom = {}
    if "$$ITEM_CF_" in page or "$$LABEL_CF_" in page:
        custom = {field.tag: field for field in shown_custom_fields(movie, metadata)}

    def substitute(match: re.Match[str]) -> str:
        tag = match[0]
        if not tag.startswith(("$$ITEM_CF_", "$$LABEL_CF_")):
            return replacements.get(tag, tag)
        key = tag.split("_", 2)[2]
        field = custom.get(key)
        if tag.startswith("$$LABEL_CF_"):
            return field.label if field else key.replace("_", " ").title()
        if field:
            return field.value
        value = _lookup_extra(movie.extras, key)
        return "" if value is None else str(value)

    # Replace each token once so movie text cannot become another template tag.
    return _TAG.sub(substitute, page)


def _lookup_extra(extras: dict, tag: str) -> object | None:
    if tag in extras:
        return extras[tag]
    folded = tag.casefold()
    for key, value in extras.items():
        if str(key).casefold() == folded:
            return value
    return None


def _rating_tags(
    value_tag: str, image_tag: str, rating: float | None, *, appreciation_alias: bool = False
) -> dict[str, str]:
    prefix = f"$$ITEM_{value_tag}"
    image_prefix = f"$$ITEM_{image_tag}"
    if rating is None:
        tags = {f"{tag}{scale}": "" for tag in (prefix, image_prefix) for scale in (4, 10)}
        if appreciation_alias:
            tags["$$ITEM_APPRECIATION"] = ""
        tags[prefix] = ""
        return tags
    internal = round(rating * 10)
    ten = round(internal / 10)
    four = _four_scale(internal)
    tags = {
        f"{prefix}10": str(ten),
        f"{prefix}4": str(four),
        f"{image_prefix}10": f'<img src="appr10_{ten}.gif" alt="{ten}/10" />',
        f"{image_prefix}4": f'<img src="{_RATING_IMAGE_ROW[four]}" alt="{four}/4" />',
        # Upstream always formats this as `FormatFloat('#0.0', rating)`: exactly
        # one decimal place, never trimmed.
        prefix: f"{rating:.1f}",
    }
    if appreciation_alias:
        tags["$$ITEM_APPRECIATION"] = tags[f"{image_prefix}4"]
    return tags


def _four_scale(internal: int) -> int:
    """Bucket a 0-100 internal rating into upstream's 0-4 appreciation scale.

    Mirrors export.pas's exact `case iRating of 0..29: 0; 30..49: 1;
    50..69: 2; 70..89: 3; 90..100: 4` — not a formula, to avoid a subtly
    wrong approximation of it.
    """
    if internal <= 29:
        return 0
    if internal <= 49:
        return 1
    if internal <= 69:
        return 2
    if internal <= 89:
        return 3
    return 4


def _picture_tags(
    movie: Movie, picture_directory: str = "", picture_filename: str | None = None
) -> dict[str, str]:
    picture = movie.picture
    filename = Path(picture.replace("\\", "/")).name if picture else ""
    reference = picture_filename or (
        f"{picture_directory.rstrip('/')}/{filename}"
        if picture_directory and filename
        else filename
    )
    image = (
        f'<img src="{escape(reference, quote=True)}" alt="pic_movie_{movie.number}" />'
        if reference
        else ""
    )
    return {
        "$$ITEM_PICTUREFILENAME": reference,
        "$$ITEM_PICTUREFILENAME_NP": reference,
        "$$ITEM_PICTURE": image,
        "$$ITEM_PICTURE_NP": image,
    }


def _size_text(movie: Movie) -> str:
    raw = movie.extras.get("xml_file_size_text")
    if isinstance(raw, str) and raw:
        return raw
    return "" if movie.file_size is None else str(movie.file_size)


def _combine_titles(first: str, second: str) -> str:
    if not second:
        return first
    if not first:
        return second
    return f"{first} ({second})"


def _with_line_breaks(text: str, line_break: str) -> str:
    return text.replace("\r\n", line_break).replace("\n", line_break) if line_break else text


def _trim_float(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text or "0"


# Dots and dashes within a field name are valid. Keep sentence punctuation outside.
_TAG = re.compile(r"\$\$(?:(?:ITEM|LABEL)_CF_[\w.-]*\w|[A-Z_0-9]+)")


class _Layout(HTMLParser):
    """Keep structural HTML only. No fetching, scripting, forms or raw attributes."""

    allowed = frozenset(
        "h1 h2 h3 h4 h5 h6 p br hr b i u em strong small div span section article blockquote ul ol li table tr th td thead tbody pre code".split()
    )

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.hidden = True
        elif tag in self.allowed:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.hidden = False
        elif tag in self.allowed:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(html.escape(data))


def template_tags(custom_tags: Iterable[str] = ()) -> list[str]:
    """List the tags a template can use, in the order of AMC's Insert Tag menu."""
    general = [tag for tag in _general_values(Catalog(), "", "\n") if "$$LABEL_" not in tag]
    movie = [tag.replace("$$LABEL_", "$$ITEM_") for tag in _LABELS if tag not in _UNIT_LABELS]
    extra = [tag.replace("$$LABEL_", "$$ITEM_") for tag in _EXTRA_LABELS]
    custom = list(custom_tags)
    return [
        *general,
        "$$ITEM_BEGIN",
        "$$ITEM_END",
        "$$ITEM_RECNR",
        *movie,
        "$$ITEM_APPRECIATION",
        "$$ITEM_APPR10",
        "$$ITEM_USERAPPR4",
        "$$ITEM_USERAPPR10",
        "$$ITEM_PICTURE_NP",
        *sorted(_LAYOUT_TEXT_TAGS),
        *sorted(_LAYOUT_FILE_TAGS),
        *(f"$$ITEM_CF_{tag}" for tag in custom),
        "$$ITEM_EXTRA_BEGIN",
        "$$ITEM_EXTRA_END",
        "$$ITEM_EXTRA_RECNR",
        *extra,
        "$$ITEM_EXTRA_PICTURE_NP",
        "$$ITEM_EXTRA_PICFILENAME",
        "$$ITEM_EXTRA_PICFILENAME_NP",
        *_LABELS,
        *(f"$$LABEL_CF_{tag}" for tag in custom),
        *_EXTRA_LABELS,
    ]


def layout_general_text(markup: str, catalog: Catalog, source_name: str = "") -> str:
    """Fill the catalog-wide tags in the part of a print layout outside the movie loop."""
    values = _general_values(catalog, source_name, "\n")
    return _replace_tags(
        markup, {tag: html.escape(text).replace("\n", "<br>") for tag, text in values.items()}
    )


def layout_fragment(
    markup: str,
    catalog: Catalog,
    movie: Movie,
    *,
    record_number: int = 1,
    poster: str = "",
    source_name: str = "",
    individual_filename: str | None = None,
    extra_image: Callable[[int], str] | None = None,
    extra_filename: Callable[[int], str] | None = None,
) -> str:
    """Fill a layout for one movie. *poster* and *extra_image* supply safe picture HTML."""
    markup = expand_extra_blocks(
        markup,
        movie,
        source_name=source_name,
        extra_image=extra_image or (lambda _index: ""),
        extra_filename=extra_filename,
    )
    general: dict[str, str] = {}
    custom = {field.tag: field for field in shown_custom_fields(movie, catalog.metadata)}
    sample = Catalog(metadata={k: v for k, v in catalog.metadata.items() if k == "amc_xml"})

    def value(match: re.Match[str]) -> str:
        tag = match[0]
        if tag == "$$ITEM_RECNR":
            return str(record_number)
        if tag == "$$ITEM_NBEXTRAS":
            return str(len(_extra_rows(movie)))
        if tag == "$$TOTALMOVIES":
            return str(len(catalog))
        if tag in {"$$ITEM_PICTURE", "$$ITEM_PICTURE_NP"}:
            return poster
        if tag in {
            "$$ITEM_APPR4",
            "$$ITEM_APPR10",
            "$$ITEM_USERAPPR4",
            "$$ITEM_USERAPPR10",
            "$$ITEM_APPRECIATION",
        }:
            rating = movie.user_rating if "USER" in tag else movie.rating
            if rating is None:
                return ""
            scale = 10 if tag.endswith("10") else 4
            stars = round(rating) if scale == 10 else _four_scale(round(rating * 10))
            return (
                f'<span aria-label="{stars}/{scale}">'
                + "★" * stars
                + "☆" * (scale - stars)
                + "</span>"
            )
        if tag.startswith(("$$ITEM_CF_", "$$LABEL_CF_")):
            field = custom.get(tag.split("_", 2)[2])
            if not field:
                return ""
            return html.escape(field.label if tag.startswith("$$LABEL") else field.value)
        if tag not in _LABELS and not tag.startswith("$$ITEM_") and not general:
            # The totals read every movie, so work them out only for a layout that needs them.
            general.update(_general_values(catalog, source_name, "\n"))
        if tag in general:
            return html.escape(general[tag]).replace("\n", "<br>")
        if tag in _LAYOUT_FILE_TAGS:
            if individual_filename is None:
                return ""
            if tag == "$$ITEM_FILEINDIV":
                return html.escape(individual_filename.format(number=movie.number))
            return html.escape(_picture_tags(movie)[tag])
        if tag in _LAYOUT_TEXT_TAGS:
            return html.escape(render_individual_template(movie, sample, tag))
        if tag not in _LABELS and tag.replace("$$ITEM_", "$$LABEL_") not in _LABELS:
            return tag
        return html.escape(
            render_individual_template(movie, sample, tag, source_name=source_name, line_break="\n")
        ).replace("\n", "<br>")

    remaining = 32 * 1024 * 1024 - len(markup.encode())

    def bounded(match: re.Match[str]) -> str:
        nonlocal remaining
        result = value(match)
        remaining -= len(result.encode()) - len(match[0].encode())
        if remaining < 0:
            raise ValueError("Printable layout exceeds 32 MiB.")
        return result

    return _TAG.sub(bounded, markup)
