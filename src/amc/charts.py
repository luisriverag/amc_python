"""Draw movie counts as SVG or PNG charts without extra dependencies.

Both formats use one list of shapes, so they always show the same chart.
"""

from __future__ import annotations

import functools
import html
import io
import re
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .collection_stats import Breakdown, Say, StatRow, rows_csv, table_rows

CHARTS = {"auto": "Automatic", "bars": "Bars", "columns": "Columns", "share": "Parts of a whole"}

# The first colors of a palette checked for color blindness. The order matters.
_PARTS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")
_BAR = _PARTS[0]
_QUIET = "#8a8a8a"
_SURFACE = "#ffffff"
_INK = "#191919"
_SOFT_INK = "#666666"
_GRID = "#e7e7e7"
_AXIS = "#c2c2c2"

_WIDTH = 760
_NARROWEST = 480
_EDGE = 16
_TOP = 76
_ROW = 26
_THICKNESS = 16
_MAX_BARS = 100
_MAX_COLUMNS = 200
_PLOT_HEIGHT = 240
_FONTS = (
    *("DejaVuSans.ttf", "segoeui.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"),
    *("NotoSans-Regular.ttf", "Arial Unicode.ttf", "NotoSansCJK-Regular.ttc", "msyh.ttc"),
    *("YuGothM.ttc", "malgun.ttf", "PingFang.ttc", "wqy-zenhei.ttc", "ipag.ttf"),
    *("DroidSansFallbackFull.ttf", "FreeSans.ttf"),
)
# XML has no way to write these characters.
_NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


@dataclass(frozen=True)
class Shape:
    """A filled box. *hint* describes it when the pointer is over *area*."""

    box: tuple[float, float, float, float]
    color: str
    rounded: str = ""
    hint: str = ""
    area: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Words:
    x: float
    y: float
    text: str
    color: str = _SOFT_INK
    size: int = 12
    anchor: str = "start"


@dataclass(frozen=True)
class Drawing:
    width: int
    height: int
    title: str
    description: str
    shapes: tuple[Shape, ...]
    words: tuple[Words, ...]


def chart_kind(breakdown: Breakdown, kind: str) -> str:
    """Check a chart choice. ``auto`` uses columns for numbers and dates."""
    if kind not in CHARTS:
        raise ValueError(f"Unknown chart: {kind[:80]!r}. Choose {', '.join(CHARTS)}.")
    if kind == "auto":
        return "columns" if breakdown.field.ordered else "bars"
    return kind


def draw_chart(
    breakdown: Breakdown,
    kind: str = "auto",
    *,
    source: str = "",
    say: Say = str,
    width: int = _WIDTH,
) -> Drawing:
    """Lay out one chart. *source* names the catalog in the line below the title.

    Many columns can make the chart wider than *width*.
    """
    width = max(width, _NARROWEST)
    kind = chart_kind(breakdown, kind)
    rows = [row for row in breakdown.rows if row.kind != "empty" or not breakdown.field.ordered]
    notes = [source, f"{say('Movies')}: {breakdown.movies:,}"]
    if breakdown.empty and breakdown.field.ordered:
        notes.append(f"{say('No value')}: {breakdown.empty:,}")
    limit = {"bars": _MAX_BARS, "columns": _MAX_COLUMNS}.get(kind, len(rows))
    if len(rows) > limit:
        notes.append(say("First {shown} of {total} rows").format(shown=limit, total=len(rows)))
        rows = rows[:limit]
    if kind == "share" and sum(row.count for row in rows) > breakdown.movies:
        notes.append(say("A movie can be in several parts"))
    title = f"{say('Movies')} — {breakdown.field.name(say)}"
    subtitle = " · ".join(note for note in notes if note)
    if not any(row.count for row in rows):
        empty = Words(_EDGE, _TOP + 16, say("No values to show."), _INK, 13)
        height, shapes, words = _TOP + 40, list[Shape](), [empty]
    else:
        layout = {"bars": _bars, "columns": _columns, "share": _share}[kind]
        width, height, shapes, words = layout(breakdown, rows, say, width)
    largest = sorted((row for row in rows if row.count), key=lambda row: -row.count)[:5]
    description = "; ".join(
        [subtitle, *(f"{_clean(row.name(say))}: {row.count:,}" for row in largest)]
    )
    heading = [
        Words(_EDGE, 30, _fit(title, 16, width - 2 * _EDGE), _INK, 16),
        Words(_EDGE, 51, _fit(subtitle, 12, width - 2 * _EDGE)),
    ]
    return Drawing(
        width, height, _clean(title), _clean(description), tuple(shapes), (*heading, *words)
    )


def _hint(breakdown: Breakdown, row: StatRow, say: Say) -> str:
    return _clean(
        f"{row.name(say)}: {row.count:,} {say('Movies').lower()}, {breakdown.share(row):.1%}"
    )


_Layout = tuple[int, int, list[Shape], list[Words]]


def _bars(breakdown: Breakdown, rows: list[StatRow], say: Say, width: int) -> _Layout:
    names = [_fit(row.name(say), 12, 240) for row in rows]
    left = _EDGE + max(_measure(name, 12) for name in names) + 8
    longest = width - _EDGE - left - _measure(f"{max(row.count for row in rows):,}", 12) - 12
    scale = longest / max(row.count for row in rows)
    shapes, words = [], []
    bottom = _TOP + _ROW * len(rows)
    for index, (row, name) in enumerate(zip(rows, names)):
        top = _TOP + _ROW * index
        end = left + max(row.count * scale, 1.0 if row.count else 0.0)
        middle = top + _ROW / 2
        shapes.append(
            Shape(
                (left, middle - _THICKNESS / 2, end, middle + _THICKNESS / 2),
                _BAR if row.kind == "value" else _QUIET,
                "right",
                _hint(breakdown, row, say),
                (0, top, width, top + _ROW),
            )
        )
        words.append(Words(left - 8, middle + 4, name, _INK, anchor="end"))
        words.append(Words(end + 6, middle + 4, f"{row.count:,}", _INK))
    shapes.append(Shape((left - 1, _TOP, left, bottom), _AXIS))
    return width, bottom + _EDGE, shapes, words


def _tick_step(largest: int) -> int:
    """Return a round step that gives at most five grid lines."""
    scale = 1
    while True:
        for step in (scale, 2 * scale, 5 * scale):
            if step * 5 >= largest:
                return step
        scale *= 10


def _columns(breakdown: Breakdown, rows: list[StatRow], say: Say, width: int) -> _Layout:
    largest = max(row.count for row in rows)
    step = _tick_step(largest)
    top_value = -(-largest // step) * step
    left = _EDGE + _measure(f"{top_value:,}", 12) + 10
    ordered = breakdown.field.ordered
    room = width - left - _EDGE
    slot = max(room / len(rows), 10 if ordered else 72)
    width = round(left + max(slot * len(rows), room) + _EDGE)
    base = _TOP + 12 + _PLOT_HEIGHT
    shapes, words = [], []
    for value in range(0, top_value + 1, step):
        y = base - _PLOT_HEIGHT * value / top_value
        shapes.append(Shape((left, y, width - _EDGE, y + 1), _GRID if value else _AXIS))
        words.append(Words(left - 8, y + 4, f"{value:,}", anchor="end"))
    thickness = min(24.0, slot - 2)
    names = [
        (row.short or row.name(say)) if ordered else _fit(row.name(say), 12, slot - 6)
        for row in rows
    ]
    every = -(-(max(_measure(name, 12) for name in names) + 10) // slot) if ordered else 1
    marked = False
    for index, (row, name) in enumerate(zip(rows, names)):
        middle = left + slot * (index + 0.5)
        y = base - _PLOT_HEIGHT * row.count / top_value
        if row.count:
            y = min(y, base - 1)
            box = (middle - thickness / 2, y, middle + thickness / 2, base)
            area = (middle - slot / 2, _TOP, middle + slot / 2, base + 24)
            color = _BAR if row.kind == "value" else _QUIET
            shapes.append(Shape(box, color, "top", _hint(breakdown, row, say), area))
        if row.count == largest and not marked:  # The scale gives the other values.
            marked = True
            words.append(Words(middle, y - 6, f"{row.count:,}", _INK, anchor="middle"))
        if index % every == 0:
            words.append(Words(middle, base + 18, name, anchor="middle"))
    return width, base + 30, shapes, words


def _share(breakdown: Breakdown, rows: list[StatRow], say: Say, width: int) -> _Layout:
    values = [row for row in rows if row.kind == "value" and row.count]
    kept = sorted(values, key=lambda row: -row.count)
    others = [row for row in rows if row.kind == "others"]
    # Six parts at most, with "Others" and "No value".
    room = len(_PARTS) - any(row.kind == "empty" for row in rows)
    rest = kept[room:]
    kept = [row for row in values if row in kept[:room]]
    parts = [(row.name(say), row.count, color) for row, color in zip(kept, _PARTS)]
    if rest or others:
        merged = len(rest) + sum(row.merged for row in others)
        count = sum(row.count for row in (*rest, *others))
        parts.append((StatRow("Others", count, "others", merged=merged).name(say), count, _QUIET))
    parts += [(row.name(say), row.count, _AXIS) for row in rows if row.kind == "empty"]
    total = sum(count for _, count, _ in parts)
    space = width - 2 * _EDGE - 2 * (len(parts) - 1)
    shapes, words = [], []
    x = float(_EDGE)
    for index, (name, count, color) in enumerate(parts):
        wide = space * count / total
        fits = _measure(f"{count:,}", 12) + 16 <= wide
        hint = _clean(f"{name}: {count:,}")
        shapes.append(
            Shape(
                (x, _TOP, x + wide, _TOP + 28), color, "all", hint, (x, _TOP, x + wide, _TOP + 28)
            )
        )
        if fits:
            ink = "#0b0b0b" if color in {_PARTS[3], _AXIS} else "#ffffff"
            words.append(Words(x + 8, _TOP + 18, f"{count:,}", ink))
        x += wide + 2
        y = _TOP + 58 + 22 * index
        shapes.append(Shape((_EDGE, y - 10, _EDGE + 12, y + 2), color))
        label = name if fits else f"{name}: {count:,}"
        words.append(Words(_EDGE + 20, y, _fit(label, 12, width - 60), _INK))
    return width, _TOP + 58 + 22 * len(parts), shapes, words


def _clean(text: str) -> str:
    return " ".join(_NOT_XML.sub("", text).split())


@functools.lru_cache(maxsize=64)
def _font(name: str, size: int) -> Any:
    if not name:
        return ImageFont.load_default(size)
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return None


@functools.lru_cache(maxsize=4096)
def _has_glyph(name: str, character: str) -> bool:
    font = _font(name, 20)
    return bytes(font.getmask(character)) != bytes(font.getmask("\U0010ffff"))


@functools.lru_cache(maxsize=1024)
def _font_for(text: str, size: int) -> Any:
    """Return the first installed font with every character of *text*."""
    installed = [name for name in _FONTS if _font(name, 20) is not None]
    characters = sorted({character for character in text if not character.isspace()})
    for name in (*installed, ""):
        if all(_has_glyph(name, character) for character in characters):
            return _font(name, size)
    return _font(installed[0] if installed else "", size)


def _measure(text: str, size: int) -> int:
    """Return the width of *text*, with room for a slightly wider browser font."""
    return round(_font_for(text, size).getlength(text) * 1.04) + 1


def _fit(text: str, size: int, width: float) -> str:
    """Shorten *text* with an ellipsis until it fits."""
    text = _clean(text)[:400]
    if _measure(text, size) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if _measure(text[:middle].rstrip() + "…", size) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


def _outline(shape: Shape) -> str:
    """Return the SVG path of a box with the chosen corners rounded."""
    left, top, right, bottom = shape.box
    radius = min(4.0, (right - left) / 2, (bottom - top) / 2)
    if shape.rounded == "right":
        radius = min(4.0, right - left)
    elif shape.rounded == "top":
        radius = min(4.0, bottom - top, (right - left) / 2)
    corners = {"": (0, 0, 0, 0), "right": (0, 1, 1, 0), "top": (1, 1, 0, 0), "all": (1, 1, 1, 1)}
    a, b, c, d = (radius * on for on in corners[shape.rounded])

    def arc(size: float, x: float, y: float) -> str:
        return f"a{size:.2f} {size:.2f} 0 0 1 {x:.2f} {y:.2f}" if size else ""

    return (
        f"M{left + a:.2f} {top:.2f}H{right - b:.2f}{arc(b, b, b)}V{bottom - c:.2f}{arc(c, -c, c)}"
        f"H{left + d:.2f}{arc(d, -d, -d)}V{top + a:.2f}{arc(a, a, -a)}Z"
    )


def render_svg(drawing: Drawing) -> str:
    """Return a complete SVG image. It also works inside an HTML page."""
    marks = []
    for shape in drawing.shapes:
        mark = f"<path d='{_outline(shape)}' fill='{shape.color}'/>"
        if shape.hint and shape.area:
            left, top, right, bottom = shape.area
            mark = (
                f"<g class='amc-mark'><title>{html.escape(shape.hint)}</title>"
                f"<rect x='{left:.2f}' y='{top:.2f}' width='{right - left:.2f}' "
                f"height='{bottom - top:.2f}' fill='none' pointer-events='all'/>{mark}</g>"
            )
        marks.append(mark)
    marks += [
        f"<text x='{word.x:.2f}' y='{word.y:.2f}' font-size='{word.size}' fill='{word.color}' "
        f"text-anchor='{word.anchor}' pointer-events='none'>{html.escape(word.text)}</text>"
        for word in drawing.words
    ]
    size = f"{drawing.width} {drawing.height}"
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{drawing.width}' "
        f"height='{drawing.height}' viewBox='0 0 {size}' role='img' "
        "aria-labelledby='amc-chart-title amc-chart-text' "
        "font-family='system-ui,-apple-system,\"Segoe UI\",sans-serif'>"
        f"<title id='amc-chart-title'>{html.escape(drawing.title)}</title>"
        f"<desc id='amc-chart-text'>{html.escape(drawing.description)}</desc>"
        "<style>.amc-mark:hover path{opacity:.75}</style>"
        f"<rect width='100%' height='100%' fill='{_SURFACE}'/>{''.join(marks)}</svg>"
    )


def render_image(drawing: Drawing, scale: int = 1) -> Image.Image:
    image = Image.new("RGB", (drawing.width * scale, drawing.height * scale), _SURFACE)
    canvas = ImageDraw.Draw(image)
    corners = {
        "right": (False, True, True, False),
        "top": (True, True, False, False),
        "all": (True, True, True, True),
    }
    for shape in drawing.shapes:
        left, top, right, bottom = (round(value * scale) for value in shape.box)
        if right <= left or bottom <= top:
            continue
        box = (left, top, right - 1, bottom - 1)
        radius = min(4 * scale, (right - left) // 2, (bottom - top) // 2)
        if shape.rounded and radius:
            canvas.rounded_rectangle(box, radius, fill=shape.color, corners=corners[shape.rounded])
        else:
            canvas.rectangle(box, fill=shape.color)
    anchors = {"start": "ls", "middle": "ms", "end": "rs"}
    for word in drawing.words:
        canvas.text(
            (word.x * scale, word.y * scale),
            word.text,
            fill=word.color,
            font=_font_for(word.text, word.size * scale),
            anchor=anchors[word.anchor],
        )
    return image


def render_png(drawing: Drawing) -> bytes:
    """Return a PNG image at twice the screen size."""
    data = io.BytesIO()
    render_image(drawing, 2).save(data, format="PNG", optimize=True)
    return data.getvalue()


def export_bytes(
    breakdown: Breakdown, suffix: str, kind: str = "auto", *, source: str = "", say: Say = str
) -> bytes:
    """Return a chart as SVG or PNG, or its numbers as CSV."""
    suffix = suffix.casefold()
    if suffix == ".csv":
        return rows_csv(table_rows(breakdown, say))
    if suffix not in {".svg", ".png"}:
        raise ValueError("Choose a file name that ends in .svg, .png or .csv.")
    drawing = draw_chart(breakdown, kind, source=source, say=say)
    return render_svg(drawing).encode("utf-8") if suffix == ".svg" else render_png(drawing)


def hint_at(drawing: Drawing, x: float, y: float) -> str:
    """Return the description of the bar under a point, or an empty text."""
    for shape in drawing.shapes:
        if shape.hint and shape.area:
            left, top, right, bottom = shape.area
            if left <= x < right and top <= y < bottom:
                return shape.hint
    return ""
