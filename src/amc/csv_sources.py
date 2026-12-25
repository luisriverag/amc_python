"""Recognize the encoding, the separator and the headings of CSV files from other programs."""

from __future__ import annotations

import codecs
import csv
import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

AUTO = "auto"
CSV_SUFFIXES = {".csv", ".tsv", ".txt"}
_SEPARATORS = (",", ";", "\t", "|")
_SAMPLE_ROWS = 50
# A long description is larger than the limit that Python starts with.
CELL_LIMIT = 16 * 1024 * 1024

# Headings of other programs, by movie field. The first one that a file has gets the field.
_MEANINGS = {
    "title": "name, movie title, movie, film, film title, titre, título, titel, titolo",
    "original_title": "original name, original movie title, originaltitel, titre original, "
    "título original",
    "director": "directors, director(s), directed by, regie, regisseur, réalisateur, regista",
    "producer": "producers, producer(s), produzent, producteur, productor",
    "writer": "writers, writer(s), screenwriter, screenwriters, drehbuch, scénariste, guionista",
    "composer": "composers, musician, musicians, music, musik, musique, música",
    "actors": "cast, actor, actor(s), stars, darsteller, schauspieler, acteurs, actores, reparto",
    "category": "genres, genre, genre(s), género, géneros",
    "country": "countries, country of origin, land, pays, país",
    "length": "runtime (mins), runtime, running time, run time, duration, length (min), dauer, "
    "laufzeit, durée, duración, durata",
    "year": "movie release year, release year, production year, year released, jahr, année, "
    "año, anno, ano",
    "rating": "imdb rating, tmdb rating, community rating, bewertung, valoración",
    "user_rating": "your rating, my rating, personal rating, meine bewertung",
    "certification": "audience rating, mpaa, mpaa rating, rated, age rating, certificate, fsk",
    "media_type": "format, medium, media",
    "media_count": "no. of discs/tapes, nr of discs, no. of discs, number of discs, discs",
    "description": "plot, synopsis, overview, summary, storyline, beschreibung, handlung, "
    "résumé, sinopsis",
    "comments": "notes, personal notes, review, notiz, notizen, kommentar, commentaires, "
    "comentarios",
    "borrower": "loaned to, lent to, verliehen an, prêté à, prestado a",
    "date": "date added, added date, added, purchase date, datum, hinzugefügt",
    "date_watched": "watched date, viewing date, date seen, last watched, last viewed, gesehen am",
    "url": "letterboxd uri, imdb url, link, uri, web page",
    "languages": "language, spoken languages, sprache, sprachen, langues, idiomas",
    "audio_format": "audio tracks, audio",
    "subtitles": "subtitle, untertitel, sous-titres, subtítulos",
    "picture": "front cover, cover, poster, image",
}
MEANINGS = {name: tuple(text.split(", ")) for name, text in _MEANINGS.items()}


@dataclass(frozen=True)
class CsvSource:
    """A program that is known by its headings."""

    name: str
    needs: frozenset[str]
    fields: dict[str, str] = field(default_factory=dict)
    best_rating: int = 10


SOURCES = (
    CsvSource(
        "Letterboxd",
        frozenset({"name", "letterboxd uri"}),
        {"rating": "user_rating", "review": "comments"},
        best_rating=5,
    ),
    CsvSource(
        "Letterboxd",
        frozenset({"position", "name", "url", "description"}),
        {"description": "comments"},
    ),
    CsvSource(
        "IMDb",
        frozenset({"const", "title type"}),
        {"description": "comments", "created": "date"},
    ),
    CsvSource(
        "Movie Collector",
        frozenset({"index", "running time", "title"}),
        {"index": "number"},
    ),
)


def find_source(headings: Iterable[str]) -> CsvSource | None:
    known = {heading.strip().casefold() for heading in headings}
    return next((source for source in SOURCES if source.needs <= known), None)


def guess_fields(
    headings: Iterable[str], source: CsvSource | None, taken: Collection[str]
) -> dict[str, str]:
    """Return movie fields for headings with another name. *taken* fields stay as they are."""
    free = {heading.strip().casefold(): heading.strip() for heading in headings if heading.strip()}
    result: dict[str, str] = {}
    used = set(taken)
    for heading, target in (source.fields if source else {}).items():
        if heading in free and target not in used:
            result[free.pop(heading)] = target
            used.add(target)
    for target, names in MEANINGS.items():
        for name in names:
            if target not in used and name in free:
                result[free.pop(name)] = target
                used.add(target)
    return result


def find_encoding(raw: bytes) -> str:
    """Return UTF-8 or UTF-16 when the bytes fit, or else Windows-1252."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if b"\0" in raw[:200]:  # Text of UTF-16 without a mark has a zero in every second byte.
        return "utf-16-le" if raw[1:2] == b"\0" else "utf-16-be"
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return "cp1252"
    return "utf-8-sig"


def _first_line(text: str) -> tuple[str, str]:
    """Return the separator of a ``sep=;`` line, which Excel reads and hides."""
    line = re.match(r'\ufeff?"?sep=(.)"?[^\S\t\r\n]*(?:\r\n|\r|\n)', text, re.IGNORECASE)
    return (line[1], text[line.end() :]) if line else ("", text)


def find_separator(text: str, quote: str = '"') -> str:
    """Return the character that splits the first rows most evenly, or blank text."""
    named, text = _first_line(text)
    if named:
        return named
    # The last line of a sample can be cut off.
    lines = text.lstrip("\ufeff").splitlines(keepends=True)[: _SAMPLE_ROWS * 4]
    best, chosen = (0.0, 0), ""
    for separator in _SEPARATORS:
        rows = []
        try:
            for row in csv.reader(lines, delimiter=separator, quotechar=quote or None):
                if any(row):
                    rows.append(len(row))
                if len(rows) >= _SAMPLE_ROWS:
                    break
        except csv.Error:
            continue
        if not rows or max(rows) < 2:
            continue
        width = max(set(rows), key=lambda value: (rows.count(value), value))
        if width < 2:
            continue
        score = (rows.count(width) / len(rows), width)
        if score > best:
            best, chosen = score, separator
    return chosen


@dataclass(frozen=True)
class CsvGuess:
    encoding: str
    separator: str  # Blank when the file has one column only.


def inspect_csv(path: Path, quote: str = '"', encoding: str = AUTO) -> CsvGuess:
    """Look at a file and tell how to read it."""
    raw = path.read_bytes()
    if encoding == AUTO:
        encoding = find_encoding(raw)
    text = raw[: 256 * 1024].decode(encoding, errors="replace")
    return CsvGuess(encoding, find_separator(text, quote))


def skip_first_line(stream: TextIO) -> None:
    """Move past a ``sep=;`` line."""
    start = stream.tell()
    if not _first_line(stream.readline())[0]:
        stream.seek(start)


def table_rows(rows: Iterator[list[str]]) -> tuple[list[str], Iterator[list[str]], list[str]]:
    """Return the headings, the other rows, and the text that Letterboxd writes above a list."""
    first = next(rows, [])
    if not first or not first[0].casefold().startswith("letterboxd list export"):
        return first, rows, []
    above: list[str] = []
    for row in rows:
        if row and row[0].strip().casefold() == "position":
            return row, rows, above
        above.append(" · ".join(cell.strip() for cell in row if cell.strip()))
    raise ValueError("The Letterboxd list has no row with headings.")
