"""Sort movies by up to 64 fields, each with its own direction."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import fields

from .catalog import sort_movies
from .custom_fields import custom_field_definitions, sort_custom_values
from .model import Movie

SortKey = tuple[str, bool]  # A field and whether it runs in descending order.
MAX_SORT_FIELDS = 64
SORT_LEVELS = range(2, MAX_SORT_FIELDS + 1)
CUSTOM = "custom:"
# The movie table names its custom columns this way.
_TABLE_CUSTOM = "custom_"
_FIELDS = tuple(item.name for item in fields(Movie) if item.name not in {"picture", "extras"})


def sort_choices(metadata: dict[str, object]) -> dict[str, str]:
    """Return the fields a list of movies can be sorted by, with their labels."""
    names = {name: name.replace("_", " ").capitalize() for name in _FIELDS}
    for item in custom_field_definitions(metadata):
        names.setdefault(CUSTOM + item.tag, f"{item.label} [{item.tag}]")
    return names


def check_sort(keys: Iterable[SortKey]) -> tuple[SortKey, ...]:
    keys = tuple(keys)
    if len(keys) > MAX_SORT_FIELDS:
        raise ValueError(f"Sort by up to {MAX_SORT_FIELDS} fields.")
    if len({name for name, _ in keys}) != len(keys):
        raise ValueError("Choose each sort field once.")
    return keys


def parse_sort(text: str) -> tuple[SortKey, ...]:
    """Read fields such as ``title,year:desc,custom:Shelf``."""
    keys = []
    for part in text.split(","):
        name, separator, direction = part.strip().rpartition(":")
        if not separator or direction.casefold() not in {"asc", "desc"}:
            name, direction = part.strip(), "asc"
        if name:
            keys.append((name, direction.casefold() == "desc"))
    return check_sort(keys)


def format_sort(keys: Iterable[SortKey]) -> str:
    return ",".join(name + (":desc" if descending else "") for name, descending in keys)


def sort_by_keys(
    movies: Iterable[Movie],
    metadata: dict[str, object],
    keys: Sequence[SortKey],
    *,
    reverse: bool = False,
) -> list[Movie]:
    """Return *movies* in the order of *keys*. *reverse* turns every direction around.

    Movies without a value come last.
    """
    result = list(movies)
    for name, descending in reversed(keys):
        for prefix in (CUSTOM, _TABLE_CUSTOM):
            if name.startswith(prefix):
                tag = name.removeprefix(prefix)
                result = sort_custom_values(result, metadata, tag, reverse=descending != reverse)
                break
        else:
            result = sort_movies(result, name, reverse=descending != reverse)
    return result
