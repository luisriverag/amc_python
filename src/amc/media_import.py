"""Choices for adding movies from media files, and the work after the files are read."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .catalog import Catalog
from .custom_fields import editable_custom_fields, with_custom_values
from .errors import CatalogError
from .filename_rules import FilenameRule, clean_filename
from .import_pictures import IMPORT_PICTURES
from .media import (
    DEFAULT_DISK_TAG_PATTERN,
    DEFAULT_MEDIA_EXTENSIONS,
    MAX_DISK_TAG_PATTERN_LENGTH,
    attach_media_pictures,
    discover_media,
    merge_media_parts,
)
from .media_fields import fill_media_fields
from .model import Movie
from .timed_regex import compile_timed

MEDIA_FIELDS = {
    "title": "Title from the file name",
    "media_label": "File name as media label",
    "media_type": "File type as media type",
    "file_path": "Full path as file path",
    "url": "Full path as web address",
    "file_size": "File size",
    "length": "Length",
    "resolution": "Resolution",
    "framerate": "Framerate",
    "video_format": "Video format",
    "video_bitrate": "Video bitrate",
    "audio_format": "Audio format",
    "audio_bitrate": "Audio bitrate",
    "languages": "Languages",
    "subtitles": "Subtitles",
}
STANDARD_FIELDS = tuple(name for name in MEDIA_FIELDS if name not in {"file_path", "url"})
SIZE_UNITS = {"B": "Bytes", "KB": "Kilobytes", "MB": "Megabytes", "GB": "Gigabytes"}
NUMBERING = {"next": "After the highest number", "gaps": "First free numbers"}
DUPLICATES = {
    "add": "Add every file",
    "file": "Skip files that the catalog already has",
    "title": "Skip titles that the catalog already has",
}
EXTRACTION = {
    "full": "Read the media details now",
    "defer": "Only add the files, and read the details later",
    "skip": "Do not read the media details",
}
MEDIA_PICTURES = {
    "": "Do not look for pictures",
    "absolute": IMPORT_PICTURES["absolute"],
    **{
        name: IMPORT_PICTURES[name]
        for name in ("relative", "store", "catalog_folder", "pictures_folder")
    },
}
DISK_TAGS = ("(cd)[0-9]{1,3}", "(cd|dvd)[0-9]{1,3}", "(cd|dvd|xvid|divx)[0-9]{1,3}")
MAX_DEPTH = 32
_EXTENSION_TEXT = 1000


@dataclass(frozen=True)
class MediaChoices:
    recursive: bool = False
    # Folder levels below the chosen one. None has no limit.
    depth: int | None = None
    # Blank reads every file.
    extensions: str = ""
    clean_names: bool = False
    merge_parts: bool = False
    disk_tag: str = DISK_TAGS[0]
    pictures: str = ""
    extraction: str = "full"
    fields: tuple[str, ...] = STANDARD_FIELDS
    size_unit: str = "B"
    numbering: str = "next"
    duplicates: str = "add"
    pictures_as_extras: bool = False
    extra_pictures: str = ""


STANDARD_MEDIA = MediaChoices()


def parse_depth(text: str) -> int | None:
    """Read a folder depth. Blank or ``*`` has no limit."""
    text = text.strip()
    if text in {"", "*"}:
        return None
    if not (text.isascii() and text.isdecimal()) or int(text[:4]) > MAX_DEPTH or len(text) > 4:
        raise ValueError(f"Enter a folder depth from 0 to {MAX_DEPTH}, or leave it blank.")
    return int(text)


def parse_extensions(text: str) -> set[str] | None:
    """Read extensions separated by commas. ``default`` means the common video types."""
    if len(text) > _EXTENSION_TEXT:
        raise ValueError("The list of file extensions is too long.")
    if text.strip().casefold() == "default":
        return set(DEFAULT_MEDIA_EXTENSIONS)
    return {item.strip() for item in text.split(",") if item.strip()} or None


def _disk_tag(text: str) -> str:
    if not text or len(text) > MAX_DISK_TAG_PATTERN_LENGTH:
        raise ValueError(f"Enter a disk tag of 1 to {MAX_DISK_TAG_PATTERN_LENGTH} characters.")
    try:
        compile_timed(text)
    except ValueError as error:
        raise ValueError(f"The disk tag is not a valid expression: {error}") from error
    return text


def parse_fields(text: str) -> tuple[str, ...]:
    names = tuple(dict.fromkeys(name.strip() for name in text.split(",") if name.strip()))
    if unknown := [name for name in names if name not in MEDIA_FIELDS]:
        raise ValueError(f"A media import cannot fill this field: {unknown[0]}")
    if not names:
        raise ValueError("Choose at least one field to fill.")
    return names


def _choice(choices: Iterable[str]) -> Callable[[str], object]:
    allowed = tuple(choices)

    def check(value: str) -> None:
        if value not in allowed:
            raise ValueError("Choose one of the listed settings.")

    return check


def _folder(text: str) -> None:
    if len(text) > 4096:
        raise ValueError("The folder name is too long.")


_flag = _choice(("0", "1"))
# The text form of each choice, with its check. Saved settings use these names.
MEDIA_CHECKS: dict[str, Callable[[str], object]] = {
    "recursive": _flag,
    "depth": parse_depth,
    "extensions": parse_extensions,
    "clean_names": _flag,
    "merge_parts": _flag,
    "disk_tag": _disk_tag,
    "pictures": _choice(MEDIA_PICTURES),
    "pictures_as_extras": _flag,
    "extraction": _choice(EXTRACTION),
    "fields": parse_fields,
    "size_unit": _choice(SIZE_UNITS),
    "numbering": _choice(NUMBERING),
    "duplicates": _choice(DUPLICATES),
    "folder": _folder,
}


def choices_from_text(values: Mapping[str, str]) -> MediaChoices:
    """Read the choices of a form. A missing one gets its default."""
    standard = choices_text(MediaChoices())
    text = {name: values.get(name, value) for name, value in standard.items()}
    for name, value in text.items():
        MEDIA_CHECKS[name](value)
    return MediaChoices(
        recursive=text["recursive"] == "1",
        depth=parse_depth(text["depth"]),
        extensions=text["extensions"].strip(),
        clean_names=text["clean_names"] == "1",
        merge_parts=text["merge_parts"] == "1",
        disk_tag=text["disk_tag"],
        pictures=text["pictures"],
        pictures_as_extras=text["pictures_as_extras"] == "1",
        extraction=text["extraction"],
        fields=parse_fields(text["fields"]),
        size_unit=text["size_unit"],
        numbering=text["numbering"],
        duplicates=text["duplicates"],
    )


def choices_text(choices: MediaChoices) -> dict[str, str]:
    return {
        "recursive": str(int(choices.recursive)),
        "depth": "" if choices.depth is None else str(choices.depth),
        "extensions": choices.extensions,
        "clean_names": str(int(choices.clean_names)),
        "merge_parts": str(int(choices.merge_parts)),
        "disk_tag": choices.disk_tag,
        "pictures": choices.pictures,
        "pictures_as_extras": str(int(choices.pictures_as_extras)),
        "extraction": choices.extraction,
        "fields": ",".join(choices.fields),
        "size_unit": choices.size_unit,
        "numbering": choices.numbering,
        "duplicates": choices.duplicates,
    }


def find_files(folder: Path, choices: MediaChoices) -> list[Path]:
    """Return the media files of a folder. A folder that is gone raises a ValueError."""
    try:
        return discover_media(
            [folder],
            recursive=choices.recursive,
            max_depth=choices.depth if choices.recursive else None,
            extensions=parse_extensions(choices.extensions),
        )
    except OSError as error:
        raise ValueError(f"The folder could not be read: {error}") from error


def _in_unit(size: int, unit: str) -> int:
    """Return a file size in whole units. A file that is not empty has at least 1."""
    divisor = 1024 ** list(SIZE_UNITS).index(unit)
    return max(round(size / divisor), int(size > 0))


def chosen_fields(movie: Movie, choices: MediaChoices) -> Movie:
    """Keep the chosen fields, and give the file size in the chosen unit."""
    path = str(movie.extras.get("media_path", ""))
    values: dict[str, object] = {}
    for name in MEDIA_FIELDS:
        if name in {"file_path", "url"}:
            values[name] = path if name in choices.fields else ""
        elif name not in choices.fields:
            values[name] = "" if isinstance(getattr(movie, name), str) else None
    if "file_size" in choices.fields and movie.file_size is not None:
        values["file_size"] = _in_unit(movie.file_size, choices.size_unit)
    return replace(movie, **values)  # type: ignore[arg-type]


def filled(movie: Movie, found: Movie, metadata: dict[str, object] | None = None) -> Movie:
    """Fill the empty fields of a movie with the details of a file. Nothing is replaced.

    With *metadata*, empty custom fields are filled too.
    """
    values: dict[str, object] = {
        name: getattr(found, name)
        for name in MEDIA_FIELDS
        if getattr(movie, name) in (None, "") and getattr(found, name) not in (None, "")
    }
    media = {name: value for name, value in found.extras.items() if name.startswith("media_")}
    result = replace(movie, **values, extras={**media, **movie.extras})  # type: ignore[arg-type]
    if not metadata:
        return result
    current = {field.tag: field.value for field in editable_custom_fields(movie, metadata)}
    changes = {
        field.tag: field.value
        for field in editable_custom_fields(found, metadata)
        if field.value and not current.get(field.tag)
    }
    return with_custom_values(result, metadata, changes)


def _known_file(text: str, base: Path) -> str:
    """Return one form of a path, so that a link and a full path to a file are equal."""
    path = Path(text.replace("\\", "/"))
    try:
        return str((base / path).resolve()).casefold()
    except (OSError, RuntimeError, ValueError):
        return text.casefold()


def _files(movie: Movie) -> list[str]:
    parts = movie.extras.get("media_parts", [])
    names = [
        movie.file_path,
        movie.extras.get("media_path"),
        *(parts if isinstance(parts, list) else ()),
    ]
    return [name for name in names if isinstance(name, str) and name]


def new_movies(
    catalog: Catalog, path: Path, movies: Iterable[Movie], duplicates: str
) -> tuple[list[Movie], int]:
    """Leave out movies that the catalog has. Return the others and the number left out."""
    if duplicates == "add":
        return list(movies), 0
    base = path.resolve().parent

    def keys(movie: Movie) -> set[object]:
        if duplicates == "file":
            return {_known_file(name, base) for name in _files(movie)}
        title = " ".join(movie.display_title().split()).casefold()
        return set() if title == "(untitled)" else {title}

    known: set[object] = set()
    for movie in catalog:
        known |= keys(movie)
    kept, left_out = [], 0
    for movie in movies:
        found = keys(movie)
        if found & known:
            left_out += 1
        else:
            kept.append(movie)
            known |= found
    return kept, left_out


def finished_movies(
    paths: Sequence[Path],
    movies: Sequence[Movie],
    choices: MediaChoices,
    rules: Iterable[FilenameRule] = (),
    metadata: dict[str, object] | None = None,
) -> list[Movie]:
    """Apply the choices to movies that were read from *paths*, in the same order.

    *metadata* has the custom fields that take a file property. They do not depend on
    the chosen movie fields.
    """
    rules = tuple(rules)
    entries = list(zip(paths, movies, strict=True))
    if choices.clean_names:
        entries = [
            (path, replace(movie, title=clean_filename(path.stem, rules)))
            for path, movie in entries
        ]
    if choices.pictures or choices.extra_pictures:
        try:
            # A relative picture path would be read from the catalog's folder later.
            full = [(path.absolute(), movie) for path, movie in entries]
            entries = list(zip(paths, attach_media_pictures(full), strict=True))
        except OSError as error:
            raise CatalogError(f"The pictures could not be read: {error}") from error
    result = [movie for _, movie in entries]
    if choices.merge_parts:
        tag = choices.disk_tag
        if tag != DEFAULT_DISK_TAG_PATTERN and not tag.startswith("(?"):
            tag = f"(?i){tag}"
        result = merge_media_parts(entries, disk_tag_pattern=tag)
    if metadata:
        cleaned = (lambda name: clean_filename(name, rules)) if choices.clean_names else None
        result = fill_media_fields(result, metadata, cleaned)
    return [chosen_fields(movie, choices) for movie in result]
