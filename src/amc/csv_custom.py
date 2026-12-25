"""Custom fields as CSV columns, named ``custom:TAG``."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping

from .custom_fields import (
    CustomField,
    CustomFieldReader,
    editable_custom_fields,
    with_custom_values,
)
from .field_options import convert_value
from .model import Movie

PREFIX = "custom:"
_TARGET = re.compile(r"custom:[A-Za-z_][A-Za-z0-9_]{0,199}")


def is_custom(name: str) -> bool:
    return _TARGET.fullmatch(name) is not None


class CustomColumns:
    """The custom fields that a CSV file can fill in one catalog."""

    def __init__(self, metadata: Mapping[str, object] | None) -> None:
        self.metadata = dict(metadata or {})
        self.fields: dict[str, CustomField] = {
            PREFIX + item.tag: item for item in editable_custom_fields(Movie(), self.metadata)
        }
        self._names = {name.casefold(): name for name in self.fields}

    @property
    def headings(self) -> dict[str, str]:
        """Return the headings that a file can use, in lower case. Tags come before labels."""
        labels = Counter(item.label.casefold() for item in self.fields.values())
        found = {
            item.label.casefold(): name
            for name, item in self.fields.items()
            if labels[item.label.casefold()] == 1
        }
        found |= {item.tag.casefold(): name for name, item in self.fields.items()}
        return found | self._names

    def target(self, name: str) -> str:
        """Return a chosen target with the spelling of the catalog."""
        if name.casefold().startswith(PREFIX):
            return self._names.get(name.casefold(), name)
        return name

    def filled(self, movie: Movie, cells: Mapping[str, str]) -> Movie:
        """Return the movie with the text of its custom columns."""
        changes: dict[str, str] = {}
        for name, text in cells.items():
            field = self.fields[name]
            if field.kind == "ftUrl":
                # The original keeps any text here, such as www.example.com, and so does the
                # export. One such value must not stop the whole import.
                changes |= {field.tag: text} if text else {}
                continue
            value = convert_value(text, field.kind)
            if value is None:
                # The message of the form names the field and its type.
                field.validate(text)
                raise ValueError(f"{field.label} requires a valid {field.kind[2:].lower()} value.")
            if value := field.validate(value):
                changes[field.tag] = value
        return with_custom_values(movie, self.metadata, changes)


def filled_columns(movies: Iterable[Movie], metadata: dict[str, object]) -> set[str]:
    """Return the custom columns that at least one movie has a value for."""
    custom = CustomFieldReader(metadata)
    return {
        PREFIX + item.tag
        for movie in movies
        for item in custom.fields(movie)
        if item.value and item.kind != "ftVirtual"
    }
