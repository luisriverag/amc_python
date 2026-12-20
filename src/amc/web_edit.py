"""Session signing and browser forms for the catalog editor."""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import secrets
import time
from datetime import date
from http.cookies import CookieError, SimpleCookie
from threading import Lock

from .custom_fields import editable_custom_fields, with_custom_values
from .model import Movie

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


def text_input(name: str, label: str, value: object = "", *, kind: str = "text") -> str:
    text = "" if value is None else html.escape(str(value), quote=True)
    if kind == "textarea":
        control = f"<textarea name='{name}' rows='4'>\n{text}</textarea>"
    else:
        control = f"<input name='{name}' type='{kind}' value='{text}'>"
    return f"<label>{html.escape(label)} {control}</label>"


def movie_form(
    movie: Movie, metadata: dict[str, object], *, csrf: str, adding: bool, catalog_query: str = ""
) -> str:
    sections = []
    for label, names in GROUPS.items():
        fields = "".join(
            text_input(
                name,
                name.replace("_", " ").capitalize(),
                getattr(movie, name),
                kind="textarea" if name in {"description", "comments"} else "text",
            )
            for name in names
        )
        sections.append(f"<fieldset><legend>{label}</legend>{fields}</fieldset>")
    custom = []
    for index, field in enumerate(editable_custom_fields(movie, metadata)):
        if field.choices or field.kind == "ftBoolean":
            values = tuple(
                dict.fromkeys(
                    (
                        "",
                        *(("True", "False") if field.kind == "ftBoolean" else field.choices),
                        field.value,
                    )
                )
            )
            options = "".join(
                f"<option value='{html.escape(value, quote=True)}'{' selected' if value == field.value else ''}>{html.escape(value)}</option>"
                for value in values
            )
            custom.append(
                f"<label>{html.escape(field.label)} <select name='custom_{index}'>{options}</select></label>"
            )
        else:
            custom.append(
                text_input(
                    f"custom_{index}",
                    field.label,
                    field.value,
                    kind="textarea" if field.kind == "ftText" else "text",
                )
            )
    if custom:
        sections.append(f"<fieldset><legend>Custom fields</legend>{''.join(custom)}</fieldset>")
    revision = (
        "" if adding else f"<input type='hidden' name='revision' value='{movie_revision(movie)}'>"
    )
    action = "/edit/new" if adding else f"/edit/{movie.number}"
    if catalog_query:
        action += "?" + catalog_query
    return post_form(
        action,
        csrf,
        revision
        + "<div class='editor-actions'><label hidden><span class='sr-only'>Find a field</span>"
        "<select id='field-finder'><option value=''>Find a field</option></select></label>"
        "<button type='button' id='field-go' hidden>Go</button>"
        "<button>Save movie</button></div>" + "".join(sections),
        attributes="class='editor-form'",
    )


def _form_text(raw: str, previous: str) -> str:
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    earlier = previous.replace("\r\n", "\n").replace("\r", "\n")
    return previous if normalized == earlier else normalized


def movie_from_post(movie: Movie, metadata: dict[str, object], values: dict[str, str]) -> Movie:
    data = movie.to_dict()
    for names in GROUPS.values():
        for name in names:
            if name not in values:
                continue
            raw = values[name]
            previous = getattr(movie, name)
            if name in {
                "year",
                "length",
                "media_count",
                "video_bitrate",
                "audio_bitrate",
                "file_size",
                "color_tag",
            }:
                data[name] = int(raw) if raw.strip() else None
            elif name in {"rating", "user_rating", "framerate"}:
                data[name] = float(raw) if raw.strip() else None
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
    for index, field in enumerate(editable_custom_fields(movie, metadata)):
        value = values.get(f"custom_{index}", field.value)
        if field.kind == "ftText":
            value = _form_text(value, field.value)
        if value != field.value:
            changes[field.tag] = field.validate(value)
    return with_custom_values(replacement, metadata, changes)
