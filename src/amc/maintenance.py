"""Catalog health scanning and duplicate review on isolated catalog snapshots."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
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

    def verify(temporary: Path) -> None:
        if fingerprint(temporary) != fingerprint(source):
            raise ValueError("Backup integrity check failed. Catalog unchanged.")

    copy_catalog(source, target, verify=verify)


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
    movies: list[Movie],
    fields: list[str],
    mode: str,
    find: str = "",
    replacement: str = "",
    *,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[Movie]:
    if not fields or set(fields) - set(TEXT_FIELDS):
        raise ValueError("Select one or more text fields.")
    import regex

    if mode in ("Replace", "Regular expression") and not find:
        raise ValueError("Enter text to find.")
    try:
        pattern = regex.compile(find) if mode == "Regular expression" else None
    except regex.error as error:
        raise ValueError(str(error)) from error
    updates = []
    for done, movie in enumerate(movies):
        if progress:
            progress(done, len(movies), movie.display_title())
        values = movie.to_dict()
        for field in fields:
            value = values[field]
            if pattern is not None:
                try:
                    parts: list[str] = []
                    offset = 0
                    size = 0
                    for match in pattern.finditer(value, timeout=0.25):
                        insert = match.expand(replacement)
                        size += len(insert) + match.start() - offset
                        if size > 2_000_000 or len(parts) > 200000:
                            raise ValueError("Replacement is too large.")
                        parts.extend((value[offset : match.start()], insert))
                        offset = match.end()
                    values[field] = "".join(parts) + value[offset:]
                except (regex.error, TimeoutError, IndexError) as error:
                    raise ValueError(f"Cannot apply expression: {error}") from error
            elif mode == "Replace":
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


def uncertain_number_matches(current: Catalog, source: Catalog) -> dict[int, tuple[Movie, Movie]]:
    """Flag number-only pairs that need explicit review before a sync."""
    from .identity import KEY

    if KEY in current.metadata and KEY in source.metadata:
        return {}

    def title(movie: Movie) -> str:
        return movie.display_title().strip().casefold()

    incoming = {movie.number: movie for movie in source}
    current_titles = Counter(map(title, current))
    source_titles = Counter(map(title, source))
    uncertain = {}
    for movie in current:
        other = incoming.get(movie.number)
        if other is None:
            continue
        name = title(movie)
        if (
            name in {"", "(untitled)"}
            or name != title(other)
            or movie.year != other.year
            or current_titles[name] > 1
            or source_titles[name] > 1
        ):
            uncertain[movie.number] = (movie, other)
    return uncertain


def differences(
    current: Catalog,
    source: Catalog,
    *,
    after: Catalog | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[tuple[int, str, object, object]]:
    """Compare by stable ID where available. Never infer identity from title."""
    from .identity import KEY

    use_ids = KEY in current.metadata and KEY in source.metadata
    if after is not None and (len({KEY in c.metadata for c in (current, source, after)}) != 1):
        raise ValueError("Choose a change after persistent IDs were enabled.")

    def index(catalog):
        return {(catalog.movie_id(m.number) if use_ids else m.number): m for m in catalog}

    incoming = index(source)
    later = index(after) if after is not None else {}
    rows = []
    for done, (key, movie) in enumerate(index(current).items()):
        if progress:
            progress(done, len(current), movie.display_title())
        if key not in incoming or (after is not None and key not in later):
            continue
        if (
            after is not None
            and not use_ids
            and any(m.display_title() != movie.display_title() for m in (incoming[key], later[key]))
        ):
            continue
        for field, value in incoming[key].to_dict().items():
            if field in PROTECTED or value == getattr(movie, field):
                continue
            if after is not None and getattr(later[key], field) != getattr(movie, field):
                continue
            rows.append((movie.number, field, getattr(movie, field), value))
    return rows


def apply_differences(catalog: Catalog, rows: list[tuple[int, str, object, object]]) -> list[Movie]:
    replacements: dict[int, dict] = {}
    for number, field, expected, value in rows:
        if number not in replacements:
            replacements[number] = catalog.get(number).to_dict()
        values = replacements[number]
        if field in PROTECTED or field not in values or values[field] != expected:
            raise ValueError("Fields changed. Review the differences again.")
        values[field] = value
    return [Movie.from_dict(data) for data in replacements.values()]
