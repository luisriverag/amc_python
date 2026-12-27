"""Portable RTF reports with optional JPEG thumbnails. Catalog data never becomes RTF markup."""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable

from .model import Movie
from .report_design import ReportRow
from .title_display import shown_title

# Paper dimensions in twips.
_PAPERS = {"A4": (11906, 16838), "A5": (8391, 11906), "Letter": (12240, 15840)}


def _text(value: str) -> str:
    def encode(match: re.Match[str]) -> str:
        char = match[0]
        if char in "{}\\":
            return "\\" + char
        if char == "\n":
            return r"\line "
        if char == "\t":
            return r"\tab "
        # RTF uses signed UTF-16 code units, including surrogate pairs.
        units = struct.iter_unpack("<h", char.encode("utf-16-le", "replace"))
        return "".join(rf"\u{unit}?" for (unit,) in units)

    return re.sub(r"[{}\\]|[^ -~]", encode, value.replace("\r\n", "\n").replace("\r", "\n"))


def render_rtf(
    entries: Iterable[ReportRow],
    template: str,
    heading: str,
    count_label: str,
    columns: dict[str, str],
    paper: str,
    margin: int,
    landscape: bool,
    layout: str,
    *,
    poster: Callable[[Movie], bytes] | None = None,
    group_pages: bool = False,
    font_size: int | None = None,
) -> str:
    """Format the same scoped movies and localized columns as the HTML report."""
    width, height = _PAPERS[paper or "A4"]
    if landscape:
        width, height = height, width
    edge = round(margin * 1440 / 25.4)
    header = (
        r"{\rtf1\ansi\deff0\uc1{\fonttbl{\f0\fswiss Arial;}}"
        + (r"\landscape" if landscape else "")
        + rf"\paperw{width}\paperh{height}\margl{edge}\margr{edge}\margt{edge}\margb{edge}"
        + rf"\pard\f0\fs40\b {_text(heading)}\b0\par "
    )
    weights = {"title": 4, "year": 2, "director": 3, "borrower": 3, "category": 3}
    sizes = [1, *(weights.get(key, 3) for key in columns)]
    usable = width - 2 * edge
    borders = "".join(
        rf"\cellx{round(usable * sum(sizes[:i]) / sum(sizes))}" for i in range(1, len(sizes) + 1)
    )
    font = font_size * 2 if font_size else (18 if layout == "compact" else 22)

    def row(values: list[str], *, first: bool = False) -> str:
        cells = "".join(_text(value) + r"\cell " for value in values)
        return (
            r"\trowd\trgaph40"
            + (r"\trhdr" if first else "")
            + borders
            + rf"\pard\intbl\fs{font}"
            + (r"\b " if first else r"\b0 ")
            + cells
            + r"\row "
        )

    rows = []
    count = 0
    for entry in entries:
        movie, values = entry.movie, entry.values
        if entry.group:
            if count and group_pages:
                rows.append(r"\pard\page ")
            rows.append(rf"\pard\keepn\sb240\b {_text(entry.group)}\b0\par ")
        if layout != "cards" and (entry.group or not count):
            rows.append(row(["#", *columns.values()], first=True))
        count += 1
        if layout == "cards":
            rows.append(
                rf"\pard\sb220\fs28\b #{movie.number} {_text(shown_title(movie))}\b0\fs{font}\par "
            )
            for key, value in zip(columns, values, strict=True):
                label = columns[key]
                if key != "title" and value:
                    rows.append(rf"{_text(label)}: {_text(value)}\par ")
        else:
            rows.append(row([str(movie.number), *values]))
        if poster and (image := poster(movie)):
            rows.append(r"\pard{\pict\jpegblip " + image.hex() + r"}\par ")
        if template == "Details" and "description" not in columns and movie.description:
            rows.append(rf"\pard\fs{font}\sa120 {_text(movie.description)}\par ")
    return header + rf"\fs22 {_text(count_label)}: {count}\par " + "".join(rows) + "}"
