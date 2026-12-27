"""JSON persistence and Ant Movie Catalog XML interchange support."""

from __future__ import annotations

import base64
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from dataclasses import asdict, fields, replace
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .catalog import Catalog
from .csv_format import (
    STANDARD_CSV,
    CsvFormat,
)
from .csv_reader import csv_headers as csv_headers
from .csv_reader import read_csv
from .csv_sources import CSV_SUFFIXES
from .import_notes import Keeper
from .import_xml import XML_SUFFIXES, decode_text, foreign_catalog, parse_xml, read_document
from .model import _XML_FIELDS as _XML_FIELDS
from .model import Movie
from .native import (
    NATIVE_HEADER_SIZE,
    NATIVE_HEADERS,
    NativeReadLimits,
    NativeWriteLimits,
    _native_framerate_string,
    _parse_native_float,
    read_native_catalog,
    replace_and_sync_directory,
    unique_temporary_path,
    write_native_catalog,
)
from .title_display import shown_title
from .xml_text import CleanXmlStream, element_name, read_fragment, write_fragment

_NATIVE_APP_METADATA_MARKER = ":amcpy1="
_FIELD_ORDER = "amc_python_field_order"
_PYTHON_TO_XML = {value: key for key, value in _XML_FIELDS.items()}
_INTEGER_FIELDS = {
    "year",
    "length",
    "media_count",
    "video_bitrate",
    "audio_bitrate",
    "file_size",
    "color_tag",
}
_FLOAT_FIELDS = {"rating", "user_rating", "framerate"}


@contextmanager
def _atomic_text(path: Path, *, encoding: str = "utf-8", newline: str | None = None):
    """Yield a durable temporary stream and atomically replace *path* on success."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = unique_temporary_path(path)
    created = False
    try:
        with temporary.open("x", encoding=encoding, newline=newline) as stream:
            created = True
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        replace_and_sync_directory(temporary, path)
    finally:
        if created:
            temporary.unlink(missing_ok=True)


@contextmanager
def _atomic_binary(path: Path):
    """Yield a durable binary stream and atomically replace *path* on success."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = unique_temporary_path(path)
    created = False
    try:
        with temporary.open("xb") as stream:
            created = True
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        replace_and_sync_directory(temporary, path)
    finally:
        if created:
            temporary.unlink(missing_ok=True)


def reads_as_csv(path: str | Path) -> bool:
    """Tell whether ``load`` reads a file as CSV."""
    path = Path(path)
    suffix = path.suffix.casefold()
    return suffix == ".csv" or (suffix in CSV_SUFFIXES and not _looks_like_json(_read_prefix(path)))


def load(
    path: str | Path,
    *,
    native_encoding: str = "cp1252",
    native_limits: NativeReadLimits | None = None,
    csv_encoding: str = "utf-8-sig",
    csv_delimiter: str = ",",
    csv_columns: Mapping[str, str] | None = None,
    csv_format: CsvFormat = STANDARD_CSV,
    csv_metadata: Mapping[str, object] | None = None,
    max_bytes: int | None = None,
    xml_encoding: str = "",
    progress: Callable[[int], None] | None = None,
) -> Catalog:
    """Read a catalog. *xml_encoding* replaces the encoding that an XML file declares.

    Files of other programs are read too. ``notes`` then says what had no place.
    """
    path = Path(path)
    prefix = _read_prefix(path)
    if prefix[:NATIVE_HEADER_SIZE] in NATIVE_HEADERS:
        return _load_native(path, native_encoding, native_limits, progress)
    if path.suffix.casefold() == ".amc" and not _looks_like_json(prefix):
        # Keep reporting useful native-header errors for malformed native files,
        # while retaining compatibility with JSON catalogs that older releases
        # allowed users to save with an .amc filename.
        return _load_native(path, native_encoding, native_limits, progress)
    if path.suffix.casefold() in XML_SUFFIXES:
        return load_xml(path, max_bytes=max_bytes, encoding=xml_encoding, metadata=csv_metadata)
    if reads_as_csv(path):
        return load_csv(
            path,
            encoding=csv_encoding,
            delimiter=csv_delimiter,
            max_bytes=max_bytes,
            columns=csv_columns,
            layout=csv_format,
            metadata=csv_metadata,
            progress=progress,
        )
    try:
        with path.open(encoding="utf-8-sig") as stream:
            document = json.load(
                stream,
                object_pairs_hook=_json_object,
                parse_constant=_reject_json_constant,
            )
    except RecursionError as error:
        raise ValueError("catalog JSON is nested too deeply") from error
    except json.JSONDecodeError as error:
        raise json.JSONDecodeError(
            f"This is not a complete JSON catalog. It may be damaged or cut off. {error.msg}",
            error.doc,
            error.pos,
        ) from error
    except UnicodeDecodeError as error:
        raise ValueError(f"This is not a readable catalog. ({error})") from error
    if isinstance(document, dict):
        format_name = document.get("format", "amc-python")
        if not isinstance(format_name, str) or format_name != "amc-python":
            raise ValueError(f"unsupported catalog format: {format_name!r}")
        version = document.get("version", 1)
        if isinstance(version, bool) or not isinstance(version, int) or version != 1:
            raise ValueError(f"unsupported catalog version: {version!r}")
    rows = document.get("movies", document) if isinstance(document, dict) else document
    if not isinstance(rows, list):
        raise ValueError("catalog JSON must contain a list of movies")
    metadata = document.get("metadata", {}) if isinstance(document, dict) else {}
    if not isinstance(metadata, dict):
        raise ValueError("catalog JSON metadata must be an object")
    movies = []
    for index, row in enumerate(rows):
        try:
            movies.append(Movie.from_dict(row))
            if progress:
                progress(index + 1)
        except (TypeError, ValueError) as error:
            raise ValueError(f"invalid movie at index {index}: {error}") from error
    return Catalog(movies, metadata=metadata)


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object while rejecting ambiguous duplicate member names."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object member: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> object:
    """Reject the non-standard NaN and infinity tokens accepted by ``json``."""
    raise ValueError(f"invalid non-finite JSON number: {value}")


def _read_prefix(path: Path, size: int = 4096) -> bytes:
    """Read a bounded prefix once for cheap multi-format content probing.

    A native header is at most `NATIVE_HEADER_SIZE` bytes and a JSON/UTF-8-BOM
    prefix check only needs a small lookahead, so both checks share a single
    file open and read instead of probing the same file twice.
    """
    with path.open("rb") as stream:
        return stream.read(size)


def _looks_like_json(prefix: bytes) -> bool:
    """Recognize a JSON object or array from an already-read file prefix."""
    if prefix.startswith(b"\xef\xbb\xbf"):
        prefix = prefix[3:]
    return prefix.lstrip().startswith((b"{", b"["))


def _load_native(
    path: Path,
    encoding: str,
    limits: NativeReadLimits | None,
    progress: Callable[[int], None] | None = None,
) -> Catalog:
    native = read_native_catalog(path, encoding=encoding, limits=limits, progress=progress)
    gui_properties = native.properties.gui_properties
    app_metadata: dict[str, object] = {}
    settings, marker, encoded = gui_properties.rpartition(_NATIVE_APP_METADATA_MARKER)
    if marker:
        try:
            decoded = json.loads(base64.b64decode(encoded, validate=True))
        except (ValueError, UnicodeError):
            pass
        else:
            if isinstance(decoded, dict) and "native" not in decoded:
                gui_properties = settings
                app_metadata = decoded
    metadata: dict[str, object] = {
        **app_metadata,
        "native": {
            "version": native.properties.version,
            "owner": native.properties.owner,
            "mail": native.properties.mail,
            "site": native.properties.site,
            "description": native.properties.description,
            "column_settings": native.properties.column_settings,
            "gui_properties": gui_properties,
            "custom_fields": [asdict(field) for field in native.properties.custom_fields],
        },
    }
    catalog = Catalog(native.movies, metadata=metadata)
    order = metadata.pop(_FIELD_ORDER, None)
    catalog.metadata.pop(_FIELD_ORDER, None)
    return _with_field_order(catalog, order) if isinstance(order, list) else catalog


def _field_tags(catalog: Catalog) -> list[str]:
    native = catalog.metadata.get("native")
    definitions = native.get("custom_fields", []) if isinstance(native, dict) else []
    if not isinstance(definitions, list) or not all(isinstance(d, dict) for d in definitions):
        return []
    return [str(definition.get("tag", "")) for definition in definitions]


def _original_field_order(catalog: Catalog) -> list[str] | None:
    """Return the order that AMC needs in a file, or None when the fields have it already.

    AMC sorts the definitions while it reads them. It then expects the values of each
    movie in that order.
    """
    tags = _field_tags(catalog)
    if any(re.search(r"[^A-Za-z0-9_]", tag) for tag in tags):
        # AMC never makes such tags, and their order depends on the Windows language.
        return None
    order = sorted(tags, key=lambda tag: tag.casefold().replace("_", " "))
    if order == tags or len({tag.casefold() for tag in tags}) != len(tags):
        return None
    return order


def _with_field_order(catalog: Catalog, order: list[str]) -> Catalog:
    """Return a copy with its native custom fields in *order*. Leave other data alone."""
    tags = _field_tags(catalog)
    if sorted(tags) != sorted(map(str, order)) or len(set(tags)) != len(tags):
        return catalog
    native = catalog.metadata["native"]
    assert isinstance(native, dict)
    definitions = dict(zip(tags, native["custom_fields"], strict=True))
    movies = []
    for movie in catalog:
        records = movie.extras.get("native_custom_values")
        if isinstance(records, list) and tags == [
            record.get("tag") if isinstance(record, dict) else None for record in records
        ]:
            values = dict(zip(tags, records, strict=True))
            movie = replace(
                movie,
                extras={**movie.extras, "native_custom_values": [values[tag] for tag in order]},
            )
        movies.append(movie)
    fields = [definitions[tag] for tag in order]
    return Catalog(
        movies, metadata={**catalog.metadata, "native": {**native, "custom_fields": fields}}
    )


def check_export_target(target: str | Path, catalog: str | Path) -> None:
    """Refuse an export that would replace the catalog it comes from."""
    target, catalog = Path(target), Path(catalog)
    try:
        same = target.resolve() == catalog.resolve() or target.samefile(catalog)
    except OSError:
        same = False
    if same:
        raise ValueError("Choose another name. This file is the open catalog.")


def save(catalog: Catalog, path: str | Path) -> None:
    path = Path(path)
    with _atomic_text(path) as stream:
        json.dump(
            {
                "format": "amc-python",
                "version": 1,
                "metadata": catalog.metadata,
                "movies": [m.to_dict() for m in catalog],
            },
            stream,
            ensure_ascii=False,
            indent=2,
        )
        stream.write("\n")


def default_catalog_path(directory: Path = Path(".")) -> Path:
    """Prefer AMC for new catalogs and keep opening an existing JSON default."""
    native = directory / "catalog.amc"
    legacy = directory / "catalog.json"
    return legacy if not native.exists() and legacy.exists() else native


def save_working_catalog(catalog: Catalog, path: Path) -> Catalog:
    """Persist editable catalogs and return the validated state stored on disk."""
    if path.suffix.casefold() != ".amc" or (path.exists() and _looks_like_json(_read_prefix(path))):
        save(catalog, path)
        return catalog

    app_metadata = {key: value for key, value in catalog.metadata.items() if key != "native"}
    native = catalog.metadata.get("native", {})
    if not isinstance(native, dict):
        raise TypeError("catalog native metadata must be an object")
    native = dict(native)
    if isinstance(xml := app_metadata.get("amc_xml"), dict):
        for key in ("owner", "mail", "site", "description"):
            if key in xml:
                native.setdefault(key, xml[key])
    order = _original_field_order(catalog)
    hidden = {**app_metadata, _FIELD_ORDER: _field_tags(catalog)} if order else app_metadata
    if hidden:
        encoded = base64.b64encode(json.dumps(hidden, allow_nan=False).encode()).decode("ascii")
        existing = native.get("gui_properties", "")
        native["gui_properties"] = f"{existing}{_NATIVE_APP_METADATA_MARKER}{encoded}"
    movies = []
    for movie in catalog:
        original_title = movie.original_title
        if not original_title and not movie.translated_title:
            original_title = movie.title
        movies.append(
            replace(
                movie,
                title="",
                original_title=original_title,
                extras={**movie.extras, "native_movie_number": movie.number},
            )
        )
    writable = Catalog(movies, metadata={"native": native})
    if order:
        writable = _with_field_order(writable, order)
    persisted = catalog

    def validate(temporary: Path) -> None:
        nonlocal persisted
        restored = _load_native(temporary, "cp1252", None)
        expected_native = catalog.metadata.get("native", {})
        if isinstance(expected_native, dict):
            expected_native = {
                key: value for key, value in expected_native.items() if key != "version"
            }
        if not _native_contains(restored.metadata, {**app_metadata, "native": expected_native}):
            raise ValueError("AMC cannot preserve this catalog's metadata. Use a JSON catalog.")
        for original, normalized, actual in zip(catalog, movies, restored, strict=True):
            if original.title and original.display_title() != actual.display_title():
                raise ValueError(
                    f"AMC cannot preserve the display title for movie {original.number}. "
                    "Edit its original or translated title, or use a JSON catalog."
                )
            expected = normalized.to_dict()
            expected["color_tag"] = normalized.color_tag or 0
            extras = expected["extras"]
            for key in ("native_date", "native_date_watched", "native_movie_number"):
                extras.pop(key, None)
            actual_data = actual.to_dict()
            for key, value in expected.items():
                if not _native_contains(actual_data[key], value):
                    raise ValueError(
                        f"AMC cannot preserve {key.replace('_', ' ')} for movie "
                        f"{original.number}. Use a JSON catalog for this value."
                    )
        persisted = restored

    try:
        write_native_catalog(writable, path, validate=validate)
    except UnicodeEncodeError as error:
        raise ValueError(
            "AMC cannot store this text in Windows-1252. Use a JSON catalog."
        ) from error
    return persisted


def _native_contains(actual: object, expected: object) -> bool:
    """Accept extra defaults supplied by the native reader."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        return all(
            key in actual and _native_contains(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(actual) == len(expected) and all(
            _native_contains(item, value) for item, value in zip(actual, expected)
        )
    return actual == expected


def save_native(
    catalog: Catalog,
    path: str | Path,
    *,
    encoding: str = "cp1252",
    limits: NativeWriteLimits | None = None,
) -> None:
    """Write an AMC 4.2 interchange export."""
    xml = catalog.metadata.get("amc_xml")
    if "native" not in catalog.metadata:
        if isinstance(xml, dict):
            catalog = _xml_to_native(catalog, xml)
        elif any("xml_movie_sections" in movie.extras for movie in catalog):
            catalog = _xml_to_native(catalog, {})
    if order := _original_field_order(catalog):
        catalog = _with_field_order(catalog, order)
    write_native_catalog(catalog, path, encoding=encoding, limits=limits)


def _xml_to_native(catalog: Catalog, metadata: dict[str, object]) -> Catalog:
    """Translate the XML fields represented by the native AMC 4.2 writer."""
    native = dict(metadata)
    native.setdefault("gui_properties", metadata.get("g_u_i_properties", ""))
    definitions = metadata.get("custom_fields", [])
    if not isinstance(definitions, list):
        raise TypeError("XML custom_fields metadata must be a list")
    native_definitions = []
    for definition in definitions:
        if not isinstance(definition, dict):
            raise TypeError("each XML custom field must be an object")
        native_definition = dict(definition)
        for key, tag in _CUSTOM_FIELD_XML_KEYS.items():
            old_key = _camel_to_snake(tag)
            if old_key in definition:
                native_definition.setdefault(key, definition[old_key])
        for key in _CUSTOM_FIELD_FLAGS:
            value = native_definition.get(key)
            if isinstance(value, str):
                native_definition[key] = _xml_true(value)
        native_definitions.append(native_definition)
    native["custom_fields"] = native_definitions
    tags = [str(definition.get("tag", "")) for definition in native_definitions]
    tag_counts = Counter(tags)
    movies = []
    for movie in catalog:
        extras = dict(movie.extras)
        if "xml_file_size_text" in extras:
            extras["native_file_size_text"] = extras["xml_file_size_text"]
        # Added Extras with a stored picture come before the ones read from XML.
        records = list(extras.get("native_supplementary_records", []))
        custom_values: dict[str, list[str]] = {}
        for fragment in extras.get("xml_movie_sections", []):
            section = read_fragment(fragment)
            if section.tag == "CustomFields":
                if len(section) or (section.text or "").strip():
                    raise ValueError(
                        f"movie {movie.number} has unsupported nested XML custom fields"
                    )
                for tag, value in section.attrib.items():
                    if tag not in tag_counts:
                        raise ValueError(
                            f"movie {movie.number} has an undefined XML custom field: {tag!r}"
                        )
                    custom_values.setdefault(tag, []).append(value)
            elif section.tag == "Extras":
                for node in section.findall("Extra"):
                    record: dict[str, object] = {
                        key: node.get(tag, "") for key, tag in _XML_SUPPLEMENT_FIELDS.items()
                    }
                    record["checked"] = _xml_true(node.get("EChecked", ""))
                    records.append(record)
        # Older XML producers put custom values directly on Movie. Prefer
        # dedicated CustomFields sections when both representations exist.
        for tag in tag_counts.keys() - custom_values.keys():
            value = movie.extras.get(tag)
            if isinstance(value, str) and tag not in {"xml_file_size_text", "xml_framerate_text"}:
                custom_values[tag] = [value]
        for tag, values in custom_values.items():
            if len(values) != tag_counts[tag]:
                raise ValueError(
                    f"movie {movie.number} has ambiguous XML custom field values: {tag!r}"
                )
        if tags:
            ordered = {tag: iter(values) for tag, values in custom_values.items()}
            extras["native_custom_values"] = [
                {"tag": tag, "value": next(ordered[tag]) if tag in ordered else ""} for tag in tags
            ]
        if records:
            extras["native_supplementary_records"] = records
        movies.append(replace(movie, extras=extras))
    return Catalog(movies, metadata={"native": native})


_CUSTOM_FIELD_FLAGS = (
    "multi_values",
    "remove_parentheses",
    "patch_values",
    "excluded_in_scripts",
    "list_auto_add",
    "list_sort",
    "list_auto_complete",
    "list_use_catalog_values",
)
_XML_SUPPLEMENT_FIELDS = {
    "tag": "ETag",
    "title": "ETitle",
    "category": "ECategory",
    "url": "EURL",
    "description": "EDescription",
    "comments": "EComments",
    "created_by": "ECreatedBy",
    "picture_path": "EPicture",
}
_NATIVE_XML_INTERNALS = {
    "native_custom_values",
    "native_date",
    "native_legacy_date",
    "native_date_watched",
    "native_file_size_text",
    "native_framerate_text",
    "native_movie_number",
    "native_supplementary_records",
}
_XML_PICTURE_EXTENSIONS = {"BMP": "bmp", "GIF": "gif", "JPEG": "jpg", "PNG": "png"}


def _xml_true(value: str) -> bool:
    return value.casefold() in {"true", "yes", "1"}


def is_working_file(path: Path) -> bool:
    """Tell whether a file holds an AMC or JSON catalog, whatever its name is."""
    prefix = _read_prefix(path)
    if prefix[:NATIVE_HEADER_SIZE] in NATIVE_HEADERS or path.suffix.casefold() == ".amc":
        return True
    return path.suffix.casefold() not in XML_SUFFIXES and not reads_as_csv(path)


def copy_catalog(
    source: str | Path, destination: str | Path, *, verify: Callable[[Path], None] | None = None
) -> None:
    """Validate and atomically copy a catalog without reserializing its contents."""
    source = Path(source)
    destination = Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("source and destination catalog paths must differ")
    working = is_working_file(source)
    if not working and source.suffix.casefold() != destination.suffix.casefold():
        raise ValueError(f"Keep the ending {source.suffix} for a copy of this file.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = unique_temporary_path(destination)
    if not working:
        # XML and CSV files are recognized by their ending.
        temporary = temporary.with_suffix(source.suffix)
    created = False
    try:
        with source.open("rb") as incoming, temporary.open("xb") as outgoing:
            created = True
            shutil.copyfileobj(incoming, outgoing)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        # Validate the bytes that will actually be installed, rather than opening
        # the source a second time and permitting a check/use race.
        load(temporary)
        if verify is not None:
            verify(temporary)
        replace_and_sync_directory(temporary, destination)
    finally:
        if created:
            temporary.unlink(missing_ok=True)


def load_csv(
    path: str | Path,
    *,
    encoding: str = "utf-8-sig",
    delimiter: str = ",",
    max_bytes: int | None = None,
    columns: Mapping[str, str] | None = None,
    layout: CsvFormat = STANDARD_CSV,
    metadata: Mapping[str, object] | None = None,
    progress: Callable[[int], None] | None = None,
) -> Catalog:
    """Load a CSV file. ``auto`` finds the encoding or the separator. See ``read_csv``."""
    path = Path(path)
    if max_bytes is not None:
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError(f"CSV file exceeds size limit: {size} > {max_bytes}")
    return read_csv(
        path,
        encoding=encoding,
        delimiter=delimiter,
        columns=columns,
        layout=layout,
        metadata=metadata,
        progress=progress,
    )


def save_csv(catalog: Catalog, path: str | Path, *, amc_compatible: bool = False) -> None:
    """Export spreadsheet CSV or the flat Windows-1252 dialect used by AMC."""
    path = Path(path)
    if amc_compatible:
        columns = {"Number": "number", "Checked": "checked"}
        columns.update(
            (tag, field) for tag, field in _XML_FIELDS.items() if field not in {"picture", "title"}
        )
        with _atomic_text(path, encoding="cp1252", newline="") as stream:
            amc_writer = csv.writer(stream, delimiter=";")
            amc_writer.writerow(columns)
            for movie in catalog:
                row = {tag: getattr(movie, field) for tag, field in columns.items()}
                row["OriginalTitle"] = movie.original_title or movie.title
                amc_writer.writerow(row.values())
        return
    fieldnames = [item.name for item in fields(Movie) if item.name != "extras"]
    extra_names = sorted({str(key) for movie in catalog for key in movie.extras} - set(fieldnames))
    with _atomic_text(path, encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames + extra_names)
        writer.writeheader()
        for movie in catalog:
            row = {name: getattr(movie, name) for name in fieldnames}
            row.update(
                {str(key): value for key, value in movie.extras.items() if str(key) in extra_names}
            )
            writer.writerow(row)


def save_xml(
    catalog: Catalog, path: str | Path, *, encoding: str = "utf-8", movies: bool = True
) -> None:
    """Write an XML catalog that Ant Movie Catalog can import.

    Without *movies*, the file has only the catalog settings, as a field definition file.
    """
    path = Path(path)
    root = ET.Element("AntMovieCatalog", {"Format": "4.2.2 Python"})
    catalog_node = ET.SubElement(root, "Catalog")
    metadata = _xml_metadata(catalog.metadata)
    native_source = "native" in catalog.metadata and "amc_xml" not in catalog.metadata
    properties = ET.SubElement(catalog_node, "Properties")
    for tag in ("Owner", "Mail", "Site", "Description"):
        value = metadata.get(tag.casefold(), "")
        if value:
            properties.set(tag, str(value))
    definitions = metadata.get("custom_fields", [])
    settings = {
        tag: metadata.get(
            _XML_CUSTOM_FIELD_KEYS.get(tag, _camel_to_snake(tag)),
            metadata.get(_camel_to_snake(tag), ""),
        )
        for tag in ("ColumnSettings", "GUIProperties", "OtherProperties")
    }
    settings_attributes = {tag: str(value) for tag, value in settings.items() if value}
    if not isinstance(definitions, list):
        definitions = []
    if definitions or settings_attributes:
        definitions_node = ET.SubElement(
            catalog_node, "CustomFieldsProperties", settings_attributes
        )
        for definition in definitions:
            if not isinstance(definition, dict):
                continue
            field_node = ET.SubElement(definitions_node, "CustomField")
            for key, value in definition.items():
                if native_source and key == "multi_value_separator" and value in (",", "\0"):
                    continue
                if key == "list_values" and isinstance(value, (list, tuple)):
                    for item in value:
                        ET.SubElement(field_node, "ListValue", {"Text": str(item)})
                elif value not in (None, "", False, [], ()):
                    field_node.set(_snake_to_camel(key), str(value))
    contents = ET.Element("Contents")
    if movies:
        catalog_node.append(contents)
    retained_children: list[tuple[ET.Element, list[ET.Element]]] = []
    sidecars: dict[str, bytes] = {}
    for movie in catalog:
        node = ET.SubElement(
            contents,
            "Movie",
            {"Number": str(movie.number), "Checked": str(movie.checked)},
        )
        for field, tag in _PYTHON_TO_XML.items():
            value = getattr(movie, field)
            if field == "file_size" and value is None:
                value = movie.extras.get(
                    "xml_file_size_text", movie.extras.get("native_file_size_text")
                )
            if field == "framerate":
                retained = movie.extras.get(
                    "xml_framerate_text", movie.extras.get("native_framerate_text", "")
                )
                value = _native_framerate_string(value, retained)
            if field == "title" and not value:
                # AMC always writes FormattedTitle in XML exports (for third-party
                # compatibility, per upstream's own comment). Synthesise it from
                # original_title/translated_title using AMC's DLL-mode formula:
                # both → "original (translated)", one → whichever is non-empty.
                orig, trans = movie.original_title, movie.translated_title
                if orig and trans:
                    value = f"{orig} ({trans})"
                elif orig:
                    value = orig
                elif trans:
                    value = trans
            if value not in (None, ""):
                node.set(tag, str(value))
        embedded = movie.extras.get("native_picture_base64", "")
        if embedded != "":
            node.set("Picture", _xml_picture_sidecar(embedded, sidecars))
        native_tags = _write_native_xml_custom_fields(node, movie) if native_source else set()
        _write_native_xml_supplementary(node, movie, sidecars)
        for tag, value in movie.extras.items():
            if tag in {
                "xml_file_size_text",
                "xml_framerate_text",
                "native_file_size_text",
                "native_framerate_text",
                "native_picture_base64",
                "native_supplementary_records",
            }:
                continue
            if native_source and (tag in native_tags or tag in _NATIVE_XML_INTERNALS):
                continue
            if tag == "xml_movie_sections":
                if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                    raise ValueError("movie extra xml_movie_sections must be a list of XML strings")
                for fragment in value:
                    try:
                        section = read_fragment(fragment)
                    except ET.ParseError as error:
                        raise ValueError("invalid retained XML movie section") from error
                    if section.tag not in {"CustomFields", "Extras"}:
                        raise ValueError(f"unsupported retained XML movie section: {section.tag!r}")
                    # Indent the enclosing catalog without rewriting retained section content.
                    retained_children.append((section, list(section)))
                    del section[:]
                    node.append(section)
                continue
            if tag not in _XML_FIELDS:
                if not isinstance(value, (str, int, float, bool)) and value is not None:
                    raise ValueError(
                        f"movie extra {tag!r} cannot be represented losslessly in AMC XML"
                    )
                # A CSV heading can hold spaces and signs that an element name cannot.
                name = element_name(tag, {"CustomFields", "Extras", *(e.tag for e in node)})
                ET.SubElement(node, name).text = "" if value is None else str(value)
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    for section, children in retained_children:
        section.extend(children)
    if path.name.casefold() in sidecars:
        raise ValueError("XML catalog destination conflicts with an image sidecar name")
    with _atomic_text(path, encoding=encoding) as stream:
        clean = CleanXmlStream(stream)
        tree.write(clean, encoding="unicode", xml_declaration=True)
        # Publish immutable sidecars before replacing the catalog that references them.
        for name, data in sidecars.items():
            sidecar = path.with_name(name)
            try:
                with sidecar.open("rb") as existing:
                    matches = existing.read(len(data) + 1) == data
            except FileNotFoundError:
                with _atomic_binary(sidecar) as picture:
                    picture.write(data)
            else:
                if not matches:
                    raise ValueError(
                        f"XML picture sidecar already exists with different bytes: {name}"
                    )


def _xml_picture_sidecar(encoded: object, sidecars: dict[str, bytes]) -> str:
    if not isinstance(encoded, str):
        raise TypeError("embedded XML export picture must be a base64 string")
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise ValueError("embedded XML export picture is not valid base64") from error
    try:
        with Image.open(io.BytesIO(data)) as picture:
            extension = _XML_PICTURE_EXTENSIONS.get(picture.format or "")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("embedded XML export picture is unreadable") from error
    if extension is None:
        raise ValueError("embedded XML export picture must be BMP, GIF, JPEG or PNG")
    name = f"amc-image-{hashlib.sha256(data).hexdigest()}.{extension}"
    sidecars.setdefault(name, data)
    return name


def _write_native_xml_custom_fields(node: ET.Element, movie: Movie) -> set[str]:
    """Write retained native custom values as XML attributes."""
    entries = movie.extras.get("native_custom_values", [])
    if not isinstance(entries, list):
        raise TypeError("native custom values must be a list")
    tags: set[str] = set()
    attributes: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise TypeError("each native custom value must be an object")
        tag, value = entry.get("tag"), entry.get("value")
        if not isinstance(tag, str) or not re.fullmatch(r"[^\W\d][\w.-]*", tag):
            raise ValueError(f"invalid XML custom field tag: {tag!r}")
        if tag in tags:
            raise ValueError(f"duplicate XML custom field tag: {tag!r}")
        if not isinstance(value, str):
            raise TypeError("native custom field value must be a string")
        tags.add(tag)
        if value:
            attributes[tag] = value
    if attributes:
        ET.SubElement(node, "CustomFields", attributes)

    return tags


def _write_native_xml_supplementary(
    node: ET.Element, movie: Movie, sidecars: dict[str, bytes]
) -> None:
    records = movie.extras.get("native_supplementary_records", [])
    if not isinstance(records, list):
        raise TypeError("native supplementary records must be a list")
    if records:
        section = ET.SubElement(node, "Extras")
        for record in records:
            if not isinstance(record, dict):
                raise TypeError("each native supplementary record must be an object")
            extra = ET.SubElement(section, "Extra", {"EChecked": str(record.get("checked", False))})
            for key, tag in _XML_SUPPLEMENT_FIELDS.items():
                value = record.get(key, "")
                if value:
                    extra.set(tag, str(value))
            embedded = record.get("picture_base64", "")
            if embedded != "":
                extra.set("EPicture", _xml_picture_sidecar(embedded, sidecars))


def save_html(
    catalog: Catalog,
    path: str | Path,
    *,
    template: str | Path | None = None,
    row_template: str | Path | None = None,
) -> None:
    """Write escaped movie rows into a safe static HTML document or template."""
    row_source = (
        '      <tr><td class="number">{{NUMBER}}</td>'
        '<td class="title">{{DISPLAY_TITLE}}</td><td class="year">{{YEAR}}</td>'
        '<td class="director">{{DIRECTOR}}</td></tr>'
    )
    if row_template is not None:
        row_path = Path(row_template)
        if row_path.stat().st_size > 256 * 1024:
            raise ValueError("HTML row template exceeds size limit")
        row_source = row_path.read_text(encoding="utf-8")
    allowed = {item.name.upper() for item in fields(Movie) if item.name != "extras"} | {
        "DISPLAY_TITLE"
    }
    markers = set(re.findall(r"{{([A-Z_]+)}}", row_source))
    unknown = sorted(markers - allowed)
    if unknown:
        raise ValueError(f"unknown HTML row template marker: {unknown[0]}")
    rows = []
    for movie in catalog:
        values = {"DISPLAY_TITLE": html.escape(shown_title(movie))}
        for item in fields(Movie):
            if item.name == "extras":
                continue
            value = getattr(movie, item.name)
            if value is None:
                text = ""
            elif isinstance(value, bool):
                text = "true" if value else "false"
            else:
                text = str(value)
            values[item.name.upper()] = html.escape(text)
        row = row_source
        for marker, value in values.items():
            row = row.replace(f"{{{{{marker}}}}}", value)
        rows.append(row)
    body = "\n".join(rows)
    default_template = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Movie Catalog</title><style>body{{font-family:sans-serif;margin:2rem}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:.4rem;text-align:left}}th{{background:#eee}}.number,.year{{text-align:right}}</style></head>
<body><h1>Movie Catalog</h1><table>
    <thead><tr><th>Number</th><th>Title</th><th>Year</th><th>Director</th></tr></thead>
    <tbody>
{{MOVIES}}
    </tbody>
  </table></body></html>
"""
    if template is None:
        source = default_template
    else:
        template_path = Path(template)
        if template_path.stat().st_size > 1024 * 1024:
            raise ValueError("HTML template exceeds size limit")
        source = template_path.read_text(encoding="utf-8")
    if source.count("{{MOVIES}}") != 1:
        raise ValueError("HTML template must contain exactly one {{MOVIES}} marker")
    document = source.replace("{{MOVIES}}", body)
    with _atomic_text(Path(path)) as stream:
        stream.write(document)


def _number(value: str | None, kind: type[int] | type[float]) -> int | float | None:
    if not value or not value.strip():
        return None
    match = re.search(r"[-+]?\d+(?:[.,]\d+)?", value)
    if not match:
        return None
    normalized = match.group().replace(",", ".")
    return kind(float(normalized)) if kind is int else kind(normalized)


def _strict_int(value: str) -> int | None:
    """Parse a plain integer, unlike `_number`'s lenient first-match regex.

    AMC's Size field is free-form text, not a plain integer: a multi-part
    release is exported as "+"-joined sizes (e.g. "698+696"). `_number`'s
    regex would silently take only the first part and discard the rest;
    returning None here instead lets the caller retain the original text
    in `extras` unmodified, matching the same pattern already used for
    unparseable native file-size/framerate text in native.py.
    """
    text = value.strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


_XML_QUOTED_VALUE = r"\"[^\"]*\"|'[^']*'"
_AMC_XML_CUSTOM_TAGS = re.compile(
    r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|"
    r"(?P<custom><CustomFields(?=[\s/>])(?:[^\"'<>]|" + _XML_QUOTED_VALUE + r")*>)",
    re.DOTALL,
)
_XML_ATTRIBUTE_VALUE = re.compile(_XML_QUOTED_VALUE)


def _escape_amc_custom_line_breaks(text: str) -> str:
    """Protect literal line breaks emitted by AMC from XML attribute normalization."""

    def escape_tag(match: re.Match[str]) -> str:
        if match.group("custom") is None:
            return match[0]
        return _XML_ATTRIBUTE_VALUE.sub(
            lambda value: re.sub(r"\r\n?|\n", "&#10;", value[0]), match[0]
        )

    return _AMC_XML_CUSTOM_TAGS.sub(escape_tag, text)


_XML_ROOTS = {"AntMovieCatalog", "Catalog", "Contents"}


def load_xml(
    path: str | Path,
    *,
    max_bytes: int | None = None,
    encoding: str = "",
    metadata: Mapping[str, object] | None = None,
) -> Catalog:
    """Read the XML export of Ant Movie Catalog 3.x/4.x, or a file of another program.

    *encoding* replaces the declared one. *metadata* has custom fields that can take values.
    """
    path = Path(path)
    if max_bytes is not None:
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError(f"XML file exceeds size limit: {size} > {max_bytes}")
    raw = path.read_bytes()
    keeper = Keeper()
    if not raw.strip():
        raise ValueError("invalid catalog XML: the file is empty")
    if b"<AntMovieCatalog" in raw[:4096].replace(b"\0", b""):
        text = decode_text(raw, encoding, keeper)
        try:
            document = parse_xml(text)
            version = document.roots[0]
            if version.get("Format") == "42" and version.get("Version"):
                document = parse_xml(_escape_amc_custom_line_breaks(text))
        except ValueError as error:
            raise ValueError(f"invalid catalog XML: {error}") from error
    else:
        document = read_document(raw, encoding)
        keeper = document.keeper
        if (found := foreign_catalog(document, path, metadata)) is not None:
            return found
    root = document.roots[0]
    if root.tag not in _XML_ROOTS and not root.findall(".//Movie"):
        raise ValueError(
            "This XML file is not from a program that AMC Python knows. It reads Ant Movie "
            "Catalog, DVD Profiler, GCstar and Kodi files."
        )
    own_metadata = _read_xml_metadata(root)
    movies: list[Movie] = []
    for node in root.findall(".//Movie"):
        values: dict[str, object] = {
            "number": int(_number(node.get("Number"), int) or 0),
            "checked": (node.get("Checked") or "").casefold() in {"true", "yes", "1"},
        }
        extras: dict[str, object] = {}
        raw_fields = {
            key: value for key, value in node.attrib.items() if key not in {"Number", "Checked"}
        }
        sections: list[str] = []
        for child in node:
            if child.tag in {"CustomFields", "Extras"}:
                child.tail = None
                sections.append(write_fragment(child))
            else:
                raw_fields[child.tag] = child.text or ""
        for tag, text in raw_fields.items():
            field = _XML_FIELDS.get(tag)
            if field == "file_size":
                parsed = _strict_int(text)
                values[field] = parsed
                if parsed is None and text.strip():
                    extras["xml_file_size_text"] = text
            elif field == "framerate":
                rate = _parse_native_float(text)
                values[field] = rate
                if text.strip() and text != str(rate):
                    extras["xml_framerate_text"] = text
            elif field in _INTEGER_FIELDS:
                values[field] = _number(text, int)
            elif field in _FLOAT_FIELDS:
                values[field] = _number(text, float)
            elif field:
                values[field] = text
            else:
                extras[tag] = text
        if sections:
            extras["xml_movie_sections"] = sections
        values["extras"] = extras
        # mypy cannot check a dict[str, object] **-unpack against Movie's
        # per-field-typed constructor; values only ever holds known Movie
        # field names built above.
        movies.append(Movie(**values))  # type: ignore[arg-type]
    catalog = Catalog(movies, metadata={"amc_xml": own_metadata} if own_metadata else {})
    catalog.notes = keeper.notes()
    return catalog


def _read_xml_metadata(root: ET.Element) -> dict[str, object]:
    result: dict[str, object] = {}
    properties = root.find("./Catalog/Properties")
    if properties is not None:
        for tag in ("Owner", "Mail", "Site", "Description"):
            value = properties.get(tag)
            if value is not None:
                result[tag.casefold()] = value
    definitions = root.find("./Catalog/CustomFieldsProperties")
    if definitions is not None:
        for setting in ("ColumnSettings", "GUIProperties", "OtherProperties"):
            value = definitions.get(setting)
            if value is not None:
                result[_XML_CUSTOM_FIELD_KEYS.get(setting, _camel_to_snake(setting))] = value
        fields: list[dict[str, object]] = []
        for node in definitions.findall("CustomField"):
            definition: dict[str, object] = {
                _XML_CUSTOM_FIELD_KEYS.get(key, _camel_to_snake(key)): value
                for key, value in node.attrib.items()
            }
            values = [item.get("Text", "") for item in node.findall("ListValue")]
            if values:
                definition["list_values"] = values
            fields.append(definition)
        if fields:
            result["custom_fields"] = fields
    return result


def _xml_metadata(metadata: dict[str, object]) -> dict[str, object]:
    xml = metadata.get("amc_xml")
    if isinstance(xml, dict):
        return xml
    native = metadata.get("native")
    return native if isinstance(native, dict) else {}


def _camel_to_snake(value: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", value).casefold()


_CUSTOM_FIELD_XML_KEYS = {
    "tag": "Tag",
    "name": "Name",
    "extension": "Ext",
    "field_type": "Type",
    "default_value": "DefaultValue",
    "media_info": "MediaInfo",
    "multi_values": "MultiValues",
    "multi_value_separator": "MultiValuesSep",
    "remove_parentheses": "MultiValuesRmP",
    "patch_values": "MultiValuesPatch",
    "excluded_in_scripts": "ExcludedInScripts",
    "gui_properties": "GUIProperties",
    "list_auto_add": "ListAutoAdd",
    "list_sort": "ListSort",
    "list_auto_complete": "ListAutoComplete",
    "list_use_catalog_values": "ListUseCatalogValues",
}
_XML_CUSTOM_FIELD_KEYS = {tag: key for key, tag in _CUSTOM_FIELD_XML_KEYS.items()}


def _snake_to_camel(value: str) -> str:
    return _CUSTOM_FIELD_XML_KEYS.get(
        value, "".join(part.capitalize() for part in value.split("_"))
    )
