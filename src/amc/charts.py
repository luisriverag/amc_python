"""Draw movie counts as SVG or PNG charts without extra dependencies.

Both formats use one list of shapes, so they always show the same chart.
"""

from __future__ import annotations

import functools
import html
import io
import math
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
    angles: tuple[float, float] | None = None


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
    if kind == "vintage" and breakdown.field.kind == "vintage":
        return kind
    if kind not in CHARTS:
        raise ValueError(f"Unknown chart: {kind[:80]!r}. Choose {', '.join(CHARTS)}.")
    if kind == "auto":
        if breakdown.field.kind == "vintage":
            return "vintage"
        return "columns" if breakdown.field.ordered else "bars"
    return kind


def draw_chart(
    breakdown: Breakdown,
    kind: str = "auto",
    *,
    source: str = "",
    say: Say = str,
    width: int = _WIDTH,
    pie: bool = False,
    legend: bool = True,
    labels: bool = True,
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
    if kind == "vintage" and rows:
        years = sorted({r.vintage[0] for r in rows if r.vintage})
        scores = sorted(
            {r.vintage[1] for r in rows if r.vintage}, key=lambda v: float(v.split("–")[0])
        )
        # Keep raster exports bounded. Fall back to the existing labeled
        # bars for unusually precise scores or implausibly long timelines.
        if len(scores) > 100 or len(years) * len(scores) > 6000 or len(years) > 200:
            kind = "bars"
    if kind == "bars" and breakdown.field.kind == "vintage" and rows and len(rows) <= 6000:
        cells = [r.vintage for r in rows if r.vintage]
        if cells and len({c[0] for c in cells}) <= 200 and len({c[1] for c in cells}) <= 100:
            kind = "vintage_bars"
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
        if kind == "vintage":
            width, height, shapes, words = _vintage(
                breakdown, rows, years, scores, say, width, labels
            )
        elif kind == "vintage_bars":
            width, height, shapes, words = _vintage_bars(
                breakdown, rows, say, width, legend, labels
            )
        elif kind == "share":
            width, height, shapes, words = _share(breakdown, rows, say, width, pie, legend, labels)
        elif kind == "bars":
            width, height, shapes, words = _bars(breakdown, rows, say, width, legend, labels)
        else:
            width, height, shapes, words = _columns(breakdown, rows, say, width, legend, labels)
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


def _vintage(
    breakdown: Breakdown,
    rows: list[StatRow],
    years: list[int],
    scores: list[str],
    say: Say,
    width: int,
    labels: bool,
) -> _Layout:
    """One cell per release year and score, with a shared count scale."""
    cells = {r.vintage: r for r in rows}
    peak = max(r.count for r in rows)
    left = 76
    cell = max(52, (width - left - _EDGE) // len(scores))
    width = max(width, left + cell * len(scores) + _EDGE)
    shapes: list[Shape] = []
    words = [Words(_EDGE, _TOP, say("Year"), _INK)]
    for j, score in enumerate(scores):
        words.append(
            Words(left + (j + 0.5) * cell, _TOP, _fit(score, 12, cell - 4), _INK, 12, "middle")
        )
    for i, year in enumerate(years):
        top = _TOP + 8 + i * 24
        words.append(Words(_EDGE, top + 16, str(year), _INK))
        for j, score in enumerate(scores):
            row = cells.get((year, score))
            x = left + j * cell
            color = "#f3f6f9"
            if row:
                weight = math.sqrt(row.count / peak)
                color = "#%02x%02x%02x" % tuple(
                    round(a + (b - a) * weight) for a, b in zip((226, 241, 255), (16, 69, 137))
                )
                if labels:
                    words.append(
                        Words(
                            x + cell / 2,
                            top + 16,
                            str(row.count),
                            _SURFACE if weight > 0.58 else _INK,
                            12,
                            "middle",
                        )
                    )
            shapes.append(
                Shape(
                    (x, top, x + cell - 2, top + 22),
                    color,
                    hint=_hint(breakdown, row, say) if row else "",
                    area=(x, top, x + cell - 2, top + 22),
                )
            )
    return width, _TOP + 24 + 24 * len(years), shapes, words


def _vintage_bars(
    breakdown: Breakdown, rows: list[StatRow], say: Say, width: int, legend: bool, labels: bool
) -> _Layout:
    """Compare the rating distribution within each release year."""
    groups: dict[int, list[StatRow]] = {}
    for row in rows:
        if row.vintage:
            groups.setdefault(row.vintage[0], []).append(row)
    totals = {year: sum(r.count for r in group) for year, group in groups.items()}
    left = 64
    right = width - _EDGE - _measure(f"{max(totals.values()):,}", 12) - 10
    shapes: list[Shape] = []
    words: list[Words] = []
    top = _TOP
    # Fixed colors across years and selections, including absent bands.
    colors = (
        "#8c2d32",
        "#bd4739",
        "#e47a45",
        "#f6aa53",
        "#ffda82",
        "#a8dbd5",
        "#63b8b2",
        "#247e86",
        "#225784",
        "#25315f",
    )
    if legend:
        step = (right - left) / 10
        words.append(Words(_EDGE, top + 14, say("Year"), _INK))
        for index, color in enumerate(colors):
            x = left + index * step
            shapes.append(Shape((x, top, x + step - 1, top + 20), color))
            words.append(
                Words(
                    x + step / 2,
                    top + 14,
                    str(index + 1),
                    _SURFACE if index < 2 or index >= 7 else _INK,
                    12,
                    "middle",
                )
            )
        top += 30
    for year, group in groups.items():
        words.append(Words(_EDGE, top + 14, str(year), _INK))
        total = totals[year]
        start = float(left)
        accumulated = 0
        for row in group:
            assert row.vintage
            band = int(float(row.vintage[1].split("–")[0])) - 1
            accumulated += row.count
            end = left + (right - left) * accumulated / total
            box = (start, top, end, top + 19)
            hint = _clean(
                f"{row.name(say)}: {row.count:,} / {total:,} {say('Movies').lower()} ({row.count / total:.1%})"
            )
            shapes.append(Shape(box, colors[band], hint=hint, area=box))
            count = f"{row.count:,}"
            if labels and len(group) > 1 and end - start >= _measure(count, 12) + 8:
                words.append(
                    Words(
                        (start + end) / 2,
                        top + 14,
                        count,
                        _SURFACE if band < 2 or band >= 7 else _INK,
                        12,
                        "middle",
                    )
                )
            start = end
        if labels:
            words.append(Words(right + 7, top + 14, f"{total:,}", _INK))
        top += 23
    return width, top + _EDGE, shapes, words


def _bars(
    breakdown: Breakdown, rows: list[StatRow], say: Say, width: int, legend: bool, labels: bool
) -> _Layout:
    names = [_fit(row.name(say), 12, 240) for row in rows]
    left = _EDGE + max(_measure(name, 12) for name in names) + 8
    if not legend:
        left = _EDGE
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
        if legend:
            words.append(Words(left - 8, middle + 4, name, _INK, anchor="end"))
        if labels:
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


def _columns(
    breakdown: Breakdown, rows: list[StatRow], say: Say, width: int, legend: bool, labels: bool
) -> _Layout:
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
        if labels and row.count == largest and not marked:  # The scale gives the other values.
            marked = True
            words.append(Words(middle, y - 6, f"{row.count:,}", _INK, anchor="middle"))
        if legend and index % every == 0:
            words.append(Words(middle, base + 18, name, anchor="middle"))
    return width, base + 30, shapes, words


def _share(
    breakdown: Breakdown,
    rows: list[StatRow],
    say: Say,
    width: int,
    pie: bool,
    legend: bool,
    labels: bool,
) -> _Layout:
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
    if pie:
        return _pie(parts, width, legend, labels)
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
        if fits and labels:
            ink = "#0b0b0b" if color in {_PARTS[3], _AXIS} else "#ffffff"
            words.append(Words(x + 8, _TOP + 18, f"{count:,}", ink))
        x += wide + 2
        if not legend:
            continue
        y = _TOP + 58 + 22 * index
        shapes.append(Shape((_EDGE, y - 10, _EDGE + 12, y + 2), color))
        label = name if fits or not labels else f"{name}: {count:,}"
        words.append(Words(_EDGE + 20, y, _fit(label, 12, width - 60), _INK))
    return width, _TOP + 58 + (22 * len(parts) if legend else 0), shapes, words


def _pie(parts: list[tuple[str, int, str]], width: int, legend: bool, labels: bool) -> _Layout:
    radius = min(145, width // 4) if legend else 145
    cx = radius + _EDGE if legend else width // 2
    cy = _TOP + radius
    box = (cx - radius, cy - radius, cx + radius, cy + radius)
    total = sum(count for _, count, _ in parts)
    shapes, words = [], []
    start = -90.0
    for index, (name, count, color) in enumerate(parts):
        if not count:
            continue
        end = start + 360 * count / total
        shapes.append(Shape(box, color, hint=_clean(f"{name}: {count:,}"), angles=(start, end)))
        if labels and end - start >= 22:
            angle = math.radians((start + end) / 2)
            words.append(
                Words(
                    cx + radius * 0.65 * math.cos(angle),
                    cy + radius * 0.65 * math.sin(angle) + 4,
                    f"{count:,}",
                    _INK,
                    anchor="middle",
                )
            )
        if legend:
            x, y = cx + radius + 18, _TOP + 24 * (index + 1)
            shapes.append(Shape((x, y - 11, x + 12, y + 1), color))
            words.append(
                Words(
                    x + 17,
                    y,
                    _fit(f"{name}: {count:,}" if labels else name, 12, width - x - 26),
                    _INK,
                )
            )
        start = end
    return width, cy + radius + _EDGE, shapes, words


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
    if shape.angles:
        start, end = shape.angles
        x, y = (left + right) / 2, (top + bottom) / 2
        radius = (right - left) / 2

        def point(angle: float) -> str:
            radians = math.radians(angle)
            return f"{x + radius * math.cos(radians):.3f} {y + radius * math.sin(radians):.3f}"

        wedge = f"A{radius} {radius} 0 0 1 "
        return f"M{x} {y}L{point(start)}{wedge}{point((start + end) / 2)}{wedge}{point(end)}Z"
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
        if shape.angles:
            mark = f"<g class='amc-mark'><title>{html.escape(shape.hint)}</title>{mark}</g>"
        elif shape.hint and shape.area:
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
        if shape.angles:
            canvas.pieslice(box, *shape.angles, fill=shape.color)
        elif shape.rounded and radius:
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
        if shape.angles:
            left, top, right, bottom = shape.box
            dx, dy = x - (left + right) / 2, y - (top + bottom) / 2
            angle = (math.degrees(math.atan2(dy, dx)) + 90) % 360 - 90
            if (
                math.hypot(dx, dy) <= (right - left) / 2
                and shape.angles[0] <= angle < shape.angles[1]
            ):
                return shape.hint
        if shape.hint and shape.area:
            left, top, right, bottom = shape.area
            if left <= x < right and top <= y < bottom:
                return shape.hint
    return ""


def render_wmf(drawing: Drawing) -> bytes:
    """Aldus placeable WMF at 96 logical units/inch, using only generated records.

    Classic WMF's TextOut uses an ANSI code page. Embed the chart as a DIB
    instead when converting its labels to ANSI would lose characters.
    """
    from struct import pack, unpack

    width, height = drawing.width, drawing.height
    if not (0 < width <= 32767 and 0 < height <= 32767):
        raise ValueError("Chart dimensions exceed the Windows metafile limit.")
    records: list[bytes] = []

    def record(code: int, payload: bytes = b"") -> None:
        records.append(pack("<IH", 3 + len(payload) // 2, code) + payload)

    def color(value: str) -> bytes:
        return bytes.fromhex(value[1:]) + b"\0"

    record(0x0103, pack("<H", 8))  # MM_ANISOTROPIC
    record(0x020B, pack("<hh", 0, 0))
    record(0x020C, pack("<hh", height, width))
    objects = 0
    try:
        labels = [word.text.encode("cp1252") for word in drawing.words]
    except UnicodeEncodeError:
        bmp = io.BytesIO()
        render_image(drawing).save(bmp, format="BMP")
        record(
            0x0F43,
            pack("<IH8h", 0x00CC0020, 0, height, width, 0, 0, height, width, 0, 0)
            + bmp.getvalue()[14:],
        )
    else:
        # Keep a null pen in slot zero. Reuse brushes and fonts via object indexes.
        record(0x02FA, pack("<HhhI", 5, 0, 0, 0))
        record(0x012D, pack("<H", 0))
        objects = 1
        brushes: dict[str, int] = {}
        for shape in (Shape((0, 0, width, height), _SURFACE), *drawing.shapes):
            if shape.color not in brushes:
                record(0x02FC, b"\0\0" + color(shape.color) + b"\0\0")
                brushes[shape.color] = objects
                objects += 1
            record(0x012D, pack("<H", brushes[shape.color]))
            left, top, right, bottom = map(round, shape.box)
            if shape.angles:
                start, end = shape.angles
                cx, cy = (left + right) / 2, (top + bottom) / 2
                n = max(1, math.ceil((end - start) / 2))
                points = [(round(cx), round(cy))]
                for step in range(n + 1):
                    theta = math.radians(start + (end - start) * step / n)
                    points.append(
                        (
                            round(cx + (right - cx) * math.cos(theta)),
                            round(cy + (bottom - cy) * math.sin(theta)),
                        )
                    )
                record(0x0324, pack("<H", len(points)) + b"".join(pack("<hh", *p) for p in points))
            else:
                record(0x041B, pack("<hhhh", bottom, right, top, left))
        record(0x0102, pack("<H", 1))  # Transparent text background.
        fonts: dict[int, int] = {}
        for word, data in zip(drawing.words, labels, strict=True):
            if word.size not in fonts:
                record(
                    0x02FB,
                    pack("<5h8B32s", -word.size, 0, 0, 0, 400, 0, 0, 0, 0, 0, 0, 0, 0x22, b"Arial"),
                )
                fonts[word.size] = objects
                objects += 1
            record(0x012D, pack("<H", fonts[word.size]))
            record(0x0209, color(word.color))
            record(0x012E, pack("<H", 24 + {"start": 0, "middle": 6, "end": 2}[word.anchor]))
            record(
                0x0521,
                pack("<H", len(data))
                + data
                + b"\0" * (len(data) % 2)
                + pack("<hh", round(word.y), round(word.x)),
            )
    record(0)
    payload = b"".join(records)
    header = pack(
        "<HHHIHIH", 1, 9, 0x0300, 9 + len(payload) // 2, objects, max(map(len, records)) // 2, 0
    )
    placeable = pack("<IH4hHI", 0x9AC6CDD7, 0, 0, 0, width, height, 96, 0)
    checksum = 0
    for part in unpack("<10H", placeable):
        checksum ^= part
    return placeable + pack("<H", checksum) + header + payload
