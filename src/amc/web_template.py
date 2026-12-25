"""The restricted HTML template preview of the web editor.

Only balanced formatting tags without attributes leave this module, around escaped
text. Pictures are the one exception, and their tags are built here from a movie
number and an Extra number. Nothing from a template or a catalog becomes an
attribute, except escaped alt text.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable

from . import web_html
from .catalog import Catalog
from .html_template import layout_fragment, layout_general_text
from .model import Movie
from .supplementary import supplementary_rows
from .title_display import shown_title

MOVIE_LIMIT = 25
PICTURE_LIMIT = 100
_SIZE_LIMIT = 8 * 1024 * 1024
_TAG = re.compile(
    r"<(/?)(h[2-4]|p|strong|em|b|i|ul|ol|li|dl|dt|dd|article|section|div|span|table|thead|tbody|tr|th|td)>"
)
_MARKER = re.compile(r"\$\$ITEM_(EXTRA_)?(BEGIN|END)")
# Brackets must stay in one piece of text, or filling the list could drop a tag.
_ARGUMENTS = re.compile(r"(?!\()|\([^)$]*\)")
_PICTURE = re.compile(r"\$\$ITEM_PICTURE(_NP)?(?![A-Z_0-9])")

# Says whether the server shows a movie's picture, or that of an Extra counted from 1.
Served = Callable[[Movie, int], bool]


def _markup(source: str) -> str:
    """Return the template with only balanced tags, also inside each list."""
    stack: list[str] = []
    output = []
    lists = 0
    for part in re.split(r"(<[^<>]*>)", source):
        if not part.startswith("<"):
            text = html.unescape(part)
            for marker in _MARKER.finditer(text):
                name = "extras" if marker[1] else "movies"
                if marker[2] == "END":
                    if not stack or stack.pop() != name:
                        raise ValueError("Close each list, and the tags inside it, in order.")
                    continue
                if name in stack or "extras" in stack:
                    raise ValueError("A list cannot start inside the same kind of list.")
                if name == "movies":
                    lists += 1
                elif not _ARGUMENTS.match(text, marker.end()):
                    raise ValueError("Close the brackets of each Extra list. Use no tags in them.")
                elif lists and "movies" not in stack:
                    raise ValueError("Put Extra lists inside the movie list.")
                stack.append(name)
            output.append(html.escape(text))
        elif part in ("<br>", "<br/>", "<br />"):
            output.append("<br>")
        elif match := _TAG.fullmatch(part):
            if not match[1]:
                stack.append(match[2])
            elif not stack or stack.pop() != match[2]:
                raise ValueError("Mismatched closing tag.")
            output.append(part)
        else:
            raise ValueError("Use simple formatting tags without attributes or external resources.")
    if stack:
        raise ValueError("Close all HTML tags and lists before previewing.")
    if lists > 1:
        raise ValueError("Use one movie list in a template.")
    return "".join(output)


class _Pictures:
    """Build the picture tags, up to a limit."""

    def __init__(self, served: Served | None, source_name: str) -> None:
        self.served = served
        self.source_name = source_name
        self.checked: dict[tuple[int, int], bool] = {}
        self.limited = False

    def tag(self, movie: Movie, extra: int, title: str) -> str:
        key = (movie.number, extra)
        if self.served is not None and key not in self.checked:
            if sum(self.checked.values()) >= PICTURE_LIMIT:
                self.limited = True
                return ""
            self.checked[key] = self.served(movie, extra)
        if not self.checked.get(key):
            return ""
        source = f"/poster/{int(movie.number)}" + (f"/extra/{int(extra)}" if extra else "")
        name = html.escape(web_html.translated("Picture for {title}", title=title), quote=True)
        return f"<img src='{source}' alt='{name}'>"

    def fill(self, markup: str, catalog: Catalog, movie: Movie, position: int) -> str:
        rows = supplementary_rows(movie) if "$$ITEM_EXTRA_PICTURE" in markup else []
        return layout_fragment(
            markup,
            catalog,
            movie,
            record_number=position,
            source_name=self.source_name,
            poster=self.tag(movie, 0, shown_title(movie)) if _PICTURE.search(markup) else "",
            extra_image=lambda index: self.tag(
                movie,
                index + 1,
                rows[index].title or web_html.translated("Extra {number}", number=index + 1),
            ),
        )


def preview_template(
    catalog: Catalog,
    movie: Movie,
    source: str,
    *,
    served: Served | None = None,
    source_name: str = "",
) -> str:
    """Emit only balanced, attribute-free formatting tags around escaped AMC text.

    A movie list starts at *movie* and shows a limited number of movies. Without
    *served*, no pictures are shown.
    """
    if not source or len(source) > 16384 or html.unescape(source).count("$$") > 64:
        raise ValueError("Use 1–16384 characters and up to 64 placeholders.")
    markup = _markup(source)
    pictures = _Pictures(served, source_name)
    numbers = [item.number for item in catalog]
    start = numbers.index(movie.number) if movie.number in numbers else 0
    before, begin, rest = markup.partition("$$ITEM_BEGIN")
    if not begin:
        page = pictures.fill(markup, catalog, movie, start + 1)
        return web_html.raw(page) + _notes(0, 0, pictures)
    body, _end, after = rest.partition("$$ITEM_END")
    shown = list(catalog)[start : start + MOVIE_LIMIT]
    parts = [layout_general_text(before, catalog, source_name)]
    size = 0
    for position, item in enumerate(shown, start + 1):
        parts.append(pictures.fill(body, catalog, item, position))
        size += len(parts[-1])
        if size > _SIZE_LIMIT:
            raise ValueError("The preview is too large. Use fewer placeholders.")
    parts.append(layout_general_text(after, catalog, source_name))
    return web_html.raw("".join(parts)) + _notes(len(shown), len(numbers), pictures)


def _notes(shown: int, total: int, pictures: _Pictures) -> str:
    notes = []
    if shown < total:
        notes.append(f"The preview shows {shown} of {total} movies.")
    if pictures.limited:
        notes.append(f"The preview shows up to {PICTURE_LIMIT} pictures.")
    return "".join(f"<p>{note}</p>" for note in notes)
