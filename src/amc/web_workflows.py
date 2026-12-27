"""Browser workflow forms and bounded staging helpers."""

from __future__ import annotations

import io
import os
import re
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import web_html as html
from . import web_postgres, web_sqlite
from .advanced_search import search_movies
from .application import CatalogService
from .catalog import Catalog
from .csv_custom import PREFIX, CustomColumns, filled_columns
from .csv_export import CsvLayout, layout_from_text
from .csv_format import (
    DATE_ORDERS,
    EXTRA_SEPARATOR,
    SEPARATORS,
    csv_format_from_text,
    parse_separator,
)
from .csv_sources import AUTO, CSV_SUFFIXES
from .errors import CatalogError
from .filename_rules import STANDARD_RULES, FilenameRule
from .import_fit import replacement
from .import_notes import note
from .import_pictures import IMPORT_PICTURES, ImportPictures
from .import_plan import (
    EXTRAS_EXISTING,
    MATCH_KEYS,
    METADATA,
    MODES,
    UPDATE_FIELDS,
    ImportPlan,
    apply_plan,
    find_matches,
    merge_catalog,
    parse_rows,
    reject_collisions,
    update_fields,
)
from .import_xml import XML_SUFFIXES
from .media import discover_media, movie_from_media
from .media_import import (
    DISK_TAGS,
    DUPLICATES,
    EXTRACTION,
    MEDIA_FIELDS,
    MEDIA_PICTURES,
    NUMBERING,
    SIZE_UNITS,
    STANDARD_FIELDS,
    MediaChoices,
    choices_from_text,
    finished_movies,
    parse_extensions,
)
from .model import Movie
from .picture_names import EXTRA_PARTS, PREFIXES, PictureNaming, movie_parts
from .picture_tools import ACTIONS as PICTURE_ACTIONS
from .picture_tools import EXPORT_ACTIONS, PictureJob, PictureResult
from .picture_tools import INCLUDE as PICTURE_INCLUDE
from .picture_tools import SOURCES as PICTURE_SOURCES
from .sql_export import SqlLayout, sql_layout_from_text
from .storage import load
from .web_edit import post_form, suggestion_lists, text_input
from .web_picture_settings import limits as _picture_limits
from .web_presets import presets
from .web_remember import remember_box
from .web_template import preview_template as preview_template
from .web_tools import SCOPES, UPLOAD_STORAGE, html_separator, sort_fields, sort_keys

if TYPE_CHECKING:
    from .web_scan import Scan

UPLOAD_LIMIT = 32 * 1024 * 1024
FORM_LIMIT = 512 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")


@dataclass(frozen=True)
class Upload:
    name: str
    data: bytes


def parse_upload(content_type: str, data: bytes) -> tuple[dict[str, str], dict[str, Upload]]:
    if "\r" in content_type or "\n" in content_type:
        raise ValueError("invalid upload type")
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\nMIME-Version: 1.0\r\n\r\n" + data
    )
    if not message.is_multipart() or message.defects:
        raise ValueError("invalid multipart upload")
    fields: dict[str, str] = {}
    files: dict[str, Upload] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        # A field that takes several files sends its name once for each file.
        if isinstance(name, str) and name.endswith("[]") and name in files:
            name += str(len(files))
        if not isinstance(name, str) or name in fields or name in files or part.is_multipart():
            raise ValueError("invalid or duplicate upload field")
        payload = part.get_payload(decode=True)
        if not isinstance(payload, bytes):
            raise ValueError("invalid upload payload")
        filename = part.get_filename()
        if filename is not None:
            if filename:
                files[name] = Upload(filename, payload)
        else:
            if len(payload) > FORM_LIMIT:
                raise ValueError("form value is too large")
            fields[name] = payload.decode("utf-8")
    return fields, files


def _select(name: str, label: str, choices: tuple[str, ...], chosen: str = "") -> str:
    options = "".join(
        f"<option{' selected' if value == chosen else ''}>{html.literal(value)}</option>"
        for value in choices
    )
    return f"<label>{label} <select name='{name}'>{options}</select></label>"


def _tick(name: str, label: str, chosen: Mapping[str, str]) -> str:
    checked = " checked" if chosen.get(name) == "1" else ""
    return f"<label><input type='checkbox' name='{name}' value='1'{checked}> {label}</label>"


def _labeled(
    name: str, label: str, choices: Mapping[str, str], chosen: Mapping[str, str], start: str = ""
) -> str:
    """Return a list whose values differ from the shown texts."""
    start = chosen.get(name, start)
    options = "".join(
        f"<option value='{html.escape(key, quote=True)}'{' selected' if key == start else ''}>"
        f"{html.shown(text)}</option>"
        for key, text in choices.items()
    )
    return f"<label>{label} <select name='{name}'>{options}</select></label>"


def _file(name: str, label: str, accept: str, *, required: bool = False) -> str:
    return f"<label>{label} <input type='file' name='{name}' accept='{accept}'{' required' if required else ''}></label>"


IMPORT_SUFFIXES = frozenset({".amc", ".json", *XML_SUFFIXES, *CSV_SUFFIXES, *web_sqlite.SUFFIXES})
_CSV_LISTS = suggestion_lists({"separators": [*SEPARATORS, "|"], "quotes": ['"', "'", "`", "None"]})


def _match_choices(metadata: dict[str, object]) -> dict[str, str]:
    """Return every field that can find the matching movie. The usual ones come first."""
    fields = {name: name.replace("_", " ").capitalize() for name in UPDATE_FIELDS}
    fields.pop("checked")
    custom = CustomColumns(metadata).fields
    return (
        MATCH_KEYS
        | {name: label for name, label in fields.items() if name not in MATCH_KEYS}
        | {name: html.Value(f"{item.label} [{item.tag}]") for name, item in custom.items()}
    )


_BACKGROUND = "<label><input type='checkbox' name='background' value='1' checked> Preview in background</label>"


def jellyfin_form(csrf: str) -> str:
    """The host chooses the server and key. Neither belongs in a browser form."""
    if not os.getenv("AMC_JELLYFIN_URL") or not os.getenv("JELLYFIN_API_KEY"):
        return "<p>Ask the server administrator to configure Jellyfin import.</p>"
    return (
        "<p>Movies are matched by Jellyfin ID. Review the changes before saving.</p>"
        + post_form(
            "/manage/import",
            csrf,
            "<input type='hidden' name='import_from' value='jellyfin'>"
            + _tick("posters", "Also get the posters", {})
            + _tick("update", "Update matching movies", {})
            + _BACKGROUND
            + "<button>Preview import</button>",
            attributes="class='workflow-form'",
        )
    )


def read_jellyfin(*, posters: bool, job: Scan | None = None) -> Catalog:
    """Fetch only from the operator's endpoint. Do not expose remote error details."""
    from .connectors import jellyfin_movies

    server = os.getenv("AMC_JELLYFIN_URL", "").strip()
    token = os.getenv("JELLYFIN_API_KEY", "").strip()
    if not (server and token):
        raise ValueError("Ask the server administrator to configure Jellyfin import.")
    try:
        if job is not None:
            job.update(0, 0, "", "jellyfin")
            return jellyfin_movies(
                server,
                token,
                pictures=posters,
                cancel=job.cancel,
                progress=lambda done: job.update(done, 0, "", "jellyfin"),
            )
        return jellyfin_movies(server, token, pictures=posters)
    except (CatalogError, OSError, ValueError, TypeError, ArithmeticError, RecursionError):
        raise ValueError(
            "Could not read Jellyfin. Ask the administrator to check the connection."
        ) from None


def _database_form(named: dict[str, Path], remote: dict[str, web_postgres.Source]) -> str:
    sources = ""
    if named or remote:
        options = "".join(
            f"<option value='{html.escape(key)}'>{html.escape(key)}</option>" for key in named
        )
        options += "".join(
            f"<option value='{html.escape(key)}'>PostgreSQL · {html.escape(key.removeprefix(web_postgres.PREFIX))}</option>"
            for key in remote
        )
        label = "Database source" if remote else "SQLite source"
        sources = (
            f"<label>{html.shown(label)} <select name='sqlite_source'>"
            f"<option value=''>Catalog file</option>{options}</select></label>"
        )
    summary = "SQLite or PostgreSQL" if remote else "SQLite database"
    failure = "Cannot read this database." if remote else "Cannot read this SQLite database."
    table_label = "Table" if remote else "SQLite table"
    columns_label = (
        "Columns, one per line (blank for all)"
        if remote
        else "SQLite columns, one per line (blank for all)"
    )
    comparisons = {
        **web_sqlite.OPERATORS,
        "contains": "Contains",
        "null": "Is null",
        "not_null": "Is not null",
    }
    conditions = "".join(
        "<fieldset><legend>Filter rows</legend>"
        + text_input(f"sqlite_filter_{i}", "Filter column", suggestions="sqlite-fields")
        + _labeled(f"sqlite_compare_{i}", "Comparison", comparisons, {}, "eq")
        + text_input(f"sqlite_value_{i}", "Value")
        + "</fieldset>"
        for i in web_sqlite.FILTERS
    )
    return (
        sources
        + f"<details data-sqlite data-error='{html.escape(html.translated(failure))}'><summary>{html.shown(summary)}</summary>"
        + "<p>Choose a closed database file. Tables use the CSV column map. Binary data, views and generated columns are skipped.</p>"
        + (
            "<p>For PostgreSQL, list the approved columns, then run the query to preview the rows.</p>"
            if remote
            else ""
        )
        + text_input("sqlite_table", table_label, suggestions="sqlite-tables")
        + "<datalist id='sqlite-tables'></datalist><button hidden type='button' data-inspect>List tables</button>"
        + "<output role='status'></output>"
        + "<datalist id='sqlite-fields'></datalist><fieldset><legend>Columns</legend>"
        + text_input("sqlite_columns", columns_label, kind="textarea")
        + "<div data-sqlite-pick></div></fieldset>"
        + _labeled("sqlite_match", "Match conditions", {"all": "All", "any": "Any"}, {}, "all")
        + conditions
        + text_input("sqlite_sort", "Sort by", suggestions="sqlite-fields")
        + _labeled(
            "sqlite_direction", "Sort order", {"asc": "Ascending", "desc": "Descending"}, {}, "asc"
        )
        + text_input("sqlite_limit", "Row limit", kind="number")
        + "<button>Run query</button></details>"
    )


def import_form(
    csrf: str,
    chosen: Mapping[str, str] | None = None,
    metadata: dict[str, object] | None = None,
) -> str:
    """Return the import form. *chosen* fills in the last choices of this browser."""
    chosen = chosen or {}
    match = chosen.get("match", "")
    named = web_sqlite.sources()
    remote = web_postgres.sources()
    fields = (
        _file(
            "catalog",
            "Catalog file",
            ",".join(sorted(IMPORT_SUFFIXES)),
            required=not (named or remote),
        )
        + _BACKGROUND
        + _database_form(named, remote)
        + _select("mode", "Operation", ("merge", "replace"), chosen.get("mode", ""))
        + _labeled(
            "collision",
            "Duplicates",
            {**MODES, "error": "Stop on duplicate numbers"},
            chosen,
            "renumber",
        )
        + "<fieldset><legend>Matching and updates</legend>"
        + "<label>Match by <select name='match'>"
        + "".join(
            f"<option value='{key}'{' selected' if key == match else ''}>"
            f"{html.shown(label)}</option>"
            for key, label in _match_choices(metadata or {}).items()
        )
        + "</select></label>"
        + text_input("rows", "Rows to import, such as 1-20, 25 (blank for all)")
        + text_input(
            "update_fields",
            "Fields to update, such as director, custom:Shelf (blank for all)",
            chosen.get("update_fields", ""),
        )
        + _tick("clear_blank", "Let blank values clear existing ones", chosen)
        + "</fieldset>"
        + _labeled("metadata", "Settings and custom fields of the file", METADATA, chosen, "add")
        + "<fieldset><legend>CSV files</legend>"
        + text_input(
            "delimiter",
            "Separator: Auto, Comma, Semicolon, Tab or one character",
            chosen.get("delimiter", "Auto"),
            suggestions="import_separators",
        )
        + text_input(
            "csv_quote",
            "Quote character, or None",
            chosen.get("csv_quote", '"'),
            suggestions="quotes",
        )
        + text_input(
            "csv_extra_separator",
            "Text between Extras",
            chosen.get("csv_extra_separator", EXTRA_SEPARATOR),
        )
        + text_input(
            "csv_line_break",
            "Text that stands for a line break (blank for none)",
            chosen.get("csv_line_break", ""),
        )
        + _tick("csv_no_headings", "The first row is a movie, not headings", chosen)
        + _labeled("dates", "Dates such as 03/04/2020", DATE_ORDERS, chosen, "auto")
        + text_input(
            "csv_encoding",
            "Encoding, such as auto, utf-8, utf-16 or cp1252",
            chosen.get("csv_encoding", "auto"),
        )
        + presets("columns")
        + suggestion_lists(
            {"import-targets": ["number", *UPDATE_FIELDS, *CustomColumns(metadata or {}).fields]}
        )
        + "<div data-map></div>"
        + text_input(
            "csv_columns",
            "Columns, one per line, such as Film name=title or Place=custom:Shelf "
            "(blank field leaves it out). Without headings, use 1=title, 2=year",
            chosen.get("csv_columns", ""),
            kind="textarea",
        )
        + suggestion_lists(
            {"import_separators": ["Auto", *SEPARATORS, "|"], "quotes": ['"', "'", "`", "None"]}
        )
        + "</fieldset><fieldset><legend>Pictures and Extras</legend>"
        + _labeled("pictures", "Movie pictures", IMPORT_PICTURES, chosen)
        + _labeled("extra_pictures", "Extra pictures", IMPORT_PICTURES, chosen)
        + "<p>Linked pictures can be read only inside the catalog's folder.</p>"
        + _tick("no_extras", "Leave out the Extras of new movies", chosen)
        + _labeled("extras_existing", "Extras of updated movies", EXTRAS_EXISTING, chosen)
        + "</fieldset>"
        + text_input(
            "native_encoding", "Native AMC encoding", chosen.get("native_encoding", "cp1252")
        )
        + text_input(
            "xml_encoding",
            "XML encoding, such as cp1252 (blank for the one in the file)",
            chosen.get("xml_encoding", ""),
        )
        + "<fieldset><legend>Filter uploaded movies</legend>"
        + _labeled(
            "query_from",
            "From",
            {"all": "All uploaded movies", "existing": "Existing movies", "new": "New movies"},
            chosen,
            "all",
        )
        + text_input("query_where", "Advanced search")
        + "<p>Filters apply to merges only. <code>[Year] &gt;= 2000</code></p>"
        + "<button>Run query</button></fieldset>"
        + remember_box()
    )
    return "<p><a href='/manage/import?from=jellyfin'>Import Jellyfin</a></p>" + post_form(
        "/manage/import",
        csrf,
        fields + "<button>Preview import</button>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )


def media_form(csrf: str, chosen: Mapping[str, str] | None = None, root: Path | None = None) -> str:
    """Return the media form. *chosen* fills in the last choices of this browser."""
    chosen = chosen or {}
    folder, note = chosen.get("folder", "."), ""
    if root is not None and folder != "." and not _inside(root, folder):
        note = f"<p role='status'>This folder is gone: {html.escape(folder)}</p>"
        folder = "."
    folders = ["."]
    if root is not None:
        try:
            from itertools import islice

            folders += sorted(
                path.name
                for path in islice(root.iterdir(), 1000)
                if not path.is_symlink() and path.is_dir() and not path.name.startswith(".")
            )
        except OSError:
            pass
    fields = "".join(
        _tick(
            f"fill_{name}",
            label,
            chosen if "fields_shown" in chosen else {f"fill_{key}": "1" for key in STANDARD_FIELDS},
        )
        for name, label in MEDIA_FIELDS.items()
    )
    return note + post_form(
        "/manage/media",
        csrf,
        "<input type='hidden' name='fields_shown' value='1'>"
        "<fieldset><legend>Files</legend>"
        + text_input(
            "folder",
            "Folder relative to the configured media root",
            folder,
            suggestions="media-folders",
        )
        + suggestion_lists({"media-folders": folders})
        + text_input("depth", "Subfolder depth", chosen.get("depth", "0"), kind="number")
        + text_input(
            "extensions",
            "Extensions, separated by commas (blank for common video types)",
            chosen.get("extensions", ""),
        )
        + _labeled("extraction", "Media details", EXTRACTION, chosen, "full")
        + "</fieldset><fieldset><legend>Titles</legend>"
        + _tick("clean_names", "Clean up file names", chosen)
        + "<p><a href='/manage/name-rules'>See or test the replacements</a></p>"
        + _tick("merge_parts", "Join the parts of one movie (CD1, CD2)", chosen)
        + text_input("disk_tag", "Disk mark in the name", chosen.get("disk_tag", DISK_TAGS[0]))
        + "</fieldset><fieldset><legend>Movies</legend>"
        + _labeled("pictures", "Pictures next to the files", MEDIA_PICTURES, chosen)
        + _tick("pictures_as_extras", "Use matching pictures as Extras instead of covers", chosen)
        + _labeled("numbering", "Numbers", NUMBERING, chosen, "next")
        + _labeled("duplicates", "Duplicates", DUPLICATES, chosen, "add")
        + "</fieldset><fieldset><legend>Fields to fill</legend>"
        + fields
        + _labeled("size_unit", "Size unit", SIZE_UNITS, chosen, "B")
        + "</fieldset>"
        + remember_box()
        + "<label><input type='checkbox' name='background' value='1' checked> Scan in background</label>"
        + "<button>Preview media import</button>",
        attributes="class='workflow-form'",
    )


def _inside(root: Path, folder: str) -> bool:
    try:
        path = (root / folder).resolve(strict=True)
        return path.is_dir() and path.is_relative_to(root.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        return False


def media_choices(form: Mapping[str, str]) -> MediaChoices:
    """Read the media form. A form without the field list fills the standard fields."""
    values = {
        **form,
        "recursive": "1",
        "depth": form.get("depth", "0").strip() or "0",
        "extensions": form.get("extensions", "").strip() or "default",
    }
    if "fields_shown" in form:
        values["fields"] = ",".join(name for name in MEDIA_FIELDS if form.get(f"fill_{name}"))
    choices = choices_from_text(values)
    if form.get("pictures_as_extras") == "1":
        if not choices.pictures:
            raise ValueError("Choose how to handle pictures next to the files.")
        return replace(choices, pictures_as_extras=True)
    return choices


def upload_storage(name: str) -> dict[str, Any]:
    """Return the storage arguments for an upload."""
    if name not in UPLOAD_STORAGE.values():
        raise ValueError("Choose how to store the picture.")
    folder = name if name in {"catalog_folder", "pictures_folder"} else None
    return {"embed": name == "embedded", "storage": folder}


def naming_fields(
    metadata: dict[str, object],
    legend: str,
    *,
    folder: bool = False,
    chosen: Mapping[str, str] | None = None,
) -> str:
    chosen = chosen or {}

    def choose(name: str, label: str, choices: dict[str, str], start: str) -> str:
        start = chosen.get(name, start)
        options = "".join(
            f"<option value='{html.escape(key, quote=True)}'{' selected' if key == start else ''}>"
            f"{html.shown(text)}</option>"
            for key, text in choices.items()
        )
        return f"<label>{label} <select name='{name}'>{options}</select></label>"

    prefixes = {key: text for key, text in PREFIXES.items() if folder or key != "export"}
    return (
        f"<fieldset><legend>{legend}</legend>"
        + choose("name_prefix", "Start with", prefixes, "")
        + text_input(
            "prefix_separator", "Separator after the start", chosen.get("prefix_separator", "_")
        )
        + choose("name_movie", "Movie part", html.labels(movie_parts(metadata)), "number")
        + choose("name_extra", "Extra part", EXTRA_PARTS, "number")
        + text_input(
            "extra_separator", "Separator before the Extra part", chosen.get("extra_separator", "_")
        )
        + _tick("leading_zeros", "Add leading zeros to numbers", chosen)
        + "</fieldset>"
    )


def picture_naming(form: dict[str, str]) -> PictureNaming:
    return PictureNaming(
        form.get("name_prefix", ""),
        form.get("name_movie", "number"),
        form.get("name_extra", "number"),
        form.get("prefix_separator", "_"),
        form.get("extra_separator", "_"),
        form.get("leading_zeros") == "1",
    )


EXPORT_PICTURES = {
    "Keep pictures as they are": "",
    **{PICTURE_ACTIONS[key]: key for key in EXPORT_ACTIONS if key != "remove"},
    "Leave pictures out": "remove",
}


def export_pictures(form: dict[str, str], folders: tuple[Path, ...] = ()) -> PictureJob | None:
    """Read the picture choice. Linked files are used only from the allowed folders."""
    choice = EXPORT_PICTURES.get(form.get("pictures", "Keep pictures as they are"))
    if choice is None:
        raise ValueError("Choose a picture action for the export.")
    if not choice or form.get("format") == "html":
        return None
    includes = {label: key for key, label in PICTURE_INCLUDE.items()}
    include = includes.get(form.get("include", PICTURE_INCLUDE["all"]), "")
    sources = {label: key for key, label in PICTURE_SOURCES.items()}
    source = form.get("picture_source", "Any")
    chosen = frozenset(PICTURE_SOURCES) if source == "Any" else frozenset({sources.get(source, "")})
    return PictureJob(choice, chosen, include, inside_only=True, folders=folders)


SQL_DATABASES = ("MySQL or MariaDB", "SQLite or PostgreSQL")
SQL_ACTIONS = (
    "Create tables and add rows",
    "Replace tables and add rows",
    "Add rows",
    "Update existing rows",
)


def sql_layout(form: dict[str, str]) -> SqlLayout | None:
    if form.get("format") != "sql":
        return None
    database = form.get("sql_database", SQL_DATABASES[0])
    action = form.get("sql_action", SQL_ACTIONS[0])
    if database not in SQL_DATABASES or action not in SQL_ACTIONS:
        raise ValueError("Choose a listed SQL option.")
    return sql_layout_from_text(
        form.get("sql_fields", ""),
        movies_table=form.get("sql_table", "movies").strip(),
        extras_table=form.get("sql_extras_table", "extras").strip(),
        extras=form.get("sql_extras", "Yes") != "No",
        drop=action == SQL_ACTIONS[1],
        create=action in SQL_ACTIONS[:2],
        update=action == SQL_ACTIONS[3],
        line_break=form.get("sql_line_break") or None,
        escape_backslashes=database == SQL_DATABASES[0],
        date_format=form.get("sql_date_format", ""),
    )


def export_form(
    csrf: str,
    catalog_query: dict[str, str],
    metadata: dict[str, object] | None = None,
    *,
    numbers: str = "",
    chosen: Mapping[str, str] | None = None,
    saved_templates: dict[str, str] | None = None,
) -> str:
    """Return the export form. *chosen* fills in the last choices of this browser."""
    chosen = chosen or {}

    def select(name: str, label: str, choices: tuple[str, ...]) -> str:
        return _select(name, label, choices, chosen.get(name, ""))

    def text(name: str, label: str, start: str = "", **options: str) -> str:
        return text_input(name, label, chosen.get(name, start), **options)

    hidden = "".join(
        f"<input type='hidden' name='query_{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    fields = (
        hidden
        + presets("export")
        + select("format", "Format", ("json", "xml", "csv", "html", "sql", "amc", "pictures"))
        + "<p>CSV and SQL let you choose the columns. The other formats always have every field "
        "they can hold, so that nothing is lost.</p>"
        + _select("scope", "Movies", SCOPES, "Selected" if numbers else "All")
        + text_input("numbers", "Selected movie numbers, such as 1, 4, 7", numbers)
        + sort_fields(metadata or {}, chosen, first="number")
        + text("encoding", "XML encoding", "utf-8")
        + select("csv_dialect", "CSV format", ("Spreadsheet", "AMC"))
        + "<fieldset><legend>CSV columns (Spreadsheet format)</legend>"
        + text("csv_fields", "Columns in order, such as number, title (blank for all)")
        + text(
            "csv_separator",
            "Separator: Comma, Semicolon, Tab or one character",
            "Comma",
            suggestions="separators",
        )
        + text("csv_quote_character", "Quote character, or None", '"', suggestions="quotes")
        + select("csv_titles", "Title row", ("Yes", "No"))
        + _tick("csv_quote", "Quote every value", chosen)
        + _tick("csv_protect", "Stop spreadsheet formulas", chosen)
        + _tick("csv_extras", "Add the Extras", chosen)
        + text("csv_extra_separator", "Text between Extras", EXTRA_SEPARATOR)
        + text("csv_line_break", "Replace line breaks with (blank to keep them)")
        + "</fieldset>"
        + "<fieldset><legend>SQL</legend>"
        + text("sql_fields", "Columns, such as title, year (blank for all)")
        + text("sql_table", "Movies table", "movies")
        + text("sql_extras_table", "Extras table", "extras")
        + select("sql_database", "Database", SQL_DATABASES)
        + select("sql_extras", "Include Extras", ("Yes", "No"))
        + select("sql_action", "Commands", SQL_ACTIONS)
        + text("sql_date_format", "Date format, such as dd/mm/yyyy (blank for yyyy-mm-dd)")
        + text("sql_line_break", "Replace line breaks with (blank to keep them)")
        + "</fieldset>"
        + "<fieldset><legend>Pictures inside a catalog export (except HTML)</legend>"
        + select("pictures", "Pictures", tuple(EXPORT_PICTURES))
        + select("include", "Which pictures", tuple(PICTURE_INCLUDE.values()))
        + select("picture_source", "Now stored as", ("Any", *PICTURE_SOURCES.values()))
        + "</fieldset>"
        + naming_fields(
            metadata or {}, "File names for a pictures export", folder=True, chosen=chosen
        )
        + "<fieldset><legend>HTML</legend>"
        + _file("template", "Upload an AMC HTML template", ".html,.htm")
        + (
            "<label>Or use a saved template "
            "<select name='saved_template'>"
            "<option value=''>— upload above —</option>"
            + "".join(
                f"<option value='{html.escape(name, quote=True)}'"
                f"{' selected' if chosen and chosen.get('saved_template') == name else ''}>"
                f"{html.escape(name)}</option>"
                for name in (saved_templates or {})
            )
            + "</select></label>"
            if saved_templates
            else ""
        )
        + text("html_source", "Edit catalog template", kind="textarea")
        + _tick("individual", "Create one HTML page per movie", chosen)
        + text("individual_filename", "Movie page filename", "movie-{number}.html")
        + text("individual_source", "Movie page template", kind="textarea")
        + "<p><code>$$ITEM_FILEINDIV</code> · <code>$$ITEM_FORMATTEDTITLE</code></p>"
        + select("html_pictures", "Copy pictures into the ZIP", HTML_PICTURES)
        + text("html_max_width", "Maximum picture width in pixels", kind="number")
        + text("html_max_height", "Maximum picture height in pixels", kind="number")
        + text("html_extra_max_width", "Maximum Extra picture width in pixels", kind="number")
        + text("html_extra_max_height", "Maximum Extra picture height in pixels", kind="number")
        + "<p>Leave both Extra sizes blank to use the movie limits.</p>"
        + "</fieldset>"
        + _CSV_LISTS
        + remember_box()
    )
    return post_form(
        "/manage/export",
        csrf,
        fields
        + "<button>Download export</button><button name='preflight' value='1'>Preview data changes (except HTML, SQL and pictures)</button>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )


def convert_pictures_form(
    csrf: str, metadata: dict[str, object], mark: str = "", numbers: str = ""
) -> str:
    return post_form(
        "/manage/convert-pictures",
        csrf,
        mark
        + text_input("numbers", "Movie numbers, comma-separated (blank for all)", numbers)
        + _select("action", "Action", tuple(PICTURE_ACTIONS.values()))
        + _select("include", "Pictures", tuple(PICTURE_INCLUDE.values()))
        + "<fieldset><legend>Change pictures that are</legend>"
        + "".join(
            f"<label><input type='checkbox' name='source_{key}' value='1' checked> {label}</label>"
            for key, label in PICTURE_SOURCES.items()
        )
        + "</fieldset><fieldset><legend>Size, for resizing</legend>"
        + text_input("max_width", "Maximum width in pixels", kind="number")
        + text_input("max_height", "Maximum height in pixels", kind="number")
        + _select("jpeg", "Convert to JPEG", ("Yes", "No"))
        + "</fieldset>"
        + naming_fields(metadata, "File names, for new names and copies")
        + "<label><input type='checkbox' name='rename' value='1'> "
        "Use these names for copies too</label>"
        + "<p>Existing picture files are never changed or deleted.</p>"
        + "<button name='preflight' value='1'>Preview</button><button>Change pictures</button>",
        attributes="class='workflow-form'",
    )


def picture_job(form: dict[str, str], folders: tuple[Path, ...] = ()) -> PictureJob:
    """Read the form. Linked files are used only from the allowed folders."""
    actions = {label: key for key, label in PICTURE_ACTIONS.items()}
    includes = {label: key for key, label in PICTURE_INCLUDE.items()}
    max_width, max_height = _picture_limits(form)
    action = actions.get(form.get("action", ""), "")
    copies = action in {"catalog_folder", "pictures_folder"} and form.get("rename") == "1"
    return PictureJob(
        action,
        frozenset(key for key in PICTURE_SOURCES if form.get(f"source_{key}") == "1"),
        includes.get(form.get("include", ""), ""),
        max_width=max_width,
        max_height=max_height,
        jpeg=form.get("jpeg", "Yes") != "No",
        inside_only=True,
        folders=folders,
        naming=picture_naming(form) if action == "rename" or copies else None,
    )


def upload_options() -> str:
    """Optional per-upload size limits, applied after any manual crop."""
    return (
        "<details data-upload-options><summary>Picture size and format</summary>"
        + text_input("max_width", "Maximum width in pixels", kind="number")
        + text_input("max_height", "Maximum height in pixels", kind="number")
        + _tick("convert_jpeg", "Convert to JPEG", {})
        + "</details>"
    )


@contextmanager
def upload_options_for(service: CatalogService, form: Mapping[str, str]) -> Iterator[None]:
    """Scope the service's upload settings to this edit under the server write lock."""
    width, height = _picture_limits(form)
    jpeg = form.get("convert_jpeg") == "1"
    if width is None and height is None and not jpeg:
        yield
        return
    job = PictureJob("resize", max_width=width, max_height=height, jpeg=jpeg)
    job.check()
    previous = service.picture_job
    try:
        service.picture_job = job
        yield
    finally:
        service.picture_job = previous


def picture_form(number: int, csrf: str, revision: str) -> str:
    return post_form(
        f"/edit/{number}/picture",
        csrf,
        revision
        + _file("picture", "Picture file", "image/*", required=True)
        + _select("storage", "Picture storage", tuple(UPLOAD_STORAGE))
        + upload_options()
        + "<fieldset><legend>Crop rectangle (optional, in pixels)</legend>"
        + "".join(
            text_input(key, label, kind="number")
            for key, label in (
                ("left", "Left"),
                ("top", "Top"),
                ("width", "Width"),
                ("height", "Height"),
            )
        )
        + "</fieldset><fieldset hidden data-crop-preview><legend>Adjust crop on preview</legend>"
        + "<div class='crop-preview'><img alt='Selected picture preview'>"
        + "<span aria-hidden='true'></span></div>"
        + "".join(
            f"<label>{label} slider <input type='range' data-crop='{key}' min='0' disabled></label>"
            for key, label in (
                ("left", "Left"),
                ("top", "Top"),
                ("width", "Width"),
                ("height", "Height"),
            )
        )
        + "</fieldset><button>Save picture</button>",
        attributes="enctype='multipart/form-data' class='workflow-form' data-picture-form",
    )


def crop_from(values: dict[str, str]) -> tuple[int, int, int, int] | None:
    left, top, width, height = (values.get(key, "") for key in ("left", "top", "width", "height"))
    if not any((left, top, width, height)):
        return None
    if not all((left, top, width, height)):
        raise ValueError("All four crop coordinates are required.")
    return int(left), int(top), int(width), int(height)


def _field_name(text: str) -> str:
    """Read a movie field name. The tag of a custom field keeps its case."""
    text = text.strip()
    if text.casefold().startswith(PREFIX):
        return PREFIX + text[len(PREFIX) :].strip()
    return text.lower().replace(" ", "_")


def parse_columns(text: str) -> dict[str, str] | None:
    """Read ``Header=field`` lines. Blank text keeps the automatic columns."""
    columns = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        header, separator, target = line.rpartition("=")
        if not separator or not header.strip():
            raise ValueError("Enter CSV columns as Header=field, one per line.")
        columns[header.strip()] = _field_name(target)
    return columns or None


def read_catalog(
    upload: Upload,
    options: dict[str, str],
    metadata: dict[str, object] | None = None,
    *,
    progress: Callable[[int], None] | None = None,
) -> Catalog:
    """Read an uploaded catalog. *metadata* has the custom fields that CSV columns can fill."""
    suffix = Path(upload.name).suffix.casefold()
    if suffix in web_sqlite.SUFFIXES:
        upload = Upload(
            "table.csv", web_sqlite.table_csv(upload.data, options.get("sqlite_table", ""), options)
        )
        suffix = ".csv"
        options = {
            **options,
            "csv_quote": '"',
            "csv_encoding": "utf-8",
            "delimiter": "Comma",
            "csv_no_headings": "0",
        }
    if suffix not in IMPORT_SUFFIXES:
        raise ValueError("Choose an AMC, XML, NFO, GCstar, SQLite, CSV, text or JSON file.")
    with tempfile.TemporaryDirectory(prefix="amc-web-import-") as directory:
        path = Path(directory) / f"catalog{suffix}"
        path.write_bytes(upload.data)
        separator = options.get("delimiter", "Comma")
        delimiter = AUTO if separator.strip().casefold() == AUTO else parse_separator(separator)
        csv_format = csv_format_from_text(
            options.get("csv_quote", '"'),
            options.get("csv_extra_separator", ""),
            options.get("csv_line_break", ""),
            options.get("csv_no_headings") != "1",
            options.get("dates", "auto"),
        )
        incoming = load(
            path,
            max_bytes=UPLOAD_LIMIT,
            progress=progress,
            native_encoding=options.get("native_encoding", "cp1252"),
            csv_encoding=options.get("csv_encoding", "utf-8-sig"),
            csv_delimiter=delimiter,
            csv_format=csv_format,
            csv_columns=parse_columns(options.get("csv_columns", "")),
            csv_metadata=metadata,
            xml_encoding=options.get("xml_encoding", "").strip(),
        )
    if count := sum(
        bool(movie.picture) and not movie.extras.get("native_picture_base64") for movie in incoming
    ):
        incoming.notes.append(
            note(
                "Pictures that are only links: {count}. An upload does not bring them.", count=count
            )
        )
    return incoming


def import_plan(
    options: dict[str, str], total: int, fields: tuple[str, ...] = UPDATE_FIELDS
) -> ImportPlan | None:
    """Return the chosen plan, or None when a plain merge does the same."""
    mode = options.get("collision", "renumber")
    match = options.get("match", "number")
    rows = parse_rows(options.get("rows", ""), total)
    extras_new = options.get("no_extras") != "1"
    # Pictures are placed for the rows that a plan uses.
    detailed = rows is not None or not extras_new or bool(_import_pictures(options, ()))
    if mode == "error":
        if match != "number" or rows is not None:
            raise ValueError("Choose what to do with matching movies.")
        if not detailed:
            return None
        mode = "renumber"  # The caller has checked that no number is taken.
    elif mode in {"renumber", "skip", "replace"} and match == "number" and not detailed:
        return None
    names = tuple(
        _field_name(name) for name in options.get("update_fields", "").split(",") if name.strip()
    )
    return ImportPlan(
        mode,
        match,
        rows,
        names or fields,
        options.get("clear_blank") != "1",
        extras_new,
        options.get("extras_existing", "") if mode.startswith("update") else "",
    )


def _import_pictures(options: Mapping[str, str], folders: tuple[Path, ...]) -> ImportPictures:
    return ImportPictures(
        options.get("pictures", ""),
        options.get("extra_pictures", ""),
        inside_only=True,
        folders=folders,
    )


def _filter_uploaded(
    current: Catalog, incoming: Catalog, options: dict[str, str]
) -> dict[str, str]:
    """Intersect the source row range with a local catalog search, preserving source indices."""
    scope = options.get("query_from", "all")
    expression = options.get("query_where", "").strip()
    if scope == "all" and not expression:
        return options
    if scope not in {"all", "existing", "new"} or options.get("mode", "merge") != "merge":
        raise ValueError("Choose a merge to filter uploaded movies.")
    allowed = parse_rows(options.get("rows", ""), len(incoming))
    found = {m.number for m in search_movies(incoming, expression, incoming.metadata)}
    matches = []
    if scope != "all":
        match = ImportPlan(match=options.get("match", "number")).match
        matches = find_matches(current, incoming, match)
    selected = [
        str(i + 1)
        for i, movie in enumerate(incoming)
        if movie.number in found
        and (allowed is None or i in allowed)
        and (scope == "all" or bool(matches[i]) == (scope == "existing"))
    ]
    if not selected:
        raise ValueError("No matching movies.")
    return {**options, "rows": ",".join(selected)}


@dataclass(frozen=True)
class ImportPreview:
    incoming: Catalog
    mode: str
    options: dict[str, Any]
    diff: dict[str, int]


def jellyfin_policy(update: bool) -> dict[str, str]:
    # Match stable server IDs and keep local ratings, comments, checks and loans.
    return {
        "match": "source",
        "collision": "update_add" if update else "skip",
        "update_fields": (
            "title,original_title,description,year,length,category,country,"
            "certification,rating,date,date_watched,file_path,director,actors,"
            "producer,composer,writer,url,video_format,resolution,languages,"
            "subtitles,audio_format,picture"
        ),
    }


def background_import(service: CatalogService, upload: Upload | None, job: Scan) -> ImportPreview:
    """Read into a private candidate. Only the polling request can stage it."""
    form = job.form
    alias = form.get("sqlite_source", "")
    source: Upload | Catalog
    if form.get("import_from") == "jellyfin":
        source = read_jellyfin(posters=form.get("posters") == "1", job=job)
        policy = jellyfin_policy(form.get("update") == "1")
    else:
        policy = form

        def rows(done: int, total: int, name: str) -> None:
            job.update(done, total, "", "query")

        if alias or (upload and Path(upload.name).suffix.casefold() in web_sqlite.SUFFIXES):
            rows(0, 0, "")
            if alias.startswith(web_postgres.PREFIX):
                data = web_postgres.table_csv(alias, form, cancel=job.cancel, progress=rows)
            else:
                snapshot = upload.data if upload else web_sqlite.read_source(alias)
                data = web_sqlite.table_csv(
                    snapshot, form.get("sqlite_table", ""), form, cancel=job.cancel, progress=rows
                )
            source = Upload("source.csv", data)
            policy = dict(
                form, csv_quote='"', csv_encoding="utf-8", delimiter="Comma", csv_no_headings="0"
            )
        elif upload:
            source = upload
        else:
            raise ValueError("Choose a catalog file.")
    job.update(0, 0, "")
    return ImportPreview(*preview_catalog_import(service, source, policy, job=job))


def preview_catalog_import(
    service: CatalogService,
    upload: Upload | Catalog,
    options: dict[str, str],
    *,
    job: Scan | None = None,
) -> tuple[Catalog, str, dict[str, Any], dict[str, int]]:
    current, path = service.catalog, service.path

    def reading(count: int) -> None:
        if job:
            job.update(count, 0, "", "read")

    source = (
        upload
        if isinstance(upload, Catalog)
        else read_catalog(upload, options, current.metadata, progress=reading if job else None)
    )
    if job:
        job.update(0, len(source), "", "prepare")
    incoming = service.for_review(source)
    if job:
        job.update(len(source), len(source), "", "prepare")
    options = _filter_uploaded(current, incoming, options)
    mode = options.get("mode", "merge")
    pictures = _import_pictures(options, service.picture_folders)
    policies: dict[str, Any] = {
        "collision": options.get("collision", "renumber"),
        "metadata": options.get("metadata", "add"),
    }
    if mode == "merge":

        def copies() -> Iterator[Movie]:
            for index, movie in enumerate(current):
                if job:
                    job.update(index, len(current), "", "compare")
                yield Movie.from_dict(movie.to_dict())

        candidate = Catalog(copies(), metadata=current.metadata)
        if job:
            job.update(0, 0, "", "compare")
        if options.get("collision") == "error":
            reject_collisions(current, incoming)
        plan = import_plan(options, len(incoming), update_fields(current, incoming))
        if plan is None:
            processed = merge_catalog(candidate, incoming, **policies, path=path)
        else:
            mode = "import"
            policies = {"plan": plan, "metadata": policies["metadata"]}
            processed = apply_plan(candidate, incoming, **policies, path=path)
    elif mode == "replace":
        if (
            filled_columns(incoming, current.metadata)
            and not {"native", "amc_xml"} & incoming.metadata.keys()
        ):
            # A file of another program has values for custom fields, but not their definitions.
            incoming.metadata.update(
                (key, current.metadata[key])
                for key in ("native", "amc_xml")
                if key in current.metadata
            )
        candidate = replacement(incoming, path)
        processed = len(incoming)
    else:
        raise ValueError("Choose merge or replace.")
    if pictures:
        policies["pictures"] = pictures
    if job:
        job.checkpoint()
    before = {movie.number: movie for movie in current}
    after = {movie.number: movie for movie in candidate}
    diff = {
        "incoming": len(incoming),
        "processed": processed,
        "added": len(after.keys() - before.keys()),
        "removed": len(before.keys() - after.keys()),
        "changed": sum(before[number] != after[number] for number in before.keys() & after.keys()),
        "total": len(candidate),
    }
    return incoming, mode, policies, diff


def apply_catalog_import(
    service: CatalogService, action: str, incoming: Catalog, policy: dict[str, Any]
) -> tuple[int, PictureResult]:
    """Apply a previewed import. Return the number of movies, and pictures with problems."""
    if action == "merge":
        return service.merge(incoming, **policy), PictureResult()
    if action == "import":
        return service.import_with_pictures(incoming, **{"pictures": ImportPictures(), **policy})
    return len(incoming), service.replace_with_import(incoming, policy.get("pictures"))


def discover_movies(
    root: Path,
    form: Mapping[str, str],
    rules: Iterable[FilenameRule] = STANDARD_RULES,
    metadata: dict[str, object] | None = None,
    *,
    checkpoint: Callable[[], None] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[Movie]:
    choices = media_choices(form)
    root = root.resolve(strict=True)
    folder = form.get("folder", ".")
    if not _inside(root, folder):
        raise ValueError("Choose a folder inside the configured media root.")
    paths = discover_media(
        [(root / folder).resolve(strict=True)],
        max_depth=choices.depth,
        extensions=parse_extensions(choices.extensions),
        max_files=1000,
        checkpoint=checkpoint,
    )
    files, movies = [], []
    for index, path in enumerate(paths):
        if progress:
            progress(index, len(paths), path.name)
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError("A media path leaves the configured root.")
        files.append(resolved)
        movies.append(movie_from_media(resolved, extraction=choices.extraction, media_root=root))
    if progress:
        progress(len(paths), len(paths), "")
    result = finished_movies(files, movies, choices, rules, metadata)
    if checkpoint:
        checkpoint()
    check_media_pictures(result, root)
    return result


def check_media_pictures(movies: Iterable[Movie], root: Path) -> None:
    """Check links again on apply because files may have moved since preview."""
    root = root.resolve(strict=True)
    for movie in movies:
        if not movie.picture:
            continue
        try:
            path = Path(movie.picture).resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise ValueError("A media picture is unavailable.") from error
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("A picture path leaves the configured root.")


def csv_layout(form: dict[str, str]) -> CsvLayout | None:
    """Return the chosen columns, or None for the standard layout."""
    text = form.get("csv_fields", "")
    separator = form.get("csv_separator", "Comma")
    titles = form.get("csv_titles", "Yes") != "No"
    quote_all = form.get("csv_quote") == "1"
    protect = form.get("csv_protect") == "1"
    line_break = form.get("csv_line_break") or None
    quote = form.get("csv_quote_character", '"')
    extras = form.get("csv_extras") == "1"
    if form.get("format") != "csv" or (
        not text.strip()
        and separator == "Comma"
        and titles
        and not quote_all
        and not protect
        and not extras
        and quote.strip() == '"'
        and line_break is None
    ):
        return None
    return layout_from_text(
        text,
        separator=separator,
        titles=titles,
        quote_all=quote_all,
        protect_formulas=protect,
        line_break=line_break,
        quote=quote,
        extras=extras,
        extra_separator=form.get("csv_extra_separator", ""),
    )


def _pictures_zip(
    service: CatalogService, form: dict[str, str], movies: list[Movie] | None
) -> tuple[str, str, bytes]:
    includes = {label: key for key, label in PICTURE_INCLUDE.items()}
    with tempfile.TemporaryDirectory(prefix="amc-web-pictures-") as directory:
        folder = Path(directory) / service.path.stem
        folder.mkdir()
        result = service.export_pictures(
            folder,
            [movie.number for movie in (service.catalog if movies is None else movies)],
            naming=picture_naming(form),
            include=includes.get(form.get("include", PICTURE_INCLUDE["all"]), ""),
            inside_only=True,
        )
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zipped:
            for path in sorted(folder.iterdir()):
                zipped.write(path, path.name)
            if result.problems:
                zipped.writestr("picture-problems.txt", "\n".join(result.problems) + "\n")
        return "pictures.zip", "application/zip", archive.getvalue()


HTML_PICTURES = ("No", "Movie pictures", "Movie and Extra pictures")
# Used when pictures are wanted and no template was uploaded.
_PICTURE_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Movie Catalog</title>
<style>body{font-family:sans-serif;margin:2rem}
article{display:flex;gap:1rem;border-top:1px solid #ccc;padding:1rem 0;break-inside:avoid}
article>div:first-child{flex:0 0 150px}img{max-width:150px;height:auto}h2{margin:0 0 .5rem}</style>
</head><body><h1>Movie Catalog</h1>
$$ITEM_BEGIN<article><div>$$ITEM_PICTURE</div><div><h2>$$ITEM_NUMBER. $$ITEM_FORMATTEDTITLE</h2>
<p>$$ITEM_YEAR $$ITEM_DIRECTOR</p><p>$$ITEM_DESCRIPTION</p>$$ITEM_EXTRA_BEGIN<p>$$ITEM_EXTRA_PICTURE
$$ITEM_EXTRA_TITLE</p>$$ITEM_EXTRA_END</div></article>
$$ITEM_END</body></html>
"""


def export_order(form: Mapping[str, str], metadata: dict[str, object]) -> dict[str, Any]:
    """Return the sort arguments of an export. A form without a sort field uses numbers."""
    keys = sort_keys({"sort": "number", **form}, metadata)
    return {"sort_by": keys or None, "sort_reverse": not keys and form.get("descending") == "1"}


def _write_html(
    service: CatalogService,
    form: dict[str, str],
    target: Path,
    movies: list[Movie] | None,
    template: Upload | None,
    pictures: str,
) -> list[str]:
    """Fill the uploaded or built-in template. Return the pictures that were skipped."""
    source = target.with_name("input-template.html")
    individual = None
    pattern = "movie-{number}.html"
    if form.get("individual") == "1":
        pattern = form.get("individual_filename", pattern)
        if not re.fullmatch(
            r"[a-zA-Z0-9_-]{0,48}\{number(?::0[1-9]d)?\}[a-zA-Z0-9_-]{0,24}\.html?", pattern
        ):
            raise ValueError("Use a filename such as movie-{number}.html.")
        individual = target.with_name("input-movie.html")
        individual.write_text(
            form.get("individual_source")
            or (
                "<!doctype html><meta charset='utf-8'><h1>$$ITEM_FORMATTEDTITLE</h1>"
                "<p>$$ITEM_YEAR · $$ITEM_DIRECTOR</p><p>$$ITEM_DESCRIPTION</p>"
            ),
            encoding="utf-8",
        )
    page = _PICTURE_PAGE
    if individual:
        page = page.replace(
            "$$ITEM_FORMATTEDTITLE", '<a href="$$ITEM_FILEINDIV">$$ITEM_FORMATTEDTITLE</a>'
        )
    source.write_bytes(template.data if template else page.encode())
    problems: list[str] = []
    max_width, max_height = _picture_limits(form, "html_")
    extra_limits = _picture_limits(form, "html_extra_")
    service.export_html_template(
        target,
        full_template=source,
        individual_template=individual,
        individual_filename=pattern,
        line_break=html_separator(form.get("html_breaks", "")),
        movies=movies,
        **export_order(form, service.catalog.metadata),
        copy_pictures=pictures != "No",
        extra_pictures=pictures == "Movie and Extra pictures",
        picture_problems=problems,
        max_width=max_width,
        max_height=max_height,
        extra_limits=extra_limits if extra_limits != (None, None) else None,
        unresized=problems,
    )
    source.unlink()
    if individual:
        individual.unlink()
    return problems


def export_bytes(
    service: CatalogService,
    form: dict[str, str],
    *,
    movies: list[Movie] | None,
    template: Upload | None,
) -> tuple[str, str, bytes]:
    kind = form.get("format", "")
    if kind == "pictures":
        return _pictures_zip(service, form, movies)
    formats = {
        "json": "application/json",
        "xml": "application/xml",
        "csv": "text/csv",
        "html": "text/html",
        "sql": "application/sql",
        "amc": "application/octet-stream",
    }
    if kind not in formats:
        raise ValueError("Choose JSON, XML, CSV, HTML, SQL, AMC, or pictures.")
    with tempfile.TemporaryDirectory(prefix="amc-web-export-") as directory:
        root = Path(directory)
        target = root / f"catalog.{kind}"
        problems: list[str] = []
        html_pictures = form.get("html_pictures", "No") if kind == "html" else "No"
        if html_pictures not in HTML_PICTURES:
            raise ValueError("Choose which pictures to copy with the page.")
        if (
            kind == "html"
            and html_pictures != "Movie and Extra pictures"
            and _picture_limits(form, "html_extra_") != (None, None)
        ):
            raise ValueError("Choose movie and Extra pictures to set a separate Extra size.")
        if (
            kind == "html"
            and html_pictures == "No"
            and _picture_limits(form, "html_") != (None, None)
        ):
            raise ValueError("Choose pictures to copy before setting their size.")
        if template is not None and kind != "html":
            raise ValueError("AMC templates can only be used with HTML export.")
        if kind == "html" and form.get("html_source", "").strip():
            template = Upload("catalog.html", form["html_source"].encode())
        if (
            template is not None
            or html_pictures != "No"
            or (kind == "html" and form.get("individual") == "1")
        ):
            problems = _write_html(service, form, target, movies, template, html_pictures)
        else:
            pictures = service.export(
                target,
                format=kind,
                movies=movies,
                **export_order(form, service.catalog.metadata),
                xml_encoding=form.get("encoding", "utf-8") if kind == "xml" else "utf-8",
                csv_amc_compatible=kind == "csv" and form.get("csv_dialect") == "AMC",
                csv_layout=csv_layout(form),
                sql_layout=sql_layout(form),
                pictures=export_pictures(form),
            )
            if pictures is not None:
                problems = pictures.problems
        if problems:
            report = "\n".join(problems) + "\n"
            (root / "picture-problems.txt").write_text(report, encoding="utf-8")
        files = sorted(path for path in root.rglob("*") if path.is_file())
        if len(files) == 1 and files[0] == target:
            return target.name, formats[kind], target.read_bytes()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for path in files:
                zipped.write(path, path.relative_to(root))
        return f"catalog-{kind}.zip", "application/zip", archive.getvalue()


def backup_path(service: CatalogService, name: str) -> Path:
    if not SAFE_NAME.fullmatch(name):
        raise ValueError(
            "Use a backup name containing letters, digits, dots, underscores or hyphens."
        )
    root = service.path.parent / f".{service.path.name}-backups"
    path = root / f"{name}{service.path.suffix}"
    older = root / f"{name}.json"  # Older versions gave every backup this ending.
    if older.is_file() and not path.exists():
        path = older
    if root.resolve().parent != service.path.parent.resolve() or path.is_symlink():
        raise ValueError("Backup must be a regular file in the catalog backup directory.")
    return path


def backup_names(service: CatalogService) -> list[str]:
    root = backup_path(service, "backup").parent
    found = {*root.glob("*.json"), *root.glob(f"*{service.path.suffix}")}
    return sorted(
        {
            path.stem
            for path in found
            if path.is_file() and not path.is_symlink() and SAFE_NAME.fullmatch(path.stem)
        }
    )


def backup_form(service: CatalogService, csrf: str) -> str:
    from .web_backups import backups_page

    return backups_page(service, csrf)
