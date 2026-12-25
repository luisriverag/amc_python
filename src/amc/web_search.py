"""Help and messages for search expressions on web pages."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from . import web_html as html
from .advanced_search import expression_fields
from .expression_help import (
    EXAMPLES,
    FUNCTIONS,
    OPERATORS,
    Choice,
    field_label,
    insertion_point,
)
from .expression_tokens import SearchError


def search_help(metadata: dict[str, object], say: Callable[[str], str] = html.translated) -> str:
    """List the text for fields, operators and functions. The page script makes it clickable."""

    def code(text: str, cursor: int | None = None) -> str:
        cursor = insertion_point(text) if cursor is None else cursor
        return (
            f"<code data-insert='{html.escape(text, quote=True)}' data-cursor='{cursor}'>"
            f"{html.escape(text.strip())}</code>"
        )

    def choices(items: Iterable[Choice]) -> str:
        return "".join(
            f"<li>{code(item.text)} {html.escape(say(item.label))}"
            f"<br><small>{html.escape(item.example)}</small></li>"
            for item in items
        )

    fields = "".join(
        f"<li>{code(item.tag)} {html.escape(field_label(item.label, item.group, say))}</li>"
        for item in expression_fields(metadata)
    )
    examples = "".join(
        f"<li>{code(expression, len(expression))}<br>{html.escape(say(meaning))}</li>"
        for expression, meaning in EXAMPLES
    )
    return (
        f"<details class='search-help'><summary>{html.escape(say('Field names and operators'))}</summary>"
        f"<h2>{html.escape(say('Examples'))}</h2><ul class='search-examples'>{examples}</ul>"
        f"<h2>{html.escape(say('Fields'))}</h2><ul>{fields}</ul>"
        f"<h2>{html.escape(say('Operators'))}</h2><ul>{choices(OPERATORS)}</ul>"
        f"<h2>{html.escape(say('Functions'))}</h2><ul>{choices(FUNCTIONS)}</ul></details>"
    )


def search_problem(
    error: SearchError, expression: str, say: Callable[[str], str] = html.translated
) -> str:
    """Say what is wrong with an expression, and mark the place."""
    place = ""
    if error.start is not None:
        text = expression.strip()
        before, wrong, after = (
            html.escape(part)
            for part in (
                text[: error.start],
                text[error.start : error.end],
                text[error.end :],
            )
        )
        place = f"<br><code>{before}<mark>{wrong or '…'}</mark>{after}</code>"
    return (
        f"<p class='warning search-problem' role='alert'>{html.escape(error.text(say))}{place}</p>"
    )
