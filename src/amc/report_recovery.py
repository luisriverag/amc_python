"""Read-only, bounded import of FreeReport 2.3 page and memo settings.

See FR_Class.pas TfrPages, TfrPage, TfrView and TfrMemoView.SaveToStream.
No native objects are instantiated. Only literal references in visible memos
are used when recognizable memo records are present.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .preferences import PRINT_MARGINS
from .report_design import SLOTS, ColumnStyle


@dataclass
class Recovery:
    columns: list[str] = field(default_factory=list)
    styles: dict[str, ColumnStyle] = field(default_factory=dict)
    paper: str = ""
    landscape: bool | None = None
    size: int = 0
    font: str = ""
    bands: dict[str, str] = field(default_factory=dict)
    numbered: bool = False
    group: str = ""
    group_pages: bool = False
    grid: bool = False
    margin: int = 0
    pictures: bool = False


class _Reader:
    def __init__(self, data: bytes, pos: int):
        self.data = data
        self.pos = pos

    def take(self, length: int) -> bytes:
        start = self.pos
        self.pos += length
        if self.pos > len(self.data):
            raise ValueError
        return self.data[start : self.pos]

    def word(self) -> int:
        return int.from_bytes(self.take(2), "little")

    def end(self) -> None:
        if self.take(1) != b"\0":
            raise ValueError

    def string(self) -> str:
        value = self.take(self.word())
        self.end()
        return value.decode("cp1252", "replace")

    def memo(self) -> str:
        count = self.word()
        if count > 256:
            raise ValueError
        lines = []
        for i in range(count):
            if i and self.take(1) != b"\r":
                raise ValueError
            lines.append(self.take(self.word()))
        self.end()
        return b"\n".join(lines).decode("cp1252", "replace")


# FreeReport stores the version byte, two WordBools and printer name before pages.
def _page(data: bytes, result: Recovery) -> int:
    if data[:1] != b"\x17":
        return 0
    stream = _Reader(data, 5)
    stream.string()
    if stream.take(1) != b"\xff":
        return 0
    page = stream.take(41)
    if page[28] not in (0, 1):
        return 0
    result.landscape = bool(page[28])
    # FR_Desgn.pas stores 18 units per 5 mm. Keep asymmetric or unsupported
    # margins unchanged instead of silently shifting the original print area.
    margins = {round(n * 5 / 18) for n in struct.unpack_from("<4i", page, 12)}
    if len(margins) == 1 and margins.issubset(PRINT_MARGINS):
        result.margin = margins.pop()
    result.paper = {1: "Letter", 9: "A4", 11: "A5"}.get(int.from_bytes(page[:4], "little"), "")
    return stream.pos


# Memo (0), picture (1) or band (2) on page 0, followed by a length-prefixed component name.
_OBJECT = re.compile(rb"[\x00-\x02]\x00[\x01-\x40]\x00[A-Za-z_][A-Za-z0-9_]{0,63}\x00")
_FIELD = re.compile(r"\[(?:label:)?([a-z_][a-z0-9_]{0,99})\]", re.I | re.ASCII)


def _memos(data: bytes, start: int, result: Recovery, names: dict[str, str]) -> bool:
    found = False
    # Views need not follow their containing band in stream order.
    spans = []
    pictures = []
    memos = []
    captions = {}
    cells = []
    end = start
    for i, match in enumerate(_OBJECT.finditer(data, start)):
        if i >= 1024:
            break
        if match.start() < end:
            continue
        r = _Reader(data, match.start() + 2)
        try:
            r.string()
            x, y, width, height = struct.unpack("<iiii", r.take(16))
            if not (0 < width <= 32767 and 0 < height <= 32767):
                continue
            flags, frame = struct.unpack("<HH18x", r.take(22))
            r.string()
            text = r.memo()
            r.memo()  # skip script
            visible = r.word()
            if data[match.start()] == 1:
                # TfrPictureView stores the absolute end offset after its type.
                # Never interpret bytes inside an embedded picture as a view.
                stop = int.from_bytes(r.take(5)[1:], "little")
                if not r.pos <= stop <= len(data):
                    # An invalid boundary makes subsequent object positions
                    # ambiguous. Stop here and suppress the raw-text fallback.
                    found = True
                    break
                found = True
                end = stop
                if visible and text.strip() == "[Picture]":
                    pictures.append(y)
                continue
            if data[match.start()] == 2:
                # TfrBandView stores its TfrBandType ordinal in FrameTyp.
                end = r.pos
                spans.append((y, y + height, frame, visible))
                if visible and frame == 16:
                    condition = _FIELD.fullmatch(text.strip())
                    if condition:
                        result.group = names.get(condition[1].casefold(), "")
                        result.group_pages = bool(flags & 2)
                continue
            font = r.string()
            size, align = struct.unpack("<i6xH", r.take(12))
            r.take(14)
            r.string()
        except ValueError:
            continue
        end = r.pos
        found = True
        if visible:
            memos.append((y, x, width, align, size, font, frame, text))

    for position in pictures:
        if all(
            enabled and kind in (5, 8, 11)
            for top, bottom, kind, enabled in spans
            if top <= position < bottom
        ):
            result.pictures = True
    for y, x, width, align, size, font, frame, text in sorted(memos):
        band, visible = next(
            ((kind, enabled) for top, bottom, kind, enabled in spans if top <= y < bottom),
            (-1, True),
        )
        if not visible:
            continue
        if band in (0, 2, 3, 4, 7, 10, 14):
            # Keep literal labels only. Page numbers have a native equivalent.
            if band in (2, 3) and "[PAGE#]" in text.upper():
                result.numbered = True
                text = re.sub(r"\[PAGE#\]", "", text, flags=re.I)
            text = " ".join(text.split())
            if not text or "[" in text or "]" in text or not text.isprintable():
                continue
            if band in (0, 2, 3):
                slot = {0: "heading", 2: "header", 3: "footer"}[band]
                limit = 160 if band == 0 else 256
                result.bands[slot] = (result.bands.get(slot, "") + " " + text).strip()[:limit]
            else:
                captions[x] = text[:80]
            continue
        if band not in (-1, 5, 8, 11):
            continue
        for tag in _FIELD.finditer(text):
            if tag[0].lower().startswith("[label:"):
                continue
            key = names.get(tag[1].casefold())
            if key:
                result.grid |= bool(frame & 15)
                cells.append((y, x, tag.start(), key, width, align, size, font))
                if len(cells) >= 256:
                    break
        if len(cells) >= 256:
            break
    if not cells:
        return found
    widest = max(c[4] for c in cells)
    for _, x, _, key, width, align, size, font in sorted(cells):
        if key in result.columns:
            continue
        result.columns.append(key)
        weight = min((2, 3, 5, 7), key=lambda w: abs(w - 7 * width / widest))
        result.styles[key] = ColumnStyle(
            caption=captions.get(x, ""),
            weight=weight,
            alignment={1: "right", 2: "center"}.get(align & 3, "left"),
        )
        if not result.size and 8 <= size <= 18:
            result.size = size
        if not result.font:
            result.font = {
                "arial": "sans",
                "georgia": "serif",
                "courier new": "mono",
                "times new roman": "serif",
                "tahoma": "sans",
            }.get(font.casefold(), "")
        if len(result.columns) == len(SLOTS):
            break
    return True


def recover_report(path: Path, fields: list[str]) -> Recovery:
    limit = 4 * 1024 * 1024
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("File exceeds 4 MiB.")
    names = {"formattedtitle": "title", "disks": "media_count", "size": "file_size"}
    names = {tag: key for tag, key in names.items() if key in fields}
    for key in fields:
        name = key[7:] if key.startswith("custom:") else key.replace("_", "")
        names.setdefault(name.casefold(), key)
    result = Recovery()
    try:
        start = _page(raw, result)
    except ValueError:
        start = 0
    if not (start and _memos(raw, start, result, names)):
        for data, codec in ((raw, "cp1252"), (raw, "utf-16-le"), (raw[1:], "utf-16-le")):
            for match in _FIELD.finditer(data.decode(codec, errors="replace")):
                key = names.get(match[1].casefold(), "")
                if key and key not in result.columns:
                    result.columns.append(key)
                    if len(result.columns) == len(SLOTS):
                        return result
    if not result.columns:
        raise ValueError("No matching fields.")
    return result
