"""Extra values of movies: what an import kept without a field for it."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .catalog import Catalog
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    CustomField,
    _namespace,
    _xml_sections,
    add_custom_field_definition,
    check_tag,
    with_custom_values,
)
from .field_options import NUMBER_KINDS, convert_value
from .import_fit import field_tags, loose_values
from .model import Movie
from .xml_text import write_fragment

# The program itself reads these, for example to play the parts of a movie.
MEDIA_VALUES = frozenset(
    {"media_path", "media_parts", "media_analysis", "media_audio_codec", "media_audio_channels"}
)


@dataclass(frozen=True)
class ExtraValue:
    name: str
    value: str

    @property
    def movable(self) -> bool:
        """Tell whether the value can become a custom field."""
        return self.name not in MEDIA_VALUES


def extra_values(movie: Movie, metadata: Mapping[str, object]) -> list[ExtraValue]:
    """Return the values that no movie field and no custom field shows."""
    return _values(movie, field_tags(metadata))


def _values(movie: Movie, tags: frozenset[str]) -> list[ExtraValue]:
    # A name can have several values, because XML files keep them in more than one place.
    found = [
        ExtraValue(
            name,
            value
            if isinstance(value := movie.extras[name], str)
            else json.dumps(value, ensure_ascii=False),
        )
        for name in loose_values(movie, tags)
    ]
    for _, section in _xml_sections(movie):
        for name, text in section.attrib.items():
            if name not in tags and text:
                found.append(ExtraValue(name, text))
    return list(dict.fromkeys(found))


def value_counts(movies: Iterable[Movie], metadata: Mapping[str, object]) -> dict[str, int]:
    """Return how many movies have each extra value."""
    tags = field_tags(metadata)
    counts: dict[str, int] = {}
    for movie in movies:
        for name in {item.name: None for item in _values(movie, tags)}:
            counts[name] = counts.get(name, 0) + 1
    return counts


def suggested_tag(name: str, metadata: Mapping[str, object]) -> str:
    """Return a tag that AMC accepts and that is still free."""
    tag = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "Value"
    if tag[0].isdigit():
        tag = f"_{tag}"
    try:
        check_tag(tag)
    except ValueError:
        tag = f"My_{tag}"
    used = {item.casefold() for item in field_tags(metadata)}
    result, place = tag, 2
    while result.casefold() in used:
        result, place = f"{tag}_{place}", place + 1
    return result


def suggested_type(name: str, movies: Iterable[Movie], metadata: Mapping[str, object]) -> str:
    """Return the label of a type that fits every value."""
    tags = field_tags(metadata)
    values = [item.value for movie in movies for item in _values(movie, tags) if item.name == name]
    if values and all(re.fullmatch(r"-?(0|[1-9][0-9]{0,8})", value) for value in values):
        return "Integer"
    if values and all(value in {"True", "False", "true", "false"} for value in values):
        return "Boolean"
    if any("\n" in value or len(value) > 200 for value in values):
        return "Text"
    return "String"


def _fitted(name: str, kind: str, value: str) -> str | None:
    """Return the value for a field of this type, or None when that would change it."""
    try:
        CustomField(name, name, kind, "").validate(value)
        result = convert_value(value, kind)
        if result is not None and kind in NUMBER_KINDS and value.strip():
            if Decimal(result) != Decimal(value.strip().replace(",", ".")):
                return None
    except (InvalidOperation, ValueError):
        return None
    return result


def value_to_field(catalog: Catalog, name: str, *, tag: str, label: str, field_type: str) -> int:
    """Make a custom field of one extra value in every movie. Return the number of movies.

    No value changes on the way. A type that does not fit every value is refused.
    """
    check_tag(tag)
    if field_type not in CUSTOM_FIELD_TYPES.values() or field_type == "ftVirtual":
        raise ValueError("Choose a supported custom field type.")
    tags = field_tags(catalog.metadata)
    found: dict[int, str] = {}
    for movie in catalog:
        items = [item for item in _values(movie, tags) if item.name == name]
        if not items:
            continue
        item = items[0]
        if not item.movable:
            raise ValueError("The program uses this value for media files. It cannot be a field.")
        if len(items) > 1:
            raise ValueError(
                f"Movie {movie.number} has several different values with this name. "
                "A field can hold only one, so nothing was changed."
            )
        value = _fitted(name, field_type, item.value)
        if value is None:
            raise ValueError(
                f"Movie {movie.number} has a value that does not fit this type. Choose String."
            )
        found[movie.number] = value
    if not found:
        raise ValueError("No movie has this extra value.")

    spaces: dict[str, None] = {}
    for number in found:
        movie = catalog.get(number)
        spaces.setdefault(_namespace(movie, catalog.metadata))
        movie.extras.pop(name, None)
        fragments = movie.extras.get("xml_movie_sections")
        for index, section in _xml_sections(movie):
            if section.attrib.pop(name, None) is not None and isinstance(fragments, list):
                fragments[index] = write_fragment(section)
    for namespace in spaces:
        add_custom_field_definition(
            catalog, namespace=namespace, tag=tag, label=label, field_type=field_type
        )
    catalog.replace_each(
        {
            number: with_custom_values(catalog.get(number), catalog.metadata, {tag: value})
            for number, value in found.items()
        }
    )
    return len(found)
