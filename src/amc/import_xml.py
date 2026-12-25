"""Read XML files of other movie programs into a separate catalog for the review."""

from __future__ import annotations

import codecs
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .catalog import Catalog
from .import_notes import Keeper, note
from .import_values import is_blank, iso_date, minutes, no_date, rating, whole, year
from .model import Movie
from .xml_text import clean_xml

XML_LIMIT = 128 * 1024**2
XML_SUFFIXES = {".xml", ".nfo", ".gcs"}
_DECLARATION = re.compile(r"\s*<\?xml[^>]*\?>")
_DECLARED = re.compile(r"""<\?xml[^>]*?encoding\s*=\s*["']([\w.:-]+)["']""")
_PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".tbn", ".gif", ".bmp")


def _as_windows(error: UnicodeError) -> tuple[str, int]:
    """Read single bytes that are not valid UTF-8 as Windows-1252."""
    if not isinstance(error, UnicodeDecodeError):
        raise error
    raw = error.object[error.start : error.end]
    return raw.decode("cp1252", errors="replace"), error.end


codecs.register_error("amc_windows", _as_windows)


@dataclass
class XmlDocument:
    """The roots of a file. Kodi can put several in one file, with a web address below."""

    roots: list[ET.Element]
    tail: str = ""
    keeper: Keeper = field(default_factory=Keeper)


def decode_text(raw: bytes, encoding: str, keeper: Keeper) -> str:
    """Decode an XML file. *encoding* replaces the encoding that the file declares."""
    for mark, name in (
        (codecs.BOM_UTF8, "utf-8"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16"),
    ):
        if raw.startswith(mark):
            encoding = name
            raw = raw.removeprefix(mark) if name == "utf-8" else raw
    if not encoding:
        declared = _DECLARED.match(raw[:300].decode("latin-1"))
        encoding = declared[1] if declared else "utf-8"
    try:
        known = codecs.lookup(encoding).name
    except LookupError:
        raise ValueError(f"The text encoding {encoding[:40]!r} is not known.") from None
    try:
        return raw.decode(known)
    except UnicodeDecodeError:
        text = raw.decode(known, errors="amc_windows" if known == "utf-8" else "replace")
        keeper.more.append(
            note(
                "Some characters do not fit the encoding {name}. Check the accents, "
                "or choose another text encoding.",
                name=known.upper(),
            )
        )
        return text


def parse_xml(text: str) -> XmlDocument:
    """Parse text without document types and entities."""
    text = _DECLARATION.sub("", text.lstrip("\ufeff"), count=1)

    def parse(source: str) -> ET.Element:
        try:
            return fromstring(source, forbid_dtd=True)
        except DefusedXmlException:
            raise ValueError(
                "The file has a document type or entities. They can harm this computer, "
                "so it is not read."
            ) from None

    try:
        return XmlDocument([parse(text)])
    except ET.ParseError as first:
        text = clean_xml(text)
        try:
            wrapper = parse(f"<files>{_DECLARATION.sub('', text)}</files>")
        except ET.ParseError:
            raise ValueError(f"This is not a complete XML file: {first}") from None
        if not len(wrapper):
            raise ValueError("This file has no movie data, only text.") from None
        tail = "\n".join(filter(None, ((node.tail or "").strip() for node in wrapper)))
        return XmlDocument(list(wrapper), tail)


def text_of(node: ET.Element | None, name: str) -> str:
    """Return the text of the first child with this name, whatever its case."""
    if node is None:
        return ""
    found = node.find(name)
    if found is None:
        found = next((child for child in node if tag_of(child) == name.casefold()), None)
    return "" if found is None else (found.text or "").strip()


def tag_of(node: ET.Element) -> str:
    return node.tag.rpartition("}")[2].casefold() if isinstance(node.tag, str) else ""


def flat_text(node: ET.Element) -> str:
    """Write an element with all its parts on a few lines, so that no value is lost."""
    parts = [f"{name}: {value.strip()}" for name, value in node.attrib.items() if value.strip()]
    if (node.text or "").strip():
        parts.insert(0, (node.text or "").strip())
    for child in node:
        if text := flat_text(child):
            parts.append(f"{child.tag}: {text}" if len(child) or child.attrib else text)
    return "; ".join(parts)


class Entry:
    """One movie of a file while it is read."""

    def __init__(self, keeper: Keeper, source: Path | None) -> None:
        self.keeper = keeper
        self.folder = None if source is None else source.parent
        self.values: dict[str, object] = {}
        self.extras: dict[str, object] = {}
        self.records: list[dict[str, object]] = []

    def text(self, name: str, text: str) -> None:
        """Fill a text field that is still blank."""
        if text.strip() and not self.values.get(name):
            self.values[name] = text.strip()

    def keep(self, name: str, text: str) -> None:
        self.keeper.keep(self.extras, name, text.strip())

    def flag(self, name: str, text: str) -> None:
        """Keep a mark. Programs also write one for every movie that does not have it."""
        if text.strip().casefold() not in {"", "0", "false", "no"}:
            self.keep(name, "Yes" if text.strip().casefold() in {"1", "true", "yes"} else text)

    def _read(self, name: str, label: str, text: str, value: object) -> None:
        if value in (None, ""):
            if not is_blank(text):
                self.keeper.not_read(self.extras, label, text)
        elif self.values.get(name) in (None, ""):
            self.values[name] = value

    def whole(self, name: str, label: str, text: str) -> None:
        self._read(name, label, text, whole(text))

    def year(self, text: str, label: str = "Year") -> None:
        if text.strip() == "0":
            return
        self._read("year", label, text, year(text))

    def length(self, text: str, label: str = "Length") -> None:
        found = minutes(text)
        if found != 0:
            self._read("length", label, text, found)

    def rating(self, name: str, label: str, text: str, best: float = 10) -> None:
        # Programs write 0 for a movie without a rating.
        if (found := rating(text, best)) != 0:
            self._read(name, label, text, found)

    def date(self, name: str, label: str, text: str) -> None:
        if not no_date(text):
            self._read(name, label, text, iso_date(text))

    def picture(self, link: str) -> None:
        if is_web_address(link):
            self.keep("Picture address", link)
        else:
            self.text("picture", link)

    def extra(self, title: str, **details: object) -> None:
        self.records.append({"title": title, "description": "", "picture_path": "", **details})

    def near(self, *stems: str) -> str:
        """Return the first picture next to the file with one of these names."""
        if self.folder is None:
            return ""
        for stem in stems:
            # A name from the file must not lead to another folder.
            name = re.sub("^(?:Images|movies)/", "", stem)
            if not name or len(name) > 200 or re.search(r"[/\\:\x00]", name):
                continue
            for suffix in _PICTURES:
                if (self.folder / f"{stem}{suffix}").is_file():
                    return f"{stem}{suffix}"
        return ""

    def movie(self) -> Movie:
        extras = dict(self.extras)
        if self.records:
            extras["native_supplementary_records"] = self.records
        return Movie(**self.values, extras=extras)  # type: ignore[arg-type]


def is_web_address(link: str) -> bool:
    return bool(re.match(r"\s*(?:https?|ftp|image)://", link, re.IGNORECASE))


Reader = Callable[[XmlDocument, "Path | None"], "list[Movie]"]


def reader_for(document: XmlDocument) -> Reader | None:
    """Return the adapter for a file, or None when it is not from a known program."""
    from .import_dvdprofiler import read_dvdprofiler
    from .import_gcstar import read_gcstar
    from .import_kodi import KODI_ROOTS, read_kodi

    names = [tag_of(root) for root in document.roots]
    if all(name in KODI_ROOTS for name in names):
        return read_kodi
    if len(names) > 1:
        return None
    root = document.roots[0]
    children = {tag_of(node) for node in root}
    if names[0] == "collection":
        if root.get("type") or "item" in children:
            return read_gcstar
        if "dvd" in children or not children:
            return read_dvdprofiler
    if names[0] == "dvd":  # One profile that was exported alone.
        return read_dvdprofiler
    return None


def read_document(raw: bytes, encoding: str = "") -> XmlDocument:
    if len(raw) > XML_LIMIT:
        raise ValueError(f"The file is larger than {XML_LIMIT // 1024**2} MiB.")
    keeper = Keeper()
    if not raw.strip():
        raise ValueError("The file is empty.")
    document = parse_xml(decode_text(raw, encoding, keeper))
    document.keeper = keeper
    return document


def foreign_catalog(
    document: XmlDocument, source: Path | None, metadata: Mapping[str, object] | None = None
) -> Catalog | None:
    """Return the movies of another program, or None when no adapter knows the file.

    *source* finds pictures next to the file. *metadata* has the custom fields of the catalog.
    """
    reader = reader_for(document)
    if reader is None:
        return None
    movies = reader(document, source)
    if not movies:
        raise ValueError("The file has no movies.")
    missing_titles(movies, document.keeper)
    movies = into_custom_fields(movies, document.keeper, metadata)
    catalog = Catalog(movies)
    catalog.notes = document.keeper.notes()
    return catalog


def missing_titles(movies: list[Movie], keeper: Keeper) -> None:
    if count := sum(not (movie.title or movie.original_title).strip() for movie in movies):
        keeper.more.append(note("Movies without a title: {count}", count=count))


def into_custom_fields(
    movies: list[Movie], keeper: Keeper, metadata: Mapping[str, object] | None
) -> list[Movie]:
    """Move extra values into the custom fields of the catalog that have the same name."""
    from .csv_custom import CustomColumns

    custom = CustomColumns(metadata)
    headings = custom.headings
    if not headings:
        return movies
    result = []
    for movie in movies:
        cells = {
            headings[name.casefold()]: name
            for name, value in movie.extras.items()
            if name.casefold() in headings and isinstance(value, str)
        }
        for target, name in cells.items():
            try:
                filled = custom.filled(movie, {target: str(movie.extras[name])})
            except ValueError:
                continue  # The value does not fit, so it stays an extra value.
            extras = {key: value for key, value in filled.extras.items() if key != name}
            movie = Movie.from_dict({**filled.to_dict(), "extras": extras})
            keeper.kept[name] -= 1
        result.append(movie)
    return result
