"""Read local AMC layouts as data and adapt them to the restricted web preview."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path

from .web_template import _markup

_LIMIT = 256 * 1024
_FORMAT = frozenset(
    "h2 h3 h4 p strong em b i ul ol li dl dt dd article section div span table thead tbody tr th td".split()
)
_IGNORED = frozenset("head script style iframe object svg math template noscript".split())


def catalog_templates(catalog: Path) -> dict[str, Path]:
    """Only direct, regular HTML files inside the catalog's own Template folder."""
    folder = catalog.parent / "Template"
    try:
        if folder.is_symlink() or not folder.is_dir():
            return {}
        paths = (
            item
            for item in folder.iterdir()
            if item.suffix.lower() in {".htm", ".html"} and not item.is_symlink() and item.is_file()
        )
        return {item.name: item for item in sorted(paths, key=lambda p: p.name.casefold())}
    except OSError:
        return {}


class _Layout(HTMLParser):
    """Keep text and simple formatting. Never pass through file attributes or URLs."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORED:
            self.skip.append(tag)
        elif not self.skip:
            if tag in _FORMAT:
                self.parts.append(f"<{tag}>")
            elif tag == "h1":
                self.parts.append("<h2>")
            elif tag == "br":
                self.parts.append("<br>")
            elif tag == "img":
                source = dict(attrs).get("src") or ""
                match = re.fullmatch(r"\$\$ITEM_(EXTRA_)?PICTURE(?:FILENAME)?(?:_NP)?", source)
                if match:
                    self.parts.append("$$ITEM_" + (match[1] or "") + "PICTURE")

    def handle_endtag(self, tag: str) -> None:
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
        elif tag in _FORMAT:
            self.parts.append(f"</{tag}>")
        elif tag == "h1":
            self.parts.append("</h2>")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(html.escape(data))


def card_source(path: Path) -> str:
    with path.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("Template file is too large.")
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = raw.decode("cp1252")
    parser = _Layout()
    try:
        parser.feed(source)
        parser.close()
    except AssertionError as error:
        # HTMLParser rejects malformed marked sections with AssertionError.
        raise ValueError("Invalid HTML declaration.") from error
    text = "".join(parser.parts).strip()
    if "$$ITEM_BEGIN" in text:
        if text.count("$$ITEM_BEGIN") != 1 or text.count("$$ITEM_END") != 1:
            raise ValueError("Use one movie list in a template.")
        text = text.partition("$$ITEM_BEGIN")[2].partition("$$ITEM_END")[0].strip()
    if not text or len(text) > 16384 or text.count("$$") > 64 or "$$ITEM_" not in text:
        raise ValueError("Choose a template with movie fields.")
    _markup(text)
    return text


def local_card(catalog: Path) -> str:
    files = catalog_templates(catalog)
    if len(files) == 1:
        try:
            return card_source(next(iter(files.values())))
        except (OSError, ValueError):
            return ""
    for stem in ("individual", "movie", "full"):
        candidates = [p for p in files.values() if p.stem.casefold() == stem]
        if len(candidates) == 1:
            try:
                return card_source(candidates[0])
            except (OSError, ValueError):
                continue
    return ""
