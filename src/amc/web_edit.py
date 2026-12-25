"""Session signing and browser forms for the catalog editor."""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import re
import secrets
import time
from collections.abc import Iterable, Mapping
from datetime import date
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from threading import Lock

from .catalog import Catalog
from .custom_fields import editable_custom_fields, with_custom_values
from .model import Movie
from .new_records import EXTRA_FIELDS, MOVIE_TEXT_FIELDS, PICTURES, default_values
from .presentation import COLOR_TAGS, file_details, linked_picture_path
from .schema_review import new_movie
from .suggestion_lists import NO_LISTS, SuggestionLists, suggested_values
from .suggestions import SUGGESTED_EXTRA_FIELDS, SUGGESTED_FIELDS
from .translations import command_label

COOKIE = "amc_editor"
SESSION_SECONDS = 8 * 60 * 60
GROUPS = {
    "Identification": (
        "title",
        "original_title",
        "translated_title",
        "media_label",
        "media_type",
        "source",
    ),
    "Classification": (
        "year",
        "category",
        "certification",
        "country",
        "length",
        "rating",
        "user_rating",
        "date",
        "date_watched",
        "color_tag",
    ),
    "Cast and crew": ("director", "producer", "writer", "composer", "actors"),
    "Description": ("description", "comments", "url"),
    "Technical details": (
        "file_path",
        "languages",
        "subtitles",
        "media_count",
        "video_format",
        "video_bitrate",
        "audio_format",
        "audio_bitrate",
        "resolution",
        "framerate",
        "file_size",
    ),
}
INTEGER_FIELDS = (
    "year",
    "length",
    "media_count",
    "video_bitrate",
    "audio_bitrate",
    "file_size",
    "color_tag",
)
DECIMAL_FIELDS = ("rating", "user_rating", "framerate")


class EditorAuth:
    def __init__(
        self,
        secret: str,
        *,
        secure: bool = False,
        readers: dict[str, str] | None = None,
        private: bool = False,
    ) -> None:
        if not secret:
            raise ValueError("the editor secret cannot be empty")
        self.secret = secret.encode()
        self.secure = secure
        self.private = private
        self.readers = readers or {}
        if (
            not isinstance(self.readers, dict)
            or any(
                not name or not isinstance(key, str) or not key or key == secret
                for name, key in self.readers.items()
            )
            or len(set(self.readers.values())) != len(self.readers)
        ):
            raise ValueError("Reader accounts require unique names and distinct non-empty secrets")
        self._active: dict[str, str | None] = {}
        self._lock = Lock()

    def authenticate(self, candidate: str) -> str | None:
        if self.verify_secret(candidate):
            return self.issue()
        for name, key in self.readers.items():
            if hmac.compare_digest(key.encode(), candidate.encode()):
                return self.issue(name)
        return None

    def editor(self, token: str) -> bool:
        with self._lock:
            return token in self._active and self._active[token] is None

    def revoke(self, token: str, *, everyone: bool = False) -> None:
        with self._lock:
            if everyone and token in self._active and self._active[token] is None:
                self._active.clear()
            else:
                self._active.pop(token, None)

    def _sign(self, context: str, value: str) -> str:
        return hmac.digest(self.secret, f"{context}:{value}".encode(), "sha256").hex()

    def verify_secret(self, candidate: str) -> bool:
        return hmac.compare_digest(self.secret, candidate.encode())

    def issue(self, reader: str | None = None) -> str:
        payload = f"{int(time.time())}.{secrets.token_urlsafe(24)}"
        token = f"{payload}.{self._sign('session', payload)}"
        with self._lock:
            if len(self._active) >= 1024:
                self._active.pop(next(iter(self._active)))
            self._active[token] = reader
        return token

    def session(self, header: str) -> str | None:
        cookies: SimpleCookie = SimpleCookie()
        try:
            cookies.load(header)
        except CookieError:
            return None
        if COOKIE not in cookies:
            return None
        token = cookies[COOKIE].value
        with self._lock:
            if token not in self._active:
                return None
        if len(token) > 160:
            return None
        parts = token.split(".")
        if len(parts) != 3 or not parts[0].isascii() or not parts[0].isdecimal():
            return None
        if not parts[-1].isascii():
            return None
        age = time.time() - int(parts[0])
        if not 0 <= age < SESSION_SECONDS:
            return None
        payload = ".".join(parts[:2])
        return token if hmac.compare_digest(self._sign("session", payload), parts[-1]) else None

    def cookie(self, token: str = "") -> str:
        max_age = SESSION_SECONDS if token else 0
        secure = "; Secure" if self.secure else ""
        return f"{COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict{secure}"

    def csrf(self, token: str) -> str:
        return self._sign("csrf", token)


def movie_revision(movie: Movie) -> str:
    values = json.dumps(movie.to_dict(), sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(values.encode()).hexdigest()


def post_form(action: str, csrf: str, body: str, *, attributes: str = "") -> str:
    return (
        f"<form method='post' action='{html.escape(action, quote=True)}' {attributes}>"
        f"<input type='hidden' name='csrf' value='{csrf}'>{body}</form>"
    )


def translated_markup(markup: str, lang: str) -> str:
    """Translate the texts of our own forms. Choices keep their English value.

    Use it only for markup that shows no text of the catalog.
    """
    if lang == "en":
        return markup

    def caption(match: re.Match[str]) -> str:
        tag, text = match[1], html.unescape(match[2])
        shown = html.escape(command_label(lang, text.strip()))
        if tag.startswith("<option") and "value=" not in tag:
            tag = f"{tag[:-1]} value='{html.escape(text, quote=True)}'>"
        return tag + text[: len(text) - len(text.lstrip())] + shown + text[len(text.rstrip()) :]

    return re.sub(r"(<[^<>]+>)([^<>]*[^<>\s][^<>]*)(?=<)", caption, markup)


def text_input(
    name: str,
    label: str,
    value: object = "",
    *,
    kind: str = "text",
    inputmode: str = "",
    suggestions: str = "",
) -> str:
    """Return a labeled field. *suggestions* names a list from suggestion_lists."""
    text = "" if value is None else html.escape(str(value), quote=True)
    if kind == "textarea":
        control = f"<textarea name='{name}' rows='4'>\n{text}</textarea>"
    else:
        mode = f" inputmode='{inputmode}'" if inputmode else ""
        listed = f" list='{suggestions}'" if suggestions else ""
        control = f"<input name='{name}' type='{kind}' value='{text}'{mode}{listed}>"
    return f"<label>{html.escape(label)} {control}</label>"


def suggestion_lists(values: dict[str, list[str]]) -> str:
    """Return the lists that text_input refers to by name."""
    return "".join(
        f"<datalist id='{name}'>"
        + "".join(f"<option value='{html.escape(item, quote=True)}'></option>" for item in items)
        + "</datalist>"
        for name, items in values.items()
    )


PROPERTY_LABELS = {
    "owner": "Owner",
    "mail": "Email",
    "site": "Website",
    "description": "Description",
}


def properties_form(catalog: Catalog, csrf: str, path: Path) -> str:
    """Return the form for the catalog's owner and description."""
    fields = "".join(
        text_input(
            name,
            label,
            getattr(catalog.properties, name),
            kind="textarea" if name == "description" else "text",
        )
        for name, label in PROPERTY_LABELS.items()
    )
    details = "".join(
        f"<dt>{label}</dt><dd>{html.escape(value)}</dd>"
        for label, value in file_details(path, catalog.metadata).items()
    )
    form = post_form(
        "/manage/properties",
        csrf,
        fields + "<button>Save</button>",
        attributes="class='editor-form'",
    )
    return form + f"<h2>Catalog file</h2><dl>{details}</dl>"


def defaults_form(catalog: Catalog, csrf: str, lists: SuggestionLists = NO_LISTS) -> str:
    """Return the form for the values that new movies and Extras start with."""
    stored = default_values(catalog.metadata)

    def field(name: str, listed: str = "") -> str:
        label = name.removeprefix("extra_").replace("_", " ").capitalize()
        kind = "textarea" if name.endswith("comments") else "text"
        return text_input(name, label, stored.get(name, ""), kind=kind, suggestions=listed)

    def box(name: str, label: str) -> str:
        checked = " checked" if stored.get(name) else ""
        return f"<label><input type='checkbox' name='{name}' value='1'{checked}> {label}</label>"

    tag = stored.get("color_tag", 0)
    tags = "".join(
        f"<option value='{index}'{' selected' if index == tag else ''}>{label}</option>"
        for index, (label, _color) in enumerate(COLOR_TAGS)
    )
    picture = "Picture file in the catalog folder"
    movies = "".join(
        field(name, f"suggest-{name}" if name in SUGGESTED_FIELDS else "")
        for name in (*MOVIE_TEXT_FIELDS, "media_count", "framerate")
    )
    movies += text_input("picture", picture, stored.get("picture", ""))
    movies += f"<label>Color tag <select name='color_tag'>{tags}</select></label>"
    extras = "".join(
        field(f"extra_{name}", f"suggest-extra_{name}" if name in SUGGESTED_EXTRA_FIELDS else "")
        for name in EXTRA_FIELDS
    )
    extras += text_input("extra_picture", picture, stored.get("extra_picture", ""))
    return post_form(
        "/manage/defaults",
        csrf,
        f"<fieldset><legend>New movies</legend>{movies}{box('checked', 'Checked')}"
        f"{box('date_today', 'Set the date to today')}</fieldset>"
        f"<fieldset><legend>New Extras</legend>{extras}{box('extra_checked', 'Checked')}</fieldset>"
        "<button>Save</button>",
        attributes="class='editor-form'",
    ) + suggestion_lists(
        {
            **{
                f"suggest-{name}": suggested_values(lists, catalog, name)
                for name in SUGGESTED_FIELDS
            },
            **{
                f"suggest-extra_{name}": suggested_values(lists, catalog, f"extra:{name}")
                for name in SUGGESTED_EXTRA_FIELDS
            },
        }
    )


def check_default_pictures(catalog: Catalog, path: Path, form: Mapping[str, str]) -> None:
    """Allow a default picture from the web only inside the catalog's folder."""
    stored = default_values(catalog.metadata)
    for name in PICTURES:
        link = form.get(name, "").strip()
        if not link or link == stored.get(name):
            continue
        found = linked_picture_path(link, path)
        if found is None or not found.resolve().is_relative_to(path.resolve().parent):
            raise ValueError("Enter a picture file that is inside the catalog's folder.")


def movie_to_add(metadata: dict[str, object], path: Path) -> Movie:
    """Return the start of a new movie: the defaults that the form does not show."""
    movie = new_movie(metadata, path)
    return Movie(checked=movie.checked, picture=movie.picture)


def editor_language(header: str) -> str:
    """Choose the highest-ranked supported browser language."""
    best = 0.0
    language = "en"
    for item in header.split(","):
        tag, _, weight = item.strip().partition(";")
        code = tag.lower().split("-", 1)[0]
        if code not in {"en", "es", "fr", "*"}:
            continue
        parameter, _, value = weight.strip().partition("=")
        try:
            quality = float(value) if parameter.lower() == "q" else float(not weight)
        except ValueError:
            continue
        if best < quality <= 1:
            language = "en" if code == "*" else code
            best = quality
    return language


def movie_form(
    movie: Movie,
    metadata: dict[str, object],
    *,
    csrf: str,
    adding: bool,
    catalog_query: str = "",
    draft: dict[str, str] | None = None,
    lang: str = "en",
    catalog: Iterable[Movie] = (),
    lists: SuggestionLists = NO_LISTS,
) -> str:
    from .web_fields import movie_inputs

    def caption(label: str) -> str:
        return html.escape(command_label(lang, label))

    values = draft if draft is not None else {}
    keyboard = {
        **dict.fromkeys(INTEGER_FIELDS, "numeric"),
        **dict.fromkeys(DECIMAL_FIELDS, "decimal"),
        "url": "url",
    }
    sections = []
    for label, names in GROUPS.items():
        fields = "".join(
            text_input(
                name,
                command_label(lang, name.replace("_", " ").capitalize()),
                values.get(name, getattr(movie, name)),
                kind="textarea" if name in {"description", "comments"} else "text",
                inputmode=keyboard.get(name, ""),
                suggestions=f"suggest-{name}" if name in SUGGESTED_FIELDS else "",
            )
            for name in names
        )
        sections.append(f"<fieldset><legend>{caption(label)}</legend>{fields}</fieldset>")
    movies = list(catalog)
    sections.append(movie_inputs(movie, metadata, values, movies, caption))
    sections.append(
        suggestion_lists(
            {f"suggest-{name}": suggested_values(lists, movies, name) for name in SUGGESTED_FIELDS}
        )
    )
    revision = (
        "" if adding else f"<input type='hidden' name='revision' value='{movie_revision(movie)}'>"
    )
    action = "/edit/new" if adding else f"/edit/{movie.number}"
    if catalog_query:
        action += "?" + catalog_query
    find = caption("Find a field")
    save = caption("Save movie")
    return post_form(
        action,
        csrf,
        revision + f"<div class='editor-actions'><label hidden><span class='sr-only'>{find}</span>"
        f"<select id='field-finder'><option value=''>{find}</option></select></label>"
        f"<button type='button' id='field-go' hidden>{caption('Go')}</button>"
        f"<button>{save}</button></div>"
        + "".join(sections)
        + f"<div class='editor-footer'><button>{save}</button></div>",
        attributes="class='editor-form' data-unsaved-draft"
        if draft is not None
        else "class='editor-form'",
    )


def _form_text(raw: str, previous: str) -> str:
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    earlier = previous.replace("\r\n", "\n").replace("\r", "\n")
    return previous if normalized == earlier else normalized


def movie_from_post(
    movie: Movie, metadata: dict[str, object], values: dict[str, str], *, lang: str = "en"
) -> Movie:
    from .web_fields import fields_revision, posted_value

    data = movie.to_dict()
    for names in GROUPS.values():
        for name in names:
            if name not in values:
                continue
            raw = values[name]
            previous = getattr(movie, name)
            if name in INTEGER_FIELDS or name in DECIMAL_FIELDS:
                integer = name in INTEGER_FIELDS
                try:
                    data[name] = (int(raw) if integer else float(raw)) if raw.strip() else None
                except ValueError as error:
                    field_label = command_label(lang, name.replace("_", " ").capitalize())
                    template = (
                        "{field} must be an integer" if integer else "{field} must be a number"
                    )
                    raise ValueError(
                        command_label(lang, template).format(field=field_label)
                    ) from error
            elif name in {"description", "comments"}:
                data[name] = _form_text(raw, previous)
            else:
                value = raw if previous == raw else raw.strip()
                if name == "date_watched" and value and value != previous:
                    try:
                        valid = date.fromisoformat(value).isoformat() == value
                    except ValueError:
                        valid = False
                    if not valid or value == "1899-12-30":
                        raise ValueError("Date watched must use YYYY-MM-DD or be left blank.")
                data[name] = value
    if not any(data[name].strip() for name in ("title", "original_title", "translated_title")):
        raise ValueError("A title is required.")
    replacement = Movie.from_dict(data)
    changes = {}
    fields = editable_custom_fields(movie, metadata)
    revision = fields_revision(fields)
    if values.get("custom_revision", revision) != revision:
        raise ValueError(
            "The custom fields of this catalog changed. Enter their values again and save."
        )
    for index, field in enumerate(fields):
        value = values.get(f"custom_{index}", field.value)
        if field.kind == "ftText":
            value = _form_text(value, field.value)
        value = posted_value(field, value, values.get(f"custom_{index}_add", ""))
        if value != field.value:
            changes[field.tag] = value
    return with_custom_values(replacement, metadata, changes)
