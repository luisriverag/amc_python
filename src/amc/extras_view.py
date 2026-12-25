"""Group, sort and display settings for a movie's Extras."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace

from .catalog import Catalog
from .model import Movie
from .supplementary import (
    EXTRA_SORT_FIELDS,
    SupplementaryRow,
    reorder_extras,
    sorted_extras,
    supplementary_rows,
)

SortKeys = Sequence[tuple[str, bool]]

# Sorting by number, descending, turns the current order around.
EXTRA_ORDER_FIELDS = {"number": "Number", **EXTRA_SORT_FIELDS}
EXTRA_GROUP_FIELDS = {
    key: EXTRA_SORT_FIELDS[key]
    for key in (
        *("category", "tag", "checked", "created_by"),
        *("title", "description", "url", "comments", "picture"),
    )
}
SEPARATORS = (",", ";", "|", "/", "\\")
SORT_KEY_LIMIT = len(EXTRA_ORDER_FIELDS)
MIN_TILE, MAX_TILE = 64, 256
_NAME_LIMIT = 128
# The check boxes of the display settings.
VIEW_LABELS = {
    "Thumbnails": {
        "title": "Show the title",
        "info": "Show information under the picture",
        "number_with_title": "Show the Extra number with the title",
        "info_without_picture": "Show information in place of a missing picture",
        "borders": "Show borders around thumbnails",
    },
    "List and thumbnails": {"checkboxes": "Show check boxes"},
    "Groups": {
        "group_count": "Show the number of Extras in each group",
        "group_expand": "Open groups at first",
        "groups_by_count": "Sort groups by size",
        "empty_last": "Put Extras without a value last",
        "group_multi": "Split categories into several groups",
        "strip_parentheses": "Leave out text between parentheses when splitting",
    },
}


@dataclass(frozen=True, slots=True)
class ExtrasView:
    """How the desktop shows Extras. The defaults follow the original program."""

    thumbnails: bool = False
    size: int = 128
    title: bool = True
    info: bool = False
    checkboxes: bool = True
    number_with_title: bool = False
    info_without_picture: bool = False
    borders: bool = False
    group: str = ""
    group_count: bool = True
    group_expand: bool = True
    # Only categories hold several values, as in the original program.
    group_multi: bool = True
    separator: str = ","
    strip_parentheses: bool = False
    groups_by_count: bool = False
    empty_last: bool = False
    # The last choice in the Sort Extras window.
    sort_keys: tuple[tuple[str, bool], ...] = (("title", False),)
    # The order on the screen only. Empty shows the order of the catalog.
    shown_order: tuple[tuple[str, bool], ...] = ()


def view_from_record(record: object) -> ExtrasView:
    """Read saved settings. Each invalid value falls back to its default."""
    view = ExtrasView()
    if not isinstance(record, dict):
        return view
    values: dict[str, object] = {}
    for item in fields(ExtrasView):
        value = record.get(item.name)
        if isinstance(getattr(view, item.name), bool) and isinstance(value, bool):
            values[item.name] = value
    size = record.get("size")
    if type(size) is int and MIN_TILE <= size <= MAX_TILE:
        values["size"] = size
    for name, allowed in (("group", EXTRA_GROUP_FIELDS), ("separator", SEPARATORS)):
        value = record.get(name)
        if isinstance(value, str) and value in allowed:
            values[name] = value
    for name in ("sort_keys", "shown_order"):
        keys = record.get(name)
        if isinstance(keys, (list, tuple)) and keys:
            try:
                values[name] = checked_keys([tuple(key) for key in keys])
            except (TypeError, ValueError):
                pass
    return replace(view, **values)  # type: ignore[arg-type]


@dataclass(frozen=True)
class ExtraGroup:
    """Extras with the same value. An empty name holds the Extras without one."""

    name: str
    indexes: tuple[int, ...]


def _without_notes(text: str) -> str:
    """Replace each closed pair of parentheses and its text with a space."""
    kept: list[str] = []
    starts: list[int] = []
    for char in text:
        if char == "(":
            starts.append(len(kept))
        elif char == ")" and starts:
            del kept[starts.pop() :]
            char = " "
        kept.append(char)
    return "".join(kept)


def _split_values(text: str, view: ExtrasView) -> list[str]:
    """Split a list of values. Separators between parentheses do not count."""
    if text.count("(") != text.count(")"):
        return text.split(view.separator)
    parts, depth, part = [], 0, ""
    for char in text:
        depth += (char == "(") - (char == ")")
        if char == view.separator and depth <= 0:
            parts.append(part)
            part = ""
        else:
            part += char
    parts.append(part)
    if view.strip_parentheses:
        parts = [_without_notes(item) for item in parts]
    return [" ".join(item.split()) for item in parts]


def _group_names(row: SupplementaryRow, field: str, view: ExtrasView) -> list[str]:
    if field == "checked":
        return ["Checked" if row.checked else "Unchecked"]
    text = str(getattr(row, field))
    names = _split_values(text, view) if field == "category" and view.group_multi else [text]
    names = [" ".join(name.split())[:_NAME_LIMIT].strip() for name in names]
    return [name for name in names if name] or [""]


def natural_key(text: str) -> tuple[tuple[int, int, str], ...]:
    """Sort numbers inside text by value, so that 10 follows 9."""
    return tuple(
        (0, int(part), "") if part.isascii() and part.isdecimal() else (1, 0, part)
        for part in re.split(r"([0-9]{1,18})", text.casefold())
        if part
    )


def group_extras(
    rows: Sequence[SupplementaryRow], field: str, view: ExtrasView | None = None
) -> list[ExtraGroup]:
    """Return the groups for one field. An Extra with several categories is in each."""
    if field not in EXTRA_GROUP_FIELDS:
        raise ValueError(f"Unknown Extra field: {field}")
    view = view or ExtrasView()
    names: dict[str, str] = {}
    members: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        for name in _group_names(row, field, view):
            key = name.casefold()
            names.setdefault(key, name)
            found = members.setdefault(key, [])
            if not found or found[-1] != index:
                found.append(index)

    def order(key: str) -> tuple[bool, int, object]:
        count = -len(members[key]) if view.groups_by_count else 0
        return (not key) is view.empty_last, count if key else 0, natural_key(key)

    return [ExtraGroup(names[key], tuple(members[key])) for key in sorted(members, key=order)]


def checked_keys(keys: Iterable[tuple[str, bool]]) -> tuple[tuple[str, bool], ...]:
    """Return valid sort keys, or raise a ValueError."""
    result = tuple((field, reverse) for field, reverse in keys)
    if not result:
        raise ValueError("Choose a field to sort by.")
    if len(result) > SORT_KEY_LIMIT:
        raise ValueError(f"Choose up to {SORT_KEY_LIMIT} fields to sort by.")
    for field, reverse in result:
        if not isinstance(field, str) or field not in EXTRA_ORDER_FIELDS:
            raise ValueError(f"Unknown Extra field: {field}")
        if not isinstance(reverse, bool):
            raise ValueError("Choose ascending or descending order.")
    if len({field for field, _ in result}) != len(result):
        raise ValueError("Choose each sort field once.")
    return result


def extras_order(rows: Sequence[SupplementaryRow], keys: SortKeys) -> list[int]:
    """Return the order for several fields. Each has its own direction."""
    order = list(range(len(rows)))
    # Sorting is stable, so the first field goes last.
    for field, reverse in reversed(checked_keys(keys)):
        if field == "number":
            order.sort(reverse=reverse)
        else:
            order = [
                order[place]
                for place in sorted_extras([rows[i] for i in order], field, reverse=reverse)
            ]
    return order


def shown_groups(rows: Sequence[SupplementaryRow], view: ExtrasView) -> list[ExtraGroup]:
    """Return the groups, or one group without a name, in the order of the screen."""
    groups = [ExtraGroup("", tuple(range(len(rows))))]
    if view.group:
        groups = group_extras(rows, view.group, view)
    if not view.shown_order:
        return groups
    rank = {index: place for place, index in enumerate(extras_order(rows, view.shown_order))}
    return [
        replace(group, indexes=tuple(sorted(group.indexes, key=rank.__getitem__)))
        for group in groups
    ]


@dataclass
class SortResult:
    movies: list[Movie]
    problems: list[str]

    def summary(self, *, done: bool = True) -> str:
        count = len(self.movies)
        if not count and not self.problems:
            return "The Extras are already in this order."
        movies = "1 movie" if count == 1 else f"{count} movies"
        text = f"Sorted the Extras of {movies}." if done else f"Would sort the Extras of {movies}."
        if self.problems:
            text += f" Skipped with a problem: {len(self.problems)}."
        return text


def sort_movies(catalog: Catalog, numbers: Iterable[int], keys: SortKeys) -> SortResult:
    """Sort the Extras inside each movie. Only movies whose order changes are returned."""
    keys = checked_keys(keys)
    result = SortResult([], [])
    for number in numbers:
        movie = catalog.get(number)
        rows = supplementary_rows(movie)
        order = extras_order(rows, keys)
        if order == list(range(len(rows))):
            continue
        try:
            result.movies.append(reorder_extras(movie, order))
        except ValueError as error:
            result.problems.append(f"#{movie.number} {movie.display_title()}: {error}")
    return result


def keys_from_form(form: Mapping[str, str]) -> tuple[tuple[str, bool], ...]:
    """Read sort, sort2 and so on, with their reverse boxes."""
    return checked_keys(
        (form[f"sort{end}"], f"reverse{end}" in form)
        for end in ("", *map(str, range(2, SORT_KEY_LIMIT + 1)))
        if form.get(f"sort{end}")
    )


def keys_from_text(values: Iterable[str]) -> tuple[tuple[str, bool], ...]:
    """Read FIELD or FIELD:desc."""
    keys = []
    for value in values:
        field, separator, direction = value.partition(":")
        if separator and direction not in {"asc", "desc"}:
            raise ValueError(f"Use {field}:asc or {field}:desc.")
        keys.append((field, direction == "desc"))
    return checked_keys(keys)
