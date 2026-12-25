"""Read movie and TV collections of GCstar (.gcs files)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .import_notes import note
from .import_values import is_blank, names, no_date, person, year
from .import_xml import Entry, XmlDocument, flat_text, tag_of
from .model import Movie

FILM_TYPES = {"", "gcfilms", "gctvseries", "gctvepisodes"}
# GCstar stores these ages for choices without a number.
_AGES = {"0": "", "1": "", "2": "All ages", "5": "Parental guidance"}
_LISTS = {
    "genre": "category",
    "country": "country",
    "director": "director",
    "directors": "director",
    "producer": "producer",
    "writer": "writer",
    "screenplay": "writer",
    "music": "composer",
    "subt": "subtitles",
}
_TEXTS = {
    "title": "title",
    "original": "original_title",
    "format": "media_type",
    "place": "media_label",
    "video": "video_format",
    "trailer": "file_path",
    "synopsis": "description",
    "comment": "comments",
}
_LABELS = {
    "id": "GCstar ID",
    "region": "Region",
    "identifier": "Identifier",
    "serie": "Series",
    "series": "Series",
    "rank": "Series number",
    "season": "Season",
    "part": "Part",
    "episode": "Episode",
    "firstaired": "First aired",
    "lenddate": "Lent on",
    "tags": "Tags",
    "borrowings": "Earlier loans",
    "location": "Location",
}
_FLAGS = {"seen": "Seen", "favourite": "Favorite"}
_DEFAULTS = {"identifier": {"0"}, "rank": {"0"}, "borrowings": set(), "region": {"0"}}


def _rows(node: ET.Element) -> list[list[str]]:
    """Return the lines of a list. Each line has one or more columns."""
    return [
        [(col.text or "").strip() for col in line] or [(line.text or "").strip()] for line in node
    ]


def _values(item: ET.Element) -> list[tuple[str, str, list[list[str]]]]:
    """Return every value as its name, its text and its lines.

    Older versions write lists as attributes with commas, and newer ones as elements.
    """
    found = []
    for name, text in item.items():
        found.append((name.casefold(), text.strip(), [[p.strip()] for p in re.split("[,;]", text)]))
    for node in item:
        rows = _rows(node)
        text = (node.text or "").strip()
        if not rows:
            rows = [[part.strip()] for part in re.split("[,;]", text)]
        elif not text:
            text = "\n".join(" · ".join(filter(None, row)) for row in rows)
        found.append((tag_of(node), text or flat_text(node), rows))
    return found


def _read(entry: Entry, item: ET.Element) -> Movie:
    title = name = ""
    for key, text, rows in _values(item):
        if not text:
            continue
        if key == "title":
            title = text
        elif key == "name":
            name = text
        elif key in _TEXTS:
            entry.text(_TEXTS[key], text)
        elif key in _LISTS:
            entry.text(_LISTS[key], names(row[0] for row in rows))
        elif key == "date":
            if year(text) is not None and not re.fullmatch(r"\D*\d{4}\D*", text):
                entry.keep("Release date", text)
            entry.year(text, "Release date")
        elif key in {"time", "duration"}:
            entry.length(text, "Time")
        elif key == "actors":
            entry.text("actors", names(person(row[0], ", ".join(row[1:])) for row in rows))
        elif key == "audio":
            entry.text("languages", names(row[0] for row in rows))
            entry.text("audio_format", names(row[1] for row in rows if len(row) > 1))
        elif key in {"image", "cover"}:
            entry.picture(text)
        elif key == "backpic":
            entry.extra("Back cover", picture_path=text)
        elif key == "webpage":
            # The address is followed by ## and the name of the website.
            address, _, website = text.partition("##")
            entry.text("url", address)
            entry.text("source", website)
        elif key == "added":
            entry.date("date", "Added", text)
        elif key == "id" and text.isascii() and text.isdecimal() and 0 < int(text[:10]) < 2**31:
            entry.values["number"] = int(text)
        elif key == "number":
            entry.whole("media_count", "Number of discs", text)
        elif key == "rating":
            entry.rating("user_rating", "Rating", text)
        elif key == "ratingpress":
            entry.rating("rating", "Press rating", text)
        elif key == "age":
            entry.text("certification", _AGES.get(text, text))
        elif key == "borrower":
            entry.text("borrower", "" if is_blank(text) else text)
        elif key in _FLAGS:
            entry.flag(_FLAGS[key], text)
        elif key == "lenddate" and no_date(text) or text in _DEFAULTS.get(key, ()):
            continue
        elif key.startswith("gcsfield") or key not in _LABELS:
            entry.keep(key.capitalize(), text)
        else:
            entry.keep(_LABELS[key], text)
    entry.text("title", title or name)
    if name and title and name.casefold() != title.casefold():
        entry.keep("Series", name)
    return entry.movie()


def read_gcstar(document: XmlDocument, source: Path | None) -> list[Movie]:
    root = document.roots[0]
    kind = root.get("type", "")
    if kind.casefold() not in FILM_TYPES:
        raise ValueError(
            f"This GCstar collection has the type {kind[:40]!r}. Only movies and TV series fit."
        )
    keeper = document.keeper
    nodes = [node for node in root if tag_of(node) == "item"]
    for node in root:
        if tag_of(node) not in {"item", "information"}:
            keeper.left_out[str(node.tag)] += 1
    movies = [_read(Entry(keeper, source), node) for node in nodes]
    if any(movie.borrower and "Lent on" in movie.extras for movie in movies):
        keeper.more.append(note("Loan dates are kept as extra values, not as loan history."))
    return movies
