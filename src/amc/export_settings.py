"""Export choices and CSV column maps that the desktop remembers.

Settings never hold a destination, a page folder or a catalog, so they cannot send an
export to another file. Import settings can hold the last source folder. The reader drops anything it does not know.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import TypeVar

from .csv_custom import is_custom
from .csv_format import (
    DATE_ORDERS,
    EXTRA_COLUMNS,
    parse_extra_separator,
    parse_quote,
    parse_separator,
)
from .import_pictures import IMPORT_PICTURES
from .import_plan import EXTRAS_EXISTING
from .media_import import MEDIA_CHECKS
from .model import Movie
from .picture_tools import EXPORT_ACTIONS, INCLUDE, SOURCES
from .sorting import parse_sort
from .sql_export import date_writer

NAME_LIMIT = 60
SETTING_LIMIT = 40
MAP_LIMIT = 40
UNNAMED_MAP_LIMIT = 10
_HEADING_LIMIT = 200
_COLUMN_LIMIT = 300
_TEXT_LIMIT = 300
_LIST_LIMIT = 10_000

_Check = Callable[[str], object]


def _text(value: str) -> None:
    if len(value) > _TEXT_LIMIT:
        raise ValueError("too long")


def _columns(value: str) -> None:
    if len(value) > _LIST_LIMIT:
        raise ValueError("too long")


def _one_of(*choices: str) -> _Check:
    def check(value: str) -> None:
        if value not in choices:
            raise ValueError("unknown choice")

    return check


def _template(value: str) -> None:
    if len(value) > 4096 or (value and not value.casefold().endswith((".html", ".htm"))):
        raise ValueError("not a template")


def _sources(value: str) -> None:
    if any(name not in SOURCES for name in value.split(",") if name):
        raise ValueError("unknown source")


XML_ENCODING_KEY = "amc_python_xml_encoding"
XML_COPY_ENCODINGS = (
    "utf-8",
    "utf-16",
    "cp1252",
    "cp1250",
    "cp1251",
    "cp1253",
    "cp1254",
    "iso-8859-15",
    "us-ascii",
    "windows-1250",
    "windows-1251",
    "windows-1252",
    "windows-1255",
    "windows-1256",
    "iso-8859-1",
    "iso-8859-2",
    "iso-8859-6",
    "iso-8859-8",
    "iso-8859-9",
    "koi8-r",
    "koi8-u",
    "shift_jis",
    "big5",
    "gb2312",
    "tis-620",
)


def catalog_xml_encoding(metadata: Mapping[str, object], fallback: str = "utf-8") -> str:
    candidate = metadata.get(XML_ENCODING_KEY)
    return candidate if isinstance(candidate, str) and candidate in XML_COPY_ENCODINGS else fallback


_FLAG = _one_of("0", "1")
_COMMON: dict[str, _Check] = {
    "scope": _one_of("all", "selected", "checked", "visible"),
    "sort": parse_sort,
    "open": _FLAG,
}
_PICTURES: dict[str, _Check] = {
    "pictures": _one_of("", *EXPORT_ACTIONS),
    "picture_include": _one_of(*INCLUDE),
    "picture_sources": _sources,
}
_CSV_FORMAT: dict[str, _Check] = {
    "quote": parse_quote,
    "extra_separator": parse_extra_separator,
    "line_break": _text,
}
# The values that each kind of export can hold, with a check for each.
KINDS: dict[str, dict[str, _Check]] = {
    "json": {**_COMMON, **_PICTURES},
    "xml": {**_COMMON, **_PICTURES},
    "amc": {**_COMMON, **_PICTURES},
    "html": _COMMON,
    "csv": {
        **_COMMON,
        **_PICTURES,
        **_CSV_FORMAT,
        "columns": _columns,
        "separator": parse_separator,
        "titles": _FLAG,
        "quote_all": _FLAG,
        "protect_formulas": _FLAG,
        "amc_tags": _FLAG,
    },
    "sql": {
        **_COMMON,
        **_PICTURES,
        "columns": _columns,
        "movies_table": _text,
        "extras_table": _text,
        "line_break": _text,
        "date_format": date_writer,
        "database": _one_of("mysql", "standard"),
        **dict.fromkeys(("extras", "drop", "create", "update"), _FLAG),
    },
    "html_template": {
        **_COMMON,
        **dict.fromkeys(("full_template", "individual_template"), _template),
        **dict.fromkeys(
            (
                *("full", "individual", "copy_pictures"),
                *("pictures_only_if_missing", "extra_pictures"),
            ),
            _FLAG,
        ),
        **dict.fromkeys(
            (
                "individual_filename",
                "picture_directory",
                "max_width",
                "max_height",
                "extra_width",
                "extra_height",
                "line_break",
            ),
            _text,
        ),
    },
    "pictures": {
        "include": _one_of(*INCLUDE),
        **dict.fromkeys(("prefix", "movie", "extra"), _text),
        **dict.fromkeys(("prefix_separator", "extra_separator"), _text),
        "zeros": _FLAG,
        "extra_zeros": _FLAG,
    },
    "csv_import": {
        **_CSV_FORMAT,
        "headings": _FLAG,
        "auto_assign": _FLAG,
        "dates": _one_of(*DATE_ORDERS),
    },
    "jellyfin": {"server": _text},
    "media_import": {**MEDIA_CHECKS, "extra_mode": MEDIA_CHECKS["pictures"]},
    "xml_copy": {"encoding": _one_of(*XML_COPY_ENCODINGS)},
    "catalog_import": {
        **dict.fromkeys(("pictures", "extra_pictures"), _one_of(*IMPORT_PICTURES)),
        "extras_existing": _one_of(*EXTRAS_EXISTING),
        "extras_new": _FLAG,
        "auto_size": _FLAG,
    },
    "renumber": {"sort": parse_sort},
}


@dataclass(frozen=True, slots=True)
class ExportSetting:
    """Choices for one kind of export. A blank name holds the last ones used."""

    kind: str
    name: str
    values: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class ColumnMap:
    """The movie field for each CSV heading. A blank name holds the last map for these headings."""

    name: str
    columns: tuple[tuple[str, str], ...]

    @property
    def headings(self) -> frozenset[str]:
        return frozenset(heading.casefold() for heading, _ in self.columns)


_Item = TypeVar("_Item", ExportSetting, ColumnMap)


def _targets() -> set[str]:
    return {"", *Movie.__dataclass_fields__, *EXTRA_COLUMNS}


def clean_name(name: str) -> str:
    """Return a usable name for a saved setting or map."""
    name = " ".join(name.split())
    if not name or len(name) > NAME_LIMIT or not name.isprintable():
        raise ValueError(f"Use a name of 1 to {NAME_LIMIT} characters.")
    return name


def make_setting(kind: str, name: str, values: Mapping[str, object]) -> ExportSetting:
    """Keep the values that are valid for this kind of export."""
    kept = []
    for key, check in KINDS[kind].items():
        value = values.get(key)
        if not isinstance(value, str) or "\0" in value:
            continue
        try:
            check(value)
        except ValueError:
            continue
        kept.append((key, value))
    return ExportSetting(kind, name, tuple(kept))


def make_map(name: str, columns: Mapping[str, str]) -> ColumnMap:
    if not 0 < len(columns) <= _COLUMN_LIMIT or any(
        not heading.strip() or len(heading) > _HEADING_LIMIT for heading in columns
    ):
        raise ValueError(
            f"A column map holds up to {_COLUMN_LIMIT} headings of {_HEADING_LIMIT} characters."
        )
    unknown = {name for name in columns.values() if not is_custom(name)} - _targets()
    if unknown:
        raise ValueError(f"unknown movie field: {min(unknown)}")
    return ColumnMap(name, tuple(columns.items()))


def _named(name: object) -> str | None:
    if name == "":
        return ""
    try:
        return clean_name(name) if isinstance(name, str) else None
    except ValueError:
        return None


def settings_from(records: object) -> tuple[ExportSetting, ...]:
    """Read stored settings. Leave out damaged ones and extra copies of a name."""
    found: dict[tuple[str, str], ExportSetting] = {}
    for record in records if isinstance(records, list) else ():
        if not isinstance(record, dict):
            continue
        kind, name, values = record.get("kind"), _named(record.get("name")), record.get("values")
        if (
            isinstance(kind, str)
            and kind in KINDS
            and name is not None
            and isinstance(values, dict)
        ):
            found.setdefault((kind, name.casefold()), make_setting(kind, name, values))
    return _bounded_settings(found.values())


def settings_records(settings: Iterable[ExportSetting]) -> list[dict[str, object]]:
    return [
        {"kind": item.kind, "name": item.name, "values": dict(item.values)} for item in settings
    ]


def maps_from(records: object) -> tuple[ColumnMap, ...]:
    """Read stored column maps. Leave out damaged ones and extra copies of a name."""
    found: list[ColumnMap] = []
    names: set[str] = set()
    for record in records if isinstance(records, list) else ():
        if not isinstance(record, dict):
            continue
        name, columns = _named(record.get("name")), record.get("columns")
        if (
            name is None
            or name.casefold() in names
            or not isinstance(columns, dict)
            or not all(isinstance(target, str) for target in columns.values())
        ):
            continue
        try:
            found.append(make_map(name, columns))
        except ValueError:
            continue
        if name:
            names.add(name.casefold())
    return _bounded_maps(found)


def maps_records(maps: Iterable[ColumnMap]) -> list[dict[str, object]]:
    return [{"name": item.name, "columns": dict(item.columns)} for item in maps]


def _bounded_settings(settings: Iterable[ExportSetting]) -> tuple[ExportSetting, ...]:
    settings = tuple(settings)
    named = [item for item in settings if item.name][:SETTING_LIMIT]
    return (*(item for item in settings if not item.name), *named)


def _bounded_maps(maps: Iterable[ColumnMap]) -> tuple[ColumnMap, ...]:
    maps = tuple(maps)
    named = [item for item in maps if item.name][:MAP_LIMIT]
    return (*[item for item in maps if not item.name][:UNNAMED_MAP_LIMIT], *named)


def find_setting(settings: Iterable[ExportSetting], kind: str, name: str) -> ExportSetting | None:
    key = name.casefold()
    return next((s for s in settings if s.kind == kind and s.name.casefold() == key), None)


def with_setting(
    settings: tuple[ExportSetting, ...], setting: ExportSetting
) -> tuple[ExportSetting, ...]:
    """Add a setting, or replace the one with the same kind and name."""
    old = find_setting(settings, setting.kind, setting.name)
    if old is not None:
        return tuple(setting if item is old else item for item in settings)
    if setting.name and sum(bool(item.name) for item in settings) >= SETTING_LIMIT:
        raise ValueError(f"Delete a saved setting first. The limit is {SETTING_LIMIT}.")
    return (*settings, setting)


def find_map(maps: Iterable[ColumnMap], name: str) -> ColumnMap | None:
    return next(
        (item for item in maps if item.name and item.name.casefold() == name.casefold()), None
    )


def matching_map(maps: Iterable[ColumnMap], headings: Iterable[str]) -> ColumnMap | None:
    """Return the map made for the same headings. The last one used comes first."""
    wanted = frozenset(heading.casefold() for heading in headings)
    return next((item for item in maps if item.headings == wanted), None)


def with_map(maps: tuple[ColumnMap, ...], column_map: ColumnMap) -> tuple[ColumnMap, ...]:
    """Add a map, or replace the one with the same name or, without a name, the same headings."""
    if column_map.name:
        old = find_map(maps, column_map.name)
        if old is not None:
            return tuple(column_map if item is old else item for item in maps)
        if sum(bool(item.name) for item in maps) >= MAP_LIMIT:
            raise ValueError(f"Delete a saved column map first. The limit is {MAP_LIMIT}.")
        return (*maps, column_map)
    others = [item for item in maps if item.name or item.headings != column_map.headings]
    return _bounded_maps((column_map, *others))


def renamed(item: _Item, name: str) -> _Item:
    return replace(item, name=clean_name(name))
