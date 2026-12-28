"""The template preview page of the web editor: the tag list and saved templates.

Templates are kept in the file of the ``--lists`` option. Without that file, each session has
its own templates until the server stops. Only editors reach this page.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict
from collections.abc import Mapping
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlencode

from . import web_html as html
from .catalog import Catalog
from .custom_fields import custom_field_definitions
from .entry_file import EntryFile
from .html_template import template_tags
from .web_catalog_templates import card_source, catalog_templates, local_card
from .web_edit import post_form, text_input
from .web_template import Served, preview_template

PATH = "/manage/template"
STANDARD = "<h2>$$ITEM_FORMATTEDTITLE</h2><p>$$ITEM_DIRECTOR</p>"
NAME_LIMIT, TEXT_LIMIT, COUNT_LIMIT = 80, 16384, 50
_SESSIONS = 20
_GROUPS = (
    ("Movie list", ("$$ITEM_BEGIN", "$$ITEM_END", "$$ITEM_RECNR")),
    ("Extras", "$$ITEM_EXTRA_"),
    ("Custom fields", ("$$ITEM_CF_", "$$LABEL_CF_")),
    ("Movie", "$$ITEM_"),
    ("Labels", "$$LABEL_"),
)


def checked_templates(record: object) -> dict[str, str]:
    """Return the usable templates of a file."""
    if not isinstance(record, dict):
        return {}
    found = {
        name: text
        for name, text in record.items()
        if isinstance(name, str)
        and isinstance(text, str)
        and 0 < len(name) <= NAME_LIMIT
        and 0 < len(text) <= TEXT_LIMIT
    }
    return dict(list(found.items())[:COUNT_LIMIT])


def revision(text: str | None) -> str:
    return "" if text is None else hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


class TemplateStore:
    """Saved templates of the file, or of one session when the server has no file."""

    def __init__(self, file: EntryFile, catalog: Path | None = None) -> None:
        self.catalog_path = catalog
        self.file = file
        self._sessions: OrderedDict[str, dict[str, str]] = OrderedDict()
        self._lock = Lock()

    def all(self, session: str) -> dict[str, str]:
        if self.file.path is not None:
            return checked_templates(self.file.templates())
        with self._lock:
            return dict(self._sessions.get(session, {}))

    def choices(self, session: str) -> dict[str, str]:
        names = {revision("saved:" + name): name for name in self.all(session)}
        if self.catalog_path:
            for name in catalog_templates(self.catalog_path):
                names[revision("file:" + name)] = "Template/" + name
        return names

    def movie_card(self, session: str, choice: str = "") -> str:
        """Prefer a saved Movie template, or an unambiguous single-record template."""
        templates = self.all(session)
        if choice == "full":
            return ""
        if choice:
            for name, source in templates.items():
                if revision("saved:" + name) == choice:
                    return source
            if self.catalog_path:
                for name, path in catalog_templates(self.catalog_path).items():
                    if revision("file:" + name) == choice:
                        try:
                            return card_source(path)
                        except (OSError, ValueError):
                            break
        for name, source in templates.items():
            if name.casefold() == "movie":
                return source
        if self.catalog_path is not None:
            source = local_card(self.catalog_path)
            if source:
                return source
        cards = [source for source in templates.values() if "$$ITEM_BEGIN" not in source]
        return cards[0] if len(cards) == 1 else ""

    def change(self, session: str, name: str, text: str | None, *, seen: str = "") -> None:
        """Save a template, or delete it without a text. *seen* is what the form showed."""
        name = " ".join(name.split())
        if not name or len(name) > NAME_LIMIT:
            raise ValueError(f"Enter a template name of up to {NAME_LIMIT} characters.")
        if text is not None and not 0 < len(text) <= TEXT_LIMIT:
            raise ValueError(f"A template needs 1 to {TEXT_LIMIT} characters.")
        templates = self.all(session)
        if text is None and name not in templates:
            raise ValueError("Choose a saved template.")
        if name in templates and revision(templates[name]) != seen and templates[name] != text:
            raise ValueError(
                "Another template has this name, or it changed after you opened it. Open it "
                "again, or choose another name."
            )
        if text is None:
            del templates[name]
        else:
            templates[name] = text
        if len(templates) > COUNT_LIMIT:
            raise ValueError(f"The server keeps up to {COUNT_LIMIT} templates. Delete one first.")
        templates = dict(sorted(templates.items(), key=lambda item: item[0].casefold()))
        if self.file.path is not None:
            self.file.save_templates(templates)
            return
        with self._lock:
            self._sessions[session] = templates
            self._sessions.move_to_end(session)
            while len(self._sessions) > _SESSIONS:
                self._sessions.popitem(last=False)


def tag_list(catalog: Catalog) -> str:
    """List every tag. The page script puts a tag into the template when it is clicked."""
    left = template_tags([item.tag for item in custom_field_definitions(catalog.metadata)])
    parts = []
    for title, start in (*_GROUPS, ("Catalog", "$$")):
        tags = [
            tag
            for tag in left
            if (tag in start if title == "Movie list" else tag.startswith(start))
        ]
        left = [tag for tag in left if tag not in tags]
        items = "".join(
            f"<li><code data-insert='{(name := html.escape(tag, quote=True))}'>{name}</code></li>"
            for tag in tags
        )
        if items:
            parts.append(f"<h3>{title}</h3><ul>{items}</ul>")
    return (
        "<details class='search-help' data-insert-into='template'><summary>Template tags</summary>"
        f"{''.join(parts)}</details>"
    )


def template_page(
    store: TemplateStore,
    session: str,
    catalog: Catalog,
    csrf: str,
    query: str = "",
    form: Mapping[str, str] | None = None,
) -> str:
    """Return the form. *form* brings back what somebody typed."""
    templates = store.all(session)
    name = (form or {}).get("name") or parse_qs(query).get("template", [""])[0]
    text = templates.get(name, STANDARD)
    disk = catalog_templates(store.catalog_path) if store.catalog_path else {}
    selected = parse_qs(query).get("file", [""])[0]
    local = ""
    if disk:
        local = (
            "<h2>Catalog templates</h2><ul>"
            + "".join(
                f"<li><a href='{PATH}?{html.escape(urlencode({'file': key}))}'>{html.escape(key)}</a></li>"
                for key in disk
            )
            + "</ul><p>Save a copy as Movie to use it for movie links.</p>"
        )
    if selected and form is None:
        if selected not in disk:
            raise ValueError("Choose a catalog template.")
        text = card_source(disk[selected])
        name = "Movie"
    seen = revision(templates.get(name))
    first = str(next((movie.number for movie in catalog), 1))
    number = parse_qs(query).get("number", [first])[0]
    if form is not None:
        text, number = form.get("template", ""), form.get("number", first)
        seen = form.get("revision", "")
    links = "".join(
        f"<li><a href='{PATH}?{html.escape(urlencode({'template': key}), quote=True)}'>"
        f"{html.escape(key)}</a></li>"
        for key in templates
    )
    kept = (
        "Every editor of this server sees these templates."
        if store.file.path is not None
        else "Only you see these templates, until you sign out or the server stops. Start the "
        "server with --lists FILE to keep them."
    )
    delete = (
        "<button name='action' value='delete'>Delete this template</button>"
        if name in templates
        else ""
    )
    return (
        "<p>A movie list between $$ITEM_BEGIN and $$ITEM_END shows up to 25 movies, "
        "starting with the chosen movie. Use $$ITEM_PICTURE to show pictures.</p>"
        + local
        + f"<h2>Saved templates</h2><p>{kept}</p>"
        + (f"<ul>{links}</ul>" if links else "<p>No saved templates.</p>")
        + post_form(
            PATH,
            csrf,
            f"<input type='hidden' name='revision' value='{html.escape(seen, quote=True)}'>"
            "<label>Movie number <input type='number' name='number' min='1' "
            f"value='{html.escape(number, quote=True)}' required></label>"
            "<label>AMC template (basic formatting without attributes)"
            f"<textarea id='template' name='template' rows='10' data-draft='{int(form is not None)}' maxlength='{TEXT_LIMIT}'>\n"
            f"{html.escape(text)}</textarea></label>"
            + tag_list(catalog)
            + "<div><button name='action' value='preview'>Preview</button></div>"
            + "<fieldset><legend>Export HTML</legend>"
            "<label><input type='checkbox' name='catalog_page' value='1' checked> Full catalog page</label>"
            "<label><input type='checkbox' name='individual_pages' value='1' checked> Individual movie pages</label>"
            "<button name='action' value='archive'>Download HTML site (ZIP)</button></fieldset>"
            + text_input("name", "Template name", name)
            + "<div><button name='action' value='save'>Save template</button> "
            + f"{delete}</div>",
            attributes="class='editor-form'",
        )
    )


def template_post(
    store: TemplateStore,
    session: str,
    catalog: Catalog,
    csrf: str,
    form: Mapping[str, str],
    *,
    served: Served | None = None,
    source_name: str = "",
) -> tuple[str, int]:
    """Preview, save or delete. Return the page and its status. A mistake keeps the text."""
    action = form.get("action", "preview")
    message, status = "", 200
    try:
        if action in {"save", "delete"}:
            text = form.get("template", "").replace("\r\n", "\n")
            store.change(
                session,
                form.get("name", ""),
                text if action == "save" else None,
                seen=form.get("revision", ""),
            )
            name = " ".join(form.get("name", "").split()) if action == "save" else ""
            note = "Template saved." if name else "Template deleted."
            page = template_page(store, session, catalog, csrf, urlencode({"template": name}))
            return f"<p role='status'>{note}</p>{page}", 200
        if action != "preview":
            raise ValueError("Choose preview, save or delete.")
        movie = catalog.get(int(form["number"]))
        body = preview_template(
            catalog, movie, form["template"], served=served, source_name=source_name
        )
        message = f"<div class='template-preview'>{body}</div>"
    except ValueError as error:
        message, status = f"<p role='alert'>{html.shown(error)}</p>", 422
    return message + template_page(store, session, catalog, csrf, form=form), status
