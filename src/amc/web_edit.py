"""Session signing and browser forms for the catalog editor."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import date
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from threading import Lock

from . import web_html as html
from .catalog import Catalog
from .custom_fields import editable_custom_fields, with_custom_values
from .model import Movie
from .new_records import (
    EXTRA_FIELDS,
    MORE_TEXT_FIELDS,
    MOVIE_TEXT_FIELDS,
    NUMBER_FIELDS,
    PICTURES,
    default_values,
)
from .picture_access import PictureAccess
from .presentation import COLOR_TAGS, file_details
from .schema_review import new_movie
from .suggestion_lists import NO_LISTS, SuggestionLists, suggested_values
from .suggestions import SUGGESTED_EXTRA_FIELDS, SUGGESTED_FIELDS
from .title_display import shown_title
from .web_access import KNOWN_COOKIE, SignInLimit, same
from .write_guard import Revision

COOKIE = "amc_editor"
SESSION_SECONDS = 8 * 60 * 60
ACCOUNT_SESSIONS = 256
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


def _cookie(header: str, name: str) -> str:
    cookies: SimpleCookie = SimpleCookie()
    try:
        cookies.load(header)
    except CookieError:
        return ""
    return cookies[name].value if name in cookies else ""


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
        # Readers get signed values, so the editor secret must not be the key.
        self._key = secrets.token_bytes(32)
        self._active: dict[str, str | None] = {}
        self._lock = Lock()
        self.limit = SignInLimit()

    def authenticate(self, candidate: str) -> str | None:
        """Return a new session, or None for a wrong secret."""
        # Compare with every secret, so that the time does not tell which one is close.
        reader = [name for name, key in dict(self.readers).items() if same(key, candidate)]
        if self.verify_secret(candidate):
            return self.issue()
        return self.issue(reader[0]) if reader else None

    def reader_sessions(self) -> dict[str, int]:
        """Count the open sessions of each reader account."""
        with self._lock:
            self._prune()
            names = list(self._active.values())
            return {name: names.count(name) for name in self.readers}

    def block_reader(self, name: str) -> set[str]:
        """End the sessions of one reader, and refuse the secret until the server restarts."""
        with self._lock:
            if name not in self.readers:
                raise ValueError("This reader account is blocked already or does not exist.")
            self.readers = {key: item for key, item in self.readers.items() if key != name}
            ended = {token for token, reader in self._active.items() if reader == name}
            for token in ended:
                del self._active[token]
            return ended

    def _prune(self) -> None:
        """Forget the sessions that are over."""
        now = time.time()
        for token in list(self._active):
            if not 0 <= now - int(token.partition(".")[0]) < SESSION_SECONDS:
                del self._active[token]

    def known_cookie(self, token: str, *, secure: bool = False) -> str:
        """Return a cookie that names the account of a new session. It gives no rights.

        All browsers of one account share the mark, so a reader cannot collect several.
        """
        with self._lock:
            reader = self._active.get(token)
        value = self._sign("account", "editor" if reader is None else f"reader {reader}")[:24]
        return (
            f"{KNOWN_COOKIE}={value}.{self._sign('known', value)}; Path=/login; "
            f"Max-Age={365 * 24 * 3600}; HttpOnly; SameSite=Strict"
            f"{'; Secure' if self.secure or secure else ''}"
        )

    def known(self, header: str) -> str:
        """Return the mark of a browser that has signed in before, or nothing."""
        value, _, signature = _cookie(header, KNOWN_COOKIE).rpartition(".")
        return value if value and same(self._sign("known", value), signature) else ""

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
        return hmac.digest(self._key, f"{context}:{value}".encode(), "sha256").hex()

    def verify_secret(self, candidate: str) -> bool:
        return same(self.secret.decode(), candidate)

    def issue(self, reader: str | None = None) -> str:
        payload = f"{int(time.time())}.{secrets.token_urlsafe(24)}"
        token = f"{payload}.{self._sign('session', payload)}"
        with self._lock:
            self._prune()
            # Many sessions of one account must not end the sessions of the others.
            own = [key for key, name in self._active.items() if name == reader]
            others = [key for key, name in self._active.items() if name is not None]
            if len(own) >= ACCOUNT_SESSIONS:
                del self._active[own[0]]
            elif len(self._active) >= 1024:
                del self._active[(others or own)[0]]
            self._active[token] = reader
        return token

    def session(self, header: str) -> str | None:
        token = _cookie(header, COOKIE)
        if not token:
            return None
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

    def cookie(self, token: str = "", *, secure: bool = False) -> str:
        max_age = SESSION_SECONDS if token else 0
        flag = "; Secure" if self.secure or secure else ""
        return f"{COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict{flag}"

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
    return f"<label>{html.shown(label)} {control}</label>"


def suggestion_lists(values: dict[str, list[str]], complete: set[str] | None = None) -> str:
    """Return the lists that text_input refers to by name."""
    return "".join(
        f"<datalist id='{name}'{' data-complete' if complete and name in complete else ''}>"
        + "".join(f"<option value='{html.escape(item, quote=True)}'></option>" for item in items)
        + "</datalist>"
        for name, items in values.items()
    )


def tag_choice(value: object) -> str:
    """Return the list of color tags. A number that the program does not know stays."""
    chosen = "" if value is None else str(value)
    tags = {str(index): name for index, (name, _color) in enumerate(COLOR_TAGS)}
    if not chosen:
        tags = {"": tags.pop("0"), **tags}
    else:
        tags.setdefault(chosen, chosen)
    options = "".join(
        f"<option value='{html.escape(key, quote=True)}'{' selected' if key == chosen else ''}>{html.escape(name) if key == name else html.shown(name)}</option>"
        for key, name in tags.items()
    )
    return f"<label>Color tag <select name='color_tag'>{options}</select></label>"


def form_revision(value: object) -> str:
    """Identify what a form shows, to notice a change by someone else before it is saved."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def check_form(form: Mapping[str, str], value: object) -> None:
    if form.get("revision", "") != form_revision(value):
        raise ValueError(
            "These values changed after the form was opened. Open the page again and compare."
        )


def file_mark(version: Revision) -> str:
    """Return the hidden field of a form that changes the whole catalog."""
    return f"<input type='hidden' name='catalog_revision' value='{form_revision(version)}'>"


def check_file_mark(form: Mapping[str, str], version: Revision) -> None:
    """Refuse a page that was opened before the last change of the catalog."""
    if form.get("catalog_revision", form_revision(version)) != form_revision(version):
        raise ValueError(
            "The catalog changed after this page was opened. Open the page again and check it."
        )


def _revision_field(value: object) -> str:
    return f"<input type='hidden' name='revision' value='{form_revision(value)}'>"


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
        _revision_field(asdict(catalog.properties)) + fields + "<button>Save</button>",
        attributes="class='editor-form'",
    )
    export = post_form(
        "/manage/export",
        csrf,
        "<input type='hidden' name='format' value='xml'><input type='hidden' name='scope' value='All'>"
        + text_input("encoding", "XML encoding", "utf-8")
        + "<button>Export catalog</button>",
        attributes="class='workflow-form'",
    )
    return form + f"<h2>Catalog file</h2><dl>{details}</dl>" + export


def defaults_form(catalog: Catalog, csrf: str, lists: SuggestionLists = NO_LISTS) -> str:
    """Return the form for the values that new movies and Extras start with."""
    stored = default_values(catalog.metadata)

    def field(name: str, listed: str = "") -> str:
        label = name.removeprefix("extra_").replace("_", " ").capitalize()
        kind = "textarea" if name.endswith(("comments", "description")) else "text"
        return text_input(name, label, stored.get(name, ""), kind=kind, suggestions=listed)

    def box(name: str, label: str) -> str:
        checked = " checked" if stored.get(name) else ""
        return f"<label><input type='checkbox' name='{name}' value='1'{checked}> {label}</label>"

    picture = "Picture file in the catalog folder"
    movies = "".join(
        field(name, f"suggest-{name}" if name in SUGGESTED_FIELDS else "")
        for name in (*MORE_TEXT_FIELDS, *MOVIE_TEXT_FIELDS, *NUMBER_FIELDS)
    )
    movies += text_input("picture", picture, stored.get("picture", ""))
    movies += tag_choice(stored.get("color_tag", 0))
    extras = "".join(
        field(f"extra_{name}", f"suggest-extra_{name}" if name in SUGGESTED_EXTRA_FIELDS else "")
        for name in EXTRA_FIELDS
    )
    extras += text_input("extra_picture", picture, stored.get("extra_picture", ""))
    return post_form(
        "/manage/defaults",
        csrf,
        _revision_field(stored)
        + f"<fieldset><legend>New movies</legend>{movies}{box('checked', 'Checked')}"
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
        },
        {f"suggest-{name}" for name in SUGGESTED_FIELDS if lists.get(name).auto_complete}
        | {
            f"suggest-extra_{name}"
            for name in SUGGESTED_EXTRA_FIELDS
            if lists.get(f"extra:{name}").auto_complete
        },
    )


def check_default_pictures(
    catalog: Catalog, pictures: PictureAccess, form: Mapping[str, str]
) -> None:
    """Allow a default picture from the web only where the server may read pictures."""
    stored = default_values(catalog.metadata)
    for name in PICTURES:
        link = form.get(name, "").strip()
        if not link or link == stored.get(name):
            continue
        if pictures.find(link) is None:
            raise ValueError("Enter a picture file that is inside the catalog's folder.")


def movie_to_add(metadata: dict[str, object], pictures: PictureAccess) -> Movie:
    """Return the start of a new movie: the defaults that the form does not show."""
    movie = new_movie(metadata, pictures.catalog, pictures.keeps)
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


class MovieInputError(ValueError):
    """A validation message and the movie control that needs attention."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


def movie_form(
    movie: Movie,
    metadata: dict[str, object],
    *,
    csrf: str,
    adding: bool,
    catalog_query: str = "",
    draft: dict[str, str] | None = None,
    invalid_field: str = "",
    catalog: Iterable[Movie] = (),
    lists: SuggestionLists = NO_LISTS,
) -> str:
    from .web_fields import fields_revision, movie_inputs

    record_revision = "" if adding else movie_revision(movie)
    recovery_key = (
        form_revision(
            (csrf, record_revision, fields_revision(editable_custom_fields(movie, metadata)))
        )
        if not adding
        else ""
    )

    values = draft if draft is not None else {}
    keyboard = {
        **dict.fromkeys(INTEGER_FIELDS, "numeric"),
        **dict.fromkeys(DECIMAL_FIELDS, "decimal"),
        "url": "url",
    }
    sections = []
    for label, names in GROUPS.items():
        fields = "".join(
            tag_choice(values.get(name, movie.color_tag))
            if name == "color_tag"
            else text_input(
                name,
                name.replace("_", " ").capitalize(),
                values.get(name, getattr(movie, name)),
                kind="textarea"
                if name in {"description", "comments"}
                else ("date" if name in {"date", "date_watched"} else "text"),
                inputmode=keyboard.get(name, ""),
                suggestions=f"suggest-{name}" if name in SUGGESTED_FIELDS else "",
            )
            for name in names
        )
        sections.append(f"<fieldset><legend>{label}</legend>{fields}</fieldset>")
    movies = list(catalog)
    sections.append(movie_inputs(movie, metadata, values, movies))
    sections.append(
        suggestion_lists(
            {f"suggest-{name}": suggested_values(lists, movies, name) for name in SUGGESTED_FIELDS},
            {f"suggest-{name}" for name in SUGGESTED_FIELDS if lists.get(name).auto_complete},
        )
    )
    revision = "" if adding else f"<input type='hidden' name='revision' value='{record_revision}'>"
    number_field = (
        "<label>Movie number (leave blank to auto-assign) "
        f"<input name='number' type='number' min='1' inputmode='numeric' "
        f"value='{html.escape(values.get('number', ''), quote=True)}'></label>"
        if adding
        else ""
    )
    action = "/edit/new" if adding else f"/edit/{movie.number}"
    if catalog_query:
        action += "?" + catalog_query

    return post_form(
        action,
        csrf,
        revision
        + number_field
        + "<div class='editor-actions'><label hidden><span class='sr-only'>Find a field</span>"
        "<select id='field-finder'><option value=''>Find a field</option></select></label>"
        "<button type='button' id='field-go' hidden>Go</button>"
        "<button>Save movie</button></div>"
        + "".join(sections)
        + "<div class='editor-footer'><button>Save movie</button></div>",
        attributes=(
            "class='editor-form'"
            + (f" data-recovery-key='{recovery_key}'" if recovery_key else "")
            + f" data-display-title='{html.escape(shown_title(movie), quote=True)}'"
            + (" data-unsaved-draft" if draft is not None else "")
            + (f" data-invalid-field='{html.escape(invalid_field)}'" if invalid_field else "")
        ),
    )


def _form_text(raw: str, previous: str) -> str:
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    earlier = previous.replace("\r\n", "\n").replace("\r", "\n")
    return previous if normalized == earlier else normalized


def movie_from_post(movie: Movie, metadata: dict[str, object], values: dict[str, str]) -> Movie:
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
                    label = name.replace("_", " ").capitalize()
                    if integer:
                        raise MovieInputError(name, f"{label} must be an integer") from error
                    raise MovieInputError(name, f"{label} must be a number") from error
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
                        raise MovieInputError(
                            name, "Date watched must use YYYY-MM-DD or be left blank."
                        )
                data[name] = value
    if not any(data[name].strip() for name in ("title", "original_title", "translated_title")):
        raise MovieInputError("title", "A title is required.")
    try:
        replacement = Movie.from_dict(data)
    except (TypeError, ValueError) as error:
        invalid_name = str(error).partition(" ")[0]
        if invalid_name in DECIMAL_FIELDS:
            raise MovieInputError(invalid_name, str(error)) from error
        raise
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
        try:
            value = posted_value(field, value, values.get(f"custom_{index}_add", ""))
        except (TypeError, ValueError) as error:
            raise MovieInputError(f"custom_{index}", str(error)) from error
        if value != field.value:
            changes[field.tag] = value
    return with_custom_values(replacement, metadata, changes)
