"""CSV export with chosen columns and separators."""

from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from pathlib import Path

from .catalog import Catalog
from .csv_format import (
    EXTRA_COLUMNS,
    EXTRA_SEPARATOR,
    CsvFormat,
    check_characters,
    extra_cell,
    extra_label,
    parse_extra_separator,
    parse_quote,
    parse_separator,
    without_formula,
)
from .csv_format import SEPARATORS as SEPARATORS
from .custom_fields import CustomFieldReader
from .model import Movie
from .storage import _atomic_text
from .supplementary import SupplementaryRow, extra_picture, supplementary_rows

MOVIE_FIELDS = tuple(item.name for item in fields(Movie) if item.name != "extras")
_CUSTOM = "custom:"


@dataclass(frozen=True)
class CsvLayout:
    """Columns are Movie field names, ``custom:`` and a custom field's tag, or ``extra:`` names."""

    columns: tuple[str, ...] = MOVIE_FIELDS
    separator: str = ","
    titles: bool = True
    quote_all: bool = False
    # Text that replaces line breaks inside values. None keeps them.
    line_break: str | None = None
    # The character around values. Blank text never quotes, and fails when a value needs it.
    quote: str = '"'
    # Text between the values of several Extras in one cell.
    extra_separator: str = EXTRA_SEPARATOR
    # Put an apostrophe before text that a spreadsheet could run as a formula.
    protect_formulas: bool = False

    @property
    def reading(self) -> CsvFormat:
        return CsvFormat(self.quote, self.extra_separator, self.line_break)


def csv_columns(catalog: Catalog, *, extras: bool = False) -> dict[str, str]:
    """Return every column that this catalog can export, with its label."""
    columns = {name: name.replace("_", " ").capitalize() for name in MOVIE_FIELDS}
    custom = CustomFieldReader(catalog.metadata)
    for movie in catalog:
        for item in custom.fields(movie):
            columns.setdefault(_CUSTOM + item.tag, item.label or item.tag)
    if extras:
        columns.update((name, extra_label(name)) for name in EXTRA_COLUMNS)
    return columns


def layout_from_text(
    text: str = "",
    *,
    separator: str = "Comma",
    titles: bool = True,
    quote_all: bool = False,
    line_break: str | None = None,
    quote: str = '"',
    extras: bool = False,
    extra_separator: str = "",
    protect_formulas: bool = False,
) -> CsvLayout:
    """Read comma-separated column names. Empty text means every movie field.

    *extras* adds the Extra columns that the text does not name.
    """
    names = [name.strip() for name in text.split(",") if name.strip()]
    columns = tuple(
        name if name.startswith(_CUSTOM) else name.lower().replace(" ", "_") for name in names
    )
    columns = columns or MOVIE_FIELDS
    if extras:
        columns += tuple(name for name in EXTRA_COLUMNS if name not in columns)
    return CsvLayout(
        columns,
        parse_separator(separator),
        titles,
        quote_all,
        line_break,
        parse_quote(quote),
        parse_extra_separator(extra_separator),
        protect_formulas,
    )


def _extra_rows(movie: Movie) -> list[SupplementaryRow]:
    """Return the Extras. A CSV file cannot hold a stored picture, so that cell stays blank."""
    return [
        replace(row, picture="") if extra_picture(movie, row).extras else row
        for row in supplementary_rows(movie)
    ]


def write_csv(catalog: Catalog, path: str | Path, layout: CsvLayout) -> None:
    known = csv_columns(catalog, extras=True)
    if unknown := [name for name in layout.columns if name not in known]:
        raise ValueError(f"Unknown CSV column: {unknown[0]}")
    if not layout.columns or len(set(layout.columns)) != len(layout.columns):
        raise ValueError("Choose each CSV column once.")
    check_characters(layout.separator, layout.quote)
    if layout.quote_all and not layout.quote:
        raise ValueError("Choose a quote character to quote every value.")
    extra_separator = parse_extra_separator(layout.extra_separator)
    reading = CsvFormat(layout.quote, extra_separator, layout.line_break)
    has_custom = any(name.startswith(_CUSTOM) for name in layout.columns)
    has_extras = any(name in EXTRA_COLUMNS for name in layout.columns)

    def clean(value: object) -> object:
        if not isinstance(value, str):
            return value
        if layout.line_break is not None:
            value = value.replace("\r\n", "\n").replace("\r", "\n")
            value = value.replace("\n", layout.line_break)
        return without_formula(value) if layout.protect_formulas else value

    custom_fields = CustomFieldReader(catalog.metadata)

    def reader(movie: Movie) -> Callable[[str], object]:
        custom = (
            {_CUSTOM + item.tag: item.value for item in custom_fields.fields(movie)}
            if has_custom
            else {}
        )
        extras = _extra_rows(movie) if has_extras else []

        def read(name: str) -> object:
            if name.startswith(_CUSTOM):
                return custom.get(name, "")
            if name not in EXTRA_COLUMNS:
                return getattr(movie, name)
            try:
                return extra_cell(extras, name, reading)
            except ValueError as error:
                raise ValueError(f"An Extra of movie {movie.number} {error}") from None

        return read

    with _atomic_text(Path(path), encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(
            stream,
            delimiter=layout.separator,
            quotechar=layout.quote or None,
            quoting=(
                csv.QUOTE_NONE
                if not layout.quote
                else csv.QUOTE_ALL
                if layout.quote_all
                else csv.QUOTE_MINIMAL
            ),
        )
        try:
            if layout.titles:
                writer.writerow(
                    [EXTRA_COLUMNS.get(name, name.removeprefix(_CUSTOM)) for name in layout.columns]
                )
            for movie in catalog:
                read = reader(movie)
                writer.writerow([clean(read(name)) for name in layout.columns])
        except csv.Error:
            raise ValueError(
                "Some values contain the separator or a line break. Choose a quote character."
            ) from None
