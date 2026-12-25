"""How the web shows the Extras of a movie: lists, thumbnails, groups and several fields."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from urllib.parse import parse_qs, urlparse

from . import web_html as html
from .extras_view import EXTRA_GROUP_FIELDS, ExtraGroup, ExtrasView, shown_groups
from .model import Movie
from .picture_access import OUTSIDE, PictureAccess
from .suggestions import SUGGESTED_EXTRA_FIELDS
from .supplementary import EXTRA_DETAILS, SupplementaryRow, extra_picture, supplementary_rows
from .web_display import current_extras_view
from .web_edit import text_input

LAYOUTS = {"list": "List", "thumbs": "Thumbnails"}
CHANGED = {
    "title": "Title",
    "category": "Category",
    "tag": "Tag",
    "url": "URL",
    "created_by": "Created by",
    "picture": "Picture path",
    "description": "Description",
    "comments": "Comments",
}
_INFO_LIMIT = 300


def web_link(value: str) -> str:
    """Show an address as a link when a browser can open it safely."""
    shown = html.escape(value, quote=True)
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return shown
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
        return shown
    target = html.escape(value.strip(), quote=True)
    return f"<a href='{target}' rel='noopener noreferrer'>{shown}</a>"


def extra_name(row: SupplementaryRow, number: int) -> str:
    """Return the escaped title of an Extra, or its number."""
    return html.escape(row.title) if row.title else html.shown("Extra {number}", number=number)


def extra_poster(movie: Movie, row: SupplementaryRow, pictures: PictureAccess) -> Movie | None:
    """Return a stand-in movie for an Extra's picture, or None when it cannot be shown."""
    picture = extra_picture(movie, row)
    return None if pictures.source(picture) is None else picture


def extra_image(
    movie: Movie, row: SupplementaryRow, number: int, pictures: PictureAccess, *, editor: bool
) -> str:
    """Return the picture of an Extra. Editors learn why one is not shown."""
    if extra_poster(movie, row, pictures) is None:
        refused = editor and pictures.refuses(extra_picture(movie, row))
        return f"<dd>{html.shown(OUTSIDE)}</dd>" if refused else ""
    label = extra_name(row, number)
    source = f"/poster/{movie.number}/extra/{number}"
    return (
        f"<dd><a href='{source}'><img class='poster-thumb' src='{source}' "
        f"alt='Picture for {label}' loading='lazy'></a></dd>"
    )


# The view of one page


def page_view(query: str) -> ExtrasView:
    """Return the settings of the visitor, with the group and layout that the address names."""
    view = current_extras_view()
    params = {key: values[0] for key, values in parse_qs(query, keep_blank_values=True).items()}
    if "group" in params:
        group = params["group"]
        view = replace(view, group=group if group in EXTRA_GROUP_FIELDS else "")
    if params.get("show") in LAYOUTS:
        view = replace(view, thumbnails=params["show"] == "thumbs")
    return view


def view_query(view: ExtrasView) -> dict[str, str]:
    """Return what an address needs to show this view again."""
    usual, found = current_extras_view(), {}
    if view.group != usual.group:
        found["group"] = view.group
    if view.thumbnails != usual.thumbnails:
        found["show"] = "thumbs" if view.thumbnails else "list"
    return found


def group_heading(group: ExtraGroup, view: ExtrasView) -> str:
    count = f" ({len(group.indexes)})" if view.group_count else ""
    return f"{html.escape(group.name) if group.name else html.shown('No value')}{count}"


def sections_markup(
    groups: Sequence[ExtraGroup],
    view: ExtrasView,
    entry: Callable[[int], str],
    *,
    grid: bool = False,
    wrap: str = "",
) -> str:
    """Return every group, each with a heading that opens and closes it."""
    parts = []
    for group in groups:
        body = "".join(map(entry, group.indexes))
        if grid:
            body = f"<div class='extra-grid' style='--tile:{view.size}px'>{body}</div>"
        elif wrap and body:
            body = f"<{wrap}>{body}</{wrap}>"
        if view.group and group.indexes:
            opened = " open" if view.group_expand else ""
            heading = group_heading(group, view)
            body = f"<details class='extra-group'{opened}><summary><h3>{heading}</h3></summary>{body}</details>"
        parts.append(body)
    return "".join(parts)


def _short(text: str) -> str:
    text = " ".join(text.split())
    return html.escape(text if len(text) <= _INFO_LIMIT else text[: _INFO_LIMIT - 1] + "…")


def extra_tile(
    movie: Movie,
    row: SupplementaryRow,
    index: int,
    view: ExtrasView,
    has_picture: bool,
    actions: str = "",
) -> str:
    """Return one thumbnail. *actions* are the box and the link of the editor page."""
    name = extra_name(row, index + 1)
    facts = [("Category", _short(row.category)), ("Tag", _short(row.tag))]
    facts.append(("URL", web_link(row.url) if len(row.url) < _INFO_LIMIT else _short(row.url)))
    info = "\n".join(
        [f"<span>{label}: {value}</span>" for label, value in facts if value.strip()]
        + [_short(text) for text in (row.description, row.comments) if text.strip()]
    )
    if has_picture:
        source = f"/poster/{movie.number}/extra/{index + 1}"
        shown = (
            f"<a class='tile-picture' href='{source}'>"
            f"<img src='{source}' alt='Picture for {name}' loading='lazy'></a>"
        )
    else:
        text = info if view.info_without_picture and info else "No picture"
        shown = f"<div class='tile-picture'>{text}</div>"
    parts = [shown]
    # Without a picture and a title, nothing tells which Extra this is.
    if view.title or not has_picture:
        number = f"{index + 1}. " if view.number_with_title else ""
        mark = f"{'☑' if row.checked else '☐'} " if view.checkboxes else ""
        parts.append(f"<p><strong>{mark}{number}{name}</strong></p>")
    if view.info and info and (has_picture or not view.info_without_picture):
        parts.append(f"<p>{info}</p>")
    framed = " framed" if view.borders else ""
    return f"<article class='extra-tile{framed}'>{''.join(parts)}{actions}</article>"


def movie_extras(movie: Movie, stored: Movie, pictures: PictureAccess, *, editor: bool) -> str:
    """Return the Extras of the movie page. *stored* has the pictures that readers do not see."""
    rows, kept = supplementary_rows(movie), supplementary_rows(stored)
    if not rows:
        return ""
    view = current_extras_view()
    groups = shown_groups(rows, view)
    if view.thumbnails:
        return "<h2>Extras</h2>" + sections_markup(
            groups,
            view,
            lambda index: extra_tile(
                movie,
                rows[index],
                index,
                view,
                extra_poster(stored, kept[index], pictures) is not None,
            ),
            grid=True,
        )

    def entry(index: int) -> str:
        row = rows[index]
        return (
            f"<dt>{extra_name(row, index + 1)}</dt>"
            f"<dd>{html.escape(row.description)}</dd>"
            + (f"<dd>Picture: {html.escape(row.picture)}</dd>" if row.picture else "")
            + extra_image(stored, kept[index], index + 1, pictures, editor=editor)
            + "".join(
                f"<dd>{label}: {web_link(value) if key == 'url' else html.escape(value)}</dd>"
                for key, (_, label) in EXTRA_DETAILS.items()
                if (value := getattr(row, key))
            )
            + ("<dd>Checked</dd>" if row.checked else "")
        )

    return "<h2>Extras</h2>" + sections_markup(groups, view, entry, wrap="dl")


# Several fields of several Extras


def change_fields() -> str:
    """Return a box and a value for each field. Only ticked fields change."""
    parts = [
        f"<fieldset><legend>{label}</legend>"
        f"<label><input type='checkbox' name='change_{name}' value='1'> Change this field</label>"
        + text_input(
            f"new_{name}",
            "New value",
            kind="textarea" if name in {"description", "comments"} else "text",
            suggestions=f"suggest-{name}" if name in SUGGESTED_EXTRA_FIELDS else "",
        )
        + "</fieldset>"
        for name, label in CHANGED.items()
    ]
    return (
        "<details class='more-columns'><summary>Change several fields</summary>"
        "<p>Only the fields with a tick change. An empty value clears the field.</p>"
        f"<div class='change-fields'>{''.join(parts)}</div>"
        "<p><button name='action' value='change'>Change fields</button></p></details>"
    )


def changed_fields(form: Mapping[str, str]) -> dict[str, object]:
    """Read the ticked fields."""
    values: dict[str, object] = {
        name: form.get(f"new_{name}", "")
        if name in {"description", "comments"}
        else form.get(f"new_{name}", "").strip()
        for name in CHANGED
        if form.get(f"change_{name}") == "1"
    }
    if not values:
        raise ValueError("Tick at least one field to change.")
    return values
