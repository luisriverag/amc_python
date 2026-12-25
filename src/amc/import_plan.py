"""Choose which incoming movies and fields an import uses."""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from . import identity
from .catalog import Catalog
from .csv_custom import PREFIX, filled_columns, is_custom
from .custom_fields import CustomFieldReader, editable_custom_fields, with_custom_values
from .field_options import convert_value
from .import_fit import (
    adopt_definitions,
    check_letters,
    field_tags,
    fitted_catalog,
    into_comments,
    is_native,
    needs_definitions,
)
from .model import Movie
from .supplementary import (
    EXTRA_DETAILS,
    SupplementaryRow,
    copy_extras,
    paste_extras,
    remove_extras,
    supplementary_rows,
)

MATCH_KEYS = {
    "number": "Movie number",
    "title_year": "Title and year",
    "url": "Web address",
}
# What happens to the custom fields and other settings of the file.
METADATA = {
    "add": "Add new custom fields, keep the other settings",
    "error": "Stop when settings differ",
    "keep": "Keep the settings of the catalog",
    "replace": "Use the settings of the file",
    "namespace": "Keep both settings",
}
MODES = {
    "renumber": "Keep both (renumber incoming)",
    "skip": "Skip incoming duplicates",
    "replace": "Replace existing movies",
    "update": "Update existing movies only",
    "update_add": "Update existing and add new",
}
EXTRAS_EXISTING = {
    "": "Leave them as they are",
    "add": "Add the new ones",
    "replace": "Replace them with the new ones",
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
    # Whether new movies bring their Extras, and what an update does with Extras.
    extras_new: bool = True
    extras_existing: str = ""

    def __post_init__(self) -> None:
        if self.extras_existing not in EXTRAS_EXISTING:
            raise ValueError("Choose what to do with the Extras of existing movies.")
        if self.mode not in MODES:
            raise ValueError("Choose what to do with matching movies.")
        if self.match not in (*MATCH_KEYS, *UPDATE_FIELDS) and not is_custom(self.match):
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


def _key(match: str, metadata: dict[str, object]) -> Callable[[Movie], object]:
    if match == "number":
        return lambda movie: movie.number if movie.number > 0 else None
    if match == "url":
        return lambda movie: movie.url.strip().rstrip("/").casefold() or None
    if match == "title_year":
        return lambda movie: (
            (title, movie.year) if (title := movie.display_title().strip().casefold()) else None
        )
    if is_custom(match):
        reader = CustomFieldReader(metadata)
        tag = match.removeprefix(PREFIX).casefold()

        def custom(movie: Movie) -> object:
            values = (f.value for f in reader.fields(movie) if f.tag.casefold() == tag)
            return next(values, "").strip().casefold() or None

        return custom
    return lambda movie: _plain(getattr(movie, match))


def _plain(value: object) -> object:
    """Return a value to compare. Blank text and a mark that is not set match nothing."""
    if isinstance(value, str):
        return " ".join(value.split()).casefold() or None
    return value or None


def find_matches(current: Iterable[Movie], incoming: Iterable[Movie], match: str) -> list[int]:
    """Return the matching existing number for each incoming movie, or 0.

    A key that several existing movies share matches none of them.
    """
    own = current.metadata if isinstance(current, Catalog) else {}
    if is_custom(match) and match.casefold() not in {
        (PREFIX + item.tag).casefold() for item in CustomFieldReader(own).fields(Movie())
    }:
        raise ValueError(f"This catalog does not have the field {match}.")
    key = _key(match, own)
    numbers: dict[object, int] = {}
    for movie in current:
        value = key(movie)
        if value is not None:
            numbers[value] = 0 if value in numbers else movie.number
    key = _key(match, _definitions_of(own, incoming))
    return [numbers.get(key(movie), 0) for movie in incoming]


def _definitions_of(own: dict[str, object], incoming: Iterable[Movie]) -> dict[str, object]:
    """Return the metadata that names the custom fields of the incoming movies."""
    if isinstance(incoming, Catalog) and {"native", "amc_xml"} & incoming.metadata.keys():
        return incoming.metadata
    return own


def update_fields(current: Catalog, incoming: Catalog) -> tuple[str, ...]:
    """Return the fields that an update can change: movie fields, then custom fields in use."""
    found = filled_columns(incoming, _definitions_of(current.metadata, incoming))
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
    own: CustomFieldReader,
    source: CustomFieldReader,
) -> Movie:
    """Copy the chosen custom fields between movies whose definitions may differ."""
    wanted = {name.casefold() for name in plan.fields if is_custom(name)}
    if not wanted:
        return existing
    values = {
        (PREFIX + item.tag).casefold(): item.value
        for item in source.fields(incoming)
        if item.kind != "ftVirtual"
    }
    changes = {}
    for field in own.fields(existing):
        name = (PREFIX + field.tag).casefold()
        if name not in wanted or field.kind == "ftVirtual":
            continue
        wanted.discard(name)
        text = values.get(name, "")
        # A field of another type can still hold the value. If not, the check names the field.
        value = field.validate(convert_value(text, field.kind) or text)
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
    return _updated_extras(Movie.from_dict(data), incoming, plan.extras_existing)


def _updated_extras(movie: Movie, incoming: Movie, action: str) -> Movie:
    rows = supplementary_rows(incoming)
    if not action or not rows:
        return movie
    records = copy_extras(incoming, range(len(rows)))
    old = supplementary_rows(movie)
    existing = range(len(old))
    if action == "replace":
        movie = remove_extras(movie, existing)
    else:
        wanted = new_extras(movie, incoming)
        records = [records[index] for index in wanted]
    return paste_extras(movie, records, xml=any(row.fragment is not None for row in old))


def new_extras(movie: Movie, incoming: Movie) -> list[int]:
    """Return the Extras of *incoming* that *movie* does not have.

    A second import of the same file must not double them. Pictures do not count, because an
    import can store them in another place.
    """
    known = {_extra_key(row) for row in supplementary_rows(movie)}
    rows = supplementary_rows(incoming)
    return [index for index, row in enumerate(rows) if _extra_key(row) not in known]


def _extra_key(row: SupplementaryRow) -> tuple[str, ...]:
    return (row.title, row.description, *(getattr(row, key) for key in EXTRA_DETAILS))


def without_known_extras(current: Catalog, incoming: Catalog, plan: ImportPlan) -> Catalog:
    """Drop Extras that an update will not add, so that their pictures are not copied."""
    if plan.extras_existing != "add" or not plan.mode.startswith("update"):
        return incoming
    movies = []
    for movie, number in zip(incoming, find_matches(current, incoming, plan.match), strict=True):
        if number:
            wanted = set(new_extras(current.get(number), movie))
            count = len(supplementary_rows(movie))
            movie = remove_extras(movie, [i for i in range(count) if i not in wanted])
        movies.append(movie)
    return Catalog(movies, metadata=incoming.metadata)


def picture_rows(
    current: Catalog, incoming: Catalog, plan: ImportPlan
) -> tuple[set[int], set[int]]:
    """Return the rows whose movie pictures, and whose Extra pictures, an import will use."""
    movies: set[int] = set()
    extras: set[int] = set()
    # The last row wins when several rows change the same movie.
    last: dict[int, int] = {}
    updating = plan.mode.startswith("update")
    for index, (movie, number) in enumerate(
        zip(incoming, find_matches(current, incoming, plan.match), strict=True)
    ):
        if plan.rows is not None and index not in plan.rows:
            continue
        if not number or plan.mode == "renumber":
            if plan.mode != "update":
                movies.add(index)
                if plan.extras_new:
                    extras.add(index)
        elif plan.mode == "replace":
            last[number] = index
        elif updating:
            if "picture" in plan.fields and (movie.picture or movie.extras.get(_STORED_PICTURE)):
                last[number] = index
            if plan.extras_existing:
                extras.add(index)
    movies |= set(last.values())
    if plan.mode == "replace":
        extras |= set(last.values())
    return movies, extras


def parse_rows(text: str, total: int) -> frozenset[int] | None:
    """Read one-based rows such as ``1-20, 25`` as positions. Blank means all."""
    if not text.strip():
        return None
    rows: set[int] = set()
    for part in text.split(","):
        match = re.fullmatch(r"\s*([0-9]{1,9})(?:\s*-\s*([0-9]{1,9}))?\s*", part, re.ASCII)
        if match is None:
            raise ValueError("Enter rows such as 1-20, 25.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise ValueError(f"The file has rows 1 to {total}.")
        rows.update(range(first - 1, last))
    return frozenset(rows)


def reject_collisions(current: Iterable[Movie], incoming: Iterable[Movie]) -> None:
    """Raise a ValueError when a movie in the file has a number that is in use."""
    used = {movie.number for movie in current}
    for movie in incoming:
        if movie.number in used:
            raise ValueError(f"duplicate movie number: {movie.number}")


def plan_import(
    current: Catalog,
    incoming: Iterable[Movie],
    plan: ImportPlan,
    place: Callable[[Movie], Movie] | None = None,
) -> PlannedImport:
    """Work out an import without changing either catalog.

    *place* finds a place for the extra values of movies that are added or replaced.
    """
    own = CustomFieldReader(current.metadata)
    source = CustomFieldReader(_definitions_of(current.metadata, incoming))
    matches = find_matches(current, incoming, plan.match)
    chosen = [
        (movie, number)
        for index, (movie, number) in enumerate(zip(incoming, matches, strict=True))
        if plan.rows is None or index in plan.rows
    ]
    existing = {movie.number: movie for movie in current}
    changed: dict[int, Movie] = {}
    added: list[Movie] = []
    skipped = unchanged = 0
    for movie, number in chosen:
        if not number or plan.mode == "renumber":
            if plan.mode == "update":
                skipped += 1
                continue
            new = Movie.from_dict((place(movie) if place else movie).to_dict())
            if not plan.extras_new:
                new = remove_extras(new, range(len(supplementary_rows(new))))
            added.append(new)
            continue
        if plan.mode == "skip":
            skipped += 1
            continue
        before = changed.get(number, existing[number])
        if plan.mode == "replace":
            new = place(movie) if place else movie
            after = Movie.from_dict({**new.to_dict(), "number": number})
        else:
            after = _with_custom_updates(
                _updated(before, movie, plan), movie, plan, current.metadata, own, source
            )
        if after != existing[number]:
            changed[number] = after
        else:
            changed.pop(number, None)
            unchanged += 1
    return PlannedImport(changed, added, skipped, unchanged)


def apply_plan(
    catalog: Catalog,
    incoming: Catalog,
    plan: ImportPlan,
    *,
    metadata: str = "error",
    path: Path | None = None,
) -> int:
    """Change *catalog* and return the number of movies changed or added.

    *path* is the file of the catalog. The policy ``add`` needs it.
    """
    incoming, metadata, place = ready_import(
        catalog, incoming, metadata, path, add=plan.mode != "update"
    )
    result = plan_import(catalog, incoming, plan, place)
    if place:
        check_letters([*result.changed.values(), *result.added])
    catalog.replace_each(result.changed)
    # Updates never read definitions from the file, so its metadata can stay behind.
    if result.added or (plan.mode == "replace" and result.changed):
        if identity.KEY in incoming.metadata and identity.KEY not in catalog.metadata:
            raise ValueError("Enable movie identities on the destination before importing IDs")
        # Only some movies are added, so the identities of the file no longer fit.
        kept = identity.without_identities(incoming.metadata)
        catalog.merge(Catalog(result.added, metadata=kept), metadata=metadata)
    return len(result.changed) + len(result.added)


def ready_import(
    catalog: Catalog, incoming: Catalog, metadata: str, path: Path | None, *, add: bool = True
) -> tuple[Catalog, str, Callable[[Movie], Movie] | None]:
    """Return the movies, the policy for a merge, and what gives extra values a place.

    The policy ``add`` can add custom fields to *catalog*. Other policies change nothing here.
    """
    if metadata != "add":
        return incoming, metadata, None
    if path is None:
        raise ValueError("The policy add needs the file of the catalog.")
    incoming = fitted_catalog(incoming, path)
    if needs_definitions(catalog, incoming, path):
        incoming = adopt_definitions(catalog, incoming, path, add=add)
    if not is_native(path):
        return incoming, "keep", None
    tags = field_tags({**incoming.metadata, **catalog.metadata})
    return incoming, "keep", functools.partial(into_comments, tags=tags)


def merge_catalog(
    catalog: Catalog, incoming: Catalog, *, collision: str, metadata: str, path: Path
) -> int:
    """Add all movies of a file with one policy for numbers that are in use."""
    incoming, metadata, place = ready_import(catalog, incoming, metadata, path)
    if place:
        incoming = Catalog(map(place, incoming), metadata=incoming.metadata)
        check_letters(incoming)
    return catalog.merge(incoming, collision=collision, metadata=metadata)
