"""Bounded primitives for the source-derived native AMC binary format."""

from __future__ import annotations

import base64
import configparser
import errno
import io
import math
import os
import shutil
import struct
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from time import sleep
from typing import TYPE_CHECKING, BinaryIO, Protocol

if TYPE_CHECKING:
    from .catalog import Catalog
    from .model import Movie

from .errors import CorruptCatalogError, UnsupportedFormatError, UnsupportedVersionError
from .write_guard import check_destination

_NO_FOLDER_SYNC = {
    getattr(errno, name, errno.EINVAL)
    for name in ("EINVAL", "ENOTSUP", "EOPNOTSUPP", "ENOSYS", "EACCES", "EPERM", "EBADF")
}
_AMC_DATE_EPOCH = date(1899, 12, 30)


class _BinaryReader(Protocol):
    """The minimal read side of `BinaryIO` this module's readers need.

    Structurally satisfied by both a real binary file handle and
    `_BoundedStringStream`, which doesn't implement full `BinaryIO`
    (no `readable`, `mode`, etc.) but does provide these three.
    """

    def read(self, size: int = -1) -> bytes: ...
    def seek(self, offset: int, whence: int = 0) -> int: ...
    def tell(self) -> int: ...


class _BinaryWriter(Protocol):
    """The minimal write side of `BinaryIO` this module's writers need.

    Structurally satisfied by both a real binary file handle and
    `_BoundedWriter`, which doesn't implement full `BinaryIO`.
    """

    def write(self, data: bytes) -> int: ...


NATIVE_HEADERS: dict[bytes, str] = {
    b" AMC_1.0 ANSYsoft Movie Catalog http://moviecatalog.ansysoft.com ": "1.0",
    b" AMC_1.1 ANSYsoft Movie Catalog http://moviecatalog.ansysoft.com ": "1.1",
    b" AMC_2.1 ANSYsoft Movie Catalog http://moviecatalog.ansysoft.com ": "2.1",
    b" AMC_3.0 Ant Movie Catalog www.buypin.com www.ant.be.tf/software ": "3.0",
    b" AMC_3.1 Ant Movie Catalog 3.1.x   www.buypin.com  www.ant.be.tf ": "3.1",
    b" AMC_3.3 Ant Movie Catalog 3.3.x   www.buypin.com  www.ant.be.tf ": "3.3",
    b" AMC_3.5 Ant Movie Catalog 3.5.x   www.buypin.com    www.antp.be ": "3.5",
    b" AMC_4.0 Ant Movie Catalog 4.0.x   antp/soulsnake    www.antp.be ": "4.0",
    b" AMC_4.1 Ant Movie Catalog 4.1.x   antp/soulsnake    www.antp.be ": "4.1",
    b" AMC_4.2 Ant Movie Catalog 4.2.x   antp/soulsnake    www.antp.be ": "4.2",
}
NATIVE_HEADER_SIZE = 65
_MAX_PROPERTY_BYTES = 16 * 1024 * 1024


_LEGACY_BASE_FIELDS: tuple[tuple[str, str, int], ...] = (
    ("number", "int", 4),
    ("original_title", "short", 64),
    ("translated_title", "short", 64),
    ("director", "short", 32),
    ("producer", "short", 32),
    ("country", "short", 32),
    ("year", "int", 4),
    ("category", "short", 32),
    ("length", "int", 4),
    ("actors", "short", 128),
    ("url", "short", 128),
    ("description", "chars", 1024),
    ("comments", "short", 128),
    ("video_format", "short", 32),
    ("file_size_text", "short", 32),
    ("resolution", "short", 16),
    ("languages", "short", 32),
    ("subtitles", "short", 32),
)
_LEGACY_PROPERTIES: tuple[tuple[str, str, int], ...] = (
    ("owner", "short", 64),
    ("icq", "short", 16),
    ("site", "short", 128),
    ("mail", "short", 128),
)


def _legacy_layout(version: str) -> tuple[dict[str, tuple[int, str, int]], int]:
    fields = list(_LEGACY_BASE_FIELDS)
    if version in {"1.1", "2.1", "3.0"}:
        fields.append(("rating", "int", 4))
    if version in {"2.1", "3.0"}:
        fields.extend((("checked", "bool", 1), ("date", "int", 4)))
    if version == "3.0":
        fields.extend(
            (
                ("picture", "short", 4),
                ("picture_size", "int", 4),
                ("borrower", "short", 32),
            )
        )
    return _layout(tuple(fields))


def _decode_native_string(raw: bytes, encoding: str) -> str:
    """Decode ANSI text while preserving undefined Windows-1252 byte values."""
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        if encoding.casefold().replace("-", "") not in {"cp1252", "windows1252"}:
            raise
        undefined = {0x81, 0x8D, 0x8F, 0x90, 0x9D}
        return "".join(
            chr(value) if value in undefined else bytes((value,)).decode("cp1252") for value in raw
        )


def _legacy_value(record: bytes, spec: tuple[int, str, int], encoding: str) -> object:
    offset, kind, size = spec
    if kind == "int":
        return struct.unpack_from("<i", record, offset)[0]
    if kind == "bool":
        value = record[offset]
        if value not in (0, 1):
            raise CorruptCatalogError(f"invalid legacy native boolean: {value}", offset=offset)
        return bool(value)
    if kind == "short":
        length = record[offset]
        if length > size:
            raise CorruptCatalogError("invalid legacy short-string length", offset=offset)
        raw = record[offset + 1 : offset + 1 + length]
    else:
        raw = record[offset : offset + size].split(b"\0", 1)[0].rstrip(b" ")
    try:
        return _decode_native_string(raw, encoding)
    except UnicodeDecodeError as error:
        raise CorruptCatalogError("cannot decode legacy native string", offset=offset) from error


@dataclass(frozen=True, slots=True)
class NativeReadLimits:
    """Resource bounds for untrusted native catalogs."""

    max_file_bytes: int = 1024 * 1024 * 1024
    max_movies: int = 1_000_000
    max_picture_bytes: int = 64 * 1024 * 1024
    max_total_picture_bytes: int = 256 * 1024 * 1024
    max_total_string_bytes: int = 256 * 1024 * 1024
    max_extras_per_movie: int = 10_000
    max_total_extras: int = 100_000
    max_custom_fields: int = 10_000
    max_list_values_per_field: int = 100_000

    def __post_init__(self) -> None:
        for name in (
            "max_file_bytes",
            "max_movies",
            "max_picture_bytes",
            "max_total_picture_bytes",
            "max_total_string_bytes",
            "max_extras_per_movie",
            "max_total_extras",
            "max_custom_fields",
            "max_list_values_per_field",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class NativeWriteLimits:
    """Resource bounds applied before and while writing native catalogs."""

    max_file_bytes: int = 1024 * 1024 * 1024
    max_movies: int = 1_000_000
    max_picture_bytes: int = 64 * 1024 * 1024
    max_total_picture_bytes: int = 256 * 1024 * 1024
    max_total_string_bytes: int = 256 * 1024 * 1024
    max_extras_per_movie: int = 10_000
    max_total_extras: int = 100_000
    max_custom_fields: int = 10_000
    max_list_values_per_field: int = 100_000

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


class _BoundedWriter:
    """Reject output as soon as it exceeds its configured byte budget."""

    def __init__(self, stream: BinaryIO, limit: int, string_limit: int) -> None:
        self.stream = stream
        self.limit = limit
        self.string_limit = string_limit
        self.written = 0
        self.string_bytes = 0

    def write(self, data: bytes) -> int:
        if self.written + len(data) > self.limit:
            raise ValueError("native catalog exceeds output-size limit")
        count = self.stream.write(data)
        self.written += count
        return count

    def account_string(self, size: int) -> None:
        """Count encoded string payload bytes independently of total output bytes."""
        if self.string_bytes + size > self.string_limit:
            raise ValueError("native catalog exceeds cumulative string-size limit")
        self.string_bytes += size


@dataclass(frozen=True, slots=True)
class NativeCustomField:
    """A source-derived AMC 4.x custom-field definition."""

    tag: str
    name: str
    extension: str
    field_type: str
    default_value: str
    media_info: str
    multi_values: bool
    multi_value_separator: str
    remove_parentheses: bool
    patch_values: bool
    excluded_in_scripts: bool
    gui_properties: str
    list_values: tuple[str, ...]
    list_auto_add: bool
    list_sort: bool
    list_auto_complete: bool
    list_use_catalog_values: bool


@dataclass(frozen=True, slots=True)
class NativeCatalogProperties:
    """Catalog-level data that precedes modern native movie records."""

    version: str
    owner: str
    mail: str
    site: str
    description: str
    data_offset: int
    column_settings: str = ""
    gui_properties: str = ""
    custom_fields: tuple[NativeCustomField, ...] = ()


def identify_native_header(header: bytes, *, file_size: int | None = None) -> str:
    """Return the version for an exact source-derived native header."""
    if header in NATIVE_HEADERS:
        return NATIVE_HEADERS[header]
    size = len(header) if file_size is None else file_size
    if header.startswith(b" AMC_") and size < NATIVE_HEADER_SIZE:
        raise CorruptCatalogError(
            f"truncated native AMC header: expected {NATIVE_HEADER_SIZE} bytes, found {size}",
            offset=size,
        )
    if header.startswith(b" AMC_"):
        candidate = header[5:8].decode("ascii", errors="replace")
        known_versions = set(NATIVE_HEADERS.values())
        if candidate not in known_versions:
            raise UnsupportedVersionError(f"unsupported native AMC version: {candidate!r}")
    raise UnsupportedFormatError("file does not have a recognized native AMC header")


def read_native_properties(
    path: str | Path,
    *,
    encoding: str = "cp1252",
    limits: NativeReadLimits | None = None,
) -> NativeCatalogProperties:
    """Read catalog properties from native AMC 3.1–4.2 without reading movies."""
    limits = limits or NativeReadLimits()
    path = Path(path)
    file_size = path.stat().st_size
    if file_size > limits.max_file_bytes:
        raise CorruptCatalogError(
            f"native catalog exceeds file-size limit: {file_size} > {limits.max_file_bytes}"
        )
    with path.open("rb") as stream:
        bounded = _BoundedStringStream(stream, limits.max_total_string_bytes)
        return _read_native_properties_stream(bounded, file_size, encoding, limits)


def _read_native_properties_stream(
    stream: _BinaryReader, file_size: int, encoding: str, limits: NativeReadLimits
) -> NativeCatalogProperties:
    """Read modern properties from a stream positioned at its native header."""
    header = stream.read(NATIVE_HEADER_SIZE)
    version = identify_native_header(header, file_size=file_size)
    if version in {"1.0", "1.1", "2.1", "3.0"}:
        raise UnsupportedVersionError(
            f"catalog properties for fixed-record AMC {version} are not implemented"
        )
    owner = _read_string(stream, encoding)
    mail = _read_string(stream, encoding)
    if version in {"3.1", "3.3"}:
        _read_string(stream, encoding)  # Removed ICQ property.
    site = _read_string(stream, encoding)
    description = _read_string(stream, encoding)
    column_settings = ""
    gui_properties = ""
    custom_fields: tuple[NativeCustomField, ...] = ()
    if version >= "4.0":
        column_settings = _read_string(stream, encoding)
        gui_properties = _read_string(stream, encoding)
        count = _read_count(stream, "custom-field")
        if count > limits.max_custom_fields:
            raise CorruptCatalogError(
                "native catalog exceeds custom-field limit", offset=stream.tell() - 4
            )
        custom_fields = tuple(
            _read_custom_field(stream, version, encoding, limits) for _ in range(count)
        )
    return NativeCatalogProperties(
        version,
        owner,
        mail,
        site,
        description,
        stream.tell(),
        column_settings,
        gui_properties,
        custom_fields,
    )


class _BoundedStringStream:
    """Delegate binary reads while accounting for decoded string payload bytes."""

    def __init__(self, stream: BinaryIO, limit: int) -> None:
        self.stream = stream
        self.limit = limit
        self.string_bytes = 0

    def read(self, size: int = -1) -> bytes:
        return self.stream.read(size)

    def seek(self, offset: int, whence: int = 0) -> int:
        return self.stream.seek(offset, whence)

    def tell(self) -> int:
        return self.stream.tell()

    def account_string(self, size: int, offset: int) -> None:
        self.string_bytes += size
        if self.string_bytes > self.limit:
            raise CorruptCatalogError(
                "native catalog exceeds cumulative string-size limit", offset=offset
            )


def _read_string(stream: _BinaryReader, encoding: str) -> str:
    offset = stream.tell()
    raw_size = stream.read(4)
    if len(raw_size) != 4:
        raise CorruptCatalogError("truncated native string length", offset=offset)
    (size,) = struct.unpack("<i", raw_size)
    if size < 0 or size > _MAX_PROPERTY_BYTES:
        raise CorruptCatalogError(f"invalid native string length: {size}", offset=offset)
    account = getattr(stream, "account_string", None)
    if account is not None:
        account(size, offset)
    raw_value = stream.read(size)
    if len(raw_value) != size:
        raise CorruptCatalogError("truncated native string value", offset=stream.tell())
    try:
        return _decode_native_string(raw_value, encoding)
    except (LookupError, UnicodeDecodeError) as error:
        raise CorruptCatalogError(
            f"cannot decode native string using {encoding}: {error}", offset=offset + 4
        ) from error


def _read_custom_field(
    stream: _BinaryReader,
    version: str,
    encoding: str,
    limits: NativeReadLimits,
) -> NativeCustomField:
    tag = _read_string(stream, encoding)
    name = _read_string(stream, encoding)
    extension = _read_string(stream, encoding) if version >= "4.1" else ""
    field_type = _read_string(stream, encoding)
    default_value = _read_string(stream, encoding)
    media_info = _read_string(stream, encoding) if version >= "4.1" else ""
    multi_values = _read_bool(stream)
    separator = ","
    remove_parentheses = False
    patch_values = False
    if version >= "4.1":
        raw_separator = _read_exact(stream, 4, "multi-value separator")
        separator = _decode_native_string(raw_separator[:1], encoding) if raw_separator[0] else ","
        remove_parentheses = _read_bool(stream)
        patch_values = _read_bool(stream)
    excluded = _read_bool(stream)
    gui_properties = _read_string(stream, encoding)
    list_values: tuple[str, ...] = ()
    list_auto_add = list_sort = list_auto_complete = list_use_catalog_values = False
    if field_type.casefold() == "ftlist":
        count = _read_count(stream, "list-value")
        if count > limits.max_list_values_per_field:
            raise CorruptCatalogError(
                "native custom field exceeds list-value limit", offset=stream.tell() - 4
            )
        list_values = tuple(_read_string(stream, encoding) for _ in range(count))
        if version >= "4.1":
            list_auto_add = _read_bool(stream)
            list_sort = _read_bool(stream)
            list_auto_complete = _read_bool(stream)
            list_use_catalog_values = _read_bool(stream)
    return NativeCustomField(
        tag,
        name,
        extension,
        field_type,
        default_value,
        media_info,
        multi_values,
        separator,
        remove_parentheses,
        patch_values,
        excluded,
        gui_properties,
        list_values,
        list_auto_add,
        list_sort,
        list_auto_complete,
        list_use_catalog_values,
    )


def _read_exact(stream: _BinaryReader, size: int, label: str) -> bytes:
    offset = stream.tell()
    value = stream.read(size)
    if len(value) != size:
        raise CorruptCatalogError(f"truncated native {label}", offset=offset)
    return value


def _read_bool(stream: _BinaryReader) -> bool:
    offset = stream.tell()
    value = _read_exact(stream, 1, "boolean")[0]
    if value not in (0, 1):
        raise CorruptCatalogError(f"invalid native boolean: {value}", offset=offset)
    return bool(value)


def _read_count(stream: _BinaryReader, label: str) -> int:
    offset = stream.tell()
    (count,) = struct.unpack("<i", _read_exact(stream, 4, f"{label} count"))
    if count < 0 or count > 100_000:
        raise CorruptCatalogError(f"invalid native {label} count: {count}", offset=offset)
    return count


@dataclass(frozen=True, slots=True)
class NativeExtra:
    """An AMC 4.2 supplementary movie record."""

    checked: bool
    tag: str
    title: str
    category: str
    url: str
    description: str
    comments: str
    created_by: str
    picture_path: str
    picture_size: int
    picture_data: bytes = b""


@dataclass(frozen=True, slots=True)
class NativeCatalog:
    """A read-only native catalog result with parsed movie rows."""

    properties: NativeCatalogProperties
    movies: tuple["Movie", ...]
    movie_extras: tuple[tuple[NativeExtra, ...], ...] = ()


def read_native_catalog(
    path: str | Path,
    *,
    encoding: str = "cp1252",
    limits: NativeReadLimits | None = None,
    progress: Callable[[int], None] | None = None,
) -> NativeCatalog:
    """Read AMC 3.1–4.2 movie rows and source-derived AMC 4.2 extras."""
    path = Path(path)
    limits = limits or NativeReadLimits()
    file_size = path.stat().st_size
    if file_size > limits.max_file_bytes:
        raise CorruptCatalogError(
            f"native catalog exceeds file-size limit: {file_size} > {limits.max_file_bytes}"
        )
    with path.open("rb") as probe:
        header = probe.read(NATIVE_HEADER_SIZE)
    version = identify_native_header(header, file_size=file_size)
    if version in {"1.0", "1.1", "2.1", "3.0"}:
        return _read_legacy_catalog(path, version, encoding, limits, progress)
    movies: list[Movie] = []
    movie_extras: list[tuple[NativeExtra, ...]] = []
    total_picture_bytes = 0
    total_extras = 0
    with path.open("rb") as stream:
        bounded = _BoundedStringStream(stream, limits.max_total_string_bytes)
        properties = _read_native_properties_stream(bounded, file_size, encoding, limits)
        while bounded.read(1):
            bounded.seek(-1, 1)
            if len(movies) >= limits.max_movies:
                raise CorruptCatalogError(
                    f"native catalog exceeds movie-count limit: {limits.max_movies}",
                    offset=bounded.tell(),
                )
            movie, extras, picture_bytes = _read_movie(bounded, properties, encoding, limits)
            total_picture_bytes += picture_bytes
            if total_picture_bytes > limits.max_total_picture_bytes:
                raise CorruptCatalogError(
                    "native catalog exceeds cumulative picture-size limit",
                    offset=bounded.tell(),
                )
            total_extras += len(extras)
            if total_extras > limits.max_total_extras:
                raise CorruptCatalogError(
                    "native catalog exceeds cumulative supplementary-record limit",
                    offset=bounded.tell(),
                )
            movies.append(movie)
            if progress:
                progress(len(movies))
            movie_extras.append(extras)
    return NativeCatalog(properties, tuple(movies), tuple(movie_extras))


def _read_legacy_catalog(
    path: Path,
    version: str,
    encoding: str,
    limits: NativeReadLimits,
    progress: Callable[[int], None] | None = None,
) -> NativeCatalog:
    """Read the fixed-record AMC 1.0–3.0 layouts declared in movieclass_old.pas."""
    from .model import Movie

    layout, record_size = _legacy_layout(version)
    movies: list[Movie] = []
    total_picture_bytes = 0
    with path.open("rb") as stream:
        stream.seek(NATIVE_HEADER_SIZE)
        owner = mail = site = ""
        if version in {"2.1", "3.0"}:
            _, property_size = _layout(_LEGACY_PROPERTIES)
            raw_properties = _read_exact(stream, property_size, "legacy properties")
            property_layout, _ = _layout(_LEGACY_PROPERTIES)
            owner = str(_legacy_value(raw_properties, property_layout["owner"], encoding))
            site = str(_legacy_value(raw_properties, property_layout["site"], encoding))
            mail = str(_legacy_value(raw_properties, property_layout["mail"], encoding))
        properties = NativeCatalogProperties(version, owner, mail, site, "", stream.tell())
        while stream.read(1):
            stream.seek(-1, 1)
            if len(movies) >= limits.max_movies:
                raise CorruptCatalogError("native catalog exceeds movie-count limit")
            offset = stream.tell()
            record = stream.read(record_size)
            if len(record) != record_size:
                raise CorruptCatalogError("truncated legacy native movie record", offset=offset)

            def get(name: str, _r: bytes = record) -> object:
                return _legacy_value(_r, layout[name], encoding)

            def get_int(name: str, _r: bytes = record, _off: int = offset) -> int:
                value = get(name, _r)
                if not isinstance(value, int):
                    raise CorruptCatalogError(
                        f"expected integer legacy native field: {name}", offset=_off
                    )
                return value

            raw_rating = get_int("rating") if "rating" in layout else 0
            rating_map = {0: None, 1: 2.0, 2: 4.0, 3: 6.0, 4: 8.0, 5: 9.0}
            rating = rating_map.get(raw_rating)
            extras: dict[str, object] = {}
            raw_date = get_int("date") if "date" in layout else 0
            if raw_date:
                extras["native_legacy_date"] = raw_date
            picture_size = get_int("picture_size") if "picture_size" in layout else 0
            if picture_size < 0 or picture_size > limits.max_picture_bytes:
                raise CorruptCatalogError("invalid legacy native picture size", offset=offset)
            picture_data = _read_exact(stream, picture_size, "legacy picture data")
            total_picture_bytes += picture_size
            if total_picture_bytes > limits.max_total_picture_bytes:
                raise CorruptCatalogError(
                    "native catalog exceeds cumulative picture-size limit",
                    offset=stream.tell(),
                )
            if picture_data:
                extras["native_picture_base64"] = base64.b64encode(picture_data).decode("ascii")
            file_size_text = str(get("file_size_text"))
            file_size_value = _parse_native_int(file_size_text)
            if file_size_text and file_size_value is None:
                extras["native_file_size_text"] = file_size_text
            raw_number = get_int("number")
            extras["native_movie_number"] = raw_number
            raw_year = get_int("year")
            raw_length = get_int("length")
            try:
                movie = Movie(
                    number=max(raw_number, 0),
                    date=_native_date_text(_legacy_date_days(raw_date, version)),
                    original_title=str(get("original_title")),
                    translated_title=str(get("translated_title")),
                    director=str(get("director")),
                    producer=str(get("producer")),
                    country=str(get("country")),
                    year=None if raw_year < 0 else raw_year,
                    category=str(get("category")),
                    length=None if raw_length < 0 else raw_length,
                    actors=str(get("actors")),
                    url=str(get("url")),
                    description=str(get("description")),
                    comments=str(get("comments")),
                    video_format=str(get("video_format")),
                    file_size=file_size_value,
                    resolution=str(get("resolution")),
                    languages=str(get("languages")),
                    subtitles=str(get("subtitles")),
                    rating=rating,
                    checked=bool(get("checked")) if "checked" in layout else True,
                    picture=str(get("picture")) if "picture" in layout else "",
                    borrower=str(get("borrower")) if "borrower" in layout else "",
                    extras=extras,
                )
            except (TypeError, ValueError) as error:
                raise CorruptCatalogError(
                    f"invalid legacy native movie value: {error}", offset=offset
                ) from error
            movies.append(movie)
            if progress:
                progress(len(movies))
    if version in {"1.0", "1.1", "2.1"}:
        _read_legacy_sidecars(path, movies, encoding, limits)
    return NativeCatalog(properties, tuple(movies), tuple(() for _ in movies))


def _preserve_case(value: str) -> str:
    """`ConfigParser.optionxform` replacement that skips the default lowercasing."""
    return value


def _read_legacy_sidecars(
    path: Path, movies: list["Movie"], encoding: str, limits: NativeReadLimits
) -> None:
    """Apply the picture and borrower sidecars used before native AMC 3.0."""
    by_number = {movie.number: movie for movie in movies}
    picture_prefix = path.with_suffix("")
    for movie in movies:
        for extension in (".jpg", ".gif", ".png"):
            picture = picture_prefix.with_name(f"{picture_prefix.name}_{movie.number}{extension}")
            if picture.is_file():
                movie.picture = picture.name
                break

    borrowers = path.with_suffix(".amcl")
    if not borrowers.is_file():
        return
    size = borrowers.stat().st_size
    if size > limits.max_file_bytes:
        raise CorruptCatalogError(
            f"legacy borrower sidecar exceeds file-size limit: {size} > {limits.max_file_bytes}"
        )
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",), strict=False)
    # mypy disallows any instance-method reassignment regardless of signature;
    # replacing optionxform to disable default option-name lowercasing is
    # ConfigParser's own documented customization mechanism.
    parser.optionxform = _preserve_case  # type: ignore[method-assign,assignment]
    try:
        with borrowers.open(encoding=encoding) as stream:
            parser.read_file(stream)
        for borrower in parser.sections():
            for value in parser.options(borrower):
                try:
                    number = int(value)
                except ValueError as error:
                    raise CorruptCatalogError(
                        f"invalid movie number in legacy borrower sidecar: {value!r}"
                    ) from error
                borrowed_movie = by_number.get(number)
                if borrowed_movie is not None:
                    borrowed_movie.borrower = borrower
    except (configparser.Error, LookupError, UnicodeError) as error:
        raise CorruptCatalogError(f"cannot read legacy borrower sidecar: {error}") from error


def _layout(
    fields: tuple[tuple[str, str, int], ...],
) -> tuple[dict[str, tuple[int, str, int]], int]:
    result: dict[str, tuple[int, str, int]] = {}
    offset = 0
    for name, kind, size in fields:
        alignment = 4 if kind == "int" else 1
        offset = (offset + alignment - 1) // alignment * alignment
        result[name] = (offset, kind, size)
        offset += size + 1 if kind == "short" else size
    return result, (offset + 3) // 4 * 4


def _read_movie(
    stream: _BinaryReader,
    properties: NativeCatalogProperties,
    encoding: str,
    limits: NativeReadLimits,
    *,
    standalone: bool = False,
) -> tuple["Movie", tuple[NativeExtra, ...], int]:
    from .model import Movie

    version = properties.version
    record_offset = stream.tell()
    number = _read_int(stream, "movie number")
    date_added = _read_int(stream, "movie date")
    date_watched = _read_int(stream, "watched date") if version >= "4.2" else 0
    user_rating_raw = _read_int(stream, "user rating") if version >= "4.2" else -1
    rating_raw = _read_int(stream, "movie rating")
    if version < "3.5" and rating_raw != -1:
        rating_raw *= 10
    year = _read_int(stream, "movie year")
    length = _read_int(stream, "movie length")
    video_bitrate = _read_int(stream, "video bitrate")
    audio_bitrate = _read_int(stream, "audio bitrate")
    media_count = _read_int(stream, "media count")
    color_tag = _read_int(stream, "color tag") if version >= "4.1" else None
    checked = _read_bool(stream)
    media_label = _read_string(stream, encoding)
    if version >= "3.3":
        media_type = _read_string(stream, encoding)
        source = _read_string(stream, encoding)
    else:
        media_type = source = ""
    borrower = _read_string(stream, encoding)
    original_title = _read_string(stream, encoding)
    translated_title = _read_string(stream, encoding)
    director = _read_string(stream, encoding)
    producer = _read_string(stream, encoding)
    writer = _read_string(stream, encoding) if version >= "4.2" else ""
    composer = _read_string(stream, encoding) if version >= "4.2" else ""
    country = _read_string(stream, encoding)
    category = _read_string(stream, encoding)
    certification = _read_string(stream, encoding) if version >= "4.2" else ""
    actors = _read_string(stream, encoding)
    url = _read_string(stream, encoding)
    description = _read_string(stream, encoding)
    comments = _read_string(stream, encoding)
    file_path = _read_string(stream, encoding) if version >= "4.2" else ""
    video_format = _read_string(stream, encoding)
    audio_format = _read_string(stream, encoding)
    resolution = _read_string(stream, encoding)
    framerate_text = _read_string(stream, encoding)
    languages = _read_string(stream, encoding)
    subtitles = _read_string(stream, encoding)
    file_size_text = _read_string(stream, encoding)
    picture_path = _read_string(stream, encoding)
    picture_size = _read_int(stream, "picture size")
    if picture_size < 0 or picture_size > limits.max_picture_bytes:
        raise CorruptCatalogError(
            f"invalid native picture size: {picture_size}", offset=stream.tell() - 4
        )
    picture_data = _read_exact(stream, picture_size, "picture data")
    if standalone:
        from .custom_fields import check_tag

        count = _read_count(stream, "custom field")
        if count > limits.max_custom_fields:
            raise CorruptCatalogError("Too many clipboard fields", offset=stream.tell() - 4)
        custom_value_items = []
        seen = set()
        for _ in range(count):
            tag = _read_string(stream, encoding)
            check_tag(tag)
            if tag.casefold() in seen:
                raise CorruptCatalogError("Duplicate clipboard field", offset=stream.tell())
            seen.add(tag.casefold())
            custom_value_items.append((tag, _read_string(stream, encoding)))
    else:
        custom_value_items = (
            [(field.tag, _read_string(stream, encoding)) for field in properties.custom_fields]
            if version >= "4.0"
            else []
        )
    custom_values = dict(custom_value_items)
    native_extras = _read_movie_extras(stream, encoding, limits) if version >= "4.2" else ()
    extras: dict[str, object] = dict(custom_values)
    if custom_value_items:
        extras["native_custom_values"] = [
            {"tag": tag, "value": value} for tag, value in custom_value_items
        ]
    if date_added:
        extras["native_date"] = date_added
    watched_str = ""
    if date_watched:
        extras["native_date_watched"] = date_watched
        watched_str = _native_date_text(date_watched)
    if picture_data:
        extras["native_picture_base64"] = base64.b64encode(picture_data).decode("ascii")
    framerate = _parse_native_float(framerate_text)
    file_size = _parse_native_int(file_size_text)
    if framerate_text.strip() and (framerate is None or framerate_text != str(framerate)):
        extras["native_framerate_text"] = framerate_text
    if file_size is None and file_size_text.strip():
        extras["native_file_size_text"] = file_size_text
    extras["native_movie_number"] = number
    if native_extras:
        extras["native_supplementary_records"] = [
            {
                "checked": item.checked,
                "tag": item.tag,
                "title": item.title,
                "category": item.category,
                "url": item.url,
                "description": item.description,
                "comments": item.comments,
                "created_by": item.created_by,
                "picture_path": item.picture_path,
                "picture_base64": base64.b64encode(item.picture_data).decode("ascii"),
            }
            for item in native_extras
        ]
    try:
        movie = Movie(
            number=max(number, 0),
            original_title=original_title,
            translated_title=translated_title,
            date=_native_date_text(date_added),
            date_watched=watched_str,
            director=director,
            producer=producer,
            writer=writer,
            composer=composer,
            country=country,
            category=category,
            certification=certification,
            year=None if year < 0 else year,
            length=None if length < 0 else length,
            rating=None if rating_raw < 0 else rating_raw / 10,
            user_rating=None if user_rating_raw < 0 else user_rating_raw / 10,
            color_tag=color_tag or 0,
            borrower=borrower,
            media_label=media_label,
            media_type=media_type,
            media_count=None if media_count < 0 else media_count,
            source=source,
            file_path=file_path,
            languages=languages,
            subtitles=subtitles,
            video_format=video_format,
            video_bitrate=None if video_bitrate < 0 else video_bitrate,
            audio_format=audio_format,
            audio_bitrate=None if audio_bitrate < 0 else audio_bitrate,
            resolution=resolution,
            framerate=framerate,
            file_size=file_size,
            url=url,
            description=description,
            comments=comments,
            actors=actors,
            checked=checked,
            picture=picture_path,
            extras=extras,
        )
    except (TypeError, ValueError) as error:
        raise CorruptCatalogError(
            f"invalid native movie value: {error}", offset=record_offset
        ) from error
    extra_picture_bytes = sum(item.picture_size for item in native_extras)
    return movie, native_extras, picture_size + extra_picture_bytes


def _read_movie_extras(
    stream: _BinaryReader, encoding: str, limits: NativeReadLimits
) -> tuple[NativeExtra, ...]:
    count = _read_count(stream, "movie-extra")
    if count > limits.max_extras_per_movie:
        raise CorruptCatalogError(
            "native movie exceeds supplementary-record limit", offset=stream.tell() - 4
        )
    result: list[NativeExtra] = []
    for _ in range(count):
        checked = _read_bool(stream)
        tag, title, category, url, description, comments, created_by = (
            _read_string(stream, encoding) for _ in range(7)
        )
        picture_path = _read_string(stream, encoding)
        picture_size = _read_int(stream, "extra picture size")
        if picture_size < 0 or picture_size > limits.max_picture_bytes:
            raise CorruptCatalogError(
                f"invalid native extra picture size: {picture_size}", offset=stream.tell() - 4
            )
        picture_data = _read_exact(stream, picture_size, "extra picture data")
        result.append(
            NativeExtra(
                checked,
                tag,
                title,
                category,
                url,
                description,
                comments,
                created_by,
                picture_path,
                picture_size,
                picture_data,
            )
        )
    return tuple(result)


def _read_int(stream: _BinaryReader, label: str) -> int:
    return struct.unpack("<i", _read_exact(stream, 4, label))[0]


def _legacy_date_days(value: int, version: str) -> int:
    """Convert Delphi TTimeStamp.Date to days since the modern AMC epoch."""
    if value == 0 or (version == "2.1" and value == 693961):
        return 0
    return value - _AMC_DATE_EPOCH.toordinal()


def _native_date_text(value: int) -> str:
    if value == 0:
        return ""
    try:
        return (_AMC_DATE_EPOCH + timedelta(days=value)).isoformat()
    except OverflowError:
        # Keep out-of-range values in the native metadata for lossless writing.
        return ""


def _parse_native_float(value: str) -> float | None:
    if not value.strip():
        return None
    try:
        parsed = float(value.replace(",", "."))
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _native_framerate_string(value: float | None, retained: object) -> object:
    if isinstance(retained, str) and _parse_native_float(retained) == value:
        return retained
    if value is None:
        return "" if isinstance(retained, str) else retained
    return str(value)


def _parse_native_int(value: str) -> int | None:
    if not value.strip():
        return None
    try:
        return int(value)
    except ValueError:
        return None


def write_native_catalog(
    catalog: "Catalog",
    path: str | Path,
    *,
    encoding: str = "cp1252",
    limits: NativeWriteLimits | None = None,
    validate: Callable[[Path], None] | None = None,
) -> None:
    """Atomically write a source-derived AMC 4.2 catalog.

    Native-only values retained by :func:`read_native_catalog` are consumed from
    the ``native`` metadata namespace and each movie's ``extras`` mapping.
    """
    path = Path(path)
    limits = limits or NativeWriteLimits()
    movies = list(catalog)
    if len(movies) > limits.max_movies:
        raise ValueError("native catalog exceeds movie-count limit")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = unique_temporary_path(path)
    created = False
    try:
        with temporary.open("xb") as stream:
            created = True
            bounded = _BoundedWriter(stream, limits.max_file_bytes, limits.max_total_string_bytes)
            bounded.write(
                next(header for header, version in NATIVE_HEADERS.items() if version == "4.2")
            )
            native = catalog.metadata.get("native", {})
            if not isinstance(native, dict):
                raise TypeError("catalog native metadata must be an object")
            for key in ("owner", "mail", "site", "description"):
                _write_string(bounded, native.get(key, ""), encoding, key)
            custom_fields = native.get("custom_fields", [])
            if not isinstance(custom_fields, list):
                raise TypeError("native custom_fields metadata must be a list")
            if len(custom_fields) > limits.max_custom_fields:
                raise ValueError("native catalog exceeds custom-field limit")
            _write_string(bounded, native.get("column_settings", ""), encoding, "column settings")
            _write_string(bounded, native.get("gui_properties", ""), encoding, "GUI properties")
            _write_int(bounded, len(custom_fields))
            tags: list[str] = []
            for field in custom_fields:
                if not isinstance(field, dict):
                    raise TypeError("each native custom field must be an object")
                values = field.get("list_values", [])
                if (
                    isinstance(values, (list, tuple))
                    and len(values) > limits.max_list_values_per_field
                ):
                    raise ValueError("native custom field exceeds list-value limit")
                tag = _write_custom_field(bounded, field, encoding)
                tags.append(tag)
            total_extras = 0
            total_pictures = 0
            for movie in movies:
                records = movie.extras.get("native_supplementary_records", [])
                if not isinstance(records, list):
                    raise TypeError("native supplementary records must be a list")
                if len(records) > limits.max_extras_per_movie:
                    raise ValueError("native movie exceeds supplementary-record limit")
                total_extras += len(records)
                if total_extras > limits.max_total_extras:
                    raise ValueError("native catalog exceeds supplementary-record limit")
                pictures = [_picture_bytes(movie.extras, "native_picture_base64")]
                for record in records:
                    if not isinstance(record, dict):
                        raise TypeError("each native supplementary record must be an object")
                    pictures.append(_picture_bytes(record, "picture_base64"))
                if any(len(picture) > limits.max_picture_bytes for picture in pictures):
                    raise ValueError("native picture exceeds picture-size limit")
                total_pictures += sum(map(len, pictures))
                if total_pictures > limits.max_total_picture_bytes:
                    raise ValueError("native catalog exceeds cumulative picture-size limit")
                _write_movie_42(bounded, movie, tags, encoding, native.get("version"))
            stream.flush()
            os.fsync(stream.fileno())
        if validate is not None:
            validate(temporary)
        if path.exists():
            _backup_native_destination(path)
        replace_and_sync_directory(temporary, path)
    finally:
        if created:
            temporary.unlink(missing_ok=True)


def _backup_native_destination(path: Path) -> None:
    """Durably replace the source-shaped ``.bak`` copy before a native save."""
    backup = path.with_suffix(".bak")
    if backup == path:
        raise ValueError("native catalog backup path must differ from destination")
    temporary = unique_temporary_path(backup)
    created = False
    try:
        with path.open("rb") as source, temporary.open("xb") as destination:
            created = True
            shutil.copyfileobj(source, destination)
            destination.flush()
            os.fsync(destination.fileno())
        replace_and_sync_directory(temporary, backup)
    finally:
        if created:
            temporary.unlink(missing_ok=True)


def replace_and_sync_directory(source: Path, destination: Path) -> None:
    """Replace a file and persist its directory entry where the OS supports it."""
    check_destination(destination)
    if os.name == "nt":
        # Concurrent renames and short-lived open handles can block MoveFileEx.
        # Retry the same atomic replacement, then report any persistent error.
        for delay in (0.01, 0.02, 0.04, 0.08):
            try:
                source.replace(destination)
            except OSError as error:
                if getattr(error, "winerror", None) not in {5, 32, 33}:
                    raise
                sleep(delay)
                check_destination(destination)
            else:
                return
        source.replace(destination)
        return
    source.replace(destination)
    try:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        descriptor = os.open(destination.parent, flags)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as error:
        # The new file is in place. Many network and USB drives cannot sync a folder,
        # and an error here would report a failed save although the file has changed.
        if error.errno not in _NO_FOLDER_SYNC:
            raise


def unique_temporary_path(destination: Path) -> Path:
    """Return a same-directory temporary path unique to one writer."""
    return destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")


def _encode_native_string(value: str, encoding: str) -> bytes:
    """Encode text for a native string field, inverting `_decode_native_string`'s
    lossless preservation of Windows-1252's five undefined byte positions.

    A genuine AMC catalog can contain one of those five raw bytes (0x81, 0x8D,
    0x8F, 0x90, 0x9D) in a string field; `_decode_native_string` reads it back
    as the identically-numbered Unicode code point rather than raising or
    dropping it. Without this inverse, re-encoding that exact string with
    plain `str.encode("cp1252")` fails outright, since cp1252 has no mapping
    for those five code points at all -- a real round-trip gap found via a
    genuine AMC 4.2 native catalog contributed by a user for local debugging.
    """
    try:
        return value.encode(encoding)
    except UnicodeEncodeError:
        if encoding.casefold().replace("-", "") not in {"cp1252", "windows1252"}:
            raise
        undefined = {0x81, 0x8D, 0x8F, 0x90, 0x9D}
        result = bytearray()
        for character in value:
            code_point = ord(character)
            if code_point in undefined:
                result.append(code_point)
            else:
                result.extend(character.encode("cp1252"))
        return bytes(result)


def _write_string(stream: _BinaryWriter, value: object, encoding: str, label: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"native {label} must be a string")
    try:
        raw = _encode_native_string(value, encoding)
    except (LookupError, UnicodeEncodeError) as error:
        raise ValueError(f"cannot encode native {label} using {encoding}: {error}") from error
    if len(raw) > _MAX_PROPERTY_BYTES:
        raise ValueError(f"native {label} exceeds string-size limit")
    if isinstance(stream, _BoundedWriter):
        stream.account_string(len(raw))
    _write_int(stream, len(raw))
    stream.write(raw)


def _write_int(stream: _BinaryWriter, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("native integer value must be an integer")
    try:
        stream.write(struct.pack("<i", value))
    except struct.error as error:
        raise ValueError(f"native integer is outside the signed 32-bit range: {value}") from error


def _write_bool(stream: _BinaryWriter, value: object, label: str) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"native {label} must be a boolean")
    stream.write(bytes((value,)))


def _write_custom_field(stream: _BinaryWriter, field: dict[str, object], encoding: str) -> str:
    tag = field.get("tag", "")
    for key in ("tag", "name", "extension", "field_type", "default_value", "media_info"):
        _write_string(stream, field.get(key, ""), encoding, f"custom field {key}")
    _write_bool(stream, field.get("multi_values", False), "custom multi_values")
    separator = field.get("multi_value_separator", ",")
    if not isinstance(separator, str):
        raise TypeError("native custom-field separator must be a string")
    try:
        encoded_separator = separator.encode(encoding)
    except (LookupError, UnicodeEncodeError) as error:
        raise ValueError(
            f"cannot encode native custom-field separator using {encoding}: {error}"
        ) from error
    if len(encoded_separator) > 1:
        raise ValueError("native custom-field separator must encode to at most one byte")
    stream.write(encoded_separator.ljust(4, b"\0"))
    for key in ("remove_parentheses", "patch_values", "excluded_in_scripts"):
        _write_bool(stream, field.get(key, False), f"custom {key}")
    _write_string(stream, field.get("gui_properties", ""), encoding, "custom GUI properties")
    if str(field.get("field_type", "")).casefold() == "ftlist":
        values = field.get("list_values", [])
        if not isinstance(values, (list, tuple)):
            raise TypeError("native custom-field list_values must be a list")
        _write_int(stream, len(values))
        for value in values:
            _write_string(stream, value, encoding, "custom list value")
        for key in ("list_auto_add", "list_sort", "list_auto_complete", "list_use_catalog_values"):
            _write_bool(stream, field.get(key, False), f"custom {key}")
    return str(tag)


def _retained_int(extras: dict[str, object], key: str, default: int) -> int:
    value = extras.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"movie extra {key} must be an integer")
    return value


def _native_date_value(number: int, field: str, value: str) -> int:
    if not value:
        return 0
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"movie {number} {field} must be YYYY-MM-DD for AMC export") from error
    if parsed.isoformat() != value:
        raise ValueError(f"movie {number} {field} must be YYYY-MM-DD for AMC export")
    days = (parsed - _AMC_DATE_EPOCH).days
    if days == 0:
        raise ValueError(f"movie {number} {field} 1899-12-30 is AMC's unset date")
    return days


def _retained_rating(movie: "Movie") -> int:
    """Return the retained user rating as a finite native tenths integer."""
    value = (
        movie.user_rating
        if movie.user_rating is not None
        else movie.extras.get("native_user_rating", -0.1)
    )
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("movie extra native_user_rating must be a number")
    if not math.isfinite(value):
        raise ValueError("movie extra native_user_rating must be finite")
    return round(value * 10)


def _picture_bytes(extras: dict[str, object], key: str) -> bytes:
    value = extras.get(key, "")
    if not isinstance(value, str):
        raise TypeError(f"movie extra {key} must be a base64 string")
    try:
        return base64.b64decode(value, validate=True) if value else b""
    except ValueError as error:
        raise ValueError(f"movie extra {key} is not valid base64") from error


def _write_movie_42(
    stream: _BinaryWriter,
    movie: "Movie",
    tags: list[str],
    encoding: str,
    source_version: object,
    *,
    standalone: bool = False,
) -> None:
    extras = movie.extras
    rating = -1 if movie.rating is None else round(movie.rating * 10)
    if movie.date_watched:
        date_watched = _native_date_value(movie.number, "date watched", movie.date_watched)
    else:
        retained = extras.get("native_date_watched", 0)
        # A representable retained date must not restore a date the user cleared.
        date_watched = (
            retained if isinstance(retained, int) and not _native_date_text(retained) else 0
        )
    if movie.date:
        date_added = _native_date_value(movie.number, "date added", movie.date)
    else:
        date_added = _retained_int(extras, "native_date", 0)
        # Older JSON imports used native_date for the unconverted legacy word.
        if source_version in ("2.1", "3.0"):
            date_added = _legacy_date_days(date_added, str(source_version))
        elif _native_date_text(date_added):
            date_added = 0  # The user cleared this date.
    integers = (
        _retained_int(extras, "native_movie_number", movie.number),
        date_added,
        date_watched,
        _retained_rating(movie),
        rating,
        -1 if movie.year is None else movie.year,
        -1 if movie.length is None else movie.length,
        -1 if movie.video_bitrate is None else movie.video_bitrate,
        -1 if movie.audio_bitrate is None else movie.audio_bitrate,
        -1 if movie.media_count is None else movie.media_count,
        (
            movie.color_tag
            if movie.color_tag is not None
            else _retained_int(extras, "native_color_tag", 0)
        ),
    )
    for value in integers:
        _write_int(stream, value)
    _write_bool(stream, movie.checked, "movie checked")
    strings = (
        movie.media_label,
        movie.media_type,
        movie.source,
        movie.borrower,
        movie.original_title or ("" if movie.translated_title else movie.title),
        movie.translated_title,
        movie.director,
        movie.producer,
        movie.writer or extras.get("native_writer", ""),
        movie.composer or extras.get("native_composer", ""),
        movie.country,
        movie.category,
        movie.certification or extras.get("native_certification", ""),
        movie.actors,
        movie.url,
        movie.description,
        movie.comments,
        movie.file_path or extras.get("native_file_path", ""),
        movie.video_format,
        movie.audio_format,
        movie.resolution,
        _native_framerate_string(
            movie.framerate,
            extras.get("xml_framerate_text", extras.get("native_framerate_text", "")),
        ),
        movie.languages,
        movie.subtitles,
        extras.get("xml_file_size_text", extras.get("native_file_size_text", ""))
        if movie.file_size is None
        else str(movie.file_size),
    )
    for index, text_value in enumerate(strings):
        _write_string(stream, text_value, encoding, f"movie string {index}")
    _write_string(stream, movie.picture, encoding, "movie picture path")
    picture = _picture_bytes(extras, "native_picture_base64")
    _write_int(stream, len(picture))
    stream.write(picture)
    ordered = extras.get("native_custom_values")
    ordered_values: list[object] | None = None
    if (
        isinstance(ordered, list)
        and len(ordered) == len(tags)
        and all(
            isinstance(item, dict) and item.get("tag") == tag for item, tag in zip(ordered, tags)
        )
    ):
        ordered_values = [item.get("value", "") for item in ordered]
    if standalone:
        _write_int(stream, len(tags))
    for index, tag in enumerate(tags):
        if standalone:
            _write_string(stream, tag, encoding, "custom field tag")
        custom_value = ordered_values[index] if ordered_values is not None else extras.get(tag, "")
        _write_string(stream, custom_value, encoding, f"custom value {tag}")
    records = extras.get("native_supplementary_records", [])
    if not isinstance(records, list):
        raise TypeError("native supplementary records must be a list")
    _write_int(stream, len(records))
    for record in records:
        if not isinstance(record, dict):
            raise TypeError("each native supplementary record must be an object")
        _write_bool(stream, record.get("checked", False), "supplementary checked")
        for key in (
            "tag",
            "title",
            "category",
            "url",
            "description",
            "comments",
            "created_by",
            "picture_path",
        ):
            _write_string(stream, record.get(key, ""), encoding, f"supplementary {key}")
        picture = _picture_bytes(record, "picture_base64")
        _write_int(stream, len(picture))
        stream.write(picture)


# TMovie.SaveToMemory passes Version=99 and Standalone=True. This is a
# single 4.2 record with counted tag/value pairs and no catalog header.
CLIPBOARD_LIMIT = 64 * 1024 * 1024


def encode_clipboard_movie(movie: Movie, fields: dict[str, str], encoding: str = "cp1252") -> bytes:
    from dataclasses import replace

    from .custom_fields import check_tag

    data = io.BytesIO()
    for tag in fields:
        check_tag(tag)
    extras = dict(movie.extras)
    # An imported catalog can retain an earlier number after renumbering.
    extras["native_movie_number"] = movie.number
    extras["native_custom_values"] = [{"tag": tag, "value": value} for tag, value in fields.items()]
    writer = _BoundedWriter(data, CLIPBOARD_LIMIT, CLIPBOARD_LIMIT)
    _write_movie_42(
        writer, replace(movie, extras=extras), list(fields), encoding, None, standalone=True
    )
    return data.getvalue()


def decode_clipboard_movie(payload: bytes, encoding: str = "cp1252") -> Movie:
    if len(payload) > CLIPBOARD_LIMIT:
        raise CorruptCatalogError("Clipboard record too large", offset=0)
    data = io.BytesIO(payload)
    props = NativeCatalogProperties("4.2", "", "", "", "", 0)
    movie, _, _ = _read_movie(data, props, encoding, NativeReadLimits(), standalone=True)
    return movie
