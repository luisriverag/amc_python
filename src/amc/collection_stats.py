"""Collection totals and movie counts by field, for tables and charts."""

from __future__ import annotations

import csv
import dataclasses
import functools
import io
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .catalog import Catalog
from .custom_fields import CustomFieldReader, _definitions
from .field_options import field_kind, read_options, unclosed_numeral
from .model import Movie
from .presentation import COLOR_TAGS
from .supplementary import supplementary_rows

Say = Callable[[str], str]

# AMC splits these at commas. Catalogs from other programs often use semicolons.
_LIST_FIELDS = {
    *("media_type", "source", "director", "producer", "writer", "composer", "actors", "country"),
    *("category", "certification", "video_format", "audio_format", "languages", "subtitles"),
}
_DATE_FIELDS = {"date", "date_watched"}
_STEPS = {
    "year": 5,
    "decade": 10,
    "length": 10,
    "rating": 1,
    "user_rating": 1,
    "video_bitrate": 50,
    "audio_bitrate": 20,
    "media_count": 1,
    "file_size": 100,
    "extras_count": 1,
}
_MOVIE_FIELDS = (
    *("category", "country", "year", "decade", "length", "rating", "user_rating", "director"),
    *("actors", "producer", "writer", "composer", "certification", "media_type", "media_label"),
    *("media_count", "source", "languages", "subtitles", "video_format", "video_bitrate"),
    *("audio_format", "audio_bitrate", "resolution", "framerate", "file_size", "date"),
    *("date_watched", "borrower", "checked", "color_tag", "title", "original_title"),
    *("translated_title", "url", "file_path", "extras_count"),
)
_LABELS = {"url": "URL", "extras_count": "Number of Extras"}
_EXTRA_FIELDS = ("title", "category", "tag", "created_by", "url", "checked")
_SMALL_SHARE = 0.005  # AMC groups values below 0.5%.
_KEPT_VALUES = 10
_GROUPED_ROWS = 25
_MAX_STEPS = 60
_MAX_MONTHS = 120
_MAX_LABEL = 128
_LARGEST_NUMBER = Decimal(10) ** 15
_MAX_DECIMALS = 40
_ROMAN = re.compile(r"\s*[IVX]{1,4}\s*")


@dataclass(frozen=True)
class StatField:
    """A field to count by. Kinds are text, list, choice, number, real and date."""

    key: str
    label: str
    kind: str
    group: str = ""
    step: int = 1
    separators: str = ",;\n"
    drop_notes: bool = False
    # Options of custom fields: drop (II) too, and ignore an unclosed one.
    drop_numerals: bool = False
    patch: bool = False

    def name(self, say: Say = str) -> str:
        # The label of a custom field belongs to the catalog.
        label = self.label if self.key.startswith("custom:") else say(self.label)
        return f"{label} ({say(self.group)})" if self.group else label

    @property
    def ordered(self) -> bool:
        return self.kind in {"number", "real", "date", "vintage"}


@dataclass(frozen=True)
class StatRow:
    """One value and its number of movies. *kind* is value, others or empty."""

    label: str
    count: int
    kind: str = "value"
    short: str = ""
    merged: int = 0
    # The label is a text of this program, such as Yes, and not a value of the catalog.
    fixed: bool = dataclasses.field(default=False, compare=False)
    vintage: tuple[int, str] | None = None

    def name(self, say: Say = str) -> str:
        if self.kind == "empty":
            return say("No value")
        if self.kind == "others":
            return f"{say('Others')} ({self.merged:,})"
        return say(self.label) if self.fixed else self.label


@dataclass(frozen=True)
class Breakdown:
    field: StatField
    rows: tuple[StatRow, ...]
    movies: int

    @property
    def empty(self) -> int:
        return next((row.count for row in self.rows if row.kind == "empty"), 0)

    def share(self, row: StatRow) -> float:
        return row.count / self.movies if self.movies else 0.0


def stat_fields(metadata: dict[str, object]) -> dict[str, StatField]:
    """Return every field that can be counted, by key."""
    fields = {}
    for key in _MOVIE_FIELDS:
        kind = (
            ("real" if key in {"rating", "user_rating"} else "number")
            if key in _STEPS
            else "date"
            if key in _DATE_FIELDS
            else "list"
            if key in _LIST_FIELDS
            else "choice"
            if key in {"checked", "color_tag"}
            else "text"
        )
        label = _LABELS.get(key, key.replace("_", " ").capitalize())
        fields[key] = StatField(
            key, label, kind, step=_STEPS.get(key, 1), drop_notes=key == "actors"
        )
        if key == "rating":
            fields["star_vintage"] = StatField(
                "star_vintage", "Star Vintage (IMDb rating by year)", "vintage"
            )
    for namespace in ("native", "amc_xml"):
        for item in _definitions(metadata, namespace):
            field = _custom_field(item)
            fields.setdefault(field.key, field)
    for name in _EXTRA_FIELDS:
        kind = {"category": "list", "checked": "choice"}.get(name, "text")
        label = "URL" if name == "url" else name.replace("_", " ").capitalize()
        fields[f"extra:{name}"] = StatField(f"extra:{name}", label, kind, "Extras")
    return fields


def _custom_field(item: dict[str, Any]) -> StatField:
    options = read_options(item)
    stored = field_kind(item)
    kind = {
        "ftInteger": "number",
        "ftReal": "real",
        "ftReal1": "real",
        "ftReal2": "real",
        "ftDate": "date",
        "ftBoolean": "choice",
    }.get(stored, "list" if options.multi_values else "text")
    return StatField(
        f"custom:{item['tag']}",
        str(item.get("name") or item["tag"]),
        kind,
        "Custom",
        5 if kind == "number" else 1,
        options.multi_value_separator,
        options.remove_parentheses,
        options.remove_parentheses,
        options.patch_values,
    )


def find_field(metadata: dict[str, object], text: str) -> StatField:
    """Find a field by key, such as ``media_type`` or ``custom:Shelf``, or by label."""
    fields = stat_fields(metadata)
    wanted = text.strip().casefold()
    if text.strip() in fields:
        return fields[text.strip()]
    for field in fields.values():
        keys = {field.key.casefold(), field.key.replace("_", " ").casefold()}
        if wanted in keys or wanted == field.name().casefold():
            return field
    for field in fields.values():
        if wanted == field.label.casefold():
            return field
    raise ValueError(f"Unknown statistics field: {text[:80]!r}.")


def split_values(
    text: str,
    separators: str = ",;\n",
    *,
    drop_notes: bool = False,
    drop_numerals: bool = False,
    patch: bool = False,
) -> list[str]:
    """Split a list. Separators inside parentheses do not count.

    With *drop_notes*, text in parentheses is removed, except Roman numerals
    such as ``(II)`` that tell people with the same name apart. *drop_numerals*
    removes those too. *patch* treats an unclosed one, such as ``(II``, as normal text.
    """
    if patch:
        pattern = unclosed_numeral(separators)
        hidden = split_values(
            pattern.sub("\0", text),
            separators,
            drop_notes=drop_notes,
            drop_numerals=drop_numerals,
        )
        return [part.replace("\0", "(") for part in hidden]
    if separators and "(" not in text and ")" not in text:
        parts = re.split(f"[{re.escape(separators)}]", text)
        return [" ".join(part.split()) for part in parts]
    depth = 0
    for character in text:
        depth += {"(": 1, ")": -1}.get(character, 0)
        if depth < 0:
            break
    if depth:  # The parentheses do not match, so ignore them.
        return [part.strip() for part in re.split(f"[{re.escape(separators)}]", text)]
    parts, current, start = [], "", 0
    for index, character in enumerate(text):
        if character == "(":
            depth += 1
            if depth == 1:
                start = index
        elif character == ")":
            depth -= 1
            if not depth:
                note = text[start : index + 1]
                if not drop_notes or (not drop_numerals and _ROMAN.fullmatch(note[1:-1])):
                    current += note
        elif depth:
            continue
        elif character in separators:
            parts.append(current)
            current = ""
        else:
            current += character
    return [" ".join(part.split()) for part in (*parts, current)]


def _choice_text(value: object) -> str:
    text = str(value).strip()
    return {"true": "Yes", "false": "No"}.get(text.casefold(), text)


def _raw_values(movie: Movie, field: StatField, custom: CustomFieldReader) -> list[object]:
    if field.key.startswith("extra:"):
        name = field.key.removeprefix("extra:")
        return [getattr(row, name) for row in supplementary_rows(movie)]
    if field.key.startswith("custom:"):
        tag = field.key.removeprefix("custom:")
        value = custom.value(movie, tag)
        return [] if value is None else [value]
    if field.key == "extras_count":
        return [len(supplementary_rows(movie))]
    if field.key == "color_tag":
        tag_number = movie.color_tag or 0
        known = 0 < tag_number < len(COLOR_TAGS)
        return [COLOR_TAGS[tag_number][0] if known else tag_number or ""]
    if field.key == "framerate":
        return ["" if movie.framerate is None else f"{movie.framerate:g}"]
    if field.key == "file_size":
        return [_file_size(movie)]
    return [getattr(movie, "year" if field.key == "decade" else field.key)]


def _texts(field: StatField, values: Iterable[object]) -> Mapping[str, str]:
    """Return the distinct values of one movie. The keys ignore upper and lower case."""
    return _split_texts(field, tuple("" if value is None else str(value) for value in values))


@functools.lru_cache(maxsize=2048)
def _split_texts(field: StatField, values: tuple[str, ...]) -> Mapping[str, str]:
    # Many movies have the same category, country or language, so results are kept.
    found: dict[str, str] = {}
    for value in values:
        text = value.strip().removesuffix(".")
        if field.kind == "choice":
            text = _choice_text(text)
        parts = (
            split_values(
                text,
                field.separators,
                drop_notes=field.drop_notes,
                drop_numerals=field.drop_numerals,
                patch=field.patch,
            )
            if field.kind == "list"
            else [" ".join(text.split())]
        )
        for part in parts:
            if part := part[:_MAX_LABEL].strip():
                found.setdefault(part.casefold(), part)
    return found


def _count_texts(
    movies: Sequence[Movie], metadata: dict[str, object], field: StatField, group: bool
) -> list[StatRow]:
    names: dict[str, str] = {}
    members: dict[str, list[int]] = {}
    empty = 0
    custom = CustomFieldReader(metadata)
    for index, movie in enumerate(movies):
        found = _texts(field, _raw_values(movie, field, custom))
        empty += not found
        for key, name in found.items():
            names.setdefault(key, name)
            members.setdefault(key, []).append(index)
    order = sorted(members, key=lambda key: (-len(members[key]), key))
    kept = len(order)
    if group:
        smallest = _SMALL_SHARE * len(movies)
        large = sum(len(members[key]) >= smallest for key in order)
        kept = min(max(large, _KEPT_VALUES), _GROUPED_ROWS, kept)
        if len(order) - kept == 1:
            kept += 1
    rows = [
        StatRow(names[key], len(members[key]), fixed=field.kind == "choice") for key in order[:kept]
    ]
    if rest := order[kept:]:
        # A movie with several of these values still counts once.
        covered = {index for key in rest for index in members[key]}
        rows.append(StatRow("Others", len(covered), "others", merged=len(rest)))
    if empty:
        rows.append(StatRow("No value", empty, "empty"))
    return rows


def _number(value: object) -> Decimal | None:
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        return None
    if not number.is_finite() or abs(number) >= _LARGEST_NUMBER:
        return None
    # A tiny number such as 1e-999999 would fill the page with zeros.
    return number if number == 0 or number.adjusted() > -_MAX_DECIMALS else None


def _plain(number: Decimal) -> str:
    text = f"{number:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _wider(step: int) -> int:
    """Return the next step in the series 1, 2, 5, 10, or double an unusual one."""
    lead = int(str(step)[0])
    scale = step // lead
    return {1: 2, 2: 5, 5: 10}.get(lead, lead * 2) * scale


def _count_numbers(
    movies: Sequence[Movie], metadata: dict[str, object], field: StatField, group: bool
) -> list[StatRow]:
    counts: dict[Decimal, int] = {}
    empty = 0
    custom = CustomFieldReader(metadata)
    for movie in movies:
        raw = _raw_values(movie, field, custom)
        number = _number(raw[0]) if raw and raw[0] is not None else None
        # Some catalogs store zero when the length or year is not known.
        if number is None or (number == 0 and field.key in {"length", "year", "decade"}):
            empty += 1
        else:
            counts[number] = counts.get(number, 0) + 1
    rows = []
    if not group and field.key != "decade":
        rows = [StatRow(_plain(number), counts[number]) for number in sorted(counts)]
    elif counts:
        step = field.step
        while len({number // step for number in counts}) > _MAX_STEPS:
            step = _wider(step)
        grouped: dict[int, int] = {}
        for number, count in counts.items():
            start = int((number / step).to_integral_value("ROUND_FLOOR")) * step
            grouped[start] = grouped.get(start, 0) + count
        starts: Iterable[int] = range(min(grouped), max(grouped) + step, step)
        if (max(grouped) - min(grouped)) // step >= _MAX_STEPS:
            starts = sorted(grouped)  # Too many empty ranges to list.
        rows = [
            StatRow(
                _range_label(field, start, step),
                grouped.get(start, 0),
                short=str(start),
                fixed=step == 10,
            )
            for start in starts
        ]
    if empty:
        rows.append(StatRow("No value", empty, "empty"))
    return rows


def _range_label(field: StatField, start: int, step: int) -> str:
    if field.key == "decade" and step == 10:
        return f"{start}s"
    if field.kind == "real":
        full_score = field.key in {"rating", "user_rating"} and start == 10
        return "10.0" if full_score else f"{start}.0 – {start + step - 1}.9"
    return str(start) if step == 1 else f"{start} – {start + step - 1}"


def _count_dates(
    movies: Sequence[Movie], metadata: dict[str, object], field: StatField, empty_months: bool
) -> list[StatRow]:
    counts: dict[int, int] = {}
    empty = 0
    custom = CustomFieldReader(metadata)
    for movie in movies:
        raw = _raw_values(movie, field, custom)
        try:
            day = date.fromisoformat(str(raw[0]).strip() if raw else "")
        except ValueError:
            empty += 1
            continue
        month = day.year * 12 + day.month - 1
        counts[month] = counts.get(month, 0) + 1
    yearly = bool(counts) and max(counts) - min(counts) >= _MAX_MONTHS
    if yearly:
        years: dict[int, int] = {}
        for month, count in counts.items():
            years[month // 12] = years.get(month // 12, 0) + count
        counts = years
    periods: Iterable[int] = sorted(counts)
    if counts and empty_months and max(counts) - min(counts) < _MAX_MONTHS:
        periods = range(min(counts), max(counts) + 1)
    rows = [
        StatRow(
            f"{period:04}" if yearly else f"{period // 12:04}-{period % 12 + 1:02}",
            counts.get(period, 0),
        )
        for period in periods
    ]
    if empty:
        rows.append(StatRow("No value", empty, "empty"))
    return rows


def _vintages(movies: Sequence[Movie], grouped: bool) -> list[StatRow]:
    """Rating is AMC's imported score. Never substitute the owner's user_rating."""
    counts: dict[tuple[int, Decimal], int] = {}
    missing = 0
    for movie in movies:
        score = _number(movie.rating)
        if not movie.year or not 1 <= movie.year <= 9999 or score is None or not 1 <= score <= 10:
            missing += 1
            continue
        key = (movie.year, Decimal(int(score)) if grouped else score)
        counts[key] = counts.get(key, 0) + 1
    rows = []
    for (year, score), count in sorted(counts.items()):
        label = f"{int(score)}–{int(score)}.9" if grouped and score < 10 else _plain(score)
        rows.append(StatRow(f"{year} · {label}", count, vintage=(year, label)))
    if missing:
        rows.append(StatRow("", missing, "empty"))
    return rows


def count_by(
    movies: Iterable[Movie],
    metadata: dict[str, object],
    field: StatField,
    *,
    group: bool = True,
    empty_months: bool = True,
) -> Breakdown:
    """Count movies by the values of *field*.

    Each row counts a movie once. A movie with several values is in several rows.
    With *group*, rare values are merged and numbers are counted in ranges.
    Numbers and dates that cannot be read count as "No value".
    """
    chosen = tuple(movies)
    if field.kind == "vintage":
        rows = _vintages(chosen, group)
    elif field.kind == "date":
        rows = _count_dates(chosen, metadata, field, empty_months)
    elif field.kind in {"number", "real"}:
        rows = _count_numbers(chosen, metadata, field, group)
    else:
        rows = _count_texts(chosen, metadata, field, group)
    return Breakdown(field, tuple(rows), len(chosen))


def _file_size(movie: Movie) -> int | None:
    """Return the size as stored. AMC writes several files as ``700+700``."""
    if movie.file_size is not None:
        return movie.file_size
    for key in ("native_file_size_text", "xml_file_size_text"):
        if parts := re.findall(r"[0-9]{1,15}", str(movie.extras.get(key) or "")):
            return sum(int(part) for part in parts)
    return None


def general_figures(movies: Iterable[Movie]) -> dict[str, int | float | None]:
    """Return the totals of `Catalog.statistics()` and those of AMC's Statistics window."""
    catalog = Catalog(movies)
    lengths = [movie.length for movie in catalog if movie.length and movie.length > 0]
    return {
        **catalog.statistics(),
        "average_length": sum(lengths) / len(lengths) if lengths else None,
        "total_size": sum(_file_size(movie) or 0 for movie in catalog),
        "total_discs": sum(max(movie.media_count or 0, 0) for movie in catalog),
        "duplicate_groups": len(catalog.duplicates()),
    }


def figure_rows(figures: dict[str, int | float | None], say: Say = str) -> list[tuple[str, str]]:
    """Return the general figures as labels and text."""

    def text(key: str, form: str = "{:,}") -> str:
        value = figures[key]
        return "—" if value is None else form.format(value)

    total = int(figures["total_length"] or 0)
    duration = say("{days} days {hours} hours {minutes} minutes").format(
        days=total // 1440, hours=total % 1440 // 60, minutes=total % 60
    )
    rows = (
        ("Movies", text("movies")),
        ("Checked", text("checked")),
        ("Average length", text("average_length", say("{:.1f} minutes"))),
        ("Total length", duration),
        ("Total size of movie files", text("total_size")),
        ("Total number of discs", text("total_discs")),
        ("Average rating", text("average_rating", "{:.2f}")),
        ("Earliest year", text("earliest_year", "{}")),
        ("Latest year", text("latest_year", "{}")),
        ("Duplicate groups", text("duplicate_groups")),
    )
    return [(say(label), value) for label, value in rows]


def table_rows(breakdown: Breakdown, say: Say = str) -> list[tuple[str, str, str]]:
    """Return the header and rows of the numbers table."""
    header = (breakdown.field.name(say), say("Movies"), say("Share of movies"))
    return [
        header,
        *(
            (row.name(say), str(row.count), f"{100 * breakdown.share(row):.1f}%")
            for row in breakdown.rows
        ),
    ]


def rows_csv(rows: Iterable[Sequence[str]]) -> bytes:
    """Return table rows as a CSV file that spreadsheets open as UTF-8."""
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows(rows)
    return stream.getvalue().encode("utf-8-sig", "replace")


def rows_text(rows: Iterable[Sequence[str]]) -> str:
    """Return table rows with tabs, ready to paste into a spreadsheet."""
    return "\n".join("\t".join(" ".join(cell.split()) for cell in row) for row in rows)
