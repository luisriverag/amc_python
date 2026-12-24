"""SQL export with the table layout of the original program."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .catalog import Catalog
from .csv_export import _CUSTOM, MOVIE_FIELDS, csv_columns
from .custom_fields import editable_custom_fields
from .model import _OPTIONAL_INTEGER_FIELDS, _OPTIONAL_NUMBER_FIELDS
from .storage import _atomic_text
from .supplementary import supplementary_rows

# Original column names that differ from ours without underscores.
_NAMES = {
    "number": "NUM",
    "title": "FORMATTEDTITLE",
    "date": "DATEADDED",
    "media_label": "MEDIA",
    "media_count": "DISKS",
    "picture": "PICTURENAME",
}
_EXTRA_COLUMNS = {
    "CHECKED": "checked",
    "TAG": "tag",
    "TITLE": "title",
    "CATEGORY": "category",
    "URL": "url",
    "DESCRIPTION": "description",
    "COMMENTS": "comments",
    "CREATEDBY": "created_by",
    "PICTURENAME": "picture",
}
_CUSTOM_TYPES = {
    "ftInteger": "INT",
    "ftReal": "FLOAT",
    "ftReal1": "FLOAT",
    "ftReal2": "FLOAT",
    "ftDate": "DATE",
}


@dataclass(frozen=True)
class SqlLayout:
    """Columns are Movie field names, or ``custom:`` and a custom field's tag."""

    columns: tuple[str, ...] = MOVIE_FIELDS
    movies_table: str = "movies"
    extras_table: str = "extras"
    extras: bool = True
    drop: bool = False
    create: bool = True
    update: bool = False
    # Text that replaces line breaks inside values. None keeps them.
    line_break: str | None = None
    # MySQL and MariaDB read a backslash as an escape. Other databases do not.
    escape_backslashes: bool = True


def sql_layout_from_text(text: str = "", **options) -> SqlLayout:
    """Read comma-separated column names. Empty text means every movie field."""
    names = [name.strip() for name in text.split(",") if name.strip()]
    columns = tuple(
        name if name.startswith(_CUSTOM) else name.lower().replace(" ", "_") for name in names
    )
    return SqlLayout(columns or MOVIE_FIELDS, **options)


def _table(name: str) -> str:
    if name[:1].isdigit():
        name = "_" + name
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", name):
        raise ValueError("Use letters, digits and underscores in SQL table names.")
    return name


def _column(name: str) -> str:
    if name.startswith(_CUSTOM):
        return "CF_" + re.sub(r"[^A-Z0-9_]", "_", name.removeprefix(_CUSTOM).upper())
    return _NAMES.get(name, name.replace("_", "").upper())


def write_sql(catalog: Catalog, path: str | Path, layout: SqlLayout) -> None:
    known = csv_columns(catalog)
    if unknown := [name for name in layout.columns if name not in known]:
        raise ValueError(f"Unknown SQL column: {unknown[0]}")
    names = [name for name in layout.columns if name != "number"]
    if len(set(layout.columns)) != len(layout.columns):
        raise ValueError("Choose each SQL column once.")
    columns = [_column(name) for name in names]
    if len(set(columns)) != len(columns):
        raise ValueError("Two custom fields share one SQL column name. Choose one of them.")
    if layout.update and not names:
        raise ValueError("Choose a column to update besides the movie number.")
    if (layout.line_break or "").endswith("\\"):
        raise ValueError("Line break text cannot end with a backslash.")
    movies, extras = _table(layout.movies_table), _table(layout.extras_table)
    if layout.extras and movies.casefold() == extras.casefold():
        raise ValueError("Use different names for the two SQL tables.")
    has_custom = any(name.startswith(_CUSTOM) for name in names)

    def quoted(value: object) -> str:
        if value is None:
            return "NULL"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        text = str(value).replace("\0", "")
        if layout.escape_backslashes:
            text = text.replace("\\", "\\\\")
        if layout.line_break is not None:
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            text = text.replace("\n", layout.line_break)
        return "'" + text.replace("'", "''") + "'"

    types = dict.fromkeys(names, "TEXT")
    types |= {name: "INT" for name in _OPTIONAL_INTEGER_FIELDS if name in types}
    types |= {name: "FLOAT" for name in _OPTIONAL_NUMBER_FIELDS if name in types}
    types |= {name: "DATE" for name in ("date", "date_watched") if name in types}
    if "file_size" in types:
        types["file_size"] = "BIGINT"
    if has_custom:
        for movie in catalog:
            for item in editable_custom_fields(movie, catalog.metadata):
                if (key := _CUSTOM + item.tag) in types:
                    types[key] = _CUSTOM_TYPES.get(item.kind, "TEXT")

    with _atomic_text(Path(path), newline="\n") as stream:
        if layout.drop:
            if layout.extras:
                stream.write(f"DROP TABLE IF EXISTS {extras};\n")
            stream.write(f"DROP TABLE IF EXISTS {movies};\n")
        if layout.create:
            parts = ["NUM INT NOT NULL"]
            parts += [
                f"{column} {types[name]}" for name, column in zip(names, columns, strict=True)
            ]
            stream.write(f"CREATE TABLE {movies} ({', '.join(parts)}, PRIMARY KEY (NUM));\n")
            if layout.extras:
                parts = ["NUM INT NOT NULL", "MOVIENUM INT NOT NULL"]
                parts += [f"{column} TEXT" for column in _EXTRA_COLUMNS]
                stream.write(
                    f"CREATE TABLE {extras} ({', '.join(parts)}, PRIMARY KEY (NUM, MOVIENUM), "
                    f"FOREIGN KEY (MOVIENUM) REFERENCES {movies}(NUM));\n"
                )
        for movie in catalog:
            custom = (
                {
                    _CUSTOM + item.tag: item.value
                    for item in editable_custom_fields(movie, catalog.metadata)
                }
                if has_custom
                else {}
            )
            values = []
            for name in names:
                value = custom.get(name, "") if name.startswith(_CUSTOM) else getattr(movie, name)
                if name == "title":
                    value = movie.display_title()
                # A blank is not a valid number or date in a strict database.
                values.append(quoted(None if value == "" and types[name] != "TEXT" else value))
            if layout.update:
                pairs = ", ".join(f"{c} = {v}" for c, v in zip(columns, values, strict=True))
                stream.write(f"UPDATE {movies} SET {pairs} WHERE NUM = {movie.number};\n")
                if layout.extras:
                    stream.write(f"DELETE FROM {extras} WHERE MOVIENUM = {movie.number};\n")
            else:
                stream.write(
                    f"INSERT INTO {movies} ({', '.join(['NUM', *columns])}) "
                    f"VALUES ({', '.join([str(movie.number), *values])});\n"
                )
            if layout.extras:
                for number, row in enumerate(supplementary_rows(movie), 1):
                    cells = [quoted(getattr(row, key)) for key in _EXTRA_COLUMNS.values()]
                    stream.write(
                        f"INSERT INTO {extras} (NUM, MOVIENUM, {', '.join(_EXTRA_COLUMNS)}) "
                        f"VALUES ({number}, {movie.number}, {', '.join(cells)});\n"
                    )
