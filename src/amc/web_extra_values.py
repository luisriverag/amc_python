"""The editor page with the extra values of a movie."""

from __future__ import annotations

import html
from collections.abc import Mapping

from .application import CatalogService
from .custom_fields import CUSTOM_FIELD_TYPES
from .extra_values import extra_values, suggested_tag, suggested_type, value_counts
from .model import Movie
from .title_display import shown_title
from .translations import command_label
from .web_edit import movie_revision, post_form, text_input
from .web_tools import _choice

NAME = "extra-values"
_NOTE = (
    "An import can bring values that this program has no field for. They stay in the catalog file."
)


def values_link(movie: Movie, metadata: Mapping[str, object]) -> str:
    """Return the link of the movie form, when there is something to see."""
    if not extra_values(movie, metadata):
        return ""
    return f"<p><a href='/edit/{movie.number}/extra-values'>Extra Values</a></p>"


def values_page(movie: Movie, service: CatalogService, csrf: str, lang: str = "en") -> str:
    """Return the values, each with a form that makes a custom field of it."""

    def say(text: str, **values: object) -> str:
        return html.escape(command_label(lang, text).format(**values))

    metadata = service.catalog.metadata
    items = extra_values(movie, metadata)
    counts = value_counts(service.catalog, metadata) if items else {}
    kinds = {
        label: command_label(lang, label) for label in CUSTOM_FIELD_TYPES if label != "Virtual"
    }
    sections = []
    for place, item in enumerate(items):
        form = ""
        if item.movable and service.is_writable:
            form = post_form(
                f"/edit/{movie.number}/extra-values",
                csrf,
                f"<input type='hidden' name='revision' value='{movie_revision(movie)}'>"
                f"<input type='hidden' name='name' value='{html.escape(item.name, quote=True)}'>"
                f"<p>{say('Moves “{name}” of {count} movie(s) to a new field.', name=item.name, count=counts[item.name])}</p>"
                + text_input("tag", command_label(lang, "Tag"), suggested_tag(item.name, metadata))
                + text_input("label", command_label(lang, "Display name"), item.name)
                + _choice(
                    "type",
                    command_label(lang, "Type"),
                    kinds,
                    suggested_type(item.name, service.catalog, metadata),
                )
                + f"<button>{say('Add')}</button>",
            )
            form = f"<details><summary>{say('Make a Custom Field…')}</summary>{form}</details>"
        name = html.escape(item.name)
        sections.append(
            f"<section><h3 id='value-{place}'>{name}</h3>"
            f"<textarea rows='{min(8, 1 + item.value.count(chr(10)) + len(item.value) // 60)}' "
            f"readonly aria-labelledby='value-{place}'>\n{html.escape(item.value)}</textarea>{form}"
            "</section>"
        )
    return (
        f"<p><a href='/edit/{movie.number}'>{say('Back to movie editor')}</a></p>"
        f"<h2>{html.escape(shown_title(movie))}</h2><p>{say(_NOTE)}</p>"
        + ("".join(sections) or f"<p>{say('This movie has no extra values.')}</p>")
    )


def move_value(service: CatalogService, movie: Movie, form: Mapping[str, str]) -> str:
    """Save the form and return the address of the next page."""
    kind = CUSTOM_FIELD_TYPES.get(form.get("type", ""))
    if kind is None:
        raise ValueError("Choose a supported custom field type.")
    service.extra_value_to_field(
        form.get("name", ""),
        tag=form.get("tag", "").strip(),
        label=form.get("label", "").strip(),
        field_type=kind,
    )
    return f"/edit/{movie.number}/extra-values"
