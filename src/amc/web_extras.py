"""Web pages and actions for the Extras of a movie."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from urllib.parse import parse_qs, quote, urlencode, urlparse

from . import web_html as html
from .application import CatalogService
from .extras_view import (
    EXTRA_GROUP_FIELDS,
    EXTRA_ORDER_FIELDS,
    ExtraGroup,
    ExtrasView,
    extras_order,
    group_extras,
    keys_from_form,
)
from .model import Movie
from .new_records import apply_extra_defaults
from .picture_access import OUTSIDE, PictureAccess
from .suggestion_lists import NO_LISTS, SuggestionLists, suggested_values
from .suggestions import SUGGESTED_EXTRA_FIELDS
from .supplementary import (
    EXTRA_DETAILS,
    SupplementaryRow,
    copy_extras,
    extra_picture,
    new_supplementary_row,
    paste_extras,
    remove_extras,
    reorder_extras,
    supplementary_rows,
    update_extras,
)
from .title_display import shown_title
from .web_edit import movie_revision, post_form, suggestion_lists, text_input
from .web_tools import SCOPES, UPLOAD_STORAGE, _box, _choice
from .web_workflows import Upload, _file, upload_storage

_MAX_FILES = 100
# A checkbox can be in the form once, so each Extra is in one group here.
_WEB_VIEW = ExtrasView(group_multi=False, empty_last=True)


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


def extra_position(text: str, movie: Movie) -> int:
    """Read the Extra number of an address. Raises KeyError for one that does not exist."""
    count = len(supplementary_rows(movie))
    if not re.fullmatch(r"[1-9][0-9]{0,8}", text, re.ASCII) or int(text) > count:
        raise KeyError(text)
    return int(text) - 1


def _extra_inputs(row: SupplementaryRow | None = None) -> str:
    fields = "".join(
        text_input(
            key,
            label,
            getattr(row, key) if row else "",
            kind="textarea" if key == "comments" else "text",
            suggestions=f"suggest-{key}" if key in SUGGESTED_EXTRA_FIELDS else "",
        )
        for key, (_, label) in EXTRA_DETAILS.items()
    )
    checked = " checked" if row and row.checked else ""
    # The marker tells an unchecked box from a form that has no checkbox.
    return (
        f"{fields}<input type='hidden' name='checked_shown' value='1'>"
        f"<label><input type='checkbox' name='checked' value='1'{checked}> Checked</label>"
    )


def _sort_inputs() -> str:
    optional = {"": "None", **EXTRA_ORDER_FIELDS}
    lines = [
        _choice("sort", "Sort by", EXTRA_ORDER_FIELDS, "title") + _box("reverse", "Descending")
    ]
    lines += [
        _choice(f"sort{place}", "Then by", optional) + _box(f"reverse{place}", "Descending")
        for place in (2, 3)
    ]
    return "".join(f"<p>{line}</p>" for line in lines)


def _selection_form(path: str, csrf: str, hidden: str) -> str:
    """Return the actions for the Extras ticked in the list above it."""
    fields = {
        key: label
        for key, label in EXTRA_ORDER_FIELDS.items()
        if key not in {"number", "checked", "picture"}
    }
    return "<h2>Selected Extras</h2>" + post_form(
        path,
        csrf,
        hidden
        + "<p><button name='action' value='check'>Check</button> "
        + "<button name='action' value='uncheck'>Uncheck</button></p><p>"
        + _choice("field", "Field", fields)
        + text_input("value", "New value")
        + "<button name='action' value='set'>Change field</button></p><p>"
        + text_input("target", "Movie number", inputmode="numeric")
        + "<button name='action' value='copy'>Copy to movie</button></p>"
        + "<p><label><input type='checkbox' name='confirm' value='yes'> Confirm removal</label>"
        + "<button name='action' value='remove-selected'>Remove selected</button></p>"
        + "<h3>Sort all Extras</h3>"
        + _sort_inputs()
        + "<p><button name='action' value='sort'>Sort</button></p>",
        attributes="id='extras-selection'",
    )


def _storage_choice(*, stored: bool = True) -> str:
    choices = [name for name in UPLOAD_STORAGE if stored or name != "Embedded"]
    return _choice("storage", "Picture storage", choices)


def _group_heading(group: ExtraGroup) -> str:
    name = html.escape(group.name) if group.name else html.shown("No value")
    return f"{name} ({len(group.indexes)})"


def _view_links(path: str, field: str, groups: Sequence[ExtraGroup]) -> str:
    """Return the links that tick boxes, and the form that groups the list."""

    def link(select: str, label: str, place: int | None = None) -> str:
        values = {"group": field, "select": select, "place": "" if place is None else place}
        query = urlencode({key: value for key, value in values.items() if value != ""})
        return (
            f"<a href='{path}{html.escape('?' + query if query else '', quote=True)}'>{label}</a>"
        )

    links = [
        link(select, label)
        for select, label in (
            ("all", "All"),
            ("checked", "Checked"),
            ("unchecked", "Unchecked"),
            ("", "None"),
        )
    ]
    whole = ""
    if field:
        whole = (
            "<nav aria-label='Select a whole group' class='catalog-links'>Whole group: "
            + " ".join(
                link("group", _group_heading(group), place) for place, group in enumerate(groups)
            )
        )
        whole += "</nav>"
    return (
        f"<form action='{path}'>"
        + _choice("group", "Group by", {"": "None", **EXTRA_GROUP_FIELDS}, field)
        + "<button>Group</button></form>"
        f"<nav aria-label='Select Extras' class='catalog-links'>Select: {' '.join(links)}</nav>{whole}"
    )


def _ticked(rows: Sequence[SupplementaryRow], groups: Sequence[ExtraGroup], query: str) -> set[int]:
    params = {key: values[0] for key, values in parse_qs(query).items()}
    select, place = params.get("select", ""), params.get("place", "")
    if select == "group" and re.fullmatch(r"[0-9]{1,6}", place, re.ASCII):
        return set(groups[int(place)].indexes) if int(place) < len(groups) else set()
    return {
        index
        for index, row in enumerate(rows)
        if select == "all" or select == ("checked" if row.checked else "unchecked")
    }


def _edit_fields(row: SupplementaryRow, moves: str) -> str:
    return (
        text_input("title", "Title", row.title)
        + text_input("description", "Description", row.description, kind="textarea")
        + text_input("picture", "Picture path", row.picture)
        + _extra_inputs(row)
        + "<button name='action' value='edit'>Save extra</button>"
        + moves
        + "<label><input type='checkbox' name='confirm' value='yes'> Confirm removal</label>"
        + "<button name='action' value='remove'>Remove extra</button>"
    )


def _moves(rows: Sequence[SupplementaryRow], index: int) -> str:
    return "".join(
        f"<button name='action' value='{action}'>Move {action}</button>"
        for delta, action in ((-1, "up"), (1, "down"))
        if 0 <= index + delta < len(rows) and rows[index].can_swap_with(rows[index + delta])
    )


def _suggestions(service: CatalogService, lists: SuggestionLists) -> str:
    return suggestion_lists(
        {
            f"suggest-{field}": suggested_values(lists, service.catalog, f"extra:{field}")
            for field in SUGGESTED_EXTRA_FIELDS
        }
    )


def _revision(movie: Movie) -> str:
    return f"<input type='hidden' name='revision' value='{movie_revision(movie)}'>"


def extras_page(
    movie: Movie,
    service: CatalogService,
    csrf: str,
    query: str,
    pictures: PictureAccess,
    lists: SuggestionLists = NO_LISTS,
) -> str:
    """Return the list of a movie's Extras with its forms."""
    path = f"/edit/{movie.number}/extras"
    revision = _revision(movie)
    rows = supplementary_rows(movie)
    field = parse_qs(query).get("group", [""])[0]
    if field not in EXTRA_GROUP_FIELDS:
        field = ""
    groups = (
        group_extras(rows, field, _WEB_VIEW) if field else [ExtraGroup("", tuple(range(len(rows))))]
    )
    ticked = _ticked(rows, groups, query)
    hidden = revision + (f"<input type='hidden' name='group' value='{field}'>" if field else "")

    def entry(index: int) -> str:
        row = rows[index]
        form = post_form(
            path,
            csrf,
            f"{hidden}<input type='hidden' name='index' value='{index}'>"
            + _edit_fields(row, _moves(rows, index)),
        )
        name = extra_name(row, index + 1)
        title = html.escape(row.title) if row.title else html.shown("Untitled extra")
        checked = " checked" if index in ticked else ""
        return (
            f"<label><input type='checkbox' form='extras-selection' "
            f"name='extra-{index}' value='1'{checked}> Select {name}</label> "
            f"<a href='{path}/{index + 1}' aria-label='Open {name}'>Open</a>"
            f"<details><summary>{index + 1}. {title}</summary>"
            f"{form}</details>"
        )

    sections = ""
    for group in groups:
        sections += f"<h3>{_group_heading(group)}</h3>" if field and group.indexes else ""
        sections += "".join(map(entry, group.indexes))
    new = apply_extra_defaults(
        new_supplementary_row(movie, xml=False),
        service.catalog.metadata,
        service.path,
        pictures.keeps,
    )
    add = post_form(
        path,
        csrf,
        hidden
        + text_input("title", "Title")
        + text_input("description", "Description", kind="textarea")
        + text_input("picture", "Picture path", new.picture)
        + _extra_inputs(new)
        + "<button name='action' value='add'>Add extra</button>",
    )
    upload = post_form(
        path,
        csrf,
        hidden + "<label>Picture files <input type='file' name='pictures[]' accept='image/*' "
        "multiple required></label>"
        + _storage_choice()
        + "<button name='action' value='upload-new'>Create Extras</button>"
        "<p>Each picture becomes an Extra with the name of its file.</p>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )
    return (
        f"<p><a href='/edit/{movie.number}'>Back to movie editor</a></p>"
        f"<h2>{html.escape(shown_title(movie))}</h2>"
        + (_view_links(path, field, groups) if rows else "<p>No extras.</p>")
        + sections
        + (_selection_form(path, csrf, hidden) if rows else "")
        + f"<h2>Add extra</h2>{add}<h2>Create Extras from pictures</h2>{upload}"
        + _suggestions(service, lists)
    )


def extra_page(
    movie: Movie,
    index: int,
    service: CatalogService,
    csrf: str,
    pictures: PictureAccess,
    lists: SuggestionLists = NO_LISTS,
) -> str:
    """Return the page for one Extra: its picture, fields and neighbors."""
    rows = supplementary_rows(movie)
    row, path = rows[index], f"/edit/{movie.number}/extras"
    here, revision = f"{path}/{index + 1}", _revision(movie)
    neighbors = " ".join(
        f"<a rel='{rel}' href='{path}/{target + 1}'>{label} Extra</a>"
        for label, rel, target in (("Previous", "prev", index - 1), ("Next", "next", index + 1))
        if 0 <= target < len(rows)
    )
    name = row.title or f"Extra {index + 1}"
    picture = ""
    if extra_poster(movie, row, pictures) is not None:
        source = f"/poster/{movie.number}/extra/{index + 1}"
        saved = re.sub(r"[^\w .-]+", "_", name)[:80].strip(" .") or "picture"
        suffix = re.search(r"\.[A-Za-z]{3,4}$", row.picture)
        saved = html.escape(saved + (suffix.group().lower() if suffix else ""), quote=True)
        picture = (
            f"<p><a href='{source}'><img src='{source}' alt='Picture for "
            f"{extra_name(row, index + 1)}'></a></p>"
            f"<p><a href='{source}' download='{saved}'>Save picture as a file</a></p>"
        )
    elif pictures.refuses(extra_picture(movie, row)):
        picture = f"<p>{html.shown(OUTSIDE)}</p>"
    elif row.picture:
        picture = "<p>The picture cannot be shown here. Check its path.</p>"
    if row.picture or "native_picture_base64" in extra_picture(movie, row).extras:
        picture += post_form(
            here,
            csrf,
            revision + "<button name='action' value='clear-picture'>Remove picture</button>",
        )
    upload = post_form(
        here,
        csrf,
        revision
        + _file("picture", "Picture file", "image/*", required=True)
        # XML records can only link to a picture file.
        + _storage_choice(stored=row.fragment is None)
        + "<button name='action' value='upload'>Save picture</button>",
        attributes="enctype='multipart/form-data' class='workflow-form'",
    )
    edit = post_form(
        here,
        csrf,
        revision + _edit_fields(row, _moves(rows, index)),
        attributes="class='editor-form'",
    )
    return (
        f"<p><a href='{path}'>All Extras</a> · {html.escape(shown_title(movie))} · "
        f"{index + 1} of {len(rows)}</p>"
        f"<nav aria-label='Extras' class='catalog-links'>{neighbors}</nav>"
        f"<h2>{extra_name(row, index + 1)}</h2><section class='catalog-preview'><h3>Picture</h3>"
        f"{picture or '<p>No picture.</p>'}{upload}</section>{edit}{_suggestions(service, lists)}"
    )


def _chosen(rows: Sequence[SupplementaryRow], form: Mapping[str, str]) -> list[int]:
    chosen = [index for index in range(len(rows)) if f"extra-{index}" in form]
    if not chosen:
        raise ValueError("Select at least one Extra.")
    return chosen


def _uses_xml(service: CatalogService) -> bool:
    metadata = service.catalog.metadata
    return "amc_xml" in metadata and "native" not in metadata


def _copy(movie: Movie, service: CatalogService, form: Mapping[str, str]) -> int:
    """Add the selected Extras to another movie and return its number."""
    chosen = _chosen(supplementary_rows(movie), form)
    text = form.get("target", "").strip()
    if not (text.isascii() and text.isdecimal()) or int(text) not in {
        item.number for item in service.catalog
    }:
        raise ValueError("Enter the number of a movie in this catalog.")
    target = service.catalog.get(int(text))
    service.replace(
        target.number, paste_extras(target, copy_extras(movie, chosen), xml=_uses_xml(service))
    )
    return target.number


def _updated(movie: Movie, service: CatalogService, form: Mapping[str, str]) -> Movie:
    action = form.get("action")
    rows = supplementary_rows(movie)
    title = form.get("title", "").strip()
    description = form.get("description", "")
    picture = form.get("picture", "").strip()
    details = {
        key: form[key] if key == "comments" else form[key].strip()
        for key in EXTRA_DETAILS
        if key in form
    }
    checked = form.get("checked") == "1" if "checked_shown" in form else None
    if action == "add":
        row = new_supplementary_row(movie, xml=_uses_xml(service))
        return row.update(
            movie, title, description, picture or None, checked=checked, details=details
        )
    if action == "sort":
        return reorder_extras(movie, extras_order(rows, keys_from_form(form)))
    if action in {"check", "uncheck", "set", "remove-selected"}:
        chosen = _chosen(rows, form)
        if action == "remove-selected":
            if form.get("confirm") != "yes":
                raise ValueError("Confirm removal before continuing.")
            return remove_extras(movie, chosen)
        if action == "set":
            field = form.get("field", "")
            if field not in {"title", "description", *EXTRA_DETAILS}:
                raise ValueError("Choose a field to change.")
            return update_extras(movie, chosen, {field: form.get("value", "")})
        return update_extras(movie, chosen, {"checked": action == "check"})
    index = int(form.get("index", "-1"))
    if not 0 <= index < len(rows):
        raise ValueError("Choose an existing extra.")
    row = rows[index]
    if action == "edit":
        return row.update(
            movie,
            title,
            description,
            None if picture == row.picture else picture,
            checked=checked,
            details=details,
        )
    if action == "clear-picture":
        return update_extras(movie, [index], {"picture": ""})
    if action == "remove":
        if form.get("confirm") != "yes":
            raise ValueError("Confirm removal before continuing.")
        return row.remove_or_swap(movie)
    if action in {"up", "down"}:
        target = index + (-1 if action == "up" else 1)
        if 0 <= target < len(rows) and row.can_swap_with(rows[target]):
            return row.remove_or_swap(movie, rows[target])
    raise ValueError("That extra cannot move in the selected direction.")


def change_extras(
    service: CatalogService,
    movie: Movie,
    form: dict[str, str],
    uploads: Mapping[str, Upload],
    position: int | None,
) -> str:
    """Apply a form of either Extras page. *position* is set for the page of one Extra."""
    path, action = f"/edit/{movie.number}/extras", form.get("action", "")
    if position is not None:
        form = {**form, "index": str(position)}
    if action == "copy":
        return f"/edit/{_copy(movie, service, form)}/extras"
    if action in {"upload", "upload-new"}:
        if action == "upload" and position is None:
            raise ValueError("Choose an existing extra.")
        places = (
            [("picture", position)]
            if action == "upload"
            else [(name, None) for name in uploads if name.startswith("pictures[]")]
        )
        files = [
            (place, uploads[name].name, uploads[name].data)
            for name, place in places
            if name in uploads
        ]
        if not files:
            raise ValueError("Choose a picture file.")
        if len(files) > _MAX_FILES:
            raise ValueError(f"Choose up to {_MAX_FILES} pictures at a time.")
        storage = upload_storage(UPLOAD_STORAGE.get(form.get("storage", "Embedded"), ""))
        service.upload_extra_pictures(movie.number, files, **storage)
    else:
        service.replace(movie.number, _updated(movie, service, form))
    if position is None:
        field = form.get("group", "")
        return f"{path}?group={quote(field)}" if field in EXTRA_GROUP_FIELDS else path
    if action == "remove":
        return path
    return f"{path}/{position + 1 + {'up': -1, 'down': 1}.get(action, 0)}"


def sort_form(csrf: str, catalog_query: Mapping[str, str], mark: str = "") -> str:
    hidden = "".join(
        f"<input type='hidden' name='query_{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in catalog_query.items()
    )
    numbers = text_input("numbers", "Selected movie numbers, such as 1, 4, 7")
    return post_form(
        "/manage/sort-extras",
        csrf,
        "<p>Sort the Extras inside each movie. Movies keep their places. "
        "You can undo this on the Manage catalog page.</p>"
        + mark
        + hidden
        + _choice("scope", "Movies", SCOPES)
        + numbers
        + _sort_inputs()
        + "<button>Sort Extras</button>",
        attributes="class='workflow-form'",
    )


def sort_result(
    service: CatalogService, form: Mapping[str, str], movies: Sequence[Movie] | None
) -> str:
    """Sort, and describe what changed."""
    chosen = list(service.catalog) if movies is None else movies
    if not chosen:
        raise ValueError("No movies match that scope.")
    result = service.sort_extras([movie.number for movie in chosen], keys_from_form(form))
    problems = "".join(f"<li>{html.shown(item)}</li>" for item in result.problems[:50])
    return (
        f"<p role='status'>{html.shown(result.summary())}</p>"
        + (f"<ul>{problems}</ul>" if problems else "")
        + "<p><a href='/manage'>Manage catalog</a></p>"
    )
