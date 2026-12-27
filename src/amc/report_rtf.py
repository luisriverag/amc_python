"""Portable RTF reports with optional JPEG thumbnails. Catalog data never becomes RTF markup."""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable

from .model import Movie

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
    entries: Iterable[tuple[Movie, list[str]]],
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
    sizes = [1, *(weights[key] for key in columns)]
    usable = width - 2 * edge
    borders = "".join(
        rf"\cellx{round(usable * sum(sizes[:i]) / sum(sizes))}" for i in range(1, len(sizes) + 1)
    )
    font = 18 if layout == "compact" else 22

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

    rows = [] if layout == "cards" else [row(["#", *columns.values()], first=True)]
    count = 0
    for movie, values in entries:
        count += 1
        if layout == "cards":
            rows.append(rf"\pard\sb220\fs28\b #{movie.number} {_text(values[0])}\b0\fs22\par ")
            for label, value in zip(list(columns.values())[1:], values[1:], strict=True):
                if value:
                    rows.append(rf"{_text(label)}: {_text(value)}\par ")
        else:
            rows.append(row([str(movie.number), *values]))
        if poster and (image := poster(movie)):
            rows.append(r"\pard{\pict\jpegblip " + image.hex() + r"}\par ")
        if template == "Details" and movie.description:
            rows.append(rf"\pard\fs{font}\sa120 {_text(movie.description)}\par ")
    return header + rf"\fs22 {_text(count_label)}: {count}\par " + "".join(rows) + "}"
