"""Web pages and actions for the Extras of a movie."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from urllib.parse import parse_qs, urlencode

from . import web_html as html
from .application import CatalogService
from .extras_view import (
    EXTRA_GROUP_FIELDS,
    EXTRA_ORDER_FIELDS,
    SORT_KEY_LIMIT,
    ExtraGroup,
    ExtrasView,
    extras_order,
    keys_from_form,
    shown_groups,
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
from .web_extra_view import (
    LAYOUTS,
    change_fields,
    changed_fields,
    extra_name,
    extra_poster,
    extra_tile,
    group_heading,
    page_view,
    sections_markup,
    view_query,
    web_link,
)
from .web_local_media import local_media
from .web_tools import SCOPES, UPLOAD_STORAGE, _box, _choice
from .web_workflows import Upload, _file, upload_options, upload_options_for, upload_storage

_MAX_FILES = 100
_SORT_LINES = 3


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
        for place in range(2, SORT_KEY_LIMIT + 1)
    ]
    more = "".join(f"<p>{line}</p>" for line in lines[_SORT_LINES:])
    return "".join(f"<p>{line}</p>" for line in lines[:_SORT_LINES]) + (
        f"<details><summary>More sort fields</summary>{more}</details>"
    )


def _selection_form(path: str, csrf: str, hidden: str) -> str:
    """Return the actions for the Extras ticked in the list above it."""
    return "<h2>Selected Extras</h2>" + post_form(
        path,
        csrf,
        hidden
        + "<button hidden type='button' data-copy-extras>Copy Extras</button>"
        + "<p><button name='action' value='check'>Check</button> "
        + "<button name='action' value='uncheck'>Uncheck</button></p>"
        + change_fields()
        + "<p>"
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
    return _choice("storage", "Picture storage", choices) + upload_options()


def _view_links(path: str, view: ExtrasView, groups: Sequence[ExtraGroup]) -> str:
    """Return the links that tick boxes, and the form that groups the list."""
    field = view.group

    def link(select: str, label: str, place: int | None = None) -> str:
        values = {**view_query(view), "select": select, "place": "" if place is None else place}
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
                link("group", group_heading(group, view), place)
                for place, group in enumerate(groups)
            )
        )
        whole += "</nav>"
    return (
        f"<form action='{path}'>"
        + _choice("group", "Group by", {"": "None", **EXTRA_GROUP_FIELDS}, field)
        + _choice("show", "Layout", LAYOUTS, "thumbs" if view.thumbnails else "list")
        + "<button>Show</button> <a class='row-link' href='/preferences#extras-display'>More display settings</a>"
        "</form>"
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
        },
        {
            f"suggest-{field}"
            for field in SUGGESTED_EXTRA_FIELDS
            if lists.get(f"extra:{field}").auto_complete
        },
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
    view = page_view(query)
    groups = shown_groups(rows, view)
    ticked = _ticked(rows, groups, query)
    hidden = revision + "".join(
        f"<input type='hidden' name='{key}' value='{value}'>"
        for key, value in view_query(view).items()
    )
    boxed: set[int] = set()

    def tick(index: int, name: str) -> str:
        """Return the box of an Extra. A form can hold it once, so a second group has none."""
        if index in boxed:
            return ""
        boxed.add(index)
        checked = " checked" if index in ticked else ""
        return (
            f"<label><input type='checkbox' form='extras-selection' "
            f"name='extra-{index}' value='1'{checked}> Select {name}</label> "
        )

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
        return (
            f"{tick(index, name)}<a href='{path}/{index + 1}' aria-label='Open {name}'>Open</a>"
            f"<details><summary>{index + 1}. {title}</summary>"
            f"{form}</details>"
        )

    def tile(index: int) -> str:
        name = extra_name(rows[index], index + 1)
        link = f"<a href='{path}/{index + 1}' aria-label='Open {name}'>Open</a>"
        found = extra_poster(movie, rows[index], pictures) is not None
        return extra_tile(
            movie,
            rows[index],
            index,
            view,
            found,
            tick(index, f"<span class='sr-only'>{name}</span>") + link,
        )

    if view.thumbnails:
        sections = sections_markup(groups, view, tile, grid=True)
    else:
        sections = sections_markup(groups, view, entry)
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
        + text_input("title", "Title", new.title)
        + text_input("description", "Description", new.description, kind="textarea")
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
        attributes="enctype='multipart/form-data' class='workflow-form' data-extra-upload",
    )
    transfer = post_form(
        path,
        csrf,
        hidden
        + "<p role='status'></p><input type='hidden' name='source'>"
        + "<input type='hidden' name='source_revision'><input type='hidden' name='indexes'>"
        + "<button hidden name='action' value='paste'>Paste Extras</button>"
        + "<label>Import local files <input type='file' multiple></label>"
        + "<p>Only file names are saved. Use picture upload for images.</p>"
        + "<input type='hidden' name='filenames'>"
        + "<button disabled name='action' value='files'>Create Extras from files</button>",
        attributes=f"hidden data-transfer-extras='{movie.number}'",
    )
    return (
        f"<p><a href='/edit/{movie.number}'>Back to movie editor</a></p>"
        f"<h2>{html.escape(shown_title(movie))}</h2>"
        + (_view_links(path, view, groups) if rows else "<p>No extras.</p>")
        + sections
        + (_selection_form(path, csrf, hidden) if rows else "")
        + transfer
        + f"<h2 id='add-extra'>Add extra</h2>{add}<h2>Create Extras from pictures</h2>{upload}"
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
    move = post_form(
        here,
        csrf,
        revision
        + f"<label>Extra number <input type='number' name='position' min='1' max='{len(rows)}' "
        + f"value='{index + 1}' required></label>"
        + "<button name='action' value='position'>Move Extra</button>",
    )
    media = local_media(Movie(url=row.url)) or (f"<p>{web_link(row.url)}</p>" if row.url else "")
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
        attributes="enctype='multipart/form-data' class='workflow-form' data-extra-upload",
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
        f"<h2>{extra_name(row, index + 1)}</h2>{move}{media}<section class='catalog-preview'><h3>Picture</h3>"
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
    if action == "paste":
        number = form.get("source", "")
        if not re.fullmatch(r"[1-9][0-9]{0,8}", number):
            raise ValueError("Enter the number of a movie in this catalog.")
        source = service.catalog.get(int(number))
        if movie_revision(source) != form.get("source_revision"):
            raise ValueError(
                "This movie changed after the form was opened. Reload it and try again."
            )
        indexes = form.get("indexes", "").split(",")
        if not all(re.fullmatch(r"[0-9]{1,9}", value) for value in indexes):
            raise ValueError("Select at least one Extra.")
        chosen = sorted({int(value) for value in indexes})
        if chosen[-1] >= len(supplementary_rows(source)):
            raise ValueError("Choose an existing extra.")
        return paste_extras(movie, copy_extras(source, chosen), xml=_uses_xml(service))
    if action == "files":
        names = form.get("filenames", "").splitlines()
        if not 1 <= len(names) <= _MAX_FILES:
            raise ValueError("Choose between 1 and 100 files.")
        if any(
            not name.strip() or re.search(r"[\\/:\x00-\x1f]", name) or len(name) > 255
            for name in names
        ):
            raise ValueError("Choose file names without folders.")
        records = [{"title": name.rpartition(".")[0] or name, "url": name} for name in names]
        return paste_extras(movie, records, xml=_uses_xml(service))
    if action == "add":
        row = new_supplementary_row(movie, xml=_uses_xml(service))
        return row.update(
            movie, title, description, picture or None, checked=checked, details=details
        )
    if action == "sort":
        return reorder_extras(movie, extras_order(rows, keys_from_form(form)))
    if action in {"check", "uncheck", "set", "change", "remove-selected"}:
        chosen = _chosen(rows, form)
        if action == "remove-selected":
            if form.get("confirm") != "yes":
                raise ValueError("Confirm removal before continuing.")
            return remove_extras(movie, chosen)
        if action == "change":
            return update_extras(movie, chosen, changed_fields(form))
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
    if action == "position":
        dest = form.get("position", "")
        if not re.fullmatch(r"[1-9][0-9]{0,8}", dest) or int(dest) > len(rows):
            raise ValueError("Choose an existing extra.")
        order = list(range(len(rows)))
        order.insert(int(dest) - 1, order.pop(index))
        return reorder_extras(movie, order)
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
        with upload_options_for(service, form):
            service.upload_extra_pictures(movie.number, files, **storage)
    else:
        service.replace(movie.number, _updated(movie, service, form))
    if position is None:
        found = urlencode(view_query(page_view(urlencode(form))))
        return f"{path}?{found}" if found else path
    if action == "position":
        return f"{path}/{form['position']}"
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


TRANSFER_TEXTS = ("Select at least one Extra.", "Copied Extras", "Browser storage is unavailable.")

TRANSFER_SCRIPT = r"""
function setupExtras(root) {
  const keys=root.closest("dialog") || root;
  keys.onkeydown=null;
  const panel = root.querySelector("[data-transfer-extras]");
  if (!panel) return;
  panel.hidden = false;
  const key = "amc-extra-source";
  const paste = panel.querySelector("button[value=paste]");
  const message = panel.querySelector("[role=status]");
  const copy = root.querySelector("[data-copy-extras]");
  const show = data => {
    if (!data || !Array.isArray(data.indexes) || !data.indexes.length) return;
    panel.elements.source.value = data.source;
    panel.elements.source_revision.value = data.revision;
    panel.elements.indexes.value = data.indexes.join(",");
    paste.hidden = false;
    message.textContent = say("Copied Extras") + " · #" + data.source + " (" + data.indexes.length + ")";
  };
  try { show(JSON.parse(sessionStorage.getItem(key))); } catch {}
  if (copy) {
    copy.hidden = false;
    copy.onclick = () => {
      const indexes = [...root.querySelectorAll("input[form=extras-selection]:checked")]
        .map(box => box.name.slice(6));
      if (!indexes.length) { message.textContent = say("Select at least one Extra."); return; }
      const data = {source:panel.dataset.transferExtras, revision:panel.elements.revision.value, indexes};
      try { sessionStorage.setItem(key, JSON.stringify(data)); show(data); }
      catch { message.textContent = say("Browser storage is unavailable."); }
      copy.textContent = message.textContent;
    };
  }
  const input = panel.querySelector("input[type=file]");
  input.onchange = () => {
    const names = [...input.files].map(file => file.name.replace(/[\r\n]/g, " "));
    panel.elements.filenames.value = names.join("\n");
    panel.querySelector("button[value=files]").disabled = names.length < 1 || names.length > 100;
  };
  keys.onkeydown=event=>{
    if (event.defaultPrevented || event.repeat || !(event.ctrlKey || event.metaKey) ||
        event.altKey || event.shiftKey || event.target.closest("textarea,select,[contenteditable],input:not([type=checkbox])")
        || window.getSelection()?.toString()) return;
    const action = event.key.toLowerCase();
    const button = action==="c" ? copy : action==="v" && !paste.hidden ? paste : null;
    if (button) {event.preventDefault();button.click();}
  };
}
if (document.querySelector("[data-transfer-extras]")) setupExtras(document.querySelector("main"));

function openExtras(id,add=false) {
  const dock=document.querySelector("aside.movie-dock");
  if (dock && !dock.canOpenExtras?.()) return;
  const dialog=document.createElement("dialog");
  dialog.className="movie-dock extras-dock";
  dialog.setAttribute("aria-label",say("Extras")+" · #"+id);
  const title=document.createElement("strong"), close=document.createElement("button");
  const bar=document.createElement("div"), error=document.createElement("span");
  bar.className="editor-actions";
  title.textContent=say("Extras")+" · #"+id;
  close.textContent=say("Close");
  error.setAttribute("role","alert");
  const full=document.createElement("a");
  full.textContent=say("Open in a new tab");
  full.href="/edit/"+id+"/extras";
  full.target="_blank";
  full.rel="noopener";
  bar.append(title,full,close,error);
  dialog.append(bar);
  document.body.append(dialog);
  const drafts=new Set();
  let busy=false, changed=false, body=document.createElement("section");
  dialog.append(body);
  const discard=(saving=null)=>![...drafts].some(form=>form!==saving) || confirm(say("Discard changes?"));
  function warn(event){if(drafts.size || busy){event.preventDefault();event.returnValue=true;}}
  window.addEventListener("beforeunload",warn);
  close.onclick=()=>{if(!busy && discard()) dialog.close();};
  dialog.oncancel=event=>{event.preventDefault();close.click();};
  dialog.onclose=()=>{
    window.removeEventListener("beforeunload",warn);
    body.dispatchEvent(new Event("amc-dispose"));
    dialog.remove();
    if(changed){
      const dock=document.querySelector("aside.movie-dock");
      if(dock) history.replaceState({...history.state,extrasDock:dock.dataset.number},"");
      location.reload();
    }
  };
  const path="/edit/"+id+"/extras";
  async function load(url,options={}) {
    if(busy) return;
    busy=true;
    close.disabled=body.inert=true;
    body.setAttribute("aria-busy","true");
    if(!body.childNodes.length) body.textContent=say("Loading…");
    error.textContent="";
    try {
      const response=await fetch(url,options);
      const doc=new DOMParser().parseFromString(await response.text(),"text/html");
      const content=doc.querySelector("main");
      const target=new URL(response.url);
      if(!response.ok || !content || !/^\/edit\/\d+\/extras(?:\/\d+)?$/.test(target.pathname))
        throw Error(doc.querySelector("[role=alert]")?.textContent || say("Could not save changes"));
      if(options.method==="POST") changed=true;
      drafts.clear();
      full.href=target.href;
      title.textContent=say("Extras")+" · #"+target.pathname.split("/")[2];
      const back=[...content.querySelectorAll("a[href]")].find(a=>a.pathname==="/edit/"+target.pathname.split("/")[2]);
      back?.parentElement.remove();
      for(const field of content.querySelectorAll("input[list]")) field.setAttribute("list","extra-"+field.getAttribute("list"));
      for(const list of content.querySelectorAll("datalist")) list.id="extra-"+list.id;
      const next=document.createElement("section");
      next.append(...content.childNodes);
      body.dispatchEvent(new Event("amc-dispose"));
      body.replaceWith(next);
      body=next;
      setupExtras(body);
      setupMediaTools(body);
      enhancePictures(body);
      for (const img of body.querySelectorAll("a[href^='/poster/'] img")) {
        img.closest("a").after(desktopButton(say("Copy picture"),()=>copyCatalogPicture(img)));
      }
      dialog.scrollTop=0;
      if(add) body.querySelector("#add-extra")?.scrollIntoView();
      add=false;
    } catch (problem) {error.textContent=problem.message;}
    finally {busy=false;close.disabled=body.inert=false;body.removeAttribute("aria-busy");}
  }
  dialog.oninput=event=>{
    const field=event.target;
    if(field.form?.method==="post" && !field.matches("input[form=extras-selection]"))
      drafts.add(field.form);
  };
  dialog.onclick=event=>{
    const link=event.target.closest("a[href]");
    if(event.defaultPrevented || !link || link===full || link.hasAttribute("download") || event.ctrlKey || event.metaKey) return;
    if(link.origin===location.origin && /^\/edit\/\d+\/extras(?:\/\d+)?$/.test(link.pathname)){
      event.preventDefault();
      if(discard()) load(link.href);
    } else if(!discard()) event.preventDefault();
  };
  dialog.onsubmit=event=>{
    event.preventDefault();
    const form=event.target;
    if(busy || !discard(form)) return;
    const data=new FormData(form,event.submitter);
    if(form.method==="get") load(form.getAttribute("action")+"?"+new URLSearchParams(data));
    else load(form.getAttribute("action"),{method:"POST",body:form.enctype==="multipart/form-data"?data:new URLSearchParams(data)});
  };
  dialog.showModal();
  load(path);
}
document.addEventListener("click",event=>{
  const link=event.target.closest("#catalog-preview a[href*='/extras']");
  if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const match=link.pathname.match(/^\/edit\/(\d+)\/extras$/);
  if(match){event.preventDefault();openExtras(match[1],link.hash==="#add-extra");}
});
"""
