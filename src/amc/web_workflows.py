"""Browser workflow forms and bounded staging helpers."""

from __future__ import annotations

import html
import io
import re
import tempfile
import zipfile
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

from .application import CatalogService
from .catalog import Catalog
from .csv_export import SEPARATORS, CsvLayout, layout_from_text
from .import_plan import MATCH_KEYS, UPDATE_FIELDS, ImportPlan, apply_plan
from .media import DEFAULT_MEDIA_EXTENSIONS, discover_media, merge_media_parts, movie_from_media
from .model import Movie
from .picture_names import EXTRA_PARTS, PREFIXES, PictureNaming, movie_parts
from .picture_tools import ACTIONS as PICTURE_ACTIONS
from .picture_tools import EXPORT_ACTIONS, PictureJob
from .picture_tools import INCLUDE as PICTURE_INCLUDE
from .picture_tools import SOURCES as PICTURE_SOURCES
from .sql_export import SqlLayout, sql_layout_from_text
from .storage import load
from .web_edit import post_form, text_input
from .web_tools import SCOPES, SORT_LABELS, UPLOAD_STORAGE, _choice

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


def _file(name: str, label: str, accept: str, *, required: bool = False) -> str:
    return f"<label>{label} <input type='file' name='{name}' accept='{accept}'{' required' if required else ''}></label>"


def import_form(csrf: str) -> str:
    fields = (
        _file("catalog", "Catalog file", ".amc,.xml,.csv,.json", required=True)
        + _select("mode", "Operation", ("merge", "replace"))
        + _select(
            "collision",
            "Movie number collisions",
            ("renumber", "error", "skip", "replace", "update", "update_add"),
        )
        + "<fieldset><legend>Matching and updates</legend>"
        + "<label>Match by <select name='match'>"
        + "".join(f"<option value='{key}'>{label}</option>" for key, label in MATCH_KEYS.items())
        + "</select></label>"
        + text_input("rows", "Rows to import, such as 1-20, 25 (blank for all)")
        + text_input("update_fields", "Fields to update, such as director, country (blank for all)")
        + "<label><input type='checkbox' name='clear_blank' value='1'> "
        "Let blank values clear existing ones</label></fieldset>"
        + _select("metadata", "Metadata conflicts", ("error", "keep", "replace", "namespace"))
        + _select("delimiter", "CSV separator", ("Comma", "Semicolon", "Tab"))
        + text_input("csv_encoding", "CSV encoding", "utf-8-sig")
        + text_input(
            "csv_columns",
            "CSV columns, one per line, such as Film name=title (blank field leaves it out)",
            kind="textarea",
        )
        + text_input("native_encoding", "Native AMC encoding", "cp1252")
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


def naming_fields(metadata: dict[str, object], legend: str, *, folder: bool = False) -> str:
    def choose(name: str, label: str, choices: dict[str, str], start: str) -> str:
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
        + text_input("prefix_separator", "Separator after the start", "_")
        + choose("name_movie", "Movie part", movie_parts(metadata), "number")
        + choose("name_extra", "Extra part", EXTRA_PARTS, "number")
        + text_input("extra_separator", "Separator before the Extra part", "_")
        + "<label><input type='checkbox' name='leading_zeros' value='1'> "
        "Add leading zeros to numbers</label></fieldset>"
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
    )


def export_form(
    csrf: str,
    catalog_query: dict[str, str],
    metadata: dict[str, object] | None = None,
    *,
    numbers: str = "",
) -> str:
    hidden = "".join(
        f"<input type='hidden' name='query_{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    fields = (
        hidden
        + _select("format", "Format", ("json", "xml", "csv", "html", "sql", "amc", "pictures"))
        + _select("scope", "Movies", SCOPES, "Selected" if numbers else "All")
        + text_input("numbers", "Selected movie numbers, such as 1, 4, 7", numbers)
        + _choice("sort", "Sort by", SORT_LABELS, "number")
        + "<label><input type='checkbox' name='descending' value='1'> Descending order</label>"
        + text_input("encoding", "XML encoding", "utf-8")
        + _select("csv_dialect", "CSV format", ("Spreadsheet", "AMC"))
        + "<fieldset><legend>CSV columns (Spreadsheet format)</legend>"
        + text_input("csv_fields", "Columns in order, such as number, title (blank for all)")
        + _select("csv_separator", "Separator", tuple(SEPARATORS))
        + _select("csv_titles", "Title row", ("Yes", "No"))
        + "<label><input type='checkbox' name='csv_quote' value='1'> Quote every value</label>"
        + text_input("csv_line_break", "Replace line breaks with (blank to keep them)")
        + "</fieldset>"
        + "<fieldset><legend>SQL</legend>"
        + text_input("sql_fields", "Columns, such as title, year (blank for all)")
        + text_input("sql_table", "Movies table", "movies")
        + text_input("sql_extras_table", "Extras table", "extras")
        + _select("sql_database", "Database", SQL_DATABASES)
        + _select("sql_extras", "Include Extras", ("Yes", "No"))
        + _select("sql_action", "Commands", SQL_ACTIONS)
        + text_input("sql_line_break", "Replace line breaks with (blank to keep them)")
        + "</fieldset>"
        + "<fieldset><legend>Pictures inside a catalog export (except HTML)</legend>"
        + _select("pictures", "Pictures", tuple(EXPORT_PICTURES))
        + _select("include", "Which pictures", tuple(PICTURE_INCLUDE.values()))
        + _select("picture_source", "Now stored as", ("Any", *PICTURE_SOURCES.values()))
        + "</fieldset>"
        + naming_fields(metadata or {}, "File names for a pictures export", folder=True)
        + "<fieldset><legend>HTML</legend>"
        + _file("template", "Optional AMC HTML template", ".html,.htm")
        + _select("html_pictures", "Copy pictures into the ZIP", HTML_PICTURES)
        + "</fieldset>"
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


def picture_job(form: dict[str, str]) -> PictureJob:
    """Read the form. Linked files are used only from inside the catalog folder."""
    actions = {label: key for key, label in PICTURE_ACTIONS.items()}
    includes = {label: key for key, label in PICTURE_INCLUDE.items()}
    sides = [form.get(name, "").strip() for name in ("max_width", "max_height")]
    if any(side and not (side.isdecimal() and len(side) < 9) for side in sides):
        raise ValueError("Enter picture sizes as whole numbers.")
    action = actions.get(form.get("action", ""), "")
    copies = action in {"catalog_folder", "pictures_folder"} and form.get("rename") == "1"
    return PictureJob(
        action,
        frozenset(key for key in PICTURE_SOURCES if form.get(f"source_{key}") == "1"),
        includes.get(form.get("include", ""), ""),
        max_width=int(sides[0]) if sides[0] else None,
        max_height=int(sides[1]) if sides[1] else None,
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


def parse_columns(text: str) -> dict[str, str] | None:
    """Read ``Header=field`` lines. Blank text keeps the automatic columns."""
    columns = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        header, separator, target = line.rpartition("=")
        if not separator or not header.strip():
            raise ValueError("Enter CSV columns as Header=field, one per line.")
        columns[header.strip()] = target.strip().lower().replace(" ", "_")
    return columns or None


def read_catalog(upload: Upload, options: dict[str, str]) -> Catalog:
    suffix = Path(upload.name).suffix.casefold()
    if suffix not in {".amc", ".xml", ".csv", ".json"}:
        raise ValueError("Choose an AMC, XML, CSV, or JSON catalog.")
    with tempfile.TemporaryDirectory(prefix="amc-web-import-") as directory:
        path = Path(directory) / f"catalog{suffix}"
        path.write_bytes(upload.data)
        delimiters = {"Comma": ",", "Semicolon": ";", "Tab": "\t"}
        delimiter = options.get("delimiter", "Comma")
        if delimiter not in delimiters:
            raise ValueError("Choose a supported CSV separator.")
        return load(
            path,
            max_bytes=UPLOAD_LIMIT,
            native_encoding=options.get("native_encoding", "cp1252"),
            csv_encoding=options.get("csv_encoding", "utf-8-sig"),
            csv_delimiter=delimiters[delimiter],
            csv_columns=parse_columns(options.get("csv_columns", "")),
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


def import_plan(options: dict[str, str], total: int) -> ImportPlan | None:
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
        name.strip().lower().replace(" ", "_")
        for name in options.get("update_fields", "").split(",")
        if name.strip()
    )
    return ImportPlan(mode, match, rows, names or UPDATE_FIELDS, options.get("clear_blank") != "1")


def preview_catalog_import(
    current: Catalog, upload: Upload, options: dict[str, str]
) -> tuple[Catalog, str, dict[str, Any], dict[str, int]]:
    incoming = read_catalog(upload, options)
    mode = options.get("mode", "merge")
    policies: dict[str, Any] = {
        "collision": options.get("collision", "renumber"),
        "metadata": options.get("metadata", "error"),
    }
    if mode == "merge":
        candidate = Catalog(
            (Movie.from_dict(movie.to_dict()) for movie in current), metadata=current.metadata
        )
        plan = import_plan(options, len(incoming))
        if plan is None:
            processed = candidate.merge(incoming, **policies)
        else:
            mode = "import"
            policies = {"plan": plan, "metadata": policies["metadata"]}
            processed = apply_plan(candidate, incoming, **policies)
    elif mode == "replace":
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
    if form.get("format") != "csv" or (
        not text.strip()
        and separator == "Comma"
        and titles
        and not quote_all
        and line_break is None
    ):
        return None
    return layout_from_text(
        text, separator=separator, titles=titles, quote_all=quote_all, line_break=line_break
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
    service.export_html_template(
        target,
        full_template=source,
        movies=movies,
        sort_by=form.get("sort", "number"),
        sort_reverse=form.get("descending") == "1",
        copy_pictures=pictures != "No",
        extra_pictures=pictures == "Movie and Extra pictures",
        picture_problems=problems,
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
        if template is not None and kind != "html":
            raise ValueError("AMC templates can only be used with HTML export.")
        if template is not None or html_pictures != "No":
            problems = _write_html(service, form, target, movies, template, html_pictures)
        else:
            pictures = service.export(
                target,
                format=kind,
                movies=movies,
                sort_by=form.get("sort", "number"),
                sort_reverse=form.get("descending") == "1",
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


def preview_template(catalog: Catalog, movie: Movie, source: str) -> str:
    """Emit only balanced, attribute-free formatting tags around escaped AMC text."""
    from .html_template import layout_fragment

    if not source or len(source) > 16384 or source.count("$$") > 64:
        raise ValueError("Use 1–16384 characters and up to 64 placeholders.")
    rendered = source
    stack: list[str] = []
    output = []
    for part in re.split(r"(<[^<>]*>)", rendered):
        if not part.startswith("<"):
            output.append(html.escape(html.unescape(part)))
            continue
        if part in ("<br>", "<br/>", "<br />"):
            output.append("<br>")
            continue
        match = re.fullmatch(
            r"<(/?)(h[2-4]|p|strong|em|b|i|ul|ol|li|dl|dt|dd|article|section|div|span|table|thead|tbody|tr|th|td)>",
            part,
        )
        if not match:
            raise ValueError("Use simple formatting tags without attributes or external resources.")
        if match[1]:
            if not stack or stack.pop() != match[2]:
                raise ValueError("Mismatched closing tag.")
        else:
            stack.append(match[2])
        output.append(part)
    if stack:
        raise ValueError("Close all HTML tags before previewing.")
    return layout_fragment("".join(output), catalog, movie)
