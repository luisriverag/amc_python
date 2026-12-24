"""Choose the title that lists, pages and reports show for a movie.

This never changes stored data. Matching, saving, data exports and loan history always use
the stored title.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, fields

from .model import Movie

TITLE_CHOICES = {
    "": "Title, or the translated title",
    "original": "Original title",
    "translated": "Translated title",
    "original_translated": "Original title (Translated title)",
    "translated_original": "Translated title (Original title)",
    "label": "Media label",
    "template": "Custom title",
}
ARTICLE_CHOICES = {
    "": "Keep them",
    "sort": "Ignore them when sorting",
    "end": "Show them at the end",
}
DEFAULT_ARTICLES = (
    *("The", "A", "An", "Le", "La", "Les", "L", "Un", "Une"),
    *("El", "Los", "Las", "Una", "Il", "Lo", "Gli", "Der", "Das"),
)
ARTICLE_LIMIT = 100
ARTICLE_LENGTH = 20
TEMPLATE_LIMIT = 200
_TAG = re.compile(r"\[([^\[\]]+)\]")
_FIELDS = {
    item.name.replace("_", ""): item.name for item in fields(Movie) if item.name != "extras"
} | {"dateadded": "date", "size": "file_size", "disks": "media_count"}


@dataclass(frozen=True, slots=True)
class TitleStyle:
    """Which title to show, and what to do with an article at its start."""

    show: str = ""
    articles: str = ""
    words: tuple[str, ...] = DEFAULT_ARTICLES
    template: str = ""

    @property
    def standard(self) -> bool:
        return not self.show and not self.articles


STANDARD = TitleStyle()


def article_words(text: str | Iterable[str]) -> tuple[str, ...]:
    """Read articles from text, separated by commas, spaces or lines, or from a list."""
    parts = re.split(r"[\s,;]+", text) if isinstance(text, str) else list(text)
    found: dict[str, str] = {}
    for part in parts:
        word = part.strip().rstrip("'’")
        if not word:
            continue
        if len(word) > ARTICLE_LENGTH or not word.isprintable() or re.search(r"[\s'’]", word):
            raise ValueError(f"This is not a single word: {word[:ARTICLE_LENGTH]}")
        found.setdefault(word.casefold(), word)
    if len(found) > ARTICLE_LIMIT:
        raise ValueError(f"Keep up to {ARTICLE_LIMIT} articles.")
    return tuple(found.values())


def check_style(style: TitleStyle) -> TitleStyle:
    """Raise a ValueError for a setting that cannot work."""
    if style.show not in TITLE_CHOICES:
        raise ValueError("Choose one of the listed titles.")
    if style.articles not in ARTICLE_CHOICES:
        raise ValueError("Choose what to do with articles.")
    if len(style.template) > TEMPLATE_LIMIT or not style.template.isprintable():
        raise ValueError(f"A custom title can hold up to {TEMPLATE_LIMIT} characters on one line.")
    if style.show == "template" and not style.template.strip():
        raise ValueError("Write a custom title, such as [OriginalTitle] - [Year].")
    return TitleStyle(style.show, style.articles, article_words(style.words), style.template)


def stored_style(record: object) -> TitleStyle:
    """Read a saved style. Damaged parts get their defaults."""
    if not isinstance(record, Mapping):
        return STANDARD
    show, articles = record.get("show"), record.get("articles")
    template, stored = record.get("template"), record.get("words")
    words: tuple[str, ...] = DEFAULT_ARTICLES
    if isinstance(stored, (list, tuple)) and all(isinstance(word, str) for word in stored):
        try:
            words = article_words(stored)
        except ValueError:
            pass
    if not isinstance(template, str) or len(template) > TEMPLATE_LIMIT:
        template = ""
    if not template.isprintable():
        template = ""
    if not isinstance(show, str) or show not in TITLE_CHOICES:
        show = ""
    if show == "template" and not template.strip():
        show = ""
    if not isinstance(articles, str) or articles not in ARTICLE_CHOICES:
        articles = ""
    return TitleStyle(show, articles, words, template)


def style_record(style: TitleStyle) -> dict[str, object]:
    return asdict(style)


_default = STANDARD
_request: ContextVar[TitleStyle | None] = ContextVar("amc_title_style", default=None)


def use_title_style(style: TitleStyle) -> None:
    """Set the style of the whole program. The desktop and the command line use this."""
    global _default
    _default = style


@contextmanager
def title_style(style: TitleStyle) -> Iterator[None]:
    """Use a style in this thread only. The web server does this for each request."""
    token = _request.set(style)
    try:
        yield
    finally:
        _request.reset(token)


def current_style() -> TitleStyle:
    return _request.get() or _default


def move_article(title: str, words: Iterable[str]) -> str:
    """Put an article at the end, as in ``Matrix, The`` and ``Avventura, L'``."""
    match = re.match(r"([^\s'’]+)([ '’])\s*(\S.*)", title, re.DOTALL)
    if match is None or match[1].casefold() not in {word.casefold() for word in words}:
        return title
    rest = match[3].rstrip()
    return f"{rest[0].upper()}{rest[1:]}, {match[1]}{match[2]}".rstrip()


def _custom_value(movie: Movie, tag: str) -> str | None:
    """Return a custom field value from the movie alone. None means that it has no such value."""
    from .custom_fields import _xml_sections

    entries = movie.extras.get("native_custom_values", [])
    for item in entries if isinstance(entries, list) else ():
        if isinstance(item, dict) and str(item.get("tag", "")).casefold() == tag:
            return str(item.get("value", ""))
    try:
        sections = _xml_sections(movie)
    except ValueError:
        return None
    for _, section in sections:
        for name, value in section.attrib.items():
            if name.casefold() == tag:
                return value
    return None


def _filled(movie: Movie, template: str, original: str, translated: str) -> str:
    def value(match: re.Match[str]) -> str:
        tag = match[1].strip().casefold()
        name = _FIELDS.get(tag.replace("_", "").replace(" ", ""))
        if name == "original_title":
            return original
        if name == "translated_title":
            return translated
        if name is not None:
            found = getattr(movie, name)
            return "" if found is None else f"{found:g}" if type(found) is float else str(found)
        custom = _custom_value(movie, tag)
        return "" if custom is None else custom

    return " ".join(_TAG.sub(value, template).split())


def _title(movie: Movie, style: TitleStyle, *, move: bool) -> str:
    """Return the title, or empty text for a movie without one."""

    def moved(text: str) -> str:
        return move_article(text, style.words) if move else text

    plain = movie.title or movie.translated_title or movie.original_title
    if not style.show:
        return moved(plain)
    # A movie made in this program can have a title but no original title.
    original = moved(movie.original_title or movie.title)
    translated = moved(movie.translated_title)
    if style.show == "original":
        return original or translated
    if style.show == "translated":
        return translated or original
    if style.show == "label":
        return movie.media_label or moved(plain)
    if style.show == "template":
        return _filled(movie, style.template, original, translated) or moved(plain)
    first, second = original, translated
    if style.show == "translated_original":
        first, second = second, first
    if not first or not second or first == second:
        return first or second
    return f"{first} ({second})"


def shown_title(movie: Movie, style: TitleStyle | None = None) -> str:
    """Return the title to show for a movie."""
    style = style or current_style()
    if style.standard:
        return movie.display_title()
    return _title(movie, style, move=style.articles == "end") or "(untitled)"


def search_title(movie: Movie) -> str:
    """Return the shown title for a search. It is empty for a movie without one."""
    style = current_style()
    return sort_title(movie, style) if style.standard else shown_title(movie, style)


def sort_title(movie: Movie, style: TitleStyle | None = None) -> str:
    """Return the title that puts a movie in order. It can be empty."""
    style = style or current_style()
    if style.standard:
        return movie.title or movie.translated_title or movie.original_title
    return _title(movie, style, move=bool(style.articles))
