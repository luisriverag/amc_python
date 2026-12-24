"""Choose which incoming movies and fields an import uses."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from typing import Any

from .catalog import Catalog
from .csv_custom import PREFIX, filled_columns, is_custom
from .custom_fields import editable_custom_fields, with_custom_values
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
    # Fields that an update changes. Custom fields have names such as custom:Shelf.
    fields: tuple[str, ...] = UPDATE_FIELDS
    # Blank incoming values leave the existing value alone.
    keep_blank: bool = True

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError("Choose what to do with matching movies.")
        if self.match not in MATCH_KEYS:
            raise ValueError("Choose how to match movies.")
        if unknown := [
            name for name in self.fields if name not in UPDATE_FIELDS and not is_custom(name)
        ]:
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


def _definitions_of(current: Catalog, incoming: Iterable[Movie]) -> dict[str, object]:
    """Return the metadata that names the custom fields of the incoming movies."""
    if isinstance(incoming, Catalog) and {"native", "amc_xml"} & incoming.metadata.keys():
        return incoming.metadata
    return current.metadata


def update_fields(current: Catalog, incoming: Catalog) -> tuple[str, ...]:
    """Return the fields that an update can change: movie fields, then custom fields in use."""
    found = filled_columns(incoming, _definitions_of(current, incoming))
    folded = {name.casefold() for name in found}
    return (
        *UPDATE_FIELDS,
        *(
            PREFIX + item.tag
            for item in editable_custom_fields(Movie(), current.metadata)
            if (PREFIX + item.tag).casefold() in folded
        ),
    )


def _with_custom_updates(
    existing: Movie,
    incoming: Movie,
    plan: ImportPlan,
    metadata: dict[str, object],
    source: dict[str, object],
) -> Movie:
    """Copy the chosen custom fields between movies whose definitions may differ."""
    wanted = {name.casefold() for name in plan.fields if is_custom(name)}
    if not wanted:
        return existing
    values = {
        (PREFIX + item.tag).casefold(): item.value
        for item in editable_custom_fields(incoming, source)
    }
    changes = {}
    for field in editable_custom_fields(existing, metadata):
        name = (PREFIX + field.tag).casefold()
        if name not in wanted:
            continue
        wanted.discard(name)
        value = field.validate(values.get(name, ""))
        if value != field.value and (value or not plan.keep_blank):
            changes[field.tag] = value
    if wanted:
        raise ValueError(f"This catalog does not have the field {min(wanted)}.")
    return with_custom_values(existing, metadata, changes)


def _updated(existing: Movie, incoming: Movie, plan: ImportPlan) -> Movie:
    data: dict[str, Any] = existing.to_dict()
    for name in plan.fields:
        if is_custom(name):
            continue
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
    source = _definitions_of(current, incoming)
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
            after = _with_custom_updates(
                _updated(before, movie, plan), movie, plan, current.metadata, source
            )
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
