"""Revision-bound selection reviews for catalog editors."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Mapping
from threading import Lock
from urllib.parse import urlencode

from . import web_html as html
from .application import CatalogService
from .model import Movie
from .presentation import COLOR_TAGS
from .title_display import shown_title
from .web_api import MAX_BATCH_MOVIES
from .web_edit import check_file_mark, file_mark, post_form, text_input
from .web_tools import movie_numbers

PATH = "/manage/batch-edit"
# Leave room for escaped form values within the 512 KiB form limit.
MAX_MATCHES = 25000
_KEY = secrets.token_bytes(32)
FIELDS = {
    "category": "Category",
    "director": "Director",
    "producer": "Producer",
    "country": "Country",
    "languages": "Languages",
    "media_type": "Media type",
    "source": "Source",
    "certification": "Certification",
    "date_watched": "Date watched (YYYY-MM-DD)",
    "comments": "Comments",
    "color_tag": "Color tag",
    "checked": "Checked",
}


DESTINATIONS = {"stats": "/statistics", "export": "/manage/export", "report": "/reports"}


class Reviews:
    """Bounded, per-catalog snapshots keep large ID lists out of GET URLs."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._items: dict[str, tuple[str, str, float, str]] = {}

    def forget(self, session: str, *, everyone: bool) -> None:
        with self._lock:
            self._items = {
                key: item
                for key, item in self._items.items()
                if not everyone and item[0] != session
            }

    def handoff(
        self, service: CatalogService, session: str, csrf: str, form: Mapping[str, str]
    ) -> str:
        numbers = form.get("numbers", "")
        if not session or not hmac.compare_digest(
            _token(service, csrf, numbers, "scope"), form.get("scope_token", "")
        ):
            raise ValueError("The selection changed. Reload the catalog and try again.")
        token = self.store(service, session, csrf, numbers)
        return (
            DESTINATIONS[form["action"]] + "?" + urlencode({"scope": "Selected", "numbers": token})
        )

    def store(self, service: CatalogService, session: str, csrf: str, numbers: str) -> str:
        """Store IDs already checked against a form or catalog revision."""
        count = len(movie_numbers(numbers))
        if not session or not csrf or count > MAX_MATCHES:
            raise ValueError("Too many movies selected.")
        token = f"review-{count}-" + secrets.token_hex(16)
        with self._lock:
            if len(self._items) >= 32:
                del self._items[next(iter(self._items))]
            self._items[token] = (
                session,
                numbers,
                time.monotonic(),
                _token(service, csrf, numbers, "scope"),
            )
        return token

    def resolve(self, service: CatalogService, session: str, csrf: str, token: str) -> list[int]:
        with self._lock:
            item = self._items.get(token)
        if item:
            owner, numbers, created, signature = item
            if (
                session
                and session == owner
                and time.monotonic() - created < 3600
                and hmac.compare_digest(signature, _token(service, csrf, numbers, "scope"))
            ):
                return movie_numbers(numbers)
        raise ValueError("The selection changed. Reload the catalog and try again.")


def _token(
    service: CatalogService, csrf: str, numbers: str, action: str, values: object = None
) -> str:
    payload = json.dumps(
        [str(service.path), service.file_revision, csrf, numbers, action, values], sort_keys=True
    )
    return hmac.new(_KEY, payload.encode(), hashlib.sha256).hexdigest()


def _hidden(name: str, value: str) -> str:
    return f"<input type='hidden' name='{name}' value='{html.escape(value)}'>"


def _scope(service: CatalogService, csrf: str, numbers: str, query: str) -> str:
    return (
        file_mark(service.file_revision)
        + _hidden("numbers", numbers)
        + _hidden("catalog_query", query)
        + _hidden("scope_token", _token(service, csrf, numbers, "scope"))
    )


def all_matches(service: CatalogService, csrf: str, movies: list[Movie], query: str) -> str:
    """Freeze the filtered numbers before multi-valued grouping duplicates any rows."""
    if not csrf or len(movies) <= MAX_BATCH_MOVIES:
        return ""
    if len(movies) > MAX_MATCHES:
        return (
            "<span>"
            + html.shown(
                "Narrow the results to {count} movies for bulk editing.", count=MAX_MATCHES
            )
            + "</span>"
        )
    numbers = ",".join(str(m.number) for m in movies)
    return post_form(
        PATH,
        csrf,
        _scope(service, csrf, numbers, query)
        + "<button id='review-matches' name='action' value='review_all'>"
        + html.shown("Select all {count} matches", count=len(movies))
        + "</button><button name='action' value='invert' id='invert-matches'>Invert matches</button>",
    )


def packed_selection(service: CatalogService, form: Mapping[str, str]) -> list[int]:
    """Accept a bounded list in one field only against the exact catalog snapshot."""
    if not form.get("catalog_revision"):
        raise ValueError("Reload the catalog and try again.")
    check_file_mark(form, service.file_revision)
    ids = movie_numbers(form["picked_numbers"])
    if len(ids) > MAX_MATCHES:
        raise ValueError("Too many movies selected.")
    return ids


def _titles(movies: list[Movie]) -> str:
    rows = "".join(f"<li>#{m.number} {html.escape(shown_title(m))}</li>" for m in movies)
    return (
        f"<details><summary>{len(movies)} selected</summary>"
        f"<ul style='max-height:14rem;overflow:auto'>{rows}</ul></details>"
    )


def editor(service: CatalogService, csrf: str, movies: list[Movie], query: str) -> str:
    if not movies:
        return "<p>No movies selected.</p>"
    numbers = ",".join(str(m.number) for m in movies)
    controls = []
    for key, label in FIELDS.items():
        if key in {"color_tag", "checked"}:
            choices = (
                [(i, name) for i, (name, _) in enumerate(COLOR_TAGS)]
                if key == "color_tag"
                else [(1, "Checked"), (0, "Unchecked")]
            )
            options = "".join(
                f"<option value='{i}'>{html.shown(name)}</option>" for i, name in choices
            )
            control = (
                f"<label>{html.shown(label)} <select name='{key}'>"
                f"<option value=''>— keep existing —</option>{options}</select></label>"
            )
        else:
            control = text_input(key, label, kind="textarea" if key == "comments" else "text")
        if key != "checked":
            control += (
                f"<label><input type='checkbox' name='clear_{key}' value='1'>"
                f"Clear<span class='sr-only'> {html.shown(label)}</span></label>"
            )
        controls.append("<div>" + control + "</div>")
    tools = post_form(
        PATH,
        csrf,
        _scope(service, csrf, numbers, query)
        + "<button name='action' value='stats'>Selection statistics</button>"
        + "<button name='action' value='export'>Export selection</button>"
        + "<button name='action' value='report'>Print selection</button>",
    )
    return (
        _titles(movies)
        + tools
        + post_form(
            PATH,
            csrf,
            _scope(service, csrf, numbers, query)
            + "<p>Leave a field blank to keep existing values.</p>"
            + "<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:1rem;width:100%'>"
            + "".join(controls)
            + "</div>"
            + "<button name='action' value='preview'>Preview changes</button>"
            + "<button name='action' value='review_remove' formnovalidate>Remove selection</button>",
            attributes="class='workflow-form'",
        )
    )


def _values(form: Mapping[str, str]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key in FIELDS:
        value = form.get(key, "").strip()
        if form.get(f"clear_{key}") == "1" and key != "checked":
            if value:
                raise ValueError("Choose either a replacement or Clear for each field.")
            result[key] = None if key == "color_tag" else ""
        elif value:
            if key == "color_tag":
                if value not in {str(n) for n in range(len(COLOR_TAGS))}:
                    raise ValueError("Choose a valid color tag.")
                result[key] = int(value)
            elif key == "checked":
                if value not in {"0", "1"}:
                    raise ValueError("Choose a valid checked state.")
                result[key] = value == "1"
            else:
                result[key] = value
    return result


def _check_loans(movies: list[Movie]) -> None:
    if any(m.borrower for m in movies):
        raise ValueError("Check in loaned movies before removing the selection.")


def review_remove(service: CatalogService, csrf: str, movies: list[Movie], query: str) -> str:
    _check_loans(movies)
    numbers = ",".join(str(m.number) for m in movies)
    return _titles(movies) + post_form(
        PATH,
        csrf,
        _scope(service, csrf, numbers, query)
        + _hidden("review_token", _token(service, csrf, numbers, "remove"))
        + "<p class='warning'>"
        + html.shown("Remove {count} movies from this catalog?", count=len(movies))
        + "</p><label><input type='checkbox' name='confirm' value='1' required>Confirm removal</label>"
        + "<button name='action' value='remove'>Remove selection</button>",
    )


def process(service: CatalogService, csrf: str, form: Mapping[str, str], query: str) -> str | None:
    """Return a review page, or None after a successful atomic change."""
    if not form.get("catalog_revision"):
        raise ValueError("Reload the catalog and try again.")
    check_file_mark(form, service.file_revision)
    numbers = form.get("numbers", "")
    ids = movie_numbers(numbers)
    if len(ids) > MAX_MATCHES:
        raise ValueError("Too many movies selected.")
    action = form.get("action", "")
    if len(ids) > MAX_BATCH_MOVIES or action in {"review_all", "invert"}:
        if not hmac.compare_digest(
            _token(service, csrf, numbers, "scope"), form.get("scope_token", "")
        ):
            raise ValueError("The selection changed. Reload the catalog and try again.")
    movies = [service.catalog.get(n) for n in ids]
    if action == "invert":
        excluded = set(movie_numbers(form["exclude"])) if form.get("exclude") else set()
        if not excluded.issubset(ids):
            raise ValueError("The selection changed. Reload the catalog and try again.")
        movies = [m for m in movies if m.number not in excluded]
    if action in {"review_all", "invert"}:
        return editor(service, csrf, movies, query)
    if action == "review_remove":
        return review_remove(service, csrf, movies, query)
    if action == "remove":
        _check_loans(movies)
        if form.get("confirm") != "1" or not hmac.compare_digest(
            _token(service, csrf, numbers, "remove"), form.get("review_token", "")
        ):
            raise ValueError("Confirm removal before continuing.")
        service.remove_many(ids)
        return None
    values = _values(form)
    changed = [m for m in movies if any(getattr(m, k) != v for k, v in values.items())]
    if not changed:
        raise ValueError("No movies would change.")
    token = _token(service, csrf, numbers, "apply", values)
    if action == "preview":
        summary = []
        controls = []
        for key, value in values.items():
            cleared = value is None or value == ""
            shown = html.shown("Clear") if cleared else html.escape(str(value))
            if key == "color_tag" and isinstance(value, int):
                shown = html.shown(COLOR_TAGS[value][0])
            elif key == "checked":
                shown = html.shown("Checked" if value else "Unchecked")
            count = sum(getattr(m, key) != value for m in movies)
            summary.append(
                f"<tr><th>{html.shown(FIELDS[key])}</th><td style='white-space:pre-wrap;overflow-wrap:anywhere'>{shown}</td><td>{count}</td></tr>"
            )
            controls.append(
                _hidden("clear_" + key, "1")
                if cleared
                else _hidden(key, str(int(value)) if isinstance(value, bool) else str(value))
            )
        return (
            "<table><thead><tr><th>Field</th><th>Replacement</th><th>Movies</th></tr></thead><tbody>"
            + "".join(summary)
            + "</tbody></table>"
            + _titles(changed)
            + post_form(
                PATH,
                csrf,
                _scope(service, csrf, numbers, query)
                + "".join(controls)
                + _hidden("review_token", token)
                + "<button name='action' value='apply'>"
                + html.shown("Apply to {count} movies", count=len(changed))
                + "</button>",
            )
        )
    # Older, bounded forms have no action and can only set non-empty values.
    legacy = (
        not action
        and len(ids) <= MAX_BATCH_MOVIES
        and values.keys()
        <= {"category", "director", "country", "languages", "date_watched", "color_tag"}
        and not any(v is None or v == "" for v in values.values())
    )
    if not legacy and (
        action != "apply" or not hmac.compare_digest(token, form.get("review_token", ""))
    ):
        raise ValueError("The selection changed. Reload the catalog and try again.")
    service.replace_many(Movie.from_dict({**m.to_dict(), **values}) for m in changed)
    return None
