"""Read CSV files into a separate catalog, and remember what had no place."""

from __future__ import annotations

import csv
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import fields
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .catalog import Catalog
from .csv_format import (
    EXTRA_COLUMNS,
    MULTILINE,
    STANDARD_CSV,
    CsvFormat,
    check_characters,
    extra_records,
)
from .csv_sources import (
    AUTO,
    CELL_LIMIT,
    CsvSource,
    find_source,
    guess_fields,
    inspect_csv,
    skip_first_line,
    table_rows,
)
from .import_notes import Keeper, note, short
from .import_values import day_first, decimal, is_blank, iso_date, minutes, no_date, rating, whole
from .import_values import yes as is_yes
from .import_xml import is_web_address, missing_titles
from .model import _XML_FIELDS, Movie
from .native import _parse_native_float

if TYPE_CHECKING:
    from .csv_custom import CustomColumns

_DATES = ("date", "date_watched")
_RATINGS = ("rating", "user_rating")
_NUMBERS = {"year", "media_count", "video_bitrate", "audio_bitrate", "color_tag"}
_BITRATE = re.compile(r"([\d.,\s]+)\s*(?:kbps|kb/s|kbit/s)", re.IGNORECASE)
_FORMULA_TEXT = re.compile(r'="((?:[^"]|"")*)"')


@contextmanager
def _opened(path: Path, encoding: str) -> Iterator[Any]:
    """Open a text file and explain a wrong encoding."""
    csv.field_size_limit(max(csv.field_size_limit(), CELL_LIMIT))
    try:
        with path.open(encoding=encoding, newline="") as stream:
            skip_first_line(stream)
            yield stream
    except LookupError as error:
        raise ValueError(f"The text encoding {encoding[:40]!r} is not known.") from error
    except UnicodeError as error:
        raise ValueError(
            f"The file does not fit the text encoding {encoding}. Choose another one, such as "
            "UTF-8, UTF-16 or Windows-1252."
        ) from error


def _reader(stream: Any, quoting: dict[str, Any]) -> Iterator[list[str]]:
    reader = csv.reader(stream, **quoting)
    try:
        yield from reader
    except csv.Error as error:
        raise ValueError(f"invalid CSV file near line {reader.line_num}: {error}") from error


def _check_quotes(path: Path, encoding: str, quoting: dict[str, Any]) -> None:
    """Refuse a file that ends inside quotes. Its last movies would become one long text."""
    if not quoting["quotechar"]:
        return
    with _opened(path, encoding) as stream:
        reader = csv.reader(stream, **quoting, strict=True)
        try:
            for _ in reader:
                pass
        except csv.Error as error:
            if "unexpected end of data" in str(error):
                raise ValueError(
                    "invalid CSV file: it ends inside quotes. The file is cut off, "
                    "or it uses another quote character."
                ) from error


def named_headings(headings: list[str]) -> list[str]:
    """Name a column without a heading by its place, such as Column 5."""
    return [name.strip() or f"Column {index}" for index, name in enumerate(headings, 1)]


class Columns:
    """The movie field of each heading."""

    def __init__(
        self,
        headings: list[str],
        aliases: Mapping[str, str],
        known: set[str],
        chosen: Mapping[str, str] | None,
    ) -> None:
        self.source: CsvSource | None = find_source(headings)
        chosen = {name.strip().casefold(): target for name, target in (chosen or {}).items()}
        own = self.source.fields if self.source else {}
        found: dict[str, str] = {}
        usual = set()
        for heading in headings:
            key = heading.strip().casefold()
            if key in chosen:
                found[heading] = chosen[key]
                # Someone who moves the column Title does not want another title instead.
                usual.add(aliases.get(key, key.replace(" ", "_")))
            elif key not in own:
                target = aliases.get(key, key.replace(" ", "_"))
                if target in known and target != "extras":
                    found[heading] = target
        rest = [heading for heading in headings if heading not in found]
        self.guessed = guess_fields(rest, self.source, {*found.values(), *usual})
        found |= self.guessed
        for heading in rest:
            if heading not in found:
                # A name such as Rating still has its usual place when nothing better took it.
                target = aliases.get(heading.casefold(), heading.casefold().replace(" ", "_"))
                free = target in known and target not in found.values()
                found[heading] = target if free else "extras"
        self.fields = {heading: found[heading] for heading in headings}

    def notes(self) -> list:
        result = []
        if self.source:
            result.append(note("The headings are those of {name}.", name=self.source.name))
        if self.guessed:
            pairs = ", ".join(
                f"{heading} → {target.replace('_', ' ')}"
                for heading, target in self.guessed.items()
            )
            result.append(note("Columns that were matched by meaning: {names}", names=pairs))
        return result


class _Values:
    """Turn the text of cells into movie values."""

    def __init__(self, layout: CsvFormat, keeper: Keeper, best_rating: int) -> None:
        self.layout = layout
        self.keeper = keeper
        self.best = dict.fromkeys(_RATINGS, best_rating)
        self.day_first = True

    def study(self, columns: dict[str, list[str]]) -> None:
        """Learn the order of dates and the highest rating from whole columns."""
        texts = [text for name in _DATES for text in columns.get(name, ())]
        order = self.layout.day_first
        if order is None:
            order = day_first(texts)
            if order is None and (
                unclear := [t for t in texts if re.match(r"\d\d?[/-]\d\d?[/-]", t)]
            ):
                self.keeper.more.append(
                    note(
                        "Dates such as {example} were read as day, month and year.",
                        example=short(unclear[0]),
                    )
                )
        self.day_first = order is not False
        for name in _RATINGS:
            numbers = [n for text in columns.get(name, ()) if (n := decimal(text)) is not None]
            if numbers and 10 < max(numbers) <= 100:
                self.best[name] = 100
                self.keeper.more.append(
                    note(
                        "{name}: these ratings go up to 100. They are divided by 10.",
                        name=name.replace("_", " ").capitalize(),
                    )
                )

    def read(self, target: str, heading: str, text: str, extras: dict[str, Any]) -> object:
        if target == "number":
            value: object = whole(text)
        elif target == "length":
            value = minutes(text)
        elif target in _RATINGS:
            value = rating(text, self.best[target])
        elif target in _DATES:
            value = "" if no_date(text) else iso_date(text, self.day_first)
            if not value and not no_date(text):
                self.keeper.not_read(extras, heading, text)
            return value
        elif target == "framerate":
            value = _parse_native_float(text)
            if text.strip() and text.strip() != str(value) and decimal(text) != value:
                extras["xml_framerate_text"] = text
                return value
        elif target == "file_size":
            value = whole(text, largest=2**63 - 1)
            if value is None and text.strip():
                extras["xml_file_size_text"] = text
                return None
        else:
            match = _BITRATE.fullmatch(text.strip())
            value = whole(match[1] if match else text)
        if value is None and not is_blank(text):
            self.keeper.not_read(extras, heading, text)
        return value


def read_csv(
    path: Path,
    *,
    encoding: str,
    delimiter: str,
    columns: Mapping[str, str] | None,
    layout: CsvFormat = STANDARD_CSV,
    metadata: Mapping[str, object] | None = None,
    progress: Callable[[int], None] | None = None,
) -> Catalog:
    """Load a CSV file whose headers use the names of AMC or of another program.

    *columns* gives the movie field for a header. ``extras`` keeps the column as an
    extra value, and an empty field leaves it out. *metadata* has the custom fields
    that columns can fill. A target such as ``custom:Shelf`` names one. In a file
    without headings, the columns are named 1, 2, 3, and one without a field is left out.
    """
    from .csv_custom import CustomColumns  # It needs the storage module, which reads CSV.

    if AUTO in {encoding, delimiter}:
        guess = inspect_csv(path, layout.quote, encoding)
        encoding = guess.encoding
        delimiter = (guess.separator or ",") if delimiter == AUTO else delimiter
    quoting = _csv_quoting(delimiter, layout.quote)
    _check_quotes(path, encoding, quoting)
    custom = CustomColumns(metadata)
    aliases, known = _targets(custom)
    chosen = {name.strip(): custom.target(target) for name, target in (columns or {}).items()}
    for target in chosen.values():
        if target and target not in known:
            raise ValueError(f"unknown movie field: {target}")
    ignored = {name.casefold() for name, target in chosen.items() if not target}
    keeper = Keeper()
    rows: list[tuple[int, list[str]]] = []
    blank_rows = 0
    with _opened(path, encoding) as stream:
        reader = _reader(stream, quoting)
        if layout.headings:
            names, reader, above = table_rows(reader)
        else:
            names, above = [], []
        for number, row in enumerate(reader, 2 if layout.headings else 1):
            if any(cell.strip() for cell in row):
                rows.append((number, row))
            else:
                blank_rows += bool(row)
    width = max((len(row) for _, row in rows), default=0)
    if layout.headings:
        names = named_headings(names)
        for number, row in rows:
            if any(cell.strip() for cell in row[len(names) :]):
                raise ValueError(f"invalid CSV row {number}: more values than headers")
    else:
        names = [str(index) for index in range(1, width + 1)]
        if unknown := set(columns or {}) - set(names):
            raise ValueError(f"The file has no column {min(unknown)}.")
        chosen = {name: chosen.get(name, "") for name in names}
    found = Columns(names, aliases, known, chosen)
    wanted = [name for name in names if name.casefold() not in ignored]
    _reject_repeated_headings(wanted, found.fields)
    if not columns:
        keeper.more += found.notes()
    if above and (text := " · ".join(filter(None, above[1:]))):
        keeper.more.append(note("Text above the list: {lines}", lines=text))
    if blank_rows:
        keeper.more.append(note("Rows without text: {count}", count=blank_rows))
    values = _Values(layout, keeper, found.source.best_rating if found.source else 10)
    targets = [found.fields[name] for name in names]
    values.study(
        {
            target: [row[index] for _, row in rows if index < len(row)]
            for index, target in enumerate(targets)
            if target in (*_DATES, *_RATINGS)
        }
    )
    movies = []
    for number, row in rows:
        try:
            cells = dict(zip(names, row))
            movies.append(_movie(cells, found.fields, values, custom, layout))
            if progress:
                progress(len(movies))
        except (TypeError, ValueError) as error:
            raise ValueError(f"invalid CSV row {number}: {error}") from error
    for index, name in enumerate(names):
        if not found.fields[name]:
            count = sum(index < len(row) and bool(row[index].strip()) for _, row in rows)
            keeper.left_out.update({name: count} if count else {})
    missing_titles(movies, keeper)
    catalog = Catalog(movies)
    catalog.notes = keeper.notes()
    return catalog


def csv_headers(
    path: str | Path,
    *,
    encoding: str,
    delimiter: str,
    quote: str = '"',
    headings: bool = True,
    metadata: Mapping[str, object] | None = None,
) -> dict[str, str]:
    """Return each CSV header with the movie field it fills, or ``extras``.

    Without *headings*, the columns are numbered from 1 and fill no field.
    *metadata* has the custom fields that columns can fill.
    """
    from .csv_custom import CustomColumns

    quoting = _csv_quoting(delimiter, quote)
    with _opened(Path(path), encoding) as stream:
        rows = _reader(stream, quoting)
        if not headings:
            width = max(map(len, rows), default=0)
            return {str(number): "" for number in range(1, width + 1)}
        names = named_headings(table_rows(rows)[0])
    aliases, known = _targets(CustomColumns(metadata))
    return Columns(names, aliases, known, None).fields


def _targets(custom: CustomColumns) -> tuple[dict[str, str], set[str]]:
    """Return the field of each usual heading, and all fields."""
    aliases = {key.casefold(): value for key, value in _XML_FIELDS.items()} | {
        heading.casefold(): name for name, heading in EXTRA_COLUMNS.items()
    }
    known = {item.name for item in fields(Movie)} | EXTRA_COLUMNS.keys()
    for heading, target in custom.headings.items():
        if heading not in aliases and heading.replace(" ", "_") not in known:
            aliases[heading] = target
    return aliases, known | custom.fields.keys()


def _csv_quoting(delimiter: str, quote: str) -> dict[str, Any]:
    check_characters(delimiter, quote)
    return {
        "delimiter": delimiter,
        "quotechar": quote or None,
        "quoting": csv.QUOTE_MINIMAL if quote else csv.QUOTE_NONE,
    }


def _reject_repeated_headings(headings: list[str], fields_of: Mapping[str, str]) -> None:
    """Refuse two columns for one field. One of them would be lost."""
    seen: dict[str, str] = {}
    for heading in headings:
        target = fields_of[heading]
        if not target:
            continue
        key = heading if target == "extras" else target
        if key in seen:
            raise ValueError(f"duplicate CSV header {heading!r} collides with {seen[key]!r}")
        seen[key] = heading


def _movie(
    row: Mapping[str, str],
    fields: Mapping[str, str],
    values: _Values,
    custom: CustomColumns,
    layout: CsvFormat,
) -> Movie:
    data: dict[str, Any] = {}
    extras: dict[str, Any] = {}
    cells: dict[str, str] = {}
    own: dict[str, str] = {}
    for heading, text in row.items():
        target = fields[heading]
        if not target:
            continue
        if formula := _FORMULA_TEXT.fullmatch(text):
            # Programs write ="0123" so that a spreadsheet keeps the zero.
            text = formula[1].replace('""', '"')
        if target == "extras":
            values.keeper.keep(extras, heading, text)
        elif target == "checked":
            data[target] = is_yes(text)
        elif target in EXTRA_COLUMNS:
            cells[target] = text
        elif target in custom.fields:
            if layout.line_break and custom.fields[target].kind == "ftText":
                text = text.replace(layout.line_break, "\n")
            own[target] = text
        elif target == "picture" and is_web_address(text):
            values.keeper.keep(extras, "Picture address", text)
        elif target in _NUMBERS or target in {
            *_DATES,
            *_RATINGS,
            *("number", "length", "framerate", "file_size"),
        }:
            data[target] = values.read(target, heading, text, extras)
        else:
            if layout.line_break and target in MULTILINE:
                text = text.replace(layout.line_break, "\n")
            data[target] = text
    data["number"] = data.get("number") or 0
    if records := extra_records(cells, layout):
        extras["native_supplementary_records"] = records
    data["extras"] = extras
    return custom.filled(Movie.from_dict(data), own)
