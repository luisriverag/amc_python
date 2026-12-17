"""Catalog health scanning and duplicate review on isolated catalog snapshots."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from threading import Event

from .catalog import Catalog
from .model import Movie
from .storage import copy_catalog


def fingerprint(path: Path) -> bytes:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.digest()


def verified_backup(source: Path, target: Path) -> None:
    """Install only a backup that can be parsed and whose content matches."""
    from .native import replace_and_sync_directory, unique_temporary_path

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = unique_temporary_path(target)
    try:
        copy_catalog(source, temporary)
        if fingerprint(temporary) != fingerprint(source):
            raise ValueError("Backup integrity check failed. Catalog unchanged.")
        replace_and_sync_directory(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def scan_health(
    catalog: Catalog, path: Path, cancel: Event, progress: Callable[[int], None]
) -> list[tuple[int, str, str]]:
    issues = []
    variants: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    for i, movie in enumerate(catalog, 1):
        if cancel.is_set():
            return []
        for field in ("year", "director", "category"):
            if not getattr(movie, field):
                issues.append((movie.number, "Missing " + field, movie.display_title()))
        if not movie.picture and not movie.extras.get("native_picture_base64"):
            issues.append((movie.number, "Missing picture", movie.display_title()))
        for field in ("picture", "file_path"):
            raw = getattr(movie, field)
            if raw and not (field == "picture" and movie.extras.get("native_picture_base64")):
                if (
                    raw.startswith(("//", "\\\\"))
                    or not (path.parent / raw.replace(chr(92), "/")).is_file()
                ):
                    issues.append((movie.number, "Check " + field, raw))
        for field in ("director", "actors", "category"):
            for name in getattr(movie, field).split(","):
                value = name.strip()
                if value:
                    variants[field, " ".join(value.casefold().split())][value] = movie.number
        if i % 100 == 0:
            progress(i)
    for (field, _), names in variants.items():
        if len(names) > 1:
            issues.append((next(iter(names.values())), "Inconsistent " + field, " / ".join(names)))
    progress(len(catalog))
    return issues


PROTECTED = {"number", "extras", "checked", "borrower", "picture"}


def merge_preview(group: list[Movie], keep: int, choices: dict[str, int]) -> Movie:
    by_number = {m.number: m for m in group}
    if keep not in by_number:
        raise ValueError("Choose a movie from the duplicate group.")
    data = by_number[keep].to_dict()
    for field, n in choices.items():
        if field in PROTECTED or field not in data or n not in by_number:
            raise ValueError("Invalid merge choice")
        data[field] = getattr(by_number[n], field)
    return Movie.from_dict(data)


TEXT_FIELDS = (
    "director",
    "actors",
    "category",
    "country",
    "producer",
    "languages",
    "media_type",
    "comments",
    "description",
    "certification",
)


def clean_values(
    movies: list[Movie], fields: list[str], mode: str, find: str = "", replacement: str = ""
) -> list[Movie]:
    if not fields or set(fields) - set(TEXT_FIELDS):
        raise ValueError("Select one or more text fields.")
    if mode == "Replace" and not find:
        raise ValueError("Enter text to find.")
    updates = []
    for movie in movies:
        values = movie.to_dict()
        for field in fields:
            value = values[field]
            if mode == "Replace":
                if value.count(find) * len(replacement) > 2_000_000:
                    raise ValueError("Replacement is too large.")
                values[field] = value.replace(find, replacement)
            elif mode == "Trim spaces":
                values[field] = "\n".join(" ".join(line.split()) for line in value.split("\n"))
            elif mode == "Title case":
                values[field] = value.title()
            elif mode == "Copy from first":
                values[field] = getattr(movies[0], field)
            else:
                raise ValueError("Unknown cleanup operation")
        updated = Movie.from_dict(values)
        if updated != movie:
            updates.append(updated)
    return updates
