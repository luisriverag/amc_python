"""Choose which incoming movies and fields an import uses."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from typing import Any

from .catalog import Catalog
from .model import Movie

MATCH_KEYS = {
    "number": "Movie number",
    "title_year": "Title and year",
    "url": "Web address",
}
MODES = {
    "renumber": "Keep both (renumber incoming)",
    "skip": "Skip incoming duplicates",
    "replace": "Replace existing movies",
    "update": "Update existing movies only",
    "update_add": "Update existing and add new",
}
# Loans have their own history, so an import must not change the borrower.
UPDATE_FIELDS = tuple(
    item.name for item in fields(Movie) if item.name not in {"number", "extras", "borrower"}
)
_STORED_PICTURE = "native_picture_base64"


@dataclass(frozen=True)
class ImportPlan:
    mode: str = "renumber"
    match: str = "number"
    # Positions of the incoming movies to use. None uses all of them.
    rows: frozenset[int] | None = None
    # Fields that an update changes.
    fields: tuple[str, ...] = UPDATE_FIELDS
    # Blank incoming values leave the existing value alone.
    keep_blank: bool = True

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError("Choose what to do with matching movies.")
        if self.match not in MATCH_KEYS:
            raise ValueError("Choose how to match movies.")
        if unknown := [name for name in self.fields if name not in UPDATE_FIELDS]:
            raise ValueError(f"An import cannot update this field: {unknown[0]}")
        if not self.fields:
            raise ValueError("Choose at least one field to update.")


@dataclass(frozen=True)
class PlannedImport:
    """Existing movies to change, by number, and movies to add."""

    changed: dict[int, Movie]
    added: list[Movie]
    skipped: int
    unchanged: int


def _key(match: str) -> Callable[[Movie], object]:
    if match == "number":
        return lambda movie: movie.number if movie.number > 0 else None
    if match == "url":
        return lambda movie: movie.url.strip().rstrip("/").casefold() or None
    return lambda movie: (
        (title, movie.year) if (title := movie.display_title().strip().casefold()) else None
    )


def find_matches(current: Iterable[Movie], incoming: Iterable[Movie], match: str) -> list[int]:
    """Return the matching existing number for each incoming movie, or 0.

    A key that several existing movies share matches none of them.
    """
    key = _key(match)
    numbers: dict[object, int] = {}
    for movie in current:
        value = key(movie)
        if value is not None:
            numbers[value] = 0 if value in numbers else movie.number
    return [numbers.get(key(movie), 0) for movie in incoming]


def _updated(existing: Movie, incoming: Movie, plan: ImportPlan) -> Movie:
    data: dict[str, Any] = existing.to_dict()
    for name in plan.fields:
        value = getattr(incoming, name)
        if name == "picture":
            stored = incoming.extras.get(_STORED_PICTURE)
            if not value and not stored and plan.keep_blank:
                continue
            data["extras"].pop(_STORED_PICTURE, None)
            if stored:
                data["extras"][_STORED_PICTURE] = stored
        elif value in (None, "") and plan.keep_blank:
            continue
        data[name] = value
    return Movie.from_dict(data)


def plan_import(current: Catalog, incoming: Iterable[Movie], plan: ImportPlan) -> PlannedImport:
    """Work out an import without changing either catalog."""
    chosen = [
        movie for index, movie in enumerate(incoming) if plan.rows is None or index in plan.rows
    ]
    existing = {movie.number: movie for movie in current}
    changed: dict[int, Movie] = {}
    added: list[Movie] = []
    skipped = unchanged = 0
    for movie, number in zip(chosen, find_matches(current, chosen, plan.match), strict=True):
        if not number or plan.mode == "renumber":
            if plan.mode == "update":
                skipped += 1
                continue
            added.append(Movie.from_dict(movie.to_dict()))
            continue
        if plan.mode == "skip":
            skipped += 1
            continue
        before = changed.get(number, existing[number])
        if plan.mode == "replace":
            after = Movie.from_dict({**movie.to_dict(), "number": number})
        else:
            after = _updated(before, movie, plan)
        if after != existing[number]:
            changed[number] = after
        else:
            changed.pop(number, None)
            unchanged += 1
    return PlannedImport(changed, added, skipped, unchanged)


def apply_plan(
    catalog: Catalog, incoming: Catalog, plan: ImportPlan, *, metadata: str = "error"
) -> int:
    """Change *catalog* and return the number of movies changed or added."""
    result = plan_import(catalog, incoming, plan)
    catalog.replace_each(result.changed)
    # Updates never read definitions from the file, so its metadata can stay behind.
    if result.added or (plan.mode == "replace" and result.changed):
        catalog.merge(Catalog(result.added, metadata=incoming.metadata), metadata=metadata)
    return len(result.changed) + len(result.added)
