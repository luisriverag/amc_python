"""CSV export with chosen columns and separators."""

from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path

from .catalog import Catalog
from .custom_fields import editable_custom_fields
from .model import Movie
from .storage import _atomic_text

SEPARATORS = {"Comma": ",", "Semicolon": ";", "Tab": "\t"}
MOVIE_FIELDS = tuple(item.name for item in fields(Movie) if item.name != "extras")
_CUSTOM = "custom:"


@dataclass(frozen=True)
class CsvLayout:
    """Columns are Movie field names, or ``custom:`` and a custom field's tag."""

    columns: tuple[str, ...] = MOVIE_FIELDS
    separator: str = ","
    titles: bool = True
    quote_all: bool = False
    # Text that replaces line breaks inside values. None keeps them.
    line_break: str | None = None


def csv_columns(catalog: Catalog) -> dict[str, str]:
    """Return every column that this catalog can export, with its label."""
    columns = {name: name.replace("_", " ").capitalize() for name in MOVIE_FIELDS}
    for movie in catalog:
        for item in editable_custom_fields(movie, catalog.metadata):
            columns.setdefault(_CUSTOM + item.tag, item.label or item.tag)
    return columns


def layout_from_text(
    text: str,
    *,
    separator: str = "Comma",
    titles: bool = True,
    quote_all: bool = False,
    line_break: str | None = None,
) -> CsvLayout:
    """Read comma-separated column names. Empty text means every movie field."""
    if separator not in SEPARATORS:
        raise ValueError("Choose Comma, Semicolon or Tab.")
    names = [name.strip() for name in text.split(",") if name.strip()]
    columns = tuple(
        name if name.startswith(_CUSTOM) else name.lower().replace(" ", "_") for name in names
    )
    return CsvLayout(columns or MOVIE_FIELDS, SEPARATORS[separator], titles, quote_all, line_break)


def write_csv(catalog: Catalog, path: str | Path, layout: CsvLayout) -> None:
    known = csv_columns(catalog)
    if unknown := [name for name in layout.columns if name not in known]:
        raise ValueError(f"Unknown CSV column: {unknown[0]}")
    if not layout.columns or len(set(layout.columns)) != len(layout.columns):
        raise ValueError("Choose each CSV column once.")
    has_custom = any(name.startswith(_CUSTOM) for name in layout.columns)

    def clean(value: object) -> object:
        if layout.line_break is None or not isinstance(value, str):
            return value
        return value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", layout.line_break)

    def reader(movie: Movie) -> Callable[[str], object]:
        custom = (
            {
                _CUSTOM + item.tag: item.value
                for item in editable_custom_fields(movie, catalog.metadata)
            }
            if has_custom
            else {}
        )
        return lambda name: (
            custom.get(name, "") if name.startswith(_CUSTOM) else getattr(movie, name)
        )

    with _atomic_text(Path(path), encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(
            stream,
            delimiter=layout.separator,
            quoting=csv.QUOTE_ALL if layout.quote_all else csv.QUOTE_MINIMAL,
        )
        if layout.titles:
            writer.writerow([name.removeprefix(_CUSTOM) for name in layout.columns])
        for movie in catalog:
            read = reader(movie)
            writer.writerow([clean(read(name)) for name in layout.columns])
