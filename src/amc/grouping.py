"""Group movies by any field, first letters, date part or number range."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields, replace
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

from .collection_stats import StatField, _number, _raw_values, _texts, stat_fields
from .custom_fields import CustomFieldReader
from .model import Movie
from .presentation import PICTURE_STATUS, picture_status
from .text_order import TextKey, text_key
from .title_display import current_style, search_title, sort_title

Say = Callable[[str], str]

GROUP_FORMATS = {
    "": "Whole value",
    "letters1": "First letter",
    "letters2": "First 2 letters",
    "letters3": "First 3 letters",
    "letters4": "First 4 letters",
    "letters5": "First 5 letters",
    "year": "Year of a date",
    "month": "Year and month of a date",
    "0.001": "Numbers in steps of 0.001",
    "0.01": "Numbers in steps of 0.01",
    "0.1": "Numbers in steps of 0.1",
    "1": "Numbers in steps of 1",
    "10": "Numbers in steps of 10",
    "100": "Numbers in steps of 100",
    "1000": "Numbers in steps of 1000",
}
GROUP_ROUNDINGS = {"down": "Round down", "nearest": "Round to nearest", "up": "Round up"}
_ROUNDINGS = {"down": ROUND_FLOOR, "nearest": ROUND_HALF_UP, "up": ROUND_CEILING}
# Any other single character also works as a separator.
GROUP_SEPARATORS = {
    "": "Automatic",
    "none": "Do not split",
    ",": ",",
    ";": ";",
    "|": "|",
    "/": "/",
    "\\": "\\",
}
# Names can contain a comma, so a semicolon wins when a value has both.
_PEOPLE = {"director", "producer", "writer", "composer", "actors"}
_MORE_FIELDS = (
    StatField("number", "Number", "number"),
    StatField("description", "Description", "text"),
    StatField("comments", "Comments", "text"),
    StatField("picture_status", "Picture status", "choice"),
    StatField("extra:description", "Description", "text", "Extras"),
    StatField("extra:comments", "Comments", "text", "Extras"),
)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# Values never start with a space, so no value can have this key.
SINGLES = " single"


@dataclass(frozen=True, slots=True)
class GroupOptions:
    """How to make and show groups. The defaults are the plain, whole values."""

    format: str = ""
    rounding: str = "nearest"
    separator: str = ""
    drop_notes: bool = False
    by_count: bool = False
    gather_singles: bool = False
    empty_first: bool = False
    hide_counts: bool = False
    collapsed: bool = False
    drop_numerals: bool = False
    patch_values: bool = False


def _valid_option(name: str, value: object) -> bool:
    if name == "format":
        return isinstance(value, str) and value in GROUP_FORMATS
    if name == "rounding":
        return isinstance(value, str) and value in GROUP_ROUNDINGS
    if name == "separator":
        return isinstance(value, str) and (
            value in GROUP_SEPARATORS
            or (len(value) == 1 and value.isprintable() and value not in " ()")
        )
    return isinstance(value, bool)


def group_options(values: Mapping[str, object]) -> GroupOptions:
    """Read options. Raise ValueError for one that does not exist."""
    found = {item.name: values[item.name] for item in fields(GroupOptions) if item.name in values}
    for name, value in found.items():
        if not _valid_option(name, value):
            raise ValueError(
                "Use one character to separate values. It cannot be a space or a parenthesis."
                if name == "separator"
                else "Choose one of the listed group options."
            )
    return replace(GroupOptions(), **found)  # type: ignore[arg-type]


def stored_group_options(values: object) -> GroupOptions:
    """Read saved options. A damaged one gets its default."""
    if not isinstance(values, dict):
        return GroupOptions()
    return group_options(
        {name: value for name, value in values.items() if _valid_option(str(name), value)}
    )


@dataclass(frozen=True)
class MovieGroup:
    """One group. *kind* is value, empty (no value) or singles (groups of one movie)."""

    key: str
    movies: tuple[Movie, ...] = ()
    kind: str = "value"
    translate: bool = False

    def name(self, say: Say = str) -> str:
        if self.kind == "empty":
            return say("(No value)")
        if self.kind == "singles":
            return say("(Groups of one movie)")
        return say(self.key) if self.translate else self.key

    def text(self, options: GroupOptions, say: Say = str) -> str:
        name = self.name(say)
        return name if options.hide_counts else f"{name} ({len(self.movies)})"


def group_fields(metadata: dict[str, object]) -> dict[str, StatField]:
    """Return every field that can make groups: movie fields, custom fields, then Extras.

    Movie fields are named by their label, as in saved filters and web addresses.
    """
    found = [f for f in stat_fields(metadata).values() if f.kind != "vintage"]
    found.extend(_MORE_FIELDS)
    movie = [item for item in found if not item.group]
    custom = [item for item in found if item.group == "Custom"]
    extras = [item for item in found if item.group == "Extras"]
    return {
        **{item.label: item for item in sorted(movie, key=lambda item: item.label)},
        **{item.key: item for item in custom},
        **{item.key: item for item in extras},
    }


def find_group_field(metadata: dict[str, object], name: str) -> StatField | None:
    """Return a field. A custom field that is gone gives None, any other name an error."""
    field = group_fields(metadata).get(name)
    if field is None and not name.startswith("custom:"):
        raise ValueError("Choose one of the listed group fields.")
    return field


def _formatted(text: str, options: GroupOptions) -> str:
    """Shorten one value. Values that do not fit the format stay whole."""
    kind = options.format
    if kind.startswith("letters"):
        return unicodedata.normalize("NFC", text)[: int(kind[-1])].strip()
    if kind in {"year", "month"}:
        try:
            if _DATE.fullmatch(text) and date.fromisoformat(text):
                return text[: 4 if kind == "year" else 7]
        except ValueError:
            pass
        return text
    if kind:
        number = _number(text)
        if number is not None:
            step = Decimal(kind)
            rounded = (number / step).to_integral_value(_ROUNDINGS[options.rounding]) * step
            # Adding zero turns -0 into 0.
            return f"{rounded + 0:f}"
    return text


def _order(text: str) -> tuple[bool, Decimal, TextKey]:
    """Sort numbers by size, then other text by letter."""
    number = _number(text)
    return number is None, number if number is not None else Decimal(0), text_key(text)


def _value_reader(
    metadata: dict[str, object], field: StatField, options: GroupOptions, catalog_name: str
) -> Callable[[Movie], Mapping[str, str]]:
    if field.kind == "list" and not field.key.startswith("custom:"):
        separators = {"": field.separators, "none": "\0"}.get(options.separator, options.separator)
        field = replace(field, separators=separators)
    field = replace(
        field,
        drop_notes=field.drop_notes or options.drop_notes or options.drop_numerals,
        drop_numerals=field.drop_numerals or options.drop_numerals,
        patch=field.patch or options.patch_values,
    )
    names = replace(field, separators=";\n") if field.key in _PEOPLE else field
    commas = replace(field, separators=",\n") if field.key in _PEOPLE else field

    custom = CustomFieldReader(metadata)

    def read(movie: Movie) -> Mapping[str, str]:
        if field.key == "picture_status":
            embedded = movie.extras.get("native_picture_base64")
            text = PICTURE_STATUS[picture_status(embedded, movie.picture, catalog_name)]
            return {text.casefold(): text}
        if field.key == "title" and not current_style().standard:
            # First letters follow the order of the list, where an article can be ignored.
            letters = options.format.startswith("letters")
            title = sort_title(movie) if letters else search_title(movie)
            return _texts(field, [title])
        values = _raw_values(movie, field, custom)
        if field.key == "decade":
            values = [f"{movie.year // 10 * 10}s"] if movie.year else []
        if field.key in _PEOPLE and not options.separator:
            return _texts(names if ";" in str(values[0]) else commas, values)
        return _texts(field, values)

    return read


def group_movies(
    movies: Iterable[Movie],
    metadata: dict[str, object],
    field: StatField,
    options: GroupOptions | None = None,
    *,
    catalog_name: str = "",
) -> list[MovieGroup]:
    """Return the groups in order. A movie with several values is in several groups."""
    options = options or GroupOptions()
    read = _value_reader(metadata, field, options, catalog_name)
    movies = list(movies)
    names: dict[str, str] = {}
    members: dict[str, list[int]] = {}
    empty = []
    for index, movie in enumerate(movies):
        texts = [_formatted(text, options) for text in read(movie).values()]
        # Upper and lower case do not make different groups.
        found = {text.casefold(): text for text in reversed(texts) if text}
        if not found:
            empty.append(movie)
        for key, text in reversed(found.items()):
            names.setdefault(key, text)
            members.setdefault(key, []).append(index)
    single: set[int] = set()
    if options.gather_singles:
        for key in [key for key, indexes in members.items() if len(indexes) == 1]:
            single.update(members.pop(key))
    order = sorted(members, key=lambda key: _order(names[key]))
    if options.by_count:
        order.sort(key=lambda key: -len(members[key]))
    translate = field.kind == "choice" or field.key == "decade"
    groups = [
        MovieGroup(names[key], tuple(movies[index] for index in members[key]), translate=translate)
        for key in order
    ]
    common = []
    if single:
        common.append(
            MovieGroup(SINGLES, tuple(movies[index] for index in sorted(single)), "singles")
        )
    if empty:
        common.append(MovieGroup("", tuple(empty), "empty"))
    return [*common, *groups] if options.empty_first else [*groups, *common]


def find_group(groups: Iterable[MovieGroup], key: str) -> MovieGroup:
    """Return the group with this key, or an empty one when no movie is in it now."""
    wanted = key.casefold()
    kind = {"": "empty", SINGLES: "singles"}.get(key, "value")
    return next(
        (group for group in groups if group.key.casefold() == wanted), MovieGroup(key, (), kind)
    )
