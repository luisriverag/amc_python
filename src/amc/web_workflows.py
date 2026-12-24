"""Browser workflow forms and bounded staging helpers."""

from __future__ import annotations

import html
import io
import re
import tempfile
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

from .application import CatalogService
from .catalog import Catalog
from .csv_custom import PREFIX, filled_columns
from .csv_export import CsvLayout, layout_from_text
from .csv_format import EXTRA_SEPARATOR, SEPARATORS, csv_format_from_text, parse_separator
from .import_plan import MATCH_KEYS, UPDATE_FIELDS, ImportPlan, apply_plan, update_fields
from .media import DEFAULT_MEDIA_EXTENSIONS, discover_media, merge_media_parts, movie_from_media
from .model import Movie
from .picture_names import EXTRA_PARTS, PREFIXES, PictureNaming, movie_parts
from .picture_tools import ACTIONS as PICTURE_ACTIONS
from .picture_tools import EXPORT_ACTIONS, PictureJob
from .picture_tools import INCLUDE as PICTURE_INCLUDE
from .picture_tools import SOURCES as PICTURE_SOURCES
from .sql_export import SqlLayout, sql_layout_from_text
from .storage import load
from .web_edit import post_form, suggestion_lists, text_input
from .web_remember import remember_box
from .web_template import preview_template as preview_template
from .web_tools import SCOPES, UPLOAD_STORAGE, sort_fields, sort_keys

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
        f"<option{' selected' if value == chosen else ''}>{html.escape(value)}</option>"
        for value in choices
    )
    return f"<label>{label} <select name='{name}'>{options}</select></label>"


def _tick(name: str, label: str, chosen: Mapping[str, str]) -> str:
    checked = " checked" if chosen.get(name) == "1" else ""
    return f"<label><input type='checkbox' name='{name}' value='1'{checked}> {label}</label>"


def _file(name: str, label: str, accept: str, *, required: bool = False) -> str:
    return f"<label>{label} <input type='file' name='{name}' accept='{accept}'{' required' if required else ''}></label>"


_CSV_LISTS = suggestion_lists({"separators": [*SEPARATORS, "|"], "quotes": ['"', "'", "`", "None"]})


def import_form(csrf: str, chosen: Mapping[str, str] | None = None) -> str:
    """Return the import form. *chosen* fills in the last choices of this browser."""
    chosen = chosen or {}
    match = chosen.get("match", "")
    fields = (
        _file("catalog", "Catalog file", ".amc,.xml,.csv,.json", required=True)
        + _select("mode", "Operation", ("merge", "replace"), chosen.get("mode", ""))
        + _select(
            "collision",
            "Movie number collisions",
            ("renumber", "error", "skip", "replace", "update", "update_add"),
            chosen.get("collision", ""),
        )
        + "<fieldset><legend>Matching and updates</legend>"
        + "<label>Match by <select name='match'>"
        + "".join(
            f"<option value='{key}'{' selected' if key == match else ''}>{label}</option>"
            for key, label in MATCH_KEYS.items()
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
        + _select(
            "metadata",
            "Metadata conflicts",
            ("error", "keep", "replace", "namespace"),
            chosen.get("metadata", ""),
        )
        + "<fieldset><legend>CSV files</legend>"
        + text_input(
            "delimiter",
            "Separator: Comma, Semicolon, Tab or one character",
            chosen.get("delimiter", "Comma"),
            suggestions="separators",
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
        + text_input("csv_encoding", "Encoding", chosen.get("csv_encoding", "utf-8-sig"))
        + text_input(
            "csv_columns",
            "Columns, one per line, such as Film name=title or Place=custom:Shelf "
            "(blank field leaves it out)",
            chosen.get("csv_columns", ""),
            kind="textarea",
        )
        + _CSV_LISTS
        + "</fieldset>"
        + text_input(
            "native_encoding", "Native AMC encoding", chosen.get("native_encoding", "cp1252")
        )
        + remember_box()
    )
    return post_form(
        "/manage/import",
        csrf,
        fields + "<button>Preview import</button>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )


def media_form(csrf: str) -> str:
    return post_form(
        "/manage/media",
        csrf,
        text_input("folder", "Folder relative to the configured media root", ".")
        + text_input("depth", "Subfolder depth", "0", kind="number")
        + text_input("extensions", "Extensions (comma-separated)")
        + _select("extraction", "Metadata extraction", ("full", "defer", "skip"))
        + "<label><input type='checkbox' name='merge_parts' value='1'> Merge multipart media</label>"
        + "<button>Preview media import</button>",
        attributes="class='workflow-form'",
    )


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
            f"{html.escape(text)}</option>"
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
        + choose("name_movie", "Movie part", movie_parts(metadata), "number")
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


def export_pictures(form: dict[str, str]) -> PictureJob | None:
    """Read the picture choice. Linked files are used only from the catalog folder."""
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
    return PictureJob(choice, chosen, include, inside_only=True)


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
        + _file("template", "Optional AMC HTML template", ".html,.htm")
        + select("html_pictures", "Copy pictures into the ZIP", HTML_PICTURES)
        + text("html_max_width", "Maximum picture width in pixels", kind="number")
        + text("html_max_height", "Maximum picture height in pixels", kind="number")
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


def convert_pictures_form(csrf: str, metadata: dict[str, object]) -> str:
    return post_form(
        "/manage/convert-pictures",
        csrf,
        text_input("numbers", "Movie numbers, comma-separated (blank for all)")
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


def _picture_limits(form: dict[str, str], prefix: str = "") -> tuple[int | None, int | None]:
    """Read the maximum width and height. A blank field means no limit."""
    sides = [form.get(f"{prefix}{name}", "").strip() for name in ("max_width", "max_height")]
    if any(side and not (side.isdecimal() and len(side) < 9) for side in sides):
        raise ValueError("Enter picture sizes as whole numbers.")
    width, height = (int(side) if side else None for side in sides)
    return width, height


def picture_job(form: dict[str, str]) -> PictureJob:
    """Read the form. Linked files are used only from inside the catalog folder."""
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
        naming=picture_naming(form) if action == "rename" or copies else None,
    )


def picture_form(number: int, csrf: str, revision: str) -> str:
    return post_form(
        f"/edit/{number}/picture",
        csrf,
        revision
        + _file("picture", "Picture file", "image/*", required=True)
        + _select("storage", "Picture storage", tuple(UPLOAD_STORAGE))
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
    upload: Upload, options: dict[str, str], metadata: dict[str, object] | None = None
) -> Catalog:
    """Read an uploaded catalog. *metadata* has the custom fields that CSV columns can fill."""
    suffix = Path(upload.name).suffix.casefold()
    if suffix not in {".amc", ".xml", ".csv", ".json"}:
        raise ValueError("Choose an AMC, XML, CSV, or JSON catalog.")
    with tempfile.TemporaryDirectory(prefix="amc-web-import-") as directory:
        path = Path(directory) / f"catalog{suffix}"
        path.write_bytes(upload.data)
        delimiter = parse_separator(options.get("delimiter", "Comma"))
        csv_format = csv_format_from_text(
            options.get("csv_quote", '"'),
            options.get("csv_extra_separator", ""),
            options.get("csv_line_break", ""),
        )
        return load(
            path,
            max_bytes=UPLOAD_LIMIT,
            native_encoding=options.get("native_encoding", "cp1252"),
            csv_encoding=options.get("csv_encoding", "utf-8-sig"),
            csv_delimiter=delimiter,
            csv_format=csv_format,
            csv_columns=parse_columns(options.get("csv_columns", "")),
            csv_metadata=metadata,
        )


def parse_rows(text: str, total: int) -> frozenset[int] | None:
    """Read one-based rows such as ``1-20, 25`` as positions. Blank means all."""
    if not text.strip():
        return None
    rows: set[int] = set()
    for part in text.split(","):
        match = re.fullmatch(r"\s*([0-9]{1,9})(?:\s*-\s*([0-9]{1,9}))?\s*", part, re.ASCII)
        if match is None:
            raise ValueError("Enter rows such as 1-20, 25.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise ValueError(f"The file has rows 1 to {total}.")
        rows.update(range(first - 1, last))
    return frozenset(rows)


def import_plan(
    options: dict[str, str], total: int, fields: tuple[str, ...] = UPDATE_FIELDS
) -> ImportPlan | None:
    """Return the chosen plan, or None when a plain merge does the same."""
    mode = options.get("collision", "renumber")
    match = options.get("match", "number")
    rows = parse_rows(options.get("rows", ""), total)
    if mode == "error" or (mode in {"renumber", "skip", "replace"} and match == "number"):
        if mode == "error" and match != "number":
            raise ValueError("Choose what to do with matching movies.")
        if rows is None:
            return None
        if mode == "error":
            raise ValueError("Choose what to do with matching movies.")
    names = tuple(
        _field_name(name) for name in options.get("update_fields", "").split(",") if name.strip()
    )
    return ImportPlan(mode, match, rows, names or fields, options.get("clear_blank") != "1")


def preview_catalog_import(
    current: Catalog, upload: Upload, options: dict[str, str]
) -> tuple[Catalog, str, dict[str, Any], dict[str, int]]:
    incoming = read_catalog(upload, options, current.metadata)
    mode = options.get("mode", "merge")
    policies: dict[str, Any] = {
        "collision": options.get("collision", "renumber"),
        "metadata": options.get("metadata", "error"),
    }
    if mode == "merge":
        candidate = Catalog(
            (Movie.from_dict(movie.to_dict()) for movie in current), metadata=current.metadata
        )
        plan = import_plan(options, len(incoming), update_fields(current, incoming))
        if plan is None:
            processed = candidate.merge(incoming, **policies)
        else:
            mode = "import"
            policies = {"plan": plan, "metadata": policies["metadata"]}
            processed = apply_plan(candidate, incoming, **policies)
    elif mode == "replace":
        if (
            filled_columns(incoming, current.metadata)
            and Path(upload.name).suffix.lower() == ".csv"
        ):
            # A CSV file has values for custom fields, but not their definitions.
            incoming.metadata.update(
                (key, current.metadata[key])
                for key in ("native", "amc_xml")
                if key in current.metadata
            )
        candidate = incoming
        processed = len(incoming)
    else:
        raise ValueError("Choose merge or replace.")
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


def discover_movies(root: Path, form: dict[str, str]) -> list[Movie]:
    root = root.resolve(strict=True)
    folder = (root / form.get("folder", ".")).resolve(strict=True)
    if not folder.is_relative_to(root) or not folder.is_dir():
        raise ValueError("Choose a folder inside the configured media root.")
    depth = int(form.get("depth", "0"))
    if not 0 <= depth <= 32:
        raise ValueError("Choose a folder depth between 0 and 32.")
    extensions = {item.strip() for item in form.get("extensions", "").split(",") if item.strip()}
    paths = discover_media(
        [folder], max_depth=depth, extensions=extensions or DEFAULT_MEDIA_EXTENSIONS, max_files=1000
    )
    entries = []
    for path in paths:
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError("A media path leaves the configured root.")
        entries.append(
            (resolved, movie_from_media(resolved, extraction=form.get("extraction", "full")))
        )
    return (
        merge_media_parts(entries)
        if form.get("merge_parts") == "1"
        else [movie for _, movie in entries]
    )


def csv_layout(form: dict[str, str]) -> CsvLayout | None:
    """Return the chosen columns, or None for the standard layout."""
    text = form.get("csv_fields", "")
    separator = form.get("csv_separator", "Comma")
    titles = form.get("csv_titles", "Yes") != "No"
    quote_all = form.get("csv_quote") == "1"
    line_break = form.get("csv_line_break") or None
    quote = form.get("csv_quote_character", '"')
    extras = form.get("csv_extras") == "1"
    if form.get("format") != "csv" or (
        not text.strip()
        and separator == "Comma"
        and titles
        and not quote_all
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
    source.write_bytes(template.data if template else _PICTURE_PAGE.encode())
    problems: list[str] = []
    max_width, max_height = _picture_limits(form, "html_")
    service.export_html_template(
        target,
        full_template=source,
        movies=movies,
        **export_order(form, service.catalog.metadata),
        copy_pictures=pictures != "No",
        extra_pictures=pictures == "Movie and Extra pictures",
        picture_problems=problems,
        max_width=max_width,
        max_height=max_height,
        unresized=problems,
    )
    source.unlink()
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
        if kind == "html" and html_pictures == "No" and any(_picture_limits(form, "html_")):
            raise ValueError("Choose pictures to copy before setting their size.")
        if template is not None and kind != "html":
            raise ValueError("AMC templates can only be used with HTML export.")
        if template is not None or html_pictures != "No":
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
    path = root / f"{name}.json"
    if root.resolve().parent != service.path.parent.resolve() or path.is_symlink():
        raise ValueError("Backup must be a regular file in the catalog backup directory.")
    return path


def backup_names(service: CatalogService) -> list[str]:
    root = backup_path(service, "backup").parent
    return [
        path.stem
        for path in sorted(root.glob("*.json"))
        if path.is_file() and not path.is_symlink() and SAFE_NAME.fullmatch(path.stem)
    ]


def backup_form(service: CatalogService, csrf: str) -> str:
    create = post_form(
        "/manage/backup", csrf, text_input("name", "Backup name") + "<button>Create backup</button>"
    )
    rows = []
    for name in backup_names(service):
        rows.append(
            post_form(
                "/manage/restore",
                csrf,
                f"<input type='hidden' name='name' value='{name}'>"
                f"<p>{html.escape(name)}</p><label><input type='checkbox' name='confirm' value='yes' required> "
                "Replace current catalog with this backup</label><button>Restore</button>",
            )
        )
    return create + "<h2>Saved backups</h2>" + ("".join(rows) if rows else "<p>No backups yet.</p>")
