"""Web catalog with read-only browsing and optional authenticated editing."""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import socket
import time
from collections import Counter
from collections.abc import Callable, Mapping
from contextvars import copy_context
from copy import copy, deepcopy
from dataclasses import asdict, dataclass, fields
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, RLock, Thread
from typing import Any, cast
from urllib.parse import parse_qs, quote, urlencode, urlparse

from PIL import Image

from . import (
    proxy,
    web_backups,
    web_batch,
    web_clipboard,
    web_collections,
    web_duplicates,
    web_extra_values,
    web_health,
    web_history,
    web_import_review,
    web_maintenance,
    web_navigation,
    web_nfo,
    web_picture_settings,
    web_postgres,
    web_presets,
    web_recovery,
    web_scan,
    web_script_bundle,
    web_script_settings,
    web_search_sites,
    web_server_files,
    web_sqlite,
    web_studio,
)
from . import web_html as html
from .advanced_search import search_movies
from .application import CatalogService
from .catalog import SEARCH_FIELDS, Catalog, CatalogProperties
from .custom_fields import (
    CustomFieldDefinition,
    custom_field_definitions,
    shown_custom_fields,
)
from .entry_file import EntryFile
from .errors import CatalogError, ConflictError
from .expression_tokens import LENGTH_LIMIT, SearchError
from .field_definitions import DefinitionsPlan, plan_clear
from .grouping import GroupOptions, MovieGroup
from .html_template import render_movie_card
from .identity import without_identities
from .library_tools import render_report
from .media_import import new_movies
from .model import Movie
from .new_records import default_values
from .omdb import fetch_omdb_record, imdb_id_from_url, preview_omdb_update
from .picture_access import (
    FOLDER_HELP,
    OPTION,
    OUTSIDE,
    PictureAccess,
    checked_image,
    leaves_folder,
    picture_folders,
)
from .picture_tools import picture_stem
from .presentation import VIEW_FILTERS, FolderNames, filter_movies, tag_name
from .reader_view import ReaderView, stored_movie
from .schema_review import plan_field_change
from .script_files import ScriptFiles, pack_script_export
from .script_properties import (
    language_names,
    languages_of,
    read_script,
    speaks,
    with_default_values,
)
from .script_questions import Offer, ScriptMovieSkipped
from .script_runtime import (
    ScriptCancelled,
    ScriptSession,
    _pinned_units,
    _read_source,
    inspect_catalog_operations,
    preview_catalog_script,
    save_catalog_script,
)
from .script_updates import review_update
from .script_versions import recover
from .script_web import PublisherUnits, download_script_update
from .scripts import (
    ScriptMergePreview,
    inspect_script,
    script_metadata,
    sensitive_parameter,
)
from .search_sites import DEFAULT_SITES, SearchSite, check_sites, read_sites, site_records
from .sorting import SORT_LEVELS, format_sort, sort_by_keys
from .storage import _atomic_text, default_catalog_path
from .suggestions import SUGGESTED_EXTRA_FIELDS, SUGGESTED_FIELDS
from .supplementary import (
    supplementary_rows,
)
from .title_display import STANDARD, current_style, shown_title, sort_title, use_request_style
from .web_access import (
    OPEN,
    client_name,
    editor_host_allowed,
    editor_lan_ip,
    find_route,
    foreign_form,
    is_local_name,
    needs_editor,
    rebound_host,
)
from .web_api import MAX_BATCH_MOVIES, MOVIE_PATH, decode_json, movie_input
from .web_bugs import BUG_CSS, BUG_SCRIPT, RequestLog, bugs_page, checks
from .web_commands import (
    COMMAND_CSS,
    COMMAND_SCRIPT,
    COMMAND_TEXTS,
    MANAGE_CSS,
    MANAGE_SCRIPT,
    catalog_servers,
    catalog_tools,
)
from .web_desktop import DESKTOP_CSS, DESKTOP_SCRIPT, DESKTOP_TEXTS
from .web_display import (
    DISPLAY_CSS,
    body_attributes,
    new_number,
    shown_rating,
    tag_class,
    tag_note,
    use_display,
)
from .web_edit import (
    PROPERTY_LABELS,
    EditorAuth,
    MovieInputError,
    check_default_pictures,
    check_file_mark,
    check_form,
    defaults_form,
    editor_language,
    file_mark,
    form_revision,
    movie_form,
    movie_from_post,
    movie_revision,
    movie_to_add,
    post_form,
    properties_form,
    text_input,
)
from .web_entry import (
    LIST_CSS,
    LIST_SCRIPT,
    list_revision,
    lists_page,
    rules_page,
    save_list,
    save_rules,
    title_style_from,
)
from .web_extra_view import extra_poster, movie_extras
from .web_extras import (
    TRANSFER_SCRIPT,
    TRANSFER_TEXTS,
    change_extras,
    extra_page,
    extra_position,
    extras_page,
    sort_form,
    sort_result,
)
from .web_fields import (
    definition_revision,
    definitions_file,
    definitions_page,
    options_from_form,
    plan_review,
    plan_upload,
)
from .web_grouping import (
    GROUP_KEYS,
    field_picker,
    first_values,
    group_view,
    option_controls,
    read_group_options,
)
from .web_inline import INLINE_CSS, INLINE_SCRIPT, INLINE_TEXTS, cell_attributes
from .web_loans import LOAN_CSS, LOAN_SCRIPT, change_loans, loans_page
from .web_local_media import MEDIA_CSS, MEDIA_SCRIPT, MEDIA_TEXTS, local_media
from .web_mobile import BARCODE_SCRIPT, offline_copy
from .web_movie_editor import (
    EDITOR_TRAVERSAL,
    MOVIE_EDITOR_CSS,
    MOVIE_EDITOR_SCRIPT,
    MOVIE_EDITOR_TEXTS,
)
from .web_picture_viewer import PICTURE_VIEWER_CSS, PICTURE_VIEWER_SCRIPT, PICTURE_VIEWER_TEXTS
from .web_readers import block_reader, readers_page
from .web_remember import choices_cookie, read_choices
from .web_saved_filters import FILTER_CSS, FILTER_SCRIPT, FILTER_TEXTS, RecentEdits, saved_filters
from .web_schema import openapi_document
from .web_script_debug import SCRIPT_CONTROLS, DebugSettings
from .web_script_tools import (
    SOURCE_COLORS,
    back,
    extra_picker,
    install,
    locks_page,
    make_script,
    manager_tools,
    movie_part,
    next_page,
    next_part,
    offer_control,
    picture_choice,
    remember_recent,
    save_locks,
    scope_fields,
    script_compatibility,
    script_sources_page,
    selected_script_extras,
    update_page,
    versions_page,
)
from .web_scripts import (
    apply_choices,
    browse_forms,
    movie_result,
    properties_page,
    protect_fields,
    result_form,
    save_properties,
    script_page,
    script_revision,
)
from .web_search import search_help, search_problem
from .web_statistics import (
    DOWNLOADS,
    extra_figures,
    statistics_chart,
    statistics_download,
    statistics_field,
    statistics_form,
    statistics_tabs,
)
from .web_sync import comparison_form, review_choices, sync_archive, upload_form, uploaded_review
from .web_template import preview_template
from .web_template_archive import template_archive
from .web_templates import TemplateStore, template_page, template_post
from .web_tools import (
    CATALOG_COLUMNS,
    DEFAULT_CATALOG_COLUMNS,
    PAGE_SIZES,
    SORT_FIELDS,
    SORT_LABELS,
    _box,
    about_page,
    catalog_columns,
    column_boxes,
    column_cells,
    column_widths,
    custom_columns,
    drop_dialog,
    help_page,
    html_separator,
    is_column,
    movie_numbers,
    page_help,
    preferences_cookie,
    preferences_from,
    preferences_page,
    read_preferences,
    renumber_form,
    reports_form,
    search_list,
    sort_keys,
    structure_summary,
    update_notice,
    with_drop_choice,
    with_preferences,
)
from .web_workflows import (
    FORM_LIMIT,
    UPLOAD_LIMIT,
    UPLOAD_STORAGE,
    ImportPreview,
    Upload,
    apply_catalog_import,
    background_import,
    backup_names,
    backup_path,
    check_media_pictures,
    convert_pictures_form,
    crop_from,
    csv_layout,
    discover_movies,
    export_bytes,
    export_form,
    export_order,
    export_pictures,
    import_form,
    jellyfin_form,
    jellyfin_policy,
    media_choices,
    media_form,
    parse_upload,
    picture_form,
    picture_job,
    preview_catalog_import,
    read_jellyfin,
    upload_options_for,
    upload_storage,
)
from .web_workspace import WORKSPACE_CSS, WORKSPACE_SCRIPT, WORKSPACE_TEXTS
from .write_guard import Revision, SaveProblem
from .write_guard import revision as disk_revision

HOST = "0.0.0.0"
PORT = 6910
MAX_POSTER_BYTES = 25 * 1024 * 1024
MAX_POSTER_PIXELS = 40_000_000
QUERY_LIMIT = 500
HISTORY_PAGE_SIZE = 100
SCRIPT_BATCH_LIMIT = 25
SCRIPT_FILE_SLOTS = 4
CATALOG_QUERY_KEYS = (
    "q",
    "field",
    "whole_field",
    "reverse",
    "view",
    "sort",
    "desc",
    "page",
    "size",
    "layout",
    "expression",
    *GROUP_KEYS,
    *(f"{prefix}{n}" for n in SORT_LEVELS for prefix in ("sort", "desc")),
    "sort_all",
    "columns",
    "widths",
    "preview",
    "row_group",
)
MOVIE_LIST_FIELDS = tuple(field.name for field in fields(Movie) if field.name != "extras")


@dataclass(frozen=True)
class PendingChange:
    session: str
    created: float
    version: Revision
    action: str
    incoming: Catalog
    policy: dict[str, Any]
    row_options: dict[str, str] | None = None


_APP_FILES = {
    "/catalog-keys.js",
    "/favicon.png",
    "/manifest.webmanifest",
    "/icon-192.png",
    "/icon-512.png",
    "/worker.js",
}


# Forms for the whole catalog. A page from before another change must not run them.
_WHOLE_CATALOG = {
    *web_maintenance.TITLES,
    *("/manage/undo", "/manage/redo", "/manage/renumber", "/manage/sort-extras"),
    *("/manage/pictures", "/manage/convert-pictures"),
}


def share_qr(origin: str) -> bytes:
    import qrcode

    parsed = urlparse(origin)
    if (
        len(origin) > 300
        or parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.params
        or any(c in origin for c in ("?", "#", "\\", ";", " ", "\n", "\r", "\t"))
    ):
        raise ValueError("Provide only the HTTPS origin, without credentials or a path")
    data = io.BytesIO()
    qrcode.make(origin.rstrip("/") + "/").save(data, format="PNG")
    return data.getvalue()


def app_asset(path: str) -> tuple[bytes, str]:
    if path == "/manifest.webmanifest":
        return json.dumps(
            {
                "name": "AMC Python",
                "short_name": "AMC",
                "start_url": "/",
                "scope": "/",
                "display": "standalone",
                "theme_color": "#234f78",
                "background_color": "#edf1f5",
                "icons": [
                    {"src": f"/icon-{size}.png", "sizes": f"{size}x{size}", "type": "image/png"}
                    for size in (192, 512)
                ],
            }
        ).encode(), "application/manifest+json"
    if path == "/worker.js":
        return (
            b"self.addEventListener('fetch', event => {event.respondWith(fetch(event.request))})",
            "application/javascript",
        )
    if path == "/catalog-keys.js":
        texts = {text: html.translated(text) for text in _SCRIPT_TEXTS}
        aliases = web_navigation.aliases(
            COMMAND_TEXTS
            + WORKSPACE_TEXTS
            + web_navigation.TEXTS
            + (
                "Edit cell",
                "Quick Commands",
                "Dock editor",
                "Zoom in",
                "Zoom out",
                "Reset size",
                "Copy picture",
                "Paste picture",
            )
        )
        script = (
            f"const texts = {json.dumps(texts, ensure_ascii=False)};{aliases}{_KEYBOARD_SCRIPT}"
        )
        return script.encode(), "application/javascript; charset=utf-8"
    icon = Path(__file__).with_name("assets") / "amc-python.png"
    if path == "/favicon.png":
        return icon.read_bytes(), "image/png"
    size = 192 if path == "/icon-192.png" else 512
    data = io.BytesIO()
    with Image.open(icon) as image:
        image.resize((size, size)).save(data, format="PNG")
    return data.getvalue(), "image/png"


_YES_NO = ("No", "Yes")


def _script_notices(messages: list[str]) -> str:
    return "".join(
        f"<p>Script message: {html.escape(message[:1200])}</p>" for message in messages[:20]
    )


def _answer(label: str, choices: tuple[str, ...]) -> str:
    """Return an answer. Only the buttons of this program are translated."""
    return html.literal(label) if choices == _YES_NO else html.escape(label)


class ScriptJob:
    """One bounded, cancellable script preview, private to its editor session."""

    def __init__(self, session: str, version: Revision, total: int):
        self.session = session
        self.version = version
        self.total = total
        self.completed = 0
        self.started = time.monotonic()
        self.current_movie = ""
        self.expires = self.started + 600
        self.stopped = Event()
        self.ready = Event()
        self.lock = RLock()
        self.debug_settings = DebugSettings()
        self.inspecting = False
        self.question = ""
        self.nonce = ""
        self.answer = ""
        self.entries = 0
        self.skip = False
        self.result: tuple[list[Movie], list[str], dict[str, Any], bytes] | None = None
        self.error = ""

    def cancelled(self) -> bool:
        return self.stopped.is_set() or time.monotonic() >= self.expires

    def stop(self) -> None:
        self.stopped.set()
        self.ready.set()

    def ask(
        self,
        title: str,
        prompt: str,
        choices: tuple[str, ...] = (),
        default: str = "",
        *,
        inspection: ScriptSession | None = None,
    ) -> str:
        with self.lock:
            if self.cancelled():
                raise ScriptCancelled()
            self.ready.clear()
            self.nonce = secrets.token_urlsafe(16)
            self.entries, self.skip = len(choices), False
            # The question is shown by later requests, maybe in another language.
            with html.marked():
                control = text_input("answer", "Answer", default)
                if isinstance(choices, Offer) and choices:
                    control = offer_control(choices)
                elif choices:
                    control = (
                        "<select name='answer' aria-label='Answer'>"
                        + "".join(
                            f"<option value='{i}'>{_answer(label, choices)}</option>"
                            for i, label in enumerate(choices)
                        )
                        + "</select>"
                    )
                self.inspecting = inspection is not None
                if inspection is not None:
                    control = self.debug_settings.fields(inspection) + control
                self.question = (
                    f"<p>{html.escape(title)} — {html.escape(prompt)}</p>"
                    f"<input type='hidden' name='nonce' value='{self.nonce}'>" + control
                )
        if not self.ready.wait(max(0, self.expires - time.monotonic())) or self.cancelled():
            raise ScriptCancelled()
        if self.skip:
            raise ScriptMovieSkipped
        return self.answer


class CatalogWebState:
    """Reload a changed catalog safely while retaining the last valid snapshot."""

    def __init__(
        self,
        path: Path,
        *,
        auth: EditorAuth | None = None,
        media_root: Path | None = None,
        scripts_dir: Path | None = None,
        script_defaults: Path | None = None,
        share_origin: str = "",
        search_sites: tuple[SearchSite, ...] = DEFAULT_SITES,
        lists: Path | None = None,
        picture_folders: tuple[Path, ...] = (),
    ) -> None:
        self.filter_key = secrets.token_bytes(32)
        self.clipboards = web_clipboard.Clipboards()
        self.recent_edits = RecentEdits()
        self.search_sites = search_sites
        self.entry = EntryFile(lists)
        self.templates = TemplateStore(self.entry, path)
        self.qr = share_qr(share_origin) if share_origin else None
        self.auth = auth
        self.lan_ip = ""
        self.requests = RequestLog()
        self.media_root = media_root or path.parent
        self.script_folder = web_script_bundle.ScriptFolder(scripts_dir, script_defaults)
        self.jobs: dict[str, ScriptJob] = {}
        self.script_options: dict[tuple[str, str], dict[str, int]] = {}
        self.manager_preferences: dict[str, web_script_settings.ManagerPreferences] = {}
        self.recent_scripts: dict[str, tuple[str, ...]] = {}
        self.script_hosts = web_script_settings.server_hosts()
        self.after_scripts: dict[str, web_script_settings.AfterAdd] = {}
        self.auto_previews: dict[str, tuple[str, str, float]] = {}
        self.script_notice = ""
        self._recent_scripts_path = path.parent / "web-recent-scripts.json"
        self.startup_scripts = self._load_persisted_recent_scripts()
        self._recent_names = self.startup_scripts
        self.scans = web_scan.MediaScans()
        self.reviews = web_batch.Reviews()
        self.pending: dict[str, PendingChange] = {}
        self.service = CatalogService(path)
        self.history = web_history.History(self.service)
        self.paths = web_history.approved(path, os.getenv("AMC_WEB_CATALOG_FILES", ""))
        self.catalogs = {path: self}
        self.selected: dict[str, Path] = {}
        self.primary = self
        self.service.picture_folders = picture_folders
        self.pictures = PictureAccess(self.service.path, picture_folders)
        self._reader: ReaderView | None = None
        self._outside: tuple[Catalog, int] | None = None
        self._version = self.service.file_revision
        self._lock = RLock()
        self.reload_error: str | None = None

    def forget_session(self, session: str, *, everyone: bool) -> None:
        self.scans.stop(session, everyone=everyone)
        self.clipboards.forget(session, everyone=everyone)
        self.reviews.forget(session, everyone=everyone)
        self.recent_edits.forget(session, everyone=everyone)
        for token, job in list(self.jobs.items()):
            if job.session == session or everyone:
                job.stop()
                del self.jobs[token]
        if everyone:
            self.after_scripts.clear()
            self.manager_preferences.clear()
            self.auto_previews.clear()
        else:
            self.after_scripts.pop(session, None)
            self.manager_preferences.pop(session, None)
            self.auto_previews.pop(session, None)
        self.script_options = {
            k: v for k, v in self.script_options.items() if not everyone and k[0] != session
        }
        self.recent_scripts = {
            k: v for k, v in self.recent_scripts.items() if not everyone and k != session
        }
        self.pending = {
            k: v for k, v in self.pending.items() if not everyone and v.session != session
        }

    def for_session(self, session: str | None) -> CatalogWebState:
        if not session:
            return self
        with self._lock:
            return self.catalogs[self.selected.get(session, self.service.path)]

    def csrf(self, session: str) -> str:
        # Keep pages in other tabs from writing to a newly selected catalog.
        assert self.auth is not None
        scope = "" if self is self.primary else "|" + self.service.path.name
        return self.auth.csrf(session + scope)

    def switch(self, session: str, target: Path) -> None:
        root = self.primary
        if target not in root.paths.values() or target.is_symlink() or not target.is_file():
            raise ValueError("Choose an approved catalog.")
        if target not in root.catalogs:
            child = CatalogWebState(
                target,
                auth=self.auth,
                media_root=self.media_root,
                scripts_dir=self.scripts_dir,
                search_sites=self.search_sites,
                lists=self.entry.path,
                picture_folders=self.service.picture_folders,
            )
            if not child.service.is_writable:
                raise ValueError("Choose an editable catalog.")
            child.primary = root
            child.clipboards = root.clipboards
            child._lock = root._lock
            child.requests = root.requests
            child.lan_ip = root.lan_ip
            child.script_folder = root.script_folder
            root.catalogs[target] = child
        assert root.auth is not None
        root.selected = {
            key: value for key, value in root.selected.items() if root.auth.editor(key)
        }
        root.selected[session] = target

    def reader(self) -> ReaderView:
        """Return what people without editing rights may see of the current catalog."""
        with self._lock:
            view = self._reader
            if view is None or view.full_catalog is not self.service.catalog:
                view = self._reader = ReaderView(self.service)
            return view

    def _load_persisted_recent_scripts(self) -> tuple[str, ...]:
        try:
            data = json.loads(self._recent_scripts_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return tuple(name for name in data[:20] if isinstance(name, str))
        except (OSError, ValueError):
            pass
        return ()

    def persist_recent_script(self, name: str) -> None:
        # Keep new activity private to its session until the next server start.
        self._recent_names = tuple(dict.fromkeys((name, *self._recent_names)))[:20]
        try:
            with _atomic_text(self._recent_scripts_path) as stream:
                json.dump(self._recent_names, stream)
        except OSError:
            pass

    def outside_pictures(self) -> int:
        """Count the movies whose picture this server does not show because of its folder."""
        catalog = self.service.catalog
        if self._outside is None or self._outside[0] is not catalog:
            names = FolderNames()
            count = sum(self.pictures.refuses(movie, names) for movie in catalog)
            self._outside = (catalog, count)
        return self._outside[1]

    @property
    def scripts_dir(self) -> Path | None:
        return self.script_folder.active

    def scripts(self) -> dict[str, Path]:
        directory = self.scripts_dir
        if directory is None or not directory.is_dir():
            return {}
        try:
            if name := recover(directory):
                self.script_notice = (
                    f"An update of {name} was interrupted. "
                    "The files from before the update are back."
                )
        except (OSError, ValueError) as error:
            self.script_notice = str(error)
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            self.script_notice = "Cannot read the Scripts folder. Check its permissions."
            return {}
        return {
            path.name: path
            for path in entries
            if path.suffix.casefold() == ".ifs"
            and path.is_file()
            and path.resolve().parent == directory
        }

    def running_jobs(self, session: str) -> str:
        """Only link to this editor's previews. Never put a job token in a URL."""
        with self._lock:
            links = []
            scan = self.scans.current(session)
            if scan:
                label = (
                    "Open preview" if scan.ready.is_set() and not scan.failure else "Check progress"
                )
                links.append(
                    f"<a href='{scan.path}'>{html.shown(web_scan.title(scan.path))} · {html.shown(label)}</a>"
                )
            if any(job.session == session and not job.cancelled() for job in self.jobs.values()):
                links.append("<a href='/manage/scripts'>Script progress</a>")
            return "<div class='running-jobs'>" + "".join(links) + "</div>" if links else ""

    def current(self) -> CatalogService:
        with self._lock:
            try:
                version = self._file_version()
            except OSError as error:
                self.reload_error = str(error)
                return self.service
            if version != self._version:
                try:
                    self.service.reload()
                    self.history.entries.clear()
                except (CatalogError, OSError, TypeError, ValueError) as error:
                    self.reload_error = str(error)
                else:
                    self._version = self.service.file_revision
                    self.reload_error = None
            return self.service

    def stage(
        self,
        session: str,
        action: str,
        incoming: Catalog,
        policy: dict[str, Any],
        *,
        row_options: dict[str, str] | None = None,
    ) -> str:
        now = time.monotonic()
        self.pending = {
            key: value for key, value in self.pending.items() if now - value.created < 600
        }
        if len(self.pending) >= 8:
            del self.pending[next(iter(self.pending))]
        token = secrets.token_urlsafe(24)
        self.pending[token] = PendingChange(
            session, now, self._version, action, incoming, policy, row_options
        )
        return token

    def pending_change(self, session: str, token: str) -> PendingChange:
        change = self.pending.get(token)
        if change is None or change.session != session or time.monotonic() - change.created >= 600:
            raise ValueError("This preview expired. Preview the changes again.")
        if change.version != self._version:
            raise ValueError("The catalog changed. Preview the changes again.")
        return change

    def staged(self, session: str, token: str, action: str, expired: str) -> dict[str, Any]:
        """Return staged data that stays valid when the catalog changes."""
        change = self.pending.get(token)
        if (
            change is None
            or change.session != session
            or change.action != action
            or time.monotonic() - change.created >= 600
        ):
            raise ValueError(expired)
        return change.policy

    def _file_version(self) -> Revision:
        return disk_revision(self.service.path)


def _remaining_sort(
    primary: str, secondary: tuple[tuple[str, bool], ...]
) -> tuple[tuple[str, bool], ...]:
    """Append remaining catalog fields in display order, using unique numbers last."""
    used = {primary, *(name for name, _ in secondary)}
    return tuple((name, False) for name in SORT_LABELS if name not in used and name != "number") + (
        () if "number" in used else (("number", False),)
    )


def _ordered_movies(
    catalog: Catalog,
    *,
    query: str,
    view: str,
    sort: str,
    descending: bool,
    field: str | None,
    whole_field: bool,
    reverse: bool,
) -> list[Movie]:
    movies = catalog.search(query, field=field, whole_field=whole_field, reverse=reverse)
    if view != "All":
        movies = filter_movies(movies, view)
    if sort == "number":
        # Numbers are always present integers. Search returns a fresh list.
        movies.sort(key=lambda movie: movie.number, reverse=descending)
        return movies
    if sort.startswith("custom:") and sort in custom_columns(catalog.metadata):
        return sort_by_keys(movies, catalog.metadata, [(sort, descending)])
    if sort not in SORT_FIELDS:
        raise ValueError(f"unknown web sort field: {sort}")
    if current_style().natural_sort:
        return sort_by_keys(movies, catalog.metadata, [(sort, descending)])
    if sort == "title":
        style = current_style()

        def key(movie: Movie) -> str | int | bool:
            return (sort_title(movie, style) or "(untitled)").casefold()
    else:

        def key(movie: Movie) -> str | int | bool:
            value = getattr(movie, sort)
            return value.casefold() if isinstance(value, str) else value

    keys = [key(movie) for movie in movies]
    present = [index for index, value in enumerate(keys) if value is not None]
    present.sort(key=keys.__getitem__, reverse=descending)
    missing = [movie for movie, value in zip(movies, keys, strict=True) if value is None]
    return [movies[index] for index in present] + missing


def _outside_notice(count: int) -> str:
    if not count:
        return ""
    return (
        f"<p class='warning'>The pictures of {count} movie(s) are not shown here, because "
        "they are outside the catalog folder. The person who runs the server can allow their "
        f"folder with {OPTION} FOLDER.</p>"
    )


def _reload_notice(error: str | None) -> str:
    if error is None:
        return ""
    return (
        "<p class='warning' role='alert'>Catalog reload failed; showing the last valid snapshot: "
        f"{html.shown(error)}</p>"
    )


def _app_header(
    filename: str,
    query: str,
    hidden: frozenset[str],
    actions: str,
    *,
    offline: bool = False,
    tools: bool = False,
    current: str = "/",
) -> str:
    """One navigation bar for the catalog and its secondary pages."""
    destinations = (
        ("statistics", "/statistics", "Statistics"),
        ("reports", "/reports", "Print reports"),
        ("loans", "/loans", "Loans"),
        ("loan_history", "/loan-history", "Loan history"),
        ("", "/preferences", "Preferences"),
        ("", "/bugs", "Bugs"),
        ("", "/help", "Help"),
    )
    links = []
    for key, path, title in destinations:
        if key and key in hidden:
            continue
        suffix = "?" + query if key and key != "loans" else ""
        active = " aria-current='page'" if current == path else ""
        links.append(f"<a href='{path}{suffix}'{active}>{title}</a>")
    if offline:
        links.append("<a href='/?offline=1' download>Download offline catalog</a>")
    catalog = f"/?{query}" if query and current != "/" else "/"
    brand = "h1" if current == "/" else "div"
    toggle = (
        "<button hidden type='button' id='tools-toggle' aria-controls='catalog-tools' aria-expanded='false'>Catalog tools</button>"
        if tools
        else ""
    )
    return (
        f"<header class='catalog-header'><{brand} class='app-name'><a href='{catalog}' title='Catalog'>"
        f"<span class='catalog-mark' aria-hidden='true'></span>AMC Python</a></{brand}>"
        f"<p>{html.escape(filename)}</p>"
        "<button hidden type='button' id='menu-toggle' aria-controls='catalog-menu' aria-expanded='false'>Catalog menu</button>"
        f"{toggle}<nav id='catalog-menu' class='catalog-links' aria-label='Catalog views'>"
        f"{''.join(links)}{actions}</nav></header>"
    )


def _hidden_links(preferences: Mapping[str, str]) -> frozenset[str]:
    return frozenset(
        key[5:] for key, value in preferences.items() if key.startswith("hide_") and value == "1"
    )


def render_catalog(
    service: CatalogService,
    *,
    query: str = "",
    field: str | None = None,
    whole_field: bool = False,
    reverse: bool = False,
    view: str = "All",
    sort: str = "number",
    descending: bool = False,
    reload_error: str | None = None,
    page: int = 1,
    page_size: int = 100,
    layout: str = "Table",
    offline: bool = False,
    editor_links: str = "",
    file_commands: str = "",
    editor_tools: str = "",
    csrf: str = "",
    borrower_names: tuple[str, ...] = (),
    expression: str = "",
    group: str = "",
    group_value: str = "",
    grouping: GroupOptions | None = None,
    secondary_sort: tuple[tuple[str, bool], ...] = (),
    sort_all: bool = False,
    navigation: str = "",
    jump: int | None = None,
    row_group: str = "",
    title_prefix: str = "",
    scripts_enabled: bool = False,
    search_enabled: bool = True,
    columns: tuple[str, ...] = DEFAULT_CATALOG_COLUMNS,
    widths: str = "",
    drop_storage: str = "",
    preview_number: int | None = None,
    movie_template: str = "",
    hidden_nav: frozenset[str] = frozenset(),
    filter_scope: str = "",
    history_controls: Mapping[str, str] | None = None,
    recent_menu: str = "",
    running_jobs: str = "",
) -> str:
    """Render the searchable table and selected-movie links as escaped HTML."""
    query_error = ""
    movies = _ordered_movies(
        service.catalog,
        query=query,
        view=view,
        sort=sort,
        descending=descending,
        field=field,
        whole_field=whole_field,
        reverse=reverse,
    )
    pictures = _pictures(service)
    names = FolderNames()
    outside: set[int] = set()

    def has_poster(movie: Movie) -> bool:
        stored = stored_movie(service, movie)
        found = pictures.source(stored, names) is not None
        if not found and leaves_folder(stored.picture):
            outside.add(movie.number)
        return found

    if page < 1:
        raise ValueError("web page must be positive")
    if page_size not in PAGE_SIZES:
        raise ValueError("unsupported web page size")
    if layout not in {"Table", "Posters", "Details", "HTML", "Poster"}:
        raise ValueError("unknown web layout")
    if (
        "title" not in columns
        or len(columns) != len(set(columns))
        or any(not is_column(name) for name in columns)
    ):
        raise ValueError("unknown or duplicate table column")
    custom = custom_columns(service.catalog.metadata)
    # A saved column can outlive its custom field.
    columns = tuple(name for name in columns if name in CATALOG_COLUMNS or name in custom)
    sizes_by_column = column_widths(widths)
    try:
        movies = search_movies(
            movies, expression, service.catalog.metadata, catalog_name=service.path.stem
        )
    except SearchError as error:
        query_error = search_problem(error, expression)
        movies = []
    available_sort = {**SORT_LABELS, **custom}
    sort_keys = [sort, *(name for name, _ in secondary_sort)]
    if any(name not in available_sort for name in sort_keys) or len(secondary_sort) > len(
        SORT_LEVELS
    ):
        raise ValueError("invalid secondary sort field")
    effective_sort = secondary_sort
    if sort_all:
        effective_sort += _remaining_sort(sort, secondary_sort)
    if effective_sort:
        movies = sort_by_keys(
            movies, service.catalog.metadata, [(sort, descending), *effective_sort]
        )
    grouped = group_view(service, movies, group, group_value, grouping or GroupOptions())
    group_picker = grouped.picker(len(movies))
    if grouped.selected is not None:
        movies = list(grouped.selected.movies)
    total_results = len(movies)
    target_number = (
        secrets.choice(movies).number
        if navigation == "random" and movies
        else jump
        if navigation == "jump"
        else None
    )
    if navigation == "prefix" and 0 < len(title_prefix) <= QUERY_LIMIT:
        prefix = title_prefix.casefold()
        target_number = next(
            (movie.number for movie in movies if shown_title(movie).casefold().startswith(prefix)),
            None,
        )
    if grouped.headed and grouped.options.collapsed and target_number is not None:
        # Open the group of this movie.
        for item in grouped.groups:
            if any(movie.number == target_number for movie in item.movies):
                grouped.selected = item
                movies = list(item.movies)
                group_picker = grouped.picker(total_results)
                total_results = len(movies)
                break
    all_matches = movies
    selection_data = ""
    subsets: dict[str, list[int]] = {}
    revisions: dict[str, str] = {}

    # Share one digest across controls for each record, only within this render.
    # Keep these separate from revisions sent to the browser for selection.
    digests: dict[int, str] = {}

    def row_revision(movie: Movie) -> str:
        if movie.number not in digests:
            digests[movie.number] = movie_revision(movie)
        return digests[movie.number]

    def remember_subset(key: str, items: list[Movie]) -> None:
        if len(items) > MAX_BATCH_MOVIES:
            return
        names = [f"select_{m.number}" for m in items]
        # Bound revision data even when a row belongs to many overlapping groups.
        if len(revisions.keys() | set(names)) > 2 * MAX_BATCH_MOVIES:
            return
        for name, movie in zip(names, items, strict=True):
            if name not in revisions:
                revisions[name] = row_revision(movie)
        subsets[key] = [m.number for m in items]

    if csrf:
        remember_subset("checked", [m for m in movies if m.checked])
        remember_subset("unchecked", [m for m in movies if not m.checked])
        if len(movies) <= MAX_BATCH_MOVIES:
            selection_data = html.escape(json.dumps(revisions), quote=True)
            if grouped.selected:
                remember_subset("group", movies)
    # Each shown row has its group. A movie can be in several groups.
    closed = grouped.headed and grouped.options.collapsed
    row_groups: list[MovieGroup | None] = [None] * len(movies)
    if grouped.headed:
        movies = [movie for item in grouped.groups for movie in item.movies]
        row_groups = [item for item in grouped.groups for _movie in item.movies]
    total_rows = len(grouped.groups) if closed else len(movies)
    total_pages = max(1, (total_rows + page_size - 1) // page_size)

    def group_id(item: MovieGroup | None) -> str:
        return hashlib.sha256(grouped.value(item).encode()).hexdigest()[:24] if item else ""

    target_index = None
    if target_number is not None:
        for index, movie in enumerate(movies):
            if movie.number != target_number:
                continue
            if target_index is None:
                target_index = index
            if not row_group or group_id(row_groups[index]) == row_group:
                target_index = index
                break
        if target_index is None:
            query_error += f"<p class='warning' role='alert'>Movie {target_number} is outside these results.</p>"
            target_number = None
        else:
            page = target_index // page_size + 1
    if page > total_pages:
        page = total_pages
    start = (page - 1) * page_size
    movies = [] if closed else movies[start : start + page_size]
    row_groups = [] if closed else row_groups[start : start + page_size]
    shown_numbers: set[int] = set()
    occurrences: dict[int, int] = {}

    def movie_anchor(number: int, index: int) -> str:
        occurrences[number] = count = occurrences.get(number, 0) + 1
        suffix = f"-copy{count}" if count > 1 else ""
        identity = group_id(row_groups[index])
        context = f"data-row-group='{identity}' " if identity else ""
        return f"id='movie-{number}{suffix}' {context}"

    split_view = layout in {"Details", "HTML", "Poster"}
    preview = None
    if split_view and movies:
        selected = target_number if target_number is not None else preview_number
        preview = next((movie for movie in movies if movie.number == selected), movies[0])
    catalog_state = {
        "q": query,
        **({"field": field} if field is not None else {}),
        **({"whole_field": 1} if whole_field else {}),
        **({"reverse": 1} if reverse else {}),
        "view": view,
        "sort": sort,
        "desc": int(descending),
        **({"sort_all": 1} if sort_all else {}),
        "page": page,
        "size": page_size,
        "layout": layout,
        **({"expression": expression} if expression else {}),
        **grouped.state(),
        **({"widths": widths} if widths else {}),
        **({"columns": ",".join(columns)} if columns != DEFAULT_CATALOG_COLUMNS else {}),
        **({"preview": preview.number} if preview is not None else {}),
    }
    for level, (name, reverse_key) in enumerate(secondary_sort, 2):
        catalog_state[f"sort{level}"] = name
        catalog_state[f"desc{level}"] = int(reverse_key)
    detail_query = html.escape(urlencode(catalog_state), quote=True)
    shown_scope = html.escape(
        urlencode({"scope": "Filtered", "catalog_query": urlencode(catalog_state)}), quote=True
    )

    def page_link(target: int, label: str) -> str:
        params = urlencode({**catalog_state, "page": target})
        return f"<a href='/?{html.escape(params, quote=True)}'>{label}</a>"

    def group_link(value: str) -> str:
        return f"/?{urlencode({**catalog_state, 'group_value': value, 'page': 1})}"

    def with_headings(parts: list[str], wrap: Callable[[str, list[str]], str]) -> str:
        """Join rows or cards, with a heading above each group."""
        if not grouped.headed:
            return "".join(parts)
        found: list[tuple[MovieGroup | None, list[str]]] = []
        for item, part in zip(row_groups, parts, strict=True):
            if not found or found[-1][0] is not item:
                found.append((item, []))
            found[-1][1].append(part)
        result = []
        for index, (item, rows) in enumerate(found):
            if item is None:
                continue
            if csrf:
                remember_subset(f"group{index}", list(item.movies))
            identity = group_id(item)
            heading_html = (
                grouped.heading(item, group_link)
                + f"<span hidden data-group-id='{identity}'></span>"
            )
            result.append(wrap(heading_html, rows))
        return "".join(result)

    def heading(field: str, label: str) -> str:
        reverse = sort == field and not descending
        state = {
            key: value
            for key, value in catalog_state.items()
            if key != "sort_all" and not re.fullmatch(r"(?:sort|desc)[0-9]+", key)
        }
        params = urlencode({**state, "sort": field, "desc": int(reverse), "page": 1})
        marker = " ▼" if sort == field and descending else " ▲" if sort == field else ""
        direction = "descending" if descending else "ascending"
        aria_sort = f" aria-sort='{direction}'" if sort == field else ""
        return f"<th scope='col'{aria_sort}><a href='/?{html.escape(params, quote=True)}'>{label}{marker}</a></th>"

    def row_actions(movie: Movie, index: int) -> str:
        if not csrf:
            return ""
        revision = f"<input type='hidden' name='revision' value='{row_revision(movie)}'>"
        checked = post_form(
            f"/edit/{movie.number}/checked",
            csrf,
            revision + f"<button>{'Uncheck' if movie.checked else 'Check'}</button>",
        )
        if movie.borrower:
            loan = post_form(
                f"/edit/{movie.number}/in", csrf, revision + "<button>Check in</button>"
            )
        else:
            loan = post_form(
                f"/edit/{movie.number}/out",
                csrf,
                revision
                + "<label>Borrower <input name='borrower' list='catalog-borrowers' required></label>"
                "<button>Check out</button>",
            )
        title = html.escape(shown_title(movie), quote=True)
        identity = group_id(row_groups[index])
        context = f"&amp;row_group={identity}" if identity else ""
        return (
            f"<td><a href='/edit/{movie.number}?{detail_query}{context}' aria-label='Edit {title}'>Edit</a>"
            f"<details class='row-actions'><summary>Actions<span class='sr-only'> for {title}</span></summary>"
            f"{checked}{loan}</details></td>"
        )

    def selection_control(movie: Movie) -> str:
        if not csrf or movie.number in shown_numbers:
            return ""
        return (
            f"<label><input type='checkbox' name='select_{movie.number}' value='{row_revision(movie)}' "
            f"form='batch-selection'> <span class='sr-only'>Select {html.escape(shown_title(movie))}</span></label>"
        )

    def drop_target(movie: Movie) -> str:
        if not csrf:
            return ""
        return (
            _preview_drop(movie, row_revision(movie))
            + (" data-checked" if movie.checked else "")
            + (" data-on-loan" if movie.borrower else "")
        )

    def row(movie: Movie, index: int) -> str:
        title = html.escape(shown_title(movie))
        anchor = movie_anchor(movie.number, index)
        focus = " autofocus" if start + index == target_index else ""
        if split_view:
            query = html.escape(urlencode({**catalog_state, "preview": movie.number}), quote=True)
            target = f"/?{query}#catalog-preview"
        else:
            target = f"/movie/{movie.number}?{detail_query}&amp;movie_view=template"
        current = (
            " aria-current='true'"
            if preview is not None
            and movie.number == preview.number
            and (bool(focus) if target_index is not None else movie.number not in shown_numbers)
            else ""
        )
        cells = {
            "number": str(movie.number),
            "title": (
                f"{selection_control(movie)}<a {anchor}href='{target}'{focus}{current}>{title}</a>{tag_note(movie)}"
            ),
        }
        shown_numbers.add(movie.number)
        others = (name for name in columns if name not in {"poster", *cells})
        cells.update(column_cells(movie, others, service.catalog.metadata))
        rendered = []
        for column in columns:
            if column == "poster":
                poster = (
                    f"<img class='poster-thumb' src='/poster/{movie.number}' alt='' loading='lazy'>"
                    if has_poster(movie)
                    else "<span class='poster-placeholder' aria-hidden='true'>—</span>"
                )
                rendered.append(f"<td class='poster-cell'>{poster}</td>")
            else:
                editable = cell_attributes(movie, column) if csrf else ""
                rendered.append(f"<td{editable}>{cells[column]}</td>")
        hidden_cover = " data-has-poster" if "poster" not in columns and has_poster(movie) else ""
        return f"<tr{tag_class(movie)}{drop_target(movie)}{hidden_cover}>{row_actions(movie, index)}{''.join(rendered)}</tr>"

    def card(movie: Movie, index: int) -> str:
        anchor = movie_anchor(movie.number, index)
        focus = " autofocus" if start + index == target_index else ""
        selection = selection_control(movie)
        shown_numbers.add(movie.number)
        poster = (
            f"<img src='/poster/{movie.number}' alt='' loading='lazy'>"
            if has_poster(movie)
            else "<span aria-hidden='true'>No poster</span>"
        )
        separator = " · " if movie.year and movie.director else ""
        status = f"Loaned to {html.escape(movie.borrower)}" if movie.borrower else "Available"
        return (
            f"<article{tag_class(movie, 'card')}{drop_target(movie)}>{selection}"
            f"<a {anchor}href='/movie/{movie.number}?{detail_query}&amp;movie_view=template'{focus}>"
            f"<div class='cover'>{poster}</div><h2>{html.escape(shown_title(movie))}{tag_note(movie)}</h2></a>"
            f"<p>{movie.year or ''}{separator}{html.escape(movie.director)}</p>"
            f"<p>{status}</p></article>"
        )

    span = len(columns) + bool(csrf)
    rows = cards = ""
    if layout != "Posters":
        rows = with_headings(
            [row(movie, index) for index, movie in enumerate(movies)],
            lambda name, parts: (
                f"</tbody><tbody><tr class='group-row'><th scope='rowgroup' colspan='{span}'>"
                f"{name}</th></tr>{''.join(parts)}"
            ),
        )
    else:
        cards = with_headings(
            [card(movie, index) for index, movie in enumerate(movies)],
            lambda name, parts: f"<h2 class='group-heading'>{name}</h2>{''.join(parts)}",
        )
    options = "".join(
        f"<option{' selected' if item == view else ''}>{item}</option>" for item in VIEW_FILTERS
    )
    sizes = "".join(
        f"<option{' selected' if item == page_size else ''}>{item}</option>"
        for item in (25, 50, 100, 250)
    )
    layouts = "".join(
        f"<option{' selected' if item == layout else ''}>{item}</option>"
        for item in ("Table", "Details", "Posters", "HTML", "Poster")
    )
    previous = page_link(page - 1, "← Previous") if page > 1 else ""
    following = page_link(page + 1, "Next →") if page < total_pages else ""
    searchable = dict(SEARCH_FIELDS)
    searchable["Media label"] = "media_label"
    if field is not None and field not in searchable.values():
        searchable[field.replace("_", " ").capitalize()] = field
    field_options = "".join(
        f"<option value='{html.escape(key or '', quote=True)}'{' selected' if key == field else ''}>"
        f"{html.shown(label)}</option>"
        for label, key in searchable.items()
    )
    borrower_options = "".join(
        f"<option value='{html.escape(name, quote=True)}'>" for name in borrower_names
    )
    borrower_list = (
        f"<datalist id='catalog-borrowers'>{borrower_options}</datalist>" if csrf else ""
    )
    action_heading = "<th scope='col'>Actions</th>" if csrf else ""
    headings = "".join(
        "<th scope='col'>Poster</th>"
        if name == "poster"
        else f"<th scope='col'>{html.escape(custom[name])}</th>"
        if name in custom
        else heading(name, CATALOG_COLUMNS[name])
        for name in columns
    )
    reorder_hint = html.shown(
        "Drag a heading or use Alt + Left or Right on its divider to move a column."
    )
    column_sizes = (
        f"<colgroup data-columns='{','.join(columns)}' data-state='{detail_query}' "
        f"data-reorder='{reorder_hint}'>"
        + ("<col class='actions-column'>" if csrf else "")
        + "".join(
            f"<col style='width:{sizes_by_column[key]}px'>" if key in sizes_by_column else "<col>"
            for key in columns
        )
        + "</colgroup>"
    )
    column_controls = column_boxes(columns, custom)
    # Only filters create a separate selection. The group value already encodes
    # the field and the options that determine membership.
    filters = ("q", "field", "whole_field", "reverse", "view", "expression", "group_value")
    selection_filter = urlencode({k: catalog_state[k] for k in filters if k in catalog_state})
    scope = hashlib.sha256((csrf + str(service.path) + selection_filter).encode()).hexdigest()
    if csrf and closed:
        for index, item in enumerate(grouped.groups[start : start + page_size]):
            remember_subset(f"group{index}", list(item.movies))
    select_all = (
        f"<button type='button' id='select-all'>Select all {total_results} matches</button>"
        "<button type='button' id='invert-matches'>Invert matches</button>"
        if selection_data and total_pages > 1
        else web_batch.all_matches(service, csrf, all_matches, urlencode(catalog_state))
    )
    batch = (
        post_form(
            "/manage/selection",
            csrf,
            f"<input type='hidden' name='catalog_query' value='{detail_query}'>"
            f"<output id='selection-count'>0 selected (limit {web_batch.MAX_MATCHES})</output>"
            "<button name='action' value='batch_edit'>Edit selection fields</button>"
            "<button name='action' value='clean'>Clean Selection</button>"
            "<button name='action' value='duplicate'>Duplicate selection</button>"
            "<button name='action' value='check'>Check selection</button>"
            "<button name='action' value='uncheck'>Uncheck selection</button>"
            "<button name='action' value='pictures'>Assign pictures</button>"
            "<button name='action' value='manage_pictures'>Manage pictures</button>"
            "<button name='action' value='loan'>Check out selection</button>"
            "<button name='action' value='checkin'>Check in selection</button>"
            "<button name='action' value='stats'>Selection statistics</button>"
            "<button name='action' value='remove'>Remove selection</button>"
            "<button name='action' value='export'>Export selection</button>"
            "<button name='action' value='report'>Print selection</button>"
            "<button name='action' value='nfo'>Export NFO</button>"
            "<details><summary>Bulk field edit</summary><label>Field <select name='bulk_field'>"
            "<option value='category'>Category</option><option value='country'>Country</option>"
            "<option value='director'>Director</option><option value='languages'>Languages</option>"
            "<option value='producer'>Producer</option><option value='media_type'>Media type</option>"
            "<option value='source'>Source</option><option value='certification'>Certification</option>"
            "<option value='comments'>Comments</option>"
            "<option value='date_watched'>Date watched</option>"
            "<option value='color_tag'>Color tag</option></select></label>"
            "<label>Replacement <input name='bulk_value' maxlength='1024'></label>"
            "<button name='action' value='bulk'>Apply to selected movies</button></details>"
            + (
                f"<button name='action' value='script'>Run script on selection</button> (up to {MAX_BATCH_MOVIES})"
                f" · <a class='row-link' href='/manage/scripts?{shown_scope}'>Run script on shown movies</a>"
                if scripts_enabled
                else ""
            ),
            attributes=f"id='batch-selection' data-key='{scope}' data-version='{form_revision(service.file_revision)}' data-matches='{selection_data}' data-subsets='{html.escape(json.dumps(subsets))}' data-extra='{html.escape(json.dumps(revisions)) if not selection_data else ''}' data-max='{web_batch.MAX_MATCHES}' data-scripts='{MAX_BATCH_MOVIES}'",
        )
        if csrf and (movies or (closed and grouped.groups))
        else ""
    )
    if batch:
        batch = (
            "<div class='selection-panel' style='display:flex;align-items:center;flex-wrap:wrap;gap:.4rem 1rem'>"
            "<div id='selection-tools' hidden style='display:flex;align-items:center;flex-wrap:wrap;gap:.4rem'>"
            "<label style='display:flex;align-items:center;min-height:44px;gap:.3rem;cursor:pointer'>"
            "<input type='checkbox' id='select-page' style='width:22px;height:22px'> Select page</label>"
            "<button type='button' id='invert-page'>Invert page</button>"
            "<select id='selection-by' aria-label='Select movies'><option value=''>Select movies</option>"
            "<option value='checked'>Select Checked</option><option value='unchecked'>Select Unchecked</option>"
            + ("<option value='group'>Select Whole Group</option>" if grouped.name else "")
            + "</select>"
            + f"{select_all}<button type='button' id='clear-selection'>Select none</button></div>"
            "<details style='min-width:0;max-width:100%'><summary>Batch actions · "
            "<span id='batch-count' aria-live='polite'>0 selected</span><span id='batch-hidden'></span></summary>"
            + batch
            + "</details></div>"
        )
    sort_controls = []
    for index, (current, reverse_key) in enumerate(
        [(sort, descending), *secondary_sort, ("", False), ("", False), ("", False), ("", False)][
            : max(5, 1 + len(secondary_sort))
        ]
    ):
        suffix = str(index + 1) if index else ""
        fields = "".join(
            f"<option value='{name}'{' selected' if name == current else ''}>{html.shown(label)}</option>"
            for name, label in available_sort.items()
        )
        empty_option = "<option value=''>None</option>" if index else ""
        sort_controls.append(
            f"<label>{'Then by' if index else 'Sort by'} "
            f"<select name='sort{suffix}'>{empty_option}{fields}</select></label>"
            f"<label><input type='checkbox' name='desc{suffix}' value='1'"
            f"{' checked' if reverse_key else ''}> Descending{' (level ' + str(index + 1) + ')' if index else ''}</label>"
        )
    # Reveal active search constraints without expanding all the display settings.
    show_more = bool(field or whole_field or reverse or expression)
    secondary_controls = "".join(
        f"<div class='sort-priority'>{pair}</div>" for pair in sort_controls[1:]
    )
    filtered = query or field or whole_field or reverse or view != "All" or expression or group
    display_state = {
        key: value
        for key, value in catalog_state.items()
        if key in {"size", "layout", "columns", "widths"} or key.startswith(("sort", "desc"))
    }
    reset_url = html.escape(urlencode(display_state), quote=True)
    clear_filters = f"<a href='/?{reset_url}'>Clear filters</a>" if filtered else ""
    empty = ""
    if closed and grouped.groups:
        empty = "<ul class='group-list'>" + "".join(
            f"<li>{grouped.heading(item, group_link)}</li>"
            for item in grouped.groups[start : start + page_size]
        )
        empty += "</ul>"
    elif not movies:
        empty = (
            "<p class='catalog-empty'>No movies match these filters. "
            "Change the search or clear filters to see all movies.</p>"
            if len(service.catalog)
            else "<p class='catalog-empty'>This catalog has no movies yet.</p>"
        )
    table = (
        "<div class='table-scroll' tabindex='0' role='region' aria-label='Scrollable movie table'>"
        f"<table><caption class='sr-only'>Movie catalog</caption>{column_sizes}<thead><tr>{action_heading}{headings}"
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
    )
    results = (
        table
        if layout != "Posters"
        else f"<section class='poster-grid' aria-label='Movie posters'>{cards}</section>"
    )
    if preview is not None:
        panel = _preview_panel(
            service,
            preview,
            layout,
            movie_template,
            detail_query,
            bool(csrf),
            has_poster(preview) if layout != "HTML" else False,
            drop_target(preview),
        )
        results = f"<div class='catalog-split'>{table}{panel}</div>"
    last = min(start + page_size, total_rows)
    shown = f"{start + 1 if total_rows else 0}–{last}"
    showing = f"Showing {shown} of {total_results}"
    if grouped.headed:
        kind = "groups" if closed else "rows"
        showing = f"Showing {kind} {shown} of {total_rows}, {total_results}"
    history = ""
    if csrf:
        for action, available, label in (
            ("undo", service.can_undo, "Undo"),
            ("redo", service.can_redo, "Redo"),
        ):
            if available:
                history += post_form(
                    f"/manage/{action}",
                    csrf,
                    file_mark(service.file_revision)
                    + f"<input type='hidden' name='catalog_return' value='{detail_query}'>"
                    + (history_controls or {}).get(action, "")
                    + f"<button>{label}</button>",
                )
    body = f"""
<a href='#results' class='skip-results'>Skip to results</a>
{_app_header(service.path.name, detail_query, hidden_nav, editor_links, offline=offline, tools=bool(editor_tools))}
{file_commands}
<div class='command-bar'>{history}</div>
<div class='catalog-workspace' data-catalog='{hashlib.sha256(str(service.path).encode()).hexdigest()[:24]}-{int(bool(csrf))}'>{editor_tools}<main id='catalog-keyboard' tabindex='0' aria-label='Movie catalog'{"" if search_enabled else " data-no-sites"}>{running_jobs}<form class='catalog-filters' role='search'><label class='catalog-search'>Search <input name='q' maxlength='{QUERY_LIMIT}' value='{html.escape(query, quote=True)}'></label>
<label><span id='filter-view'>View</span> <select name='view' aria-labelledby='filter-view'>{options}</select></label><label><span id='filter-layout'>Layout</span> <select name='layout' aria-labelledby='filter-layout'>{layouts}</select></label>
{sort_controls[0]}
{field_picker(service.catalog.metadata, grouped.name)}{group_picker}
<button>Apply filters</button>{clear_filters}
<button name='navigation' value='random'>Random movie</button>
<button hidden type='button' id='scan-barcode'>Scan barcode</button><span id='scan-status' role='status'></span>
<details class='catalog-more-filters'{" open" if show_more else ""}><summary>More filters</summary><div>
<label><span id='filter-field'>Search in</span> <select name='field' aria-labelledby='filter-field'>{field_options}</select></label>
<label><input type='checkbox' name='whole_field' value='1'{" checked" if whole_field else ""}> Whole field only</label>
<label><input type='checkbox' name='reverse' value='1'{" checked" if reverse else ""}> Exclude matches</label>
<label><span id='filter-size'>Rows</span> <select name='size' aria-labelledby='filter-size'>{sizes}</select></label></div>
<div><label class='catalog-search'>Advanced search
<input name='expression' maxlength='{LENGTH_LIMIT}' value='{html.escape(expression, quote=True)}'></label>{search_help(service.catalog.metadata)}</div>
<div><label>Movie number <input type='number' name='jump' min='1'></label>
<button name='navigation' value='jump'>Go to movie</button></div>
<details class='catalog-more-filters' id='sort-priorities' data-max='{len(SORT_LEVELS)}'><summary>Sort by Several Fields…</summary>
<label><input name='sort_all' type='checkbox' value='1'{" checked" if sort_all else ""}> Add all fields</label>
<button type='button' id='clear-sort' hidden>Remove all</button>{secondary_controls}</details>
{option_controls(grouped.options)}
<details class='catalog-more-filters'><summary>Table columns</summary>
<fieldset data-column-search='{html.shown("Search columns")}'><legend class='sr-only'>Table columns</legend><input type='hidden' name='choose_columns' value='1'>
{column_controls}<label>Order <input name='order' value='{",".join(columns)}'></label>
<label>Widths in pixels <input name='widths' placeholder='title:300,year:80' value='{html.escape(widths, quote=True)}'></label></fieldset>
</details></details></form>
{saved_filters(filter_scope)}{recent_menu if csrf else ""}
{query_error}
{_reload_notice(reload_error)}{_outside_notice(len(outside)) if csrf else ""}{borrower_list}
<p class='catalog-count' id='results' tabindex='-1' role='status'>{showing} matching movie(s); {len(service.catalog)} total</p>
{batch}
{empty or results}<nav class='catalog-pager' data-page='{page}' data-pages='{total_pages}' data-state='{detail_query}' aria-label='Catalog pages'>{previous}<span>Page {page} of {total_pages}</span>{following}</nav><p><a href='/shortcuts'>Keyboard shortcuts</a> · <a href='/about'>About</a></p></main></div>{drop_dialog(csrf, detail_query, drop_storage) if csrf else ""}"""
    return _page("Catalog", body)


def _catalog_query_values(query_string: str) -> dict[str, str]:
    params = parse_qs(query_string, keep_blank_values=True)
    values = {key: params[key][0] for key in CATALOG_QUERY_KEYS if key in params}
    if params.get("choose_columns") == ["1"]:
        values["columns"] = ",".join(catalog_columns(params))
    return values


def _catalog_back_link(query_string: str) -> str:
    query = urlencode(_catalog_query_values(query_string))
    return f"/?{html.escape(query, quote=True)}" if query else "/"


def _movie_card(service: CatalogService, movie: Movie, source: str) -> str:
    if source:
        try:
            return preview_template(
                service.catalog,
                movie,
                source,
                served=lambda item, extra: _serves_picture(service, item, extra),
                source_name=service.path.name,
            )
        except ValueError:
            return ""
    if any((movie.year, movie.director, movie.category, movie.description, movie.actors)):
        return html.raw(render_movie_card(movie))
    return ""


def _preview_drop(movie: Movie, revision: str) -> str:
    title = html.escape(f"#{movie.number} {shown_title(movie)}", quote=True)
    return (
        f" data-drop-number='{movie.number}' data-drop-revision='{revision}'"
        f" data-drop-title='{title}'"
    )


def _media_fields(movie: Movie) -> tuple[tuple[str, object], ...]:
    return (
        ("Media label", movie.media_label),
        ("Media type", movie.media_type),
        ("Media count", movie.media_count),
        ("Source", movie.source),
        ("Languages", movie.languages),
        ("Subtitles", movie.subtitles),
        ("Video format", movie.video_format),
        ("Video bitrate", movie.video_bitrate),
        ("Audio format", movie.audio_format),
        ("Audio bitrate", movie.audio_bitrate),
        ("Resolution", movie.resolution),
        ("Framerate", movie.framerate),
        ("File size", movie.file_size),
    )


def _preview_panel(
    service: CatalogService,
    movie: Movie,
    layout: str,
    template: str,
    query: str,
    editable: bool,
    has_poster: bool,
    drop: str,
) -> str:
    """Use the same panel for the initial page and subsequent row changes."""
    if layout == "Poster":
        name = html.escape(shown_title(movie), quote=True)
        content = (
            f"<img class='poster-focus' src='/poster/{movie.number}' alt='{name}'>"
            if has_poster
            else "<p>No poster assigned</p>"
        ) + f"<h2>{name}</h2>"
    elif layout == "HTML":
        content = _movie_card(service, movie, template) or html.raw(render_movie_card(movie))
    else:
        name = html.escape(shown_title(movie))
        poster = (
            f"<img src='/poster/{movie.number}' alt='Poster for {html.escape(shown_title(movie), quote=True)}'>"
            if has_poster
            else ""
        )

        def section(
            key: str, heading: str, fields: tuple[tuple[str, object], ...], cover: str = ""
        ) -> str:
            values = "".join(
                f"<dt>{label}</dt><dd>{html.escape(str(value))}</dd>"
                for label, value in fields
                if value or value == 0
            )
            if not values and key != "general":
                return ""
            return (
                f"<section data-section='{key}'><h3>{html.shown(heading)}</h3>"
                f"{cover}<dl>{values}</dl></section>"
            )

        content = (
            f"<h2>{name}</h2>"
            + section(
                "general",
                "General information",
                (
                    ("Original title", movie.original_title),
                    ("Translated title", movie.translated_title),
                    ("Year", movie.year),
                    ("Director", movie.director),
                    ("Category", movie.category),
                    ("Length", movie.length),
                    ("Rating", shown_rating(movie)),
                    ("User rating", movie.user_rating),
                    ("Country", movie.country),
                    ("Certification", movie.certification),
                    ("Borrower", movie.borrower),
                    ("Description", movie.description),
                    ("Comments", movie.comments),
                ),
                poster,
            )
            + section(
                "credits",
                "Cast and crew",
                (
                    ("Director", movie.director),
                    ("Producer", movie.producer),
                    ("Writer", movie.writer),
                    ("Composer", movie.composer),
                    ("Actors", movie.actors),
                ),
            )
            + section("media", "Media details", _media_fields(movie))
        )
        custom = shown_custom_fields(movie, service.catalog.metadata)
        fields_html = "".join(
            f"<dt>{html.escape(field.label)}</dt><dd>{html.escape(field.value) or '—'}</dd>"
            for field in custom
        )
        custom_actions = extras_actions = ""
        if editable:
            if custom:
                custom_actions = f"<a href='/edit/{movie.number}?{query}#custom-fields'>Edit custom fields</a> · "
            custom_actions += "<a href='/manage/custom-fields'>Custom Field Definitions</a>"
            extras_actions = (
                f"<a href='/edit/{movie.number}/extras'>Manage Extras</a> · "
                f"<a href='/edit/{movie.number}/extras#add-extra'>Add extra</a>"
            )
            extras_actions += web_extra_values.values_link(movie, service.catalog.metadata)
        extras = movie_extras(
            movie, stored_movie(service, movie), _pictures(service), editor=editable
        ).removeprefix("<h2>Extras</h2>")
        content += (
            "<section data-section='custom'><h3>Custom Fields</h3>"
            + custom_actions
            + (f"<dl>{fields_html}</dl>" if fields_html else "<p>No custom fields.</p>")
            + "</section><section data-section='extras'><h3>Extras</h3>"
            + extras_actions
            + (extras or "<p>No Extras for this movie.</p>")
            + "</section>"
        )
    edit = f" · <a href='/edit/{movie.number}?{query}'>Edit movie</a>" if editable else ""
    return (
        f"<section id='catalog-preview' class='catalog-preview' tabindex='-1'"
        f" aria-live='polite' data-number='{movie.number}'{drop}>"
        f"<p><a href='/movie/{movie.number}?{query}'>Open full details</a>{edit}</p>"
        f"{content}</section>"
    )


def _movie_navigation(
    service: CatalogService,
    number: int,
    query: dict[str, str],
    template: bool,
    *,
    editor: bool = False,
    hidden_groups: frozenset[str] = frozenset(),
    play: str = "",
) -> str:
    """Follow the catalog's result order and retain the page of each destination."""
    try:
        size = int(query.get("size", "100"))
        if size not in PAGE_SIZES or len(query.get("q", "")) > QUERY_LIMIT:
            return ""
        sort = query.get("sort", "number")
        descending = query.get("desc") == "1"
        movies = _ordered_movies(
            service.catalog,
            query=query.get("q", ""),
            field=query.get("field") or None,
            whole_field=query.get("whole_field") == "1",
            reverse=query.get("reverse") == "1",
            view=query.get("view", "All"),
            sort=sort,
            descending=descending,
        )
        movies = search_movies(
            movies,
            query.get("expression", ""),
            service.catalog.metadata,
            catalog_name=service.path.stem,
        )
        secondary = [
            (key, query.get(f"desc{level}") == "1")
            for level in SORT_LEVELS
            if (key := query.get(f"sort{level}"))
        ]
        if query.get("sort_all") == "1":
            secondary.extend(_remaining_sort(sort, tuple(secondary)))
        if secondary:
            known = {**SORT_LABELS, **custom_columns(service.catalog.metadata)}
            if any(name not in known for name, _ in secondary):
                return ""
            movies = sort_by_keys(
                movies, service.catalog.metadata, [(sort, descending), *secondary]
            )
        grouped = group_view(
            service,
            movies,
            query.get("group", ""),
            query.get("group_value", ""),
            read_group_options(query),
        )
    except ValueError:
        # A stale filter must not stop a direct link from opening the movie.
        return ""
    if grouped.selected is not None:
        movies = list(grouped.selected.movies)
    if grouped.headed and grouped.options.collapsed:
        return ""

    # Retain row positions for pagination even when a group is hidden. In
    # the editor, start at the actual occurrence the collector is editing.
    positions: list[tuple[int, int, str]] = []
    seen: set[int] = set()
    offset = 0

    def append_group(items: list[Movie], identity: str) -> None:
        nonlocal offset
        if identity not in hidden_groups:
            for index, item in enumerate(items, offset):
                if editor or item.number not in seen:
                    positions.append((item.number, index // size + 1, identity))
                    seen.add(item.number)
        offset += len(items)

    if grouped.headed:
        for item_group in grouped.groups:
            append_group(
                list(item_group.movies),
                hashlib.sha256(grouped.value(item_group).encode()).hexdigest()[:24],
            )
    else:
        append_group(movies, "")
    if number not in seen:
        return ""
    occurrence = query.get("row_group") if editor else None
    current = next(i for i, row in enumerate(positions) if row[0] == number)
    if occurrence:
        current = next(
            (i for i, row in enumerate(positions) if row[0] == number and row[2] == occurrence),
            current,
        )
    links = []
    for step, rel, label in ((-1, "prev", "Previous Movie"), (1, "next", "Next Movie")):
        if step == 1 and play:
            links.append(play)
        index = current + step
        while 0 <= index < len(positions) and positions[index][0] == number:
            index += step
        if 0 <= index < len(positions):
            target, page, identity = positions[index]
            values = {**query, "page": str(page)}
            if editor and identity:
                values["row_group"] = identity
            if values.get("layout") in {"HTML", "Details", "Poster"} or "preview" in values:
                values["preview"] = str(target)
            if template:
                values["movie_view"] = "template"
            href = html.escape(urlencode(values), quote=True)
            route = f"/edit/{target}" if editor else f"/movie/{target}"
            links.append(f"<a rel='{rel}' href='{route}?{href}'>{label}</a>")
    if not links:
        return ""
    attributes = " class='editor-traversal'" if editor else ""
    return f"<nav{attributes}>" + "".join(links) + "</nav>"


def render_movie(
    service: CatalogService,
    movie: Movie,
    *,
    app_header: str = "",
    catalog_query: str = "",
    movie_template: str = "",
    editor: str = "",
    search_sites: tuple[SearchSite, ...] = DEFAULT_SITES,
) -> str:
    """Render one movie using the desktop details/poster vocabulary."""
    back = f"{_catalog_back_link(catalog_query)}#movie-{movie.number}"
    pictures = _pictures(service)
    stored = stored_movie(service, movie)
    fields = (
        ("Number", movie.number),
        ("Original title", movie.original_title),
        ("Translated title", movie.translated_title),
        ("Director", movie.director),
        ("Producer", movie.producer),
        ("Country", movie.country),
        ("Category", movie.category),
        ("Year", movie.year),
        ("Length", movie.length),
        ("Rating", shown_rating(movie)),
        ("Date", movie.date),
        ("Borrower", movie.borrower),
        *_media_fields(movie),
        ("User rating", movie.user_rating),
        ("Color tag", tag_name(movie)),
        ("File path", movie.file_path or movie.extras.get("native_file_path", "")),
        ("Actors", movie.actors),
        ("Description", movie.description),
        ("Comments", movie.comments),
    )
    details = "".join(
        f"<dt>{label}</dt>"
        f"<dd>{html.shown(value) if label == 'Color tag' else html.escape(str(value))}</dd>"
        for label, value in fields
        if value
    )
    query = _catalog_query_values(catalog_query)
    card = ""
    template = parse_qs(catalog_query).get("movie_view") == ["template"]
    suffix = "?" + html.escape(urlencode(query), quote=True) if query else ""
    edit_url = f"/edit/{movie.number}{suffix}" if editor else ""
    player = local_media(movie, detail=True, edit_url=edit_url)
    play = (
        "<button type='button' hidden id='play-movie' aria-haspopup='dialog'>Play</button>"
        if player
        else ""
    )
    navigation = _movie_navigation(service, movie.number, query, template, play=play) or play
    if template:
        card = _movie_card(service, movie, movie_template)
    details = f"<dl>{details}</dl>"
    custom = shown_custom_fields(movie, service.catalog.metadata)
    if custom:
        values = "".join(
            f"<dt>{html.escape(field.label)}</dt><dd>{html.escape(field.value) or '—'}</dd>"
            for field in custom
        )
        details += f"<h2>Custom Fields</h2><dl>{values}</dl>"
    details += movie_extras(movie, stored, pictures, editor=bool(editor))
    if card:
        if movie_template:
            details = (
                "<details><summary>More movie fields and Extras</summary>" + details + "</details>"
            )
        details = card + details
        switch_label = "Full details"
    else:
        query["movie_view"] = "template"
        switch_label = "HTML movie card"
    view_url = html.escape(urlencode(query), quote=True)
    view_link = f"<p><a href='/movie/{movie.number}?{view_url}'>{switch_label}</a></p>"
    poster = pictures.source(stored)
    missing = html.shown(OUTSIDE) if editor and pictures.refuses(stored) else "No poster assigned"
    image = (
        f"<img src='/poster/{movie.number}' alt='Poster for {html.escape(shown_title(movie), quote=True)}'>"
        if poster
        else f"<p>{missing}</p>"
    )
    link = ""
    raw_url = movie.url.strip()
    imdb_id = imdb_id_from_url(raw_url)
    if imdb_id:
        canonical = f"https://www.imdb.com/title/{imdb_id}/"
        link = f"<p><a id='movie-url' href='{html.escape(canonical, quote=True)}' rel='noopener noreferrer'>Open on IMDb ({html.escape(imdb_id)})</a></p>"
    else:
        parsed = urlparse(raw_url)
        if parsed.scheme.casefold() in {"http", "https"} and parsed.netloc:
            link = f"<p><a id='movie-url' href='{html.escape(raw_url, quote=True)}' rel='noopener noreferrer'>Open movie URL</a></p>"
    return _page(
        html.Value(shown_title(movie)),
        f"{app_header}<header><a href='{back}'>← Catalog</a><h1>{html.escape(shown_title(movie))}</h1>{editor}</header><main class='details'>{image}<section>{navigation}{view_link}{player}{details}{link}{search_list(search_sites, movie, service.catalog.metadata)}</section></main>",
    )


def _pictures(service: CatalogService) -> PictureAccess:
    return PictureAccess(service.path, service.picture_folders)


def _serves_picture(service: CatalogService, movie: Movie, extra: int) -> bool:
    """Return whether /poster/N, or /poster/N/extra/M, answers with a picture."""
    try:
        if extra:
            picture = extra_poster(movie, supplementary_rows(movie)[extra - 1], _pictures(service))
            if picture is None:
                return False
            movie = picture
        poster_response(service, movie)
    except (IndexError, OSError, ValueError):
        return False
    return True


def poster_response(service: CatalogService, movie: Movie) -> tuple[bytes, str]:
    """Return a verified, bounded poster payload and its detected MIME type."""
    embedded = movie.extras.get("native_picture_base64")
    if isinstance(embedded, str) and len(embedded) > ((MAX_POSTER_BYTES + 2) // 3) * 4:
        raise ValueError("poster exceeds the web size limit")
    source = _pictures(service).source(movie)
    if source is None:
        raise FileNotFoundError("movie has no readable poster")

    kind, value = source
    if kind == "data":
        try:
            data = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("poster contains invalid base64 data") from error
    else:
        path = Path(value)
        if path.stat().st_size > MAX_POSTER_BYTES:
            raise ValueError("poster exceeds the web size limit")
        data = path.read_bytes()

    if len(data) > MAX_POSTER_BYTES:
        raise ValueError("poster exceeds the web size limit")
    return data, checked_image(data, MAX_POSTER_PIXELS)


def _catalog_summary(catalog: Catalog) -> dict[str, object]:
    metadata = catalog.metadata
    native = metadata.get("native")
    xml = metadata.get("amc_xml")
    properties = {
        **(native if isinstance(native, dict) else {}),
        **(xml if isinstance(xml, dict) else {}),
        **metadata,
    }
    fields = properties.get("custom_fields", [])
    owner = properties.get("owner")
    description = properties.get("description")
    return {
        "movie_count": len(catalog),
        "owner": owner if isinstance(owner, str) else "",
        "description": description if isinstance(description, str) else "",
        "custom_fields": [field for field in fields if isinstance(field, dict)]
        if isinstance(fields, list)
        else [],
    }


def _catalog_statistics(catalog: Catalog) -> dict[str, object]:
    result: dict[str, object] = dict(catalog.statistics())
    for label, field in (
        ("top_directors", "director"),
        ("top_genres", "category"),
        ("top_countries", "country"),
    ):
        counts = Counter(getattr(movie, field).strip() for movie in catalog)
        counts.pop("", None)
        result[label] = [
            {"name": name, "count": count}
            for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:10]
        ]
    ratings = Counter(movie.rating for movie in catalog if movie.rating is not None)
    result["rating_distribution"] = [
        {"rating": rating, "count": count} for rating, count in sorted(ratings.items())
    ]
    return result


def render_statistics(
    catalog: Catalog,
    *,
    app_header: str = "",
    catalog_query: str = "",
    reload_error: str | None = None,
    form: Mapping[str, str] | None = None,
    source: str = "",
) -> str:
    """Render the aggregates of the statistics API, and a chart of one field."""
    form = form or {}
    query_values = _catalog_query_values(catalog_query)
    vintage = statistics_field(catalog, form) == "star_vintage"
    if vintage and not form.get("chart"):
        form = {**form, "by": "star_vintage", "chart": "bars"}
    options = statistics_form(catalog, form, query_values)
    tabs = statistics_tabs(form, query_values, vintage)
    if vintage:
        content = statistics_chart(catalog, form, query_values, source, options=options)
    else:
        totals, tables = _statistics_summary(catalog)
        content = options + totals + statistics_chart(catalog, form, query_values, source) + tables
    return _page(
        "Statistics",
        f"{app_header}<header><a href='{_catalog_back_link(catalog_query)}'>← Catalog</a><h1>Catalog statistics</h1></header><main>{_reload_notice(reload_error)}"
        f"{tabs}{content}</main>",
    )


def _statistics_summary(catalog: Catalog) -> tuple[str, str]:
    stats = _catalog_statistics(catalog)
    labels = (
        ("Movies", "movies"),
        ("Checked", "checked"),
        ("Total minutes", "total_length"),
        ("Average rating", "average_rating"),
        ("Earliest year", "earliest_year"),
        ("Latest year", "latest_year"),
    )
    average = stats["average_rating"]
    if isinstance(average, float):
        stats["average_rating"] = f"{average:.2f}"
    summary = "".join(
        f"<div><dt>{label}</dt><dd>{stats[key] if stats[key] is not None else '—'}</dd></div>"
        for label, key in labels
    )
    sections = []
    for label, key, column in (
        ("Top directors", "top_directors", "name"),
        ("Top categories", "top_genres", "name"),
        ("Top countries", "top_countries", "name"),
        ("Rating distribution", "rating_distribution", "rating"),
    ):
        data = cast(list[dict[str, object]], stats[key])
        rows = "".join(
            f"<tr><th scope='row'>{html.escape(str(row[column]))}</th><td>{row['count']}</td></tr>"
            for row in data
        )
        table = (
            f"<table><caption class='sr-only'>{label}</caption>"
            f"<thead><tr><th scope='col'>{column.title()}</th><th scope='col'>Movies</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            if rows
            else "<p>No data</p>"
        )
        sections.append(f"<section><h2>{label}</h2>{table}</section>")
    totals = f"<dl class='stat-summary'>{summary}{extra_figures(catalog)}</dl>"
    tables = (
        "<p>The tables below count the whole text of each field.</p>"
        f"<div class='stat-tables'>{''.join(sections)}</div>"
    )
    return totals, tables


def render_loan_history(
    service: CatalogService,
    *,
    app_header: str = "",
    catalog_query: str = "",
    page: int = 1,
    reload_error: str | None = None,
) -> str:
    """Render a bounded, newest-first page of retained loan events."""
    if page < 1:
        raise ValueError("history page must be positive")
    events = service.loan_history()
    total_pages = max(1, (len(events) + HISTORY_PAGE_SIZE - 1) // HISTORY_PAGE_SIZE)
    page = min(page, total_pages)
    start = (page - 1) * HISTORY_PAGE_SIZE
    visible = events[max(0, len(events) - start - HISTORY_PAGE_SIZE) : len(events) - start]
    query_values = _catalog_query_values(catalog_query)

    def history_link(target: int, label: str) -> str:
        query = urlencode({**query_values, "history_page": target})
        return f"<a href='/loan-history?{html.escape(query, quote=True)}'>{label}</a>"

    rows = []
    for event in reversed(visible):
        cells = (
            event.timestamp,
            "Checked out" if event.action == "out" else "Checked in",
            str(event.movie_number),
            event.title,
            event.borrower,
        )
        shown = [
            html.shown(value) if index == 1 else html.escape(value)
            for index, value in enumerate(cells)
        ]
        rows.append("<tr>" + "".join(f"<td>{value}</td>" for value in shown) + "</tr>")
    content = "<p>No loan history has been recorded.</p>"
    if rows:
        headings = "".join(
            f"<th scope='col'>{label}</th>"
            for label in ("Date and time", "Action", "Movie #", "Movie", "Borrower")
        )
        previous = history_link(page - 1, "← Previous") if page > 1 else ""
        following = history_link(page + 1, "Next →") if page < total_pages else ""
        content = (
            f"<p>Showing {start + 1}–{start + len(visible)} of {len(events)} events</p>"
            "<div class='table-scroll'><table><caption class='sr-only'>Loan history</caption>"
            f"<thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
            f"<nav aria-label='Loan history pages'>{previous}<span>Page {page} of {total_pages}</span>"
            f"{following}</nav>"
        )
    return _page(
        "Loan history",
        f"{app_header}<header><a href='{_catalog_back_link(catalog_query)}'>← Catalog</a><h1>Loan history</h1></header><main>"
        f"{_reload_notice(reload_error)}<p><a href='/loan-history.tsv'>Download TSV</a></p>{content}</main>",
    )


def _search_options(params: dict[str, list[str]]) -> tuple[str | None, bool, bool]:
    field = params.get("field", [""])[0] or None
    whole_field = params.get("whole_field", ["0"])[0]
    reverse = params.get("reverse", ["0"])[0]
    if whole_field not in {"0", "1"} or reverse not in {"0", "1"}:
        raise ValueError("whole_field and reverse must be 0 or 1")
    return field, whole_field == "1", reverse == "1"


def _movie_list(catalog: Catalog, query_string: str, catalog_name: str = "") -> dict[str, object]:
    params = parse_qs(query_string, keep_blank_values=True)
    query = params.get("q", [""])[0]
    page = int(params.get("page", ["1"])[0])
    size = int(params.get("size", ["100"])[0])
    direction = params.get("desc", ["0"])[0]
    field, whole_field, reverse = _search_options(params)
    if (
        len(query) > QUERY_LIMIT
        or page < 1
        or size not in PAGE_SIZES
        or direction not in {"0", "1"}
    ):
        raise ValueError("invalid search, pagination or sort direction")
    movies = _ordered_movies(
        catalog,
        query=query,
        view=params.get("view", ["All"])[0],
        sort=params.get("sort", ["number"])[0],
        descending=direction == "1",
        field=field,
        whole_field=whole_field,
        reverse=reverse,
    )
    movies = search_movies(
        movies, params.get("expression", [""])[0], catalog.metadata, catalog_name=catalog_name
    )
    start = (page - 1) * size
    return {
        "page": page,
        "size": size,
        "total": len(movies),
        "movies": [
            {field: getattr(movie, field) for field in MOVIE_LIST_FIELDS}
            for movie in movies[start : start + size]
        ],
    }


def _movie_detail(movie: Movie) -> dict[str, object]:
    data = movie.to_dict()
    extras = data["extras"]
    embedded = bool(extras.pop("native_picture_base64", None))
    records = extras.get("native_supplementary_records")
    if isinstance(records, list):
        for record in records:
            if isinstance(record, dict):
                record.pop("picture_base64", None)
    data["picture_info"] = {
        "embedded": embedded,
        "url": f"/api/v1/movies/{movie.number}/picture" if embedded or movie.picture else None,
    }
    return data


def _page(title: str, body: str) -> str:
    return html.finish(f"""<!doctype html><html lang='{html.language()}'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><link rel='manifest' href='/manifest.webmanifest'><link rel='icon' type='image/png' href='/favicon.png'><title>AMC Python - {html.shown(title)}</title><style>
:root{{--accent:#234f78;--line:#c8d2dc;--paper:#fff;--bg:#edf1f5}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);font:16px system-ui;color:#17212b}}header,main{{max-width:1100px;margin:auto;padding:1rem}}header{{background:var(--accent);color:white}}header a{{color:white}}form{{display:flex;gap:1rem;align-items:end;flex-wrap:wrap}}input,select,button{{font:inherit;padding:.5rem}}.warning{{padding:.75rem;border-left:5px solid #a33;background:#fff0f0}}.table-scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;background:var(--paper)}}th,td{{padding:.65rem;border:1px solid var(--line);text-align:left}}th{{background:#dce6ef}}th a{{color:#17212b}}tbody tr:hover{{background:#f4f8fb}}.poster-cell{{width:76px;text-align:center;padding:.3rem}}.poster-thumb{{display:block;width:56px;height:78px;object-fit:cover;margin:auto;background:#dce6ef}}.poster-placeholder{{display:grid;place-items:center;width:56px;height:78px;margin:auto;background:#e7edf2;color:#48586a}}nav{{display:flex;justify-content:center;align-items:center;gap:1.5rem;padding:1rem}}.poster-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:1rem}}.card{{background:white;border:1px solid var(--line);padding:.75rem}}.card a{{color:inherit;text-decoration:none}}.card h2{{font-size:1.05rem;margin:.65rem 0}}.card p{{margin:.35rem 0;color:#45515d}}.cover{{height:250px;display:grid;place-items:center;background:#dce6ef;color:#48586a}}.cover img{{width:100%;height:100%;object-fit:contain}}.details{{display:grid;grid-template-columns:minmax(220px,320px) 1fr;gap:2rem;background:white}}.details img{{max-width:100%;max-height:420px}}dt{{font-weight:700;margin-top:.8rem}}dd{{margin:.2rem 0;overflow-wrap:anywhere;white-space:pre-wrap}}.sr-only{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}}a:focus-visible,input:focus-visible,select:focus-visible,button:focus-visible,textarea:focus-visible,main:focus-visible{{outline:3px solid #234f78;outline-offset:2px}}header a:focus-visible,header button:focus-visible{{outline-color:white}}@media(max-width:650px){{.details{{grid-template-columns:1fr}}table{{font-size:.85rem}}}}
main nav.statistics-tabs{{display:flex;justify-content:flex-start;align-items:stretch;gap:0;flex-wrap:nowrap;padding:0;margin:0 0 .75rem;border-bottom:1px solid var(--line);font-size:.95rem}}
.statistics-tabs :is(a,span){{padding:.7rem .85rem;text-align:center;align-content:center;color:var(--accent);font-weight:600}}
.statistics-tabs [aria-current]{{background:var(--soft);box-shadow:inset 0 -3px var(--accent)}}
#statistics-chart:has(.chart-data) svg{{display:block;width:100%;height:auto;min-width:540px}}
.chart-data summary{{cursor:pointer;padding:.6rem;font-weight:600;background:var(--soft);color:var(--accent)}}
.catalog-links{{justify-content:flex-start;flex-wrap:wrap;padding:0}}.stat-summary,.stat-tables{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:1rem}}.stat-summary{{margin:0 0 1rem}}.stat-summary div,.stat-tables section{{background:var(--paper);border:1px solid var(--line);padding:1rem}}.stat-summary dt,.stat-tables h2{{margin:0 0 .5rem}}.stat-summary dd{{font-size:1.75rem;font-weight:650}}
.editor-form{{display:grid;align-items:start}}.editor-form fieldset{{min-width:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:.75rem}}[data-drop-over]{{outline:3px dashed var(--accent);outline-offset:-3px}}dialog{{border:1px solid var(--line);border-radius:.85rem;max-width:min(92vw,28rem)}}.more-columns{{flex-basis:100%;grid-column:1/-1}}.more-columns>div{{display:flex;flex-wrap:wrap;gap:.35rem 1rem}}.editor-form label{{display:grid;gap:.2rem}}.editor-form label:has(>input[type=checkbox]){{display:flex;align-items:center}}.editor-form textarea{{font:inherit;width:100%}}.editor-form button{{justify-self:start}}.report-layout span{{display:block;border:1px solid var(--line);border-radius:4px;padding:.5rem}}
.report-layout input:checked+span{{outline:2px solid var(--accent)}}
.report-layout i{{display:block;width:6rem;height:3.3rem;background:repeating-linear-gradient(currentColor 0 2px,transparent 2px 12px);opacity:.65}}
.report-layout .compact{{background-size:100% 7px}}
.report-layout .cards{{background:linear-gradient(currentColor 0 4px,transparent 4px 9px,currentColor 9px 10px,transparent 10px 15px,currentColor 15px 16px,transparent 16px) 0 0/100% 26px}}
.workflow-form{{align-items:start}}.workflow-form fieldset{{max-width:100%;min-width:0}}.workflow-form fieldset label{{display:inline-block;max-width:100%;margin:.15rem 1rem .35rem 0}}input,select{{max-width:100%}}
[hidden]{{display:none!important}}.crop-preview{{position:relative;width:fit-content;max-width:100%}}.crop-preview img{{display:block;max-width:100%;max-height:300px}}.crop-preview span{{position:absolute;border:3px solid white;box-shadow:0 0 0 1px #17212b;pointer-events:none}}
/* Catalog and movie detail share spacing, surfaces and focus treatment. */
.catalog-header, header:has(+ .details) {{background:#182835;border-radius:0 0 1rem 1rem}}
.catalog-header h1, header:has(+ .details) h1 {{margin:.25rem 0;overflow-wrap:anywhere;line-height:1.15}}
.catalog-header h1 {{display:flex;align-items:center;gap:.55rem}}
.catalog-mark {{flex:none}}
.catalog-header p {{margin:.4rem 0 .85rem;color:#d0dde6;overflow-wrap:anywhere}}
.catalog-filters {{padding:1rem;background:var(--paper);border:1px solid var(--line);border-radius:.85rem;gap:.75rem}}
.catalog-filters label:has(select),.catalog-search {{display:grid;min-width:0;gap:.25rem;font-weight:600}}
.catalog-search {{flex:1 1 16rem}}
.catalog-more-filters {{flex-basis:100%}}
.catalog-more-filters summary {{cursor:pointer;width:fit-content;padding:.35rem 0}}
.catalog-more-filters summary:focus-visible {{outline:3px solid var(--accent);outline-offset:2px}}
.catalog-more-filters > div {{display:flex;align-items:end;flex-wrap:wrap;gap:.75rem;padding-top:.45rem}}
.catalog-more-filters fieldset {{display:flex;flex-wrap:wrap;gap:.65rem;min-width:0;margin:.65rem 0 0}}
.catalog-split {{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:1rem;align-items:start}}
.catalog-preview {{min-width:0;background:var(--paper);border:1px solid var(--line);border-radius:.75rem;padding:1rem;overflow-wrap:anywhere}}
.catalog-preview h2 {{margin:0 0 .75rem}}
.catalog-preview img,.template-preview img {{max-width:100%;max-height:300px;object-fit:contain}}
.catalog-split [aria-current=true] {{font-weight:700}}
.group-options label:has(>input[type=checkbox]) {{display:flex;align-items:center;gap:.35rem;font-weight:400}}
.search-help {{flex-basis:100%}}.search-help ul {{list-style:none;margin:.25rem 0 .75rem;padding:0;columns:15rem}}
.search-help li {{break-inside:avoid;padding:.15rem 0}}.search-help h2 {{margin:.5rem 0 0;font-size:1rem}}
.search-help button {{padding:.2rem .5rem;font-family:monospace;text-align:left}}
.search-help .search-examples {{columns:22rem}}.search-help code,.search-problem code {{overflow-wrap:anywhere}}.search-help small {{color:#45515d;font-variant-ligatures:none}}
.search-problem mark {{background:#ffd7d7;outline:2px solid #a33}}
.group-options>div {{align-items:end;padding:.35rem 0}}
.group-row th {{background:#e7edf2;padding:.35rem .65rem}}
.group-row a,.group-heading a,.group-list a {{color:var(--accent);font-weight:700;overflow-wrap:anywhere}}
.group-heading {{grid-column:1/-1;margin:.5rem 0 0;font-size:1.1rem}}
.group-list {{list-style:none;margin:0;padding:.35rem 1rem;background:var(--paper);border:1px solid var(--line);border-radius:.75rem;columns:18rem}}
.group-list a {{display:inline-flex;align-items:center;min-height:44px}}
.picture-assignments {{display:grid;gap:.65rem;overflow-wrap:anywhere;flex-basis:100%}}
.picture-assignments label {{display:grid;gap:.25rem}}
.catalog-more-filters input[type=number] {{width:10ch}}
.script-browse {{margin-bottom:.75rem}}.script-properties fieldset {{align-items:start}}
.script-properties fieldset[hidden] {{display:none}}
.script-properties :is(.script-row-buttons,.script-choices) {{display:flex;flex-wrap:wrap;gap:.4rem;grid-column:1/-1;min-width:0}}
.script-properties .script-choices select {{min-width:0;max-width:100%;flex:1 1 11rem}}
.script-properties :is(h3,p) button {{margin-inline-start:.5rem}}
.script-preview {{display:block}}.script-preview>button {{margin-top:1rem}}
.script-changes {{list-style:none;padding:0}}.script-changes li {{margin:.6rem 0}}
.script-values {{margin-left:1.6rem;white-space:pre-line;overflow-wrap:anywhere}}
.script-difference {{overflow-x:auto;max-width:100%}}.script-difference ins,.script-difference del {{text-decoration:none}}
.script-difference ins {{background:#dff3df;color:#1a1a1a}}.script-difference del {{background:#f9dede;color:#1a1a1a}}
.script-offer {{display:block;flex:1 1 100%;min-width:0}}.script-offer li {{overflow-wrap:anywhere}}
.script-source {{display:block;width:min(78vw,62rem);max-width:100%;font-family:monospace}}
.catalog-filters button {{background:var(--accent);border:1px solid var(--accent);border-radius:.4rem;color:white;cursor:pointer}}
.catalog-count {{color:#45515d}}
.catalog-empty {{padding:1rem;background:var(--paper);border:1px solid var(--line);border-radius:.75rem}}
.table-scroll {{border:1px solid var(--line);border-radius:.75rem}}
.table-scroll:focus-visible {{outline:3px solid var(--accent);outline-offset:2px}}
.table-scroll th,.table-scroll td {{border-width:0 0 1px}}
.table-scroll td {{overflow-wrap:anywhere}}
body:has(.catalog-header) nav {{flex-wrap:wrap;gap:.75rem 1.25rem}}
.poster-grid {{grid-template-columns:repeat(auto-fill,minmax(min(100%,8.5rem),1fr))}}
.card {{border-radius:.75rem;min-width:0;overflow-wrap:anywhere}}
.card h2 {{line-height:1.25}}
.card a:hover h2 {{text-decoration:underline}}
.cover {{height:auto;aspect-ratio:2 / 3;border-radius:.4rem;overflow:hidden}}
.details {{margin-top:1rem;border:1px solid var(--line);border-radius:.85rem;grid-template-columns:minmax(0,320px) minmax(0,1fr)}}
.details > section {{min-width:0}}
@media(max-width:650px) {{
  form,fieldset,label,input,select,textarea,button {{min-width:0;max-width:100%;overflow-wrap:anywhere}}
  fieldset {{margin-inline:0}}
  form button,form select,form input:not([type=checkbox],[type=radio]) {{min-height:44px}}
  form label {{flex:1 1 12rem}}
  nav {{flex-wrap:wrap;gap:.75rem}}
  .catalog-search {{flex-basis:100%}}
  .catalog-filters button {{min-height:44px}}
  .details {{grid-template-columns:minmax(0,1fr);gap:1rem}}
  .details img {{max-height:300px}}
  .catalog-split {{grid-template-columns:minmax(0,1fr)}}
}}

.skip-results {{position:absolute;left:1rem;top:-10rem;background:white;padding:.75rem;z-index:5}}
.skip-results:focus {{top:1rem}}
:focus-visible {{outline:3px solid var(--accent);outline-offset:2px}}
header :focus-visible {{outline-color:white}}
header {{background:#182835}}
header h1 {{overflow-wrap:anywhere}}
button,summary {{cursor:pointer}}
button:disabled {{cursor:default}}
input:not([type=checkbox],[type=radio]),select,textarea {{border:1px solid #687c8d;border-radius:.4rem;background:white;color:#17212b}}
textarea {{padding:.5rem}}
input[type=checkbox],input[type=radio] {{accent-color:var(--accent)}}
.catalog-filters>a,.catalog-links a {{display:inline-flex;align-items:center;min-height:44px}}
.catalog-filters>a {{color:var(--accent)}}
.selection-panel,.editor-form fieldset,.editor-actions {{background:var(--paper);border:1px solid var(--line);border-radius:.75rem;padding:.85rem}}
.selection-panel {{margin-bottom:1rem;padding:.25rem .85rem}}
.selection-panel summary,.catalog-more-filters summary {{min-height:44px;line-height:2;font-weight:600;padding:.4rem 0;color:var(--accent)}}
.selection-panel form {{padding-bottom:.75rem;gap:.65rem}}
.movie-script-links {{display:flex;flex-wrap:wrap;gap:.4rem 1rem}}
.movie-script-links a {{display:flex;align-items:center;min-height:44px;overflow-wrap:anywhere}}
.workflow-form details[data-sqlite] > fieldset {{margin-block:.65rem}}
.row-actions summary {{position:relative;min-height:44px;padding:.65rem 0;white-space:nowrap;color:var(--accent)}}
.row-actions[open] {{width:min(12rem,45vw)}}
.row-actions :is(form,label,input,button) {{min-width:0;max-width:100%;overflow-wrap:anywhere}}
/* Scroll the action column with its row, keeping narrow columns unobstructed. */
.table-scroll td:has(>.row-actions) {{border-inline-end:1px solid var(--line)}}
.editor-form {{grid-template-columns:minmax(0,1fr)}}
.editor-form legend {{font-weight:700;color:var(--accent);padding:0 .4rem}}
.editor-form label {{min-width:0;overflow-wrap:anywhere;align-content:start}}
.editor-form :is(input,textarea,select) {{min-width:0;scroll-margin-block:6rem}}
.editor-actions {{position:sticky;top:0;z-index:1;display:flex;gap:.65rem;align-items:center;justify-content:space-between;padding:.6rem;box-shadow:0 3px 8px #18283512}}
.editor-actions label {{flex:1;max-width:21rem}}
.editor-actions button,.editor-footer button,#menu-toggle,#tools-toggle {{background:var(--accent);color:white;min-height:44px;border:1px solid currentColor;border-radius:.4rem;white-space:nowrap}}
.editor-footer {{display:none}}
#field-go {{background:white;color:var(--accent)}}
input[form=batch-selection] {{width:24px;height:24px;vertical-align:middle}}
.table-scroll a,.row-link {{display:inline-flex;align-items:center;min-height:28px;min-width:28px}}
.table-scroll td:has(a[id^=movie-]) {{min-width:10rem}}
.table-scroll tr:focus-within,.card:focus-within {{background:#e8f1fb}}
.card a {{display:block}}
main form>p:has(>label,>button) {{display:flex;flex-wrap:wrap;align-items:end;gap:.5rem 1rem;margin:.25rem 0}}
main form label:has(>textarea) {{display:grid;gap:.25rem}}
main form+form,main form button+button {{margin-top:.75rem}}
main form>:is(h2,h3) {{flex-basis:100%;margin-bottom:0}}
.table-scroll th {{overflow-wrap:normal}}
@media(max-width:650px) {{
  main summary {{padding-block:.65rem}}
  main form label:has(>:is(input,select,textarea):not([type=checkbox],[type=radio])) {{display:grid;gap:.25rem}}
  main form label>:is(input,select,textarea):not([type=checkbox],[type=radio]) {{width:100%}}
  main label:has(>:is([type=checkbox],[type=radio])) {{display:flex;align-items:center;gap:.4rem;min-height:2.25rem}}
  label>:is([type=checkbox],[type=radio]) {{flex:none}}
  .table-scroll td input[type=checkbox] {{width:1.75rem;height:1.75rem}}
  header,main {{padding:.75rem}}
  .catalog-header h1 {{font-size:1.35rem}}
  .catalog-header p {{margin-bottom:.4rem}}
  .catalog-links {{margin-top:.6rem}}
  .catalog-filters {{padding:.75rem;gap:.5rem}}
  .catalog-filters>label:has(select) {{flex:1 1 7rem}}
  .catalog-filters>label.catalog-search {{flex:1 1 100%}}
  .catalog-filters>button {{flex:1 1 8rem}}
  .catalog-more-filters {{min-width:0}}
  .catalog-more-filters>div {{align-items:stretch}}
  .catalog-more-filters fieldset {{display:grid;grid-template-columns:minmax(0,1fr)}}
  .catalog-more-filters label:has(input[type=checkbox]), label:has(input[form=batch-selection]),
  .table-scroll a, .details a, header a, nav a, .catalog-preview a {{
    display:inline-flex;align-items:center;min-width:44px;min-height:44px;gap:.4rem
  }}
  .table-scroll label:has(input[form=batch-selection]) {{justify-content:center}}
  input[type=checkbox],input[type=radio] {{width:1.25rem;height:1.25rem}}
  .editor-form fieldset {{padding:.75rem}}
  .editor-actions {{padding:.45rem;gap:.4rem}}
  .editor-actions button {{flex:none}}
  .editor-actions {{flex-wrap:wrap}}
  .editor-actions label {{flex:1 1 8rem}}
  .editor-form:has(fieldset :is(input,textarea):focus) .editor-actions {{position:static}}
  .editor-footer {{display:grid}}
  .editor-footer button {{justify-self:stretch}}
  .poster-grid {{gap:.6rem;grid-template-columns:repeat(2,minmax(0,1fr))}}
  .card {{padding:.55rem}}
}}
.catalog-header,.catalog-workspace {{max-width:96rem;margin:auto}}
.catalog-header {{display:flex;align-items:center;gap:.45rem 1rem;flex-wrap:wrap;padding:.65rem 1rem}}
.catalog-header h1 {{font-size:1.35rem}}
.catalog-header p {{margin:0;flex:1;min-width:8rem}}
#catalog-menu {{gap:.25rem .95rem;font-size:.94rem}}
#catalog-menu a {{text-decoration:none}}
#catalog-menu a:hover {{text-decoration:underline}}
#catalog-menu a[href="/edit/new"] {{background:#a2e3d6;color:#102f35;border-radius:.45rem;padding:0 .8rem;font-weight:650}}
.account-menu summary {{padding:.65rem 0}}
.account-menu button {{color:white;background:transparent;border:1px solid #9aafbf;border-radius:.4rem}}
.catalog-workspace main {{width:100%;max-width:none;min-width:0}}
.catalog-filters #scan-status:empty {{display:none}}
.catalog-filters>button {{margin-top:0}}
@media(min-width:851px) {{
  .catalog-split .catalog-preview {{position:sticky;top:.5rem;max-height:calc(100vh - 1rem);overflow:auto}}
  .catalog-filters {{padding:.7rem;gap:.45rem .7rem}}
  .catalog-filters>.catalog-more-filters:not([open]) {{flex-basis:auto}}
  .catalog-count {{margin:.7rem 0}}
  .catalog-workspace .selection-panel {{margin-bottom:.65rem}}
}}

.catalog-tools {{background:var(--paper);border:1px solid var(--line);border-radius:.8rem;align-self:start}}
.catalog-tools section {{padding:.65rem}}
.catalog-tools h2 {{font-size:.77rem;letter-spacing:.075em;text-transform:uppercase;color:#506376;margin:.35rem .5rem}}
.catalog-tools a,.catalog-tools summary {{display:block;color:var(--accent);font-size:.92rem;font-weight:550;padding:.48rem .5rem;text-decoration:none;border-radius:.35rem}}
.catalog-tools a:hover,.catalog-tools a:focus-visible {{background:#e5eff8;text-decoration:underline}}
.catalog-tools summary {{display:list-item;padding:.75rem 1.15rem}}
.catalog-tools details,.catalog-tools details section {{border-top:1px solid var(--line)}}
main .catalog-tools details>div {{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr))}}
.catalog-workspace .catalog-tools {{margin:1rem 0 0 1rem}}
.catalog-filters>label:has(input[name=desc]) {{display:flex;align-items:center;min-height:44px}}
.catalog-filters>button[name=navigation],#selection-tools button {{background:#edf3f9;border:1px solid var(--line);border-radius:.4rem;color:var(--accent)}}
#selection-tools button:disabled {{color:#616d77;background:#f4f6f7}}
.catalog-workspace .table-scroll td a {{color:var(--accent);text-underline-offset:.2em}}
.catalog-workspace .table-scroll td a[id^=movie-] {{font-weight:600}}
#filter-layout {{display:block;font-weight:600;margin-bottom:.25rem}}
.layout-switch {{display:flex;flex-wrap:wrap;gap:.15rem}}
.catalog-filters .layout-switch button {{margin:0;background:var(--paper);color:var(--accent);border:1px solid var(--line)}}
.catalog-filters .layout-switch button[aria-pressed=true] {{background:var(--accent);color:white}}
@media(min-width:1050px) {{
  .catalog-workspace:has(.catalog-tools) {{display:grid;grid-template-columns:14rem minmax(0,1fr)}}
  .catalog-workspace .catalog-tools {{position:sticky;top:.5rem;max-height:calc(100vh - 1rem);overflow:auto}}
}}
@media(max-width:1049px) {{
  .catalog-workspace .catalog-tools {{margin:.75rem .75rem 0}}
  .catalog-tools section {{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr));gap:.15rem;padding:.4rem}}
  .catalog-tools h2 {{grid-column:1/-1}}
  .catalog-tools a {{background:#edf3f9;display:flex;align-items:center;min-height:44px;font-size:.85rem}}
  .catalog-tools summary {{padding:.6rem 1rem}}
}}
@media(max-width:650px) {{
  .catalog-header {{gap:.4rem .65rem}}
  .catalog-header p {{text-align:right}}
  #menu-toggle,#tools-toggle {{flex:1 0 42%}}
  .catalog-filters {{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:end;gap:.35rem;padding:.5rem}}
  .catalog-filters>* {{grid-column:1/-1}}
  .catalog-filters>label:not(.catalog-search),.catalog-filters>button {{grid-column:auto}}
  .catalog-filters>label:has(input[name=desc]) {{grid-row:4;grid-column:2}}
  .catalog-filters>label:has(select[name=group]) {{grid-row:2;grid-column:2}}
  .catalog-filters .layout-switch button {{flex:1 1 auto;padding:.4rem}}
  .catalog-count {{font-size:.9rem;margin:.5rem 0}}
  #selection-tools button {{min-height:44px;padding:.4rem;font-size:.88rem}}
  .catalog-workspace .selection-panel {{padding:.25rem .4rem}}
}}
@media(max-height:400px) {{.editor-actions {{position:static}}}}
#catalog-keyboard th:has(.column-resize) {{position:relative;padding-right:1.15rem;overflow-wrap:normal;cursor:grab;user-select:none;touch-action:pan-y}}
#catalog-keyboard .sized-columns th:has(.column-resize) {{overflow-wrap:anywhere}}
#catalog-keyboard th.column-moving {{background:#aecfe6;cursor:grabbing}}
.column-before {{box-shadow:inset 4px 0 var(--accent)}}
.column-after {{box-shadow:inset -4px 0 var(--accent)}}
.column-resize {{position:absolute;inset:0 0 0 auto;width:1rem;cursor:col-resize;touch-action:none;user-select:none}}
.column-resize::after {{content:"";position:absolute;inset:18% 4px;border-inline:2px solid #687c8d}}
.column-resize:is(:hover,:focus-visible,:active) {{background:#aecfe6;outline-offset:-3px}}
.sized-columns {{table-layout:fixed}}
#catalog-keyboard .sized-columns :is(td,th)>:is(a,label,img,span:not(.column-resize)) {{min-width:0;max-width:100%;overflow-wrap:anywhere}}
.backup-list .unit {{display:none}}
@media(max-width:650px) {{
.backup-list thead {{display:none}}
.backup-list tr {{display:flex;flex-wrap:wrap;gap:.2rem 1rem;padding:.75rem;border-bottom:1px solid var(--line)}}
.backup-list td {{border:0;padding:0}}
.backup-list td:empty {{display:none}}
.backup-list td:nth-child(2),.backup-list td:nth-child(5),.backup-list td:nth-child(6) {{flex:1 1 100%}}
.backup-list .unit {{display:inline}}
.backup-list td:nth-child(6) a {{display:inline-block;margin-right:1rem}}
}}
@media(forced-colors:active) {{:focus-visible {{outline:3px solid Highlight!important}}}}
{WORKSPACE_CSS}
{COMMAND_CSS}
{FILTER_CSS}
{MOVIE_EDITOR_CSS}
{INLINE_CSS}
{web_clipboard.CSS}
{web_recovery.CSS}
{MANAGE_CSS}
{PICTURE_VIEWER_CSS}
{MEDIA_CSS}
{web_server_files.CSS}
{web_health.CSS}
{DISPLAY_CSS}
{DESKTOP_CSS}
{web_studio.CSS}
{web_navigation.CSS}
{web_maintenance.REVIEW_CSS if title in web_maintenance.TITLES.values() else ""}
{web_import_review.REVIEW_CSS}
{web_presets.REPORT_CSS}
{web_duplicates.CSS if title == "Review duplicates" else ""}
{LIST_CSS if title == "Suggestion lists" else ""}
{LOAN_CSS if title == "Loans" else ""}
{BUG_CSS if title == "Bugs" else ""}
{web_search_sites.CSS if title == "Search site links" else ""}
{web_navigation.SHELL_CSS}
</style><script src='/catalog-keys.js' defer></script></head><body{body_attributes()}>{body}</body></html>""")


# The texts of the page script. The server sends their translations with it.
_SCRIPT_TEXTS = (
    "Settings loaded",
    "Settings saved",
    "Cannot save settings",
    "Invalid preset",
    "Do not import this field",
    *COMMAND_TEXTS,
    *DESKTOP_TEXTS,
    *MOVIE_EDITOR_TEXTS,
    "Search template tags",
    *INLINE_TEXTS,
    "Movie changed",
    "No matching fields.",
    "Skipped",
    "File exceeds 4 MiB.",
    "Replace report columns?",
    *web_clipboard.TEXTS,
    *PICTURE_VIEWER_TEXTS,
    *TRANSFER_TEXTS,
    "Open in a new tab",
    "Loading…",
    "Extras",
    "Close",
    "Save movie changes before editing Extras.",
    "Enter a new value.",
    "Delete saved settings?",
    "Replace saved settings?",
    *MEDIA_TEXTS,
    *web_server_files.TEXTS,
    *web_health.TEXTS,
    *WORKSPACE_TEXTS,
    *web_studio.TEXTS,
    *web_navigation.TEXTS,
    *FILTER_TEXTS,
    "{count} selected",
    "{count} selected (limit {limit})",
    "Select up to {count} movies at once.",
    "Apply this change to {count} selected movies?",
    "Drop a picture file.",
    "Syntax colors",
    "Find",
    "Match case",
    "No matches",
    "Unsaved changes",
    "New template",
    "Open template",
    "Download template",
    "Template file is too large.",
    "Template name",
    "Save As",
    "New option",
    "New parameter",
    "Restore",
    "Default value",
    "Add value",
    "Remove value",
    "Discard unsaved changes?",
    "No product barcode found. Try again or type the number.",
)
_KEYBOARD_SCRIPT = (
    SOURCE_COLORS
    + SCRIPT_CONTROLS
    + BARCODE_SCRIPT
    + """
const say = (text, values = {}) =>
  (texts[text] ?? text).replace(/\\{(\\w+)\\}/g, (_, name) => values[name]);
for (const form of document.querySelectorAll(".script-properties")) setupScriptProperties(form);
if (window.isSecureContext && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/worker.js").catch(() => {});
}
document.getElementById("print-report")?.addEventListener("click", () => window.print());
const menuToggle = document.getElementById("menu-toggle");
if (menuToggle) {
  const menu = document.getElementById("catalog-menu");
  const narrow = matchMedia("(max-width: 1049px)");
  function displayMenu(open) {
    menu.hidden = !open;
    menuToggle.setAttribute("aria-expanded", String(open));
  }
  function resizeMenu() {
    menuToggle.hidden = !narrow.matches;
    displayMenu(!narrow.matches || menu.contains(document.activeElement));
  }
  menuToggle.onclick = () => displayMenu(menu.hidden);
  menu.addEventListener("keydown", event => {
    if (event.key === "Escape" && narrow.matches) {
      displayMenu(false);
      menuToggle.focus();
    }
  });
  narrow.addEventListener("change", resizeMenu);
  resizeMenu();
}
const toolsToggle = document.getElementById("tools-toggle");
if (toolsToggle) {
  const panel = document.getElementById("catalog-tools");
  const phone = matchMedia("(max-width: 1049px)");
  function displayTools(open) {
    panel.hidden = !open;
    toolsToggle.setAttribute("aria-expanded", String(open));
  }
  function resizePanel() {
    toolsToggle.hidden = !phone.matches;
    displayTools(!phone.matches || panel.contains(document.activeElement));
  }
  toolsToggle.onclick = () => displayTools(panel.hidden);
  panel.addEventListener("keydown", event => {
    if (event.key === "Escape" && phone.matches) {
      displayTools(false);
      toolsToggle.focus();
    }
  });
  phone.addEventListener("change", resizePanel);
  resizePanel();
}
const moreTools = document.querySelector(".catalog-workspace .catalog-tools details");
if (moreTools) {
  const desktop = matchMedia("(min-width: 1050px)");
  const resizeTools = () => {
    if (!moreTools.contains(document.activeElement)) moreTools.open = desktop.matches;
  };
  desktop.addEventListener("change", resizeTools);
  resizeTools();
}
const layoutSelect = document.querySelector(".catalog-filters select[name=layout]");
if (layoutSelect) {
  const switcher = document.createElement("div");
  switcher.className = "layout-switch";
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-labelledby", "filter-layout");
  for (const option of layoutSelect.options) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = option.text;
    button.setAttribute("aria-pressed", String(option.selected));
    button.onclick = () => {
      layoutSelect.value = option.value;
      layoutSelect.form.requestSubmit();
    };
    switcher.append(button);
  }
  document.querySelector(".catalog-search input").placeholder = say("Search");
  const label = layoutSelect.closest("label");
  const container = document.createElement("div");
  container.append(document.getElementById("filter-layout"), switcher);
  label.hidden = true;
  label.after(container);
}
const displayQuery = new URLSearchParams(location.search);
const preferredWidths = document.querySelector("form[action='/preferences'] input[name=widths]");
if (preferredWidths) {
  if (displayQuery.get("widths")) preferredWidths.value = displayQuery.get("widths");
  const order = displayQuery.get("columns")?.split(",");
  if (order?.includes("title")) {
    preferredWidths.form.elements.order.value = order.join(",");
    for (const box of preferredWidths.form.querySelectorAll("input[name=column]")) {
      box.checked = order.includes(box.value);
    }
  }
}
function offerColumns(columns, widths) {
  const values = new URLSearchParams();
  if (columns) values.set("columns", columns);
  if (widths) values.set("widths", widths);
  for (const link of document.querySelectorAll("a[href='/preferences'],a[href^='/preferences?']")) {
    link.setAttribute("href", "/preferences?" + values);
  }
}
const columnPicker = document.querySelector("fieldset[data-column-search]");
if (columnPicker) {
  const values = columnPicker.form.elements;
  if (["widths", "columns", "choose_columns"].some(key => displayQuery.has(key))) {
    offerColumns(values.order.value, values.widths.value);
  }
  const more = columnPicker.querySelector(".more-columns");
  const boxes = [...columnPicker.querySelectorAll("input[name=column]")];
  const label = document.createElement("label");
  const search = document.createElement("input");
  const count = document.createElement("output");
  search.type = "search";
  search.autocomplete = "off";
  label.append(columnPicker.dataset.columnSearch, search);
  columnPicker.querySelector("legend").after(label, count);
  let expanded;
  search.oninput = () => {
    const term = search.value.trim().toLocaleLowerCase();
    if (term && expanded === undefined) expanded = more.open;
    let matches = 0;
    for (const box of boxes) {
      const row = box.closest("label");
      row.hidden = !row.textContent.toLocaleLowerCase().includes(term);
      if (!row.hidden) matches++;
    }
    more.open = term ? true : expanded ?? more.open;
    if (!term) expanded = undefined;
    count.textContent = term ? matches + " / " + boxes.length : "";
  };
  search.onkeydown = event => { if (event.key === "Enter") event.preventDefault(); };
}
const sizing = document.querySelector("#catalog-keyboard colgroup[data-columns]");
if (sizing) {
  const table = sizing.closest("table");
  const field = document.querySelector(".catalog-filters input[name=widths]");
  const columns = sizing.dataset.columns.split(",");
  const orderField = field.form.elements.order;
  const order = [...columns];
  // Edit commands lead the row and are never part of the reorderable data.
  const offset = sizing.querySelector(".actions-column") ? 1 : 0;
  const colNodes = [...sizing.children].slice(offset);
  const headers = [...table.tHead.rows[0].cells].slice(offset);
  const sizes = new Map();
  for (const pair of field.value.split(",").filter(Boolean)) {
    const split = pair.lastIndexOf(":");
    sizes.set(pair.slice(0, split), Number(pair.slice(split + 1)));
  }
  const clamp = value => Math.max(48, Math.min(800, Math.round(value)));
  const widths = [];
  const actions = offset ? table.tHead.rows[0].cells[0] : null;
  let normal;
  function paint() {
    table.classList.add("sized-columns");
    let total = normal;
    if (actions && table.querySelector(".row-actions[open]")) {
      total = Math.max(normal, Math.min(192, innerWidth * .45) + 24);
    }
    widths.forEach((value, index) => {
      colNodes[index].style.width = value + "px";
      total += value;
    });
    table.style.width = total + "px";
  }
  function remember(index) {
    if (index !== undefined) {
      sizes.set(columns[index], widths[index]);
      field.value = [...sizes].map(([key, value]) => key + ":" + value).join(",");
    }
    const query = new URLSearchParams(sizing.dataset.state);
    query.set("columns", order.join(","));
    if (field.value) query.set("widths", field.value);
    offerColumns(order.join(","), field.value);
    history.replaceState(history.state, "", "/?" + query + location.hash);
    for (const link of document.querySelectorAll("a[href^='/']")) {
      const url = new URL(link.href);
      if (url.origin !== location.origin || !url.searchParams.has("layout")) continue;
      url.searchParams.set("columns", order.join(","));
      if (field.value) url.searchParams.set("widths", field.value);
      link.setAttribute("href", url.pathname + url.search + url.hash);
    }
    for (const input of document.querySelectorAll("input[type=hidden][name=catalog_query]")) {
      input.value = query.toString();
    }
  }
  // Keep the original index for sizes and headers. Only their visual order changes.
  function moveColumn(key, to) {
    const from = order.indexOf(key);
    if (from === to || to < 0 || to >= order.length) return;
    const before = to > from ? to + 1 : to;
    sizing.insertBefore(sizing.children[from + offset], sizing.children[before + offset] || null);
    for (const row of table.rows) {
      if (row.cells.length !== headers.length + offset) continue; // Group heading.
      row.insertBefore(row.cells[from + offset], row.cells[before + offset] || null);
    }
    order.splice(from, 1);
    order.splice(to, 0, key);
    orderField.value = order.join(",");
    sizing.dataset.columns = orderField.value;
    remember();
  }
  function allowReordering(heading, key) {
    heading.title = sizing.dataset.reorder;
    heading.ondragstart = event => event.preventDefault();
    let moved = false;
    heading.addEventListener("click", event => {
      if (moved && event.detail) event.preventDefault();
    }, true);
    heading.onpointerdown = event => {
      if (!event.isPrimary || event.button !== 0 || event.target.closest(".column-resize")) return;
      moved = false;
      const start = event.clientX;
      const target = event.target;
      let destination;
      target.setPointerCapture(event.pointerId);
      heading.onpointermove = move => {
        if (move.pointerId !== event.pointerId) return;
        if (!moved && Math.abs(move.clientX - start) < 5) return;
        moved = true;
        heading.classList.add("column-moving");
        destination?.classList.remove("column-before", "column-after");
        const cell = document.elementFromPoint(move.clientX, move.clientY)?.closest("th");
        destination = cell && headers.includes(cell) && cell !== actions ? cell : null;
        if (destination && destination !== heading) {
          destination.classList.add(destination.cellIndex < heading.cellIndex ? "column-before" : "column-after");
        }
      };
      heading.onpointerup = up => {
        if (up.pointerId === event.pointerId && destination) moveColumn(key, destination.cellIndex - offset);
      };
      heading.onlostpointercapture = () => {
        heading.onpointermove = heading.onpointerup = heading.onlostpointercapture = null;
        heading.classList.remove("column-moving");
        destination?.classList.remove("column-before", "column-after");
      };
    };
  }
  const handles = columns.map((key, index) => {
    const heading = headers[index];
    const handle = document.createElement("span");
    handle.className = "column-resize";
    handle.tabIndex = 0;
    handle.setAttribute("role", "separator");
    handle.setAttribute("aria-orientation", "vertical");
    handle.setAttribute("aria-valuemin", "48");
    handle.setAttribute("aria-valuemax", "800");
    handle.dataset.column = key;
    handle.title = field.labels[0].textContent.trim() + " · " + heading.textContent.trim();
    handle.setAttribute("aria-label", handle.title);
    heading.append(handle);
    if (columns.length > 1) {
      allowReordering(heading, key);
      handle.setAttribute("aria-keyshortcuts", "Alt+ArrowLeft Alt+ArrowRight");
      handle.setAttribute("aria-description", heading.title);
      handle.title += " · " + heading.title;
    }
    const resize = value => {
      widths[index] = clamp(value);
      handle.setAttribute("aria-valuenow", widths[index]);
      paint();
    };
    handle.onkeydown = event => {
      if (event.altKey && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
        event.preventDefault();
        moveColumn(key, order.indexOf(key) + (event.key === "ArrowLeft" ? -1 : 1));
        handle.focus();
        return;
      }
      const step = event.shiftKey ? 1 : 10;
      const next = {ArrowLeft: widths[index] - step, ArrowRight: widths[index] + step,
                    Home: 48, End: 800}[event.key];
      if (!Number.isFinite(next)) return;
      event.preventDefault();
      resize(next);
      remember(index);
    };
    handle.onpointerdown = event => {
      if (!event.isPrimary || event.button !== 0) return;
      event.preventDefault();
      handle.focus({preventScroll:true});
      const start = event.clientX, original = widths[index];
      handle.setPointerCapture(event.pointerId);
      handle.onpointermove = move => {
        if (move.pointerId === event.pointerId) resize(original + move.clientX - start);
      };
      handle.onlostpointercapture = () => {
        handle.onpointermove = handle.onpointercancel = handle.onlostpointercapture = null;
        if (widths[index] !== original) remember(index);
      };
      handle.onpointercancel = () => resize(original);
    };
    return handle;
  });
  // Measure only this page, with the browser's own font and cell metrics.
  function fitColumns(index) {
    table.classList.remove("sized-columns");
    table.style.width = "max-content";
    for (const col of colNodes) col.style.width = "";
    const measured = columns.map((_, i) => clamp(headers[i].offsetWidth));
    columns.forEach((key, i) => {
      if (index !== undefined && i !== index) return;
      widths[i] = measured[i];
      sizes.set(key, widths[i]);
      handles[i].setAttribute("aria-valuenow", widths[i]);
    });
    field.value = [...sizes].map(([key, value]) => key + ":" + value).join(",");
    paint();
    remember();
  }
  handles.forEach((handle, i) => handle.ondblclick = () => fitColumns(i));
  table.addEventListener("amc-fit-columns", () => fitColumns());
  function measure() {
    normal = actions?.offsetWidth || 0;
    columns.forEach((key, index) => {
      widths[index] = sizes.get(key) || clamp(headers[index].offsetWidth);
      handles[index].setAttribute("aria-valuenow", widths[index]);
    });
  }
  measure();
  if (sizes.size) paint();
  else window.addEventListener("resize", () => { if (!sizes.size) measure(); });
  table.addEventListener("toggle", () => { if (sizes.size) paint(); }, true);
}
"""
    + LIST_SCRIPT
    + web_presets.SCRIPT
    + web_import_review.REVIEW_SCRIPT
    + web_navigation.SCRIPT
    + web_studio.SCRIPT
    + DESKTOP_SCRIPT
    + LOAN_SCRIPT
    + BUG_SCRIPT
    + WORKSPACE_SCRIPT
    + MANAGE_SCRIPT
    + FILTER_SCRIPT
    + EDITOR_TRAVERSAL
    + web_clipboard.SCRIPT
    + COMMAND_SCRIPT
    + """
for (const clearSort of document.querySelectorAll("#clear-sort,.sort-order .clear-sort")) {
  const catalogSort = clearSort.id==="clear-sort";
  const controls = clearSort.form.elements;
  clearSort.hidden = false;
  if (catalogSort) controls.sort_all.addEventListener("change", () => {
    if (controls.sort_all.checked && controls.sort.value === "number") controls.sort.value = "title";
  });
  const panel = clearSort.closest(catalogSort?"details":".sort-order");
  const direction = catalogSort?"desc":"descending";
  const rows = () => [...panel.querySelectorAll(".sort-priority")];
  const limit = Number(panel.dataset.max);
  const add = desktopButton(say("Add priority"), () => addRow().querySelector("select").focus());
  panel.append(add);
  function pair(n) {
    const suffix = n === 1 ? "" : n;
    return [controls["sort"+suffix],controls[direction+suffix]];
  }
  function swap(n,m) {
    const [a,b] = pair(n), [c,d] = pair(m);
    [a.value,c.value] = [c.value,a.value];
    [b.checked,d.checked] = [d.checked,b.checked];
  }
  function refresh() {
    add.disabled = rows().length >= limit;
    rows().forEach((row,i) => {
      row.querySelector(".priority-down").disabled = i === rows().length - 1;
    });
  }
  function setup(row,n) {
    const move = desktopButton("↑", () => swap(n,n-1));
    move.title = say("Move up");
    const down = desktopButton("↓", () => swap(n,n+1));
    down.className = "priority-down";
    down.title = say("Move down");
    const remove = desktopButton("×", () => {
      for (let i=n;i<=rows().length;i++) swap(i,i+1);
      const last = rows().at(-1);
      if (rows().length > 4) last.remove();
      else {
        last.querySelector("select").value = "";
        last.querySelector("input").checked = false;
      }
      refresh();
    });
    remove.title = say("Remove");
    for (const button of [move,down,remove]) {
      button.setAttribute("aria-label",button.title+" "+n);
      row.append(button);
    }
  }
  function addRow() {
    const n = rows().length + 2;
    const row = rows()[0].cloneNode(true);
    row.querySelectorAll("button").forEach(button => button.remove());
    const select = row.querySelector("select");
    select.name = "sort"+n;
    select.value = "";
    const check = row.querySelector("input");
    check.name = direction+n;
    check.checked = false;
    const caption = check.parentNode.lastChild;
    caption.textContent = caption.textContent.replace(/2/,String(n));
    setup(row,n);
    add.before(row);
    refresh();
    return row;
  }
  rows().forEach((row,i) => setup(row,i+2));
  refresh();
  clearSort.onclick = () => {
    if (catalogSort) controls.sort_all.checked = false;
    rows().slice(4).forEach(row => row.remove());
    for (let n=1;n<=5;n++) {
      const [select,check] = pair(n);
      select.value = catalogSort && n === 1 ? "number" : "";
      check.checked = false;
    }
    refresh();
  };
  if (!catalogSort) {
    panel.expandTo = n => {
      while (rows().length+1<n && rows().length<limit) addRow();
    };
  }
  const picker=desktopButton(say("Sort by Several Fields…"),()=>{
    chooseSortFields(clearSort.form,Array.from({length:rows().length+1},(_,i)=>pair(i+1)),
                     limit+1,catalogSort && controls.sort_all.checked);
  });
  picker.className="edit-sort-fields";
  clearSort.before(picker);
  clearSort.form.restoreSort = values => {
    if (!Array.isArray(values)) return;
    clearSort.click();
    values.slice(0,limit+1).forEach(([name,desc],i) => {
      if (i > rows().length) addRow();
      const [select,check] = pair(i+1);
      if ([...select.options].some(option => option.value === name)) {
        select.value = name;
        check.checked = desc === true;
      }
    });
  };
}
const finder = document.getElementById("field-finder");
if (finder) standaloneEditor(finder);
function setupMovieForm(finder) {
  const form = finder.form;
  const snapshot = () => {
    const values = new URLSearchParams(new FormData(form));
    values.sort(); // Moving a custom field does not change the movie.
    return values.toString();
  };
  const initialDraft = snapshot();
  let dirty = false;
  function warnBeforeLeaving(event) {
    event.preventDefault();
    event.returnValue = true;
  }
  function updateDraftWarning() {
    const changed = form.hasAttribute("data-unsaved-draft") || snapshot() !== initialDraft;
    if (changed === dirty) return;
    dirty = changed;
    if (dirty) window.addEventListener("beforeunload", warnBeforeLeaving);
    else window.removeEventListener("beforeunload", warnBeforeLeaving);
  }
  form.addEventListener("amc-recover",()=>window.removeEventListener("beforeunload",warnBeforeLeaving));
  form.addEventListener("input", updateDraftWarning);
  form.addEventListener("change", updateDraftWarning);
  if (!form.closest(".movie-dock")) form.addEventListener("submit", () => {
    window.removeEventListener("beforeunload", warnBeforeLeaving);
    dirty = false;
  });
  window.addEventListener("pageshow", updateDraftWarning);
"""
    + MOVIE_EDITOR_SCRIPT
    + """
  const fields = [...finder.form.querySelectorAll("fieldset label")].filter(label=>label.control?.name);
  for (const [index, label] of fields.entries()) {
    finder.add(new Option(label.firstChild.textContent.trim(), String(index)));
  }
  finder.parentElement.hidden = false;
  const go = document.getElementById("field-go");
  go.hidden = false;
  go.addEventListener("click", () => {
    if (finder.value === "") { finder.focus(); return; }
    const target = fields[Number(finder.value)].control;
    finder.value = "";
    reveal(target);
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"center"});
  });
  if (location.hash==="#file-path" && finder.isConnected) {
    const field=form.elements.namedItem("file_path");
    if (field) requestAnimationFrame(()=>{
      reveal(field);
      field.focus({preventScroll:true});
      field.select();
      field.scrollIntoView({block:"center"});
    });
  }
  return {dirty:()=>dirty,dispose:()=>{
    window.removeEventListener("beforeunload",warnBeforeLeaving);
    window.removeEventListener("pageshow",updateDraftWarning);
    form.dispatchEvent(new Event("dispose"));
  }};
}
// Without this script the help lists the text to type.
for (const code of document.querySelectorAll(".search-help code[data-insert]")) {
  const target = document.getElementById(code.closest(".search-help").dataset.insertInto)
    || document.querySelector("input[name=expression]");
  if (!target) continue;
  // A text area starts with the cursor before its text.
  if (target.selectionEnd === 0) target.setSelectionRange(target.value.length, target.value.length);
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = code.textContent;
  button.addEventListener("click", () => {
    const text = code.dataset.insert;
    const start = target.selectionStart ?? target.value.length;
    target.setRangeText(text, start, start, "end");
    target.dispatchEvent(new Event("input", {bubbles:true}));
    const cursor = start + Number(code.dataset.cursor ?? text.length);
    target.focus();
    target.setSelectionRange(cursor, cursor);
  });
  code.replaceWith(button);
}
const tags = document.querySelector(".search-help[data-insert-into=template]");
if (tags) {
  const filter = document.createElement("input");
  filter.type = "search";
  filter.placeholder = say("Search template tags");
  filter.setAttribute("aria-label", filter.placeholder);
  const groups = [...tags.querySelectorAll("ul")];
  const count = document.createElement("output");
  count.setAttribute("aria-live", "polite");
  tags.querySelector("summary").after(filter, count);
  filter.oninput = () => {
    const term = filter.value.trim().toUpperCase();
    let matches = 0;
    for (const list of groups) {
      let visible = 0;
      for (const entry of list.children) {
        entry.hidden = !entry.textContent.toUpperCase().includes(term);
        if (!entry.hidden) visible++;
      }
      list.hidden = list.previousElementSibling.hidden = visible === 0;
      matches += visible;
    }
    count.textContent = " " + matches;
  };
  filter.onkeydown = event => {
    if (event.key !== "Enter" || event.isComposing) return;
    event.preventDefault();
    tags.querySelector("li:not([hidden]) button")?.click();
  };
}
const batch = document.getElementById("batch-selection");
if (batch) {
  const page = [...document.querySelectorAll("input[form='batch-selection']")];
  const key = "amc-selection-" + batch.dataset.key;
  const max = Number(batch.dataset.max);
  const selected = new Map();
  const selectPage = document.getElementById("select-page");
  const clearSelection = document.getElementById("clear-selection");
  const selectAll = document.getElementById("select-all");
  const matches = JSON.parse(batch.dataset.matches || "null");
  try {
    const saved=JSON.parse(sessionStorage.getItem(key) || "null");
    // Compact large submissions use a whole-file revision. Never promote old
    // off-page picks to a new snapshot when those rows cannot be checked.
    const recheck=saved?.version!==batch.dataset.version && !matches;
    const visibleVersions=new Map(page.map(c=>[c.name,c.value]));
    for (const [name, revision] of saved?.items || []) {
      if (recheck && visibleVersions.get(name)!==revision) continue;
      if (/^select_[0-9]+$/.test(name) && /^[a-f0-9]{64}$/.test(revision) &&
          selected.size < max && (!matches || matches[name] === revision))
        selected.set(name, revision);
    }
  } catch { selected.clear(); }
  const keyOf = box => box.name || box.dataset.copyOf;
  const visible = () => page.filter(box=>!box.closest("[hidden]"));
  let anchor = null;
  function resetRange() {
    anchor = null;
    batch.dispatchEvent(new Event("amc-reset-range"));
  }
  for (const c of page) {
    if (selected.get(keyOf(c)) !== c.value) selected.delete(keyOf(c));
    c.addEventListener("click", event => {
      const rows = visible();
      const start = rows.indexOf(anchor), end = rows.indexOf(c);
      const extend = event.shiftKey && start >= 0 && end >= 0;
      const range = extend ? rows.slice(Math.min(start,end), Math.max(start,end)+1) : [c];
      const checked = c.checked, origin = anchor;
      update(range, () => checked);
      anchor = extend ? origin : c;
    });
  }
  function sync() {
    for (const c of page) c.checked = selected.has(keyOf(c));
    const rows = visible();
    const onPage = rows.filter(c => c.checked);
    const hidden = selected.size - new Set(onPage.map(keyOf)).size;
    selectPage.disabled = !rows.length;
    document.getElementById("invert-page").disabled = !rows.length;
    selectPage.checked = onPage.length > 0 && onPage.length === rows.length;
    selectPage.indeterminate = onPage.length > 0 && onPage.length < rows.length;
    clearSelection.disabled = !selected.size;
    if (selectAll) selectAll.disabled = selected.size === Object.keys(matches).length;
    document.getElementById("batch-count").textContent = say("{count} selected", {count: selected.size});
    const outside = hidden ? " · " + say("{count} out of view",{count:hidden}) : "";
    document.getElementById("batch-hidden").textContent = outside;
    document.getElementById("selection-count").textContent = say("{count} selected (limit {limit})", {count: selected.size, limit: max}) + outside;
    for (const button of batch.querySelectorAll("button[name=action]")) {
      const limited=["script","pictures","manage_pictures","duplicate","clean","nfo"].includes(button.value);
      const over=limited && selected.size>Number(batch.dataset.scripts);
      button.disabled = !selected.size || over;
      button.title=over?say("Select up to {count} movies at once.",{count:batch.dataset.scripts}):"";
    }
    try {
      if (selected.size) sessionStorage.setItem(key, JSON.stringify({version:batch.dataset.version,items:[...selected]}));
      else sessionStorage.removeItem(key);
    } catch { /* Single page selection still works without browser storage. */ }
  }
  function update(items, choose, base=null) {
    if (!base) resetRange();
    const next = new Map(base || selected);
    for (const c of items) {
      if (choose(c)) next.set(keyOf(c), c.value);
      else next.delete(keyOf(c));
    }
    if (next.size > max) window.alert(say("Select up to {count} movies at once.", {count: max}));
    else {
      selected.clear();
      for (const [name, revision] of next) selected.set(name, revision);
    }
    sync();
    return next.size <= max;
  }
  // Take revisions only from validated selections, never the navigation handoff.
  batch.selectRange = (boxes,keep) =>
    update(boxes,()=>true,new Map([...selected].filter(([name])=>keep.has(name))));
  batch.onVisibilityChange = () => {resetRange();sync();};
  batch.movieSelection = () => selected.entries();
  batch.refreshMovie = (id,revision) => {
    if (selected.has("select_"+id)) {
      selected.set("select_"+id,revision);
      sync();
    }
  };
  const subset = document.getElementById("selection-by");
  const subsets = JSON.parse(batch.dataset.subsets);
  const versions = matches || JSON.parse(batch.dataset.extra);
  const headings = [...document.querySelectorAll(".group-row,.group-heading,.group-list>li")];
  function chooseSubset(key) {
    if (key === "group" && headings.length) {
      const active = document.querySelector(".active-movie");
      const at = headings.findLastIndex(h => active && (h.compareDocumentPosition(active) & Node.DOCUMENT_POSITION_FOLLOWING));
      key += Math.max(0,at);
    }
    const numbers = subsets[key];
    if (!numbers) {
      window.alert(say("Narrow the results before selecting this set. Limit: {count} movies.", {count:batch.dataset.scripts}));
      return;
    }
    update(numbers.map(n => ({name:"select_"+n,value:versions["select_"+n]})), () => true);
  }
  subset.onchange = () => {
    if (subset.value) chooseSubset(subset.value);
    subset.value = "";
  };
  headings.forEach((heading,index) => {
    const button = desktopButton(say("Select Whole Group"), () => chooseSubset("group"+index));
    button.className = "choose-group";
    (heading.querySelector("th") || heading).append(button);
  });
  if (!page.length) {
    selectPage.closest("label").hidden = true;
    document.getElementById("invert-page").hidden = true;
  }
  selectPage.onchange = () => update(visible(), () => selectPage.checked);
  document.getElementById("invert-page").onclick = () => update(visible(), c => !c.checked);
  clearSelection.onclick = () => { resetRange(); selected.clear(); sync(); };
  const invertMatches = document.getElementById("invert-matches");
  if (matches) {
    invertMatches?.addEventListener("click", () => {
      update(Object.entries(matches).map(([name,value]) => ({name,value})), c=>!selected.has(c.name));
    });
  } else {
    invertMatches?.form.addEventListener("formdata", event=>{
      event.formData.set("exclude",[...selected.keys()].map(k=>k.slice(7)).join(","));
    });
  }
  selectAll?.addEventListener("click", () => {
    resetRange();
    selected.clear();
    for (const [name, revision] of Object.entries(matches)) selected.set(name, revision);
    sync();
  });
  let keepSelection = false;
  batch.addEventListener("submit", event => {
    keepSelection = ["checkin","stats","loan"].includes(event.submitter?.value);
    if (["bulk", "duplicate"].includes(event.submitter?.value) &&
        !confirm(say("Apply this change to {count} selected movies?", {count: selected.size}))) {
      event.preventDefault();
      return;
    }
  });
  batch.addEventListener("formdata", event => {
    if (selected.size>Number(batch.dataset.scripts)) {
      for (const box of page) if (box.name) event.formData.delete(box.name);
      event.formData.set("picked_numbers",[...selected.keys()].map(k=>k.slice(7)).join(","));
      event.formData.set("catalog_revision",batch.dataset.version);
    } else for (const [name, revision] of selected) event.formData.set(name, revision);
    if (!keepSelection) {
      try { sessionStorage.removeItem(key); } catch { /* storage disabled */ }
    }
  });
  sync();
  document.getElementById("selection-tools").hidden = false;
}
const catalog = document.getElementById("catalog-keyboard");
if (catalog) {
  const search = catalog.querySelector("input[name=q]");
  const fragment = window.location.hash;
  if (/^#movie-[0-9]+$/.test(fragment)) {
    const movie = document.getElementById(fragment.slice(1));
    if (movie) movie.focus();
    else search.focus({preventScroll:true});
  }
  // Each occurrence has a focus anchor. Only the canonical checkbox submits a name.
  const allTitles = [...catalog.querySelectorAll("a[id^='movie-']")];
  catalog.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.metaKey ||
        event.ctrlKey || event.shiftKey) return;
    const titles = allTitles.filter(title=>!title.closest("[hidden]"));
    if (event.target === search && event.key === "ArrowDown" && titles.length) {
      event.preventDefault();
      titles[0].focus();
      return;
    }
    const current = titles.indexOf(event.target);
    if (current < 0 && event.target !== catalog) return;
    if (movement.includes(event.key)) {
      const index = current === -1 ? 0 : current + (event.key === movement[1] ? 1 : -1);
      if (titles[index]) { event.preventDefault(); titles[index].focus(); }
      else if (current >= 0 && !event.repeat) {
        const step = index < 0 ? -1 : 1;
        if (catalog.movePage?.(step)) event.preventDefault();
      }
      return;
    }
    if (current < 0) return;
    if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      titles[event.key === "Home" ? 0 : titles.length - 1].focus();
      return;
    }
    // Leave Enter to normal link navigation, including in the split preview.
    if (!batch || (event.key !== " " && event.key !== "F2")) return;
    const number = titles[current].id.split("-")[1];
    const checkbox = titles[current].closest("tr,article").querySelector("input[form=batch-selection]");
    if (!checkbox) return;
    event.preventDefault();
    if (event.repeat) return;
    if (event.key === " ") checkbox.click();
    else window.location.assign("/edit/" + number + "?" + batch.elements.catalog_query.value);
  });
  catalog.addEventListener("keydown", (event) => {
    if (event.target !== catalog || event.altKey || event.ctrlKey || event.metaKey || event.repeat) return;
    if (event.key === "/") {
      event.preventDefault();
      catalog.querySelector("input[name=q]").focus();
      return;
    }
    const prefix = {s: "/statistics?", l: "/loan-history?", n: "/edit/new"}[event.key.toLowerCase()];
    const link = prefix && document.querySelector("header a[href^='" + prefix + "']");
    if (link) {
      event.preventDefault();
      link.click();
    }
  });
}
"""
    + web_recovery.SCRIPT
    + INLINE_SCRIPT
    + PICTURE_VIEWER_SCRIPT
    + TRANSFER_SCRIPT
    + web_server_files.SCRIPT
    + web_health.SCRIPT
    + MEDIA_SCRIPT
    + web_search_sites.SCRIPT
    + """
const dropZones = "[data-picture-form],label:has(input[type=file]),[data-drop-number]";
if (document.querySelector(dropZones)) {
  const dialog = document.getElementById("picture-drop");
  let over = null;
  const mark = zone => {
    if (zone === over) return;
    if (over) over.removeAttribute("data-drop-over");
    if (zone) zone.setAttribute("data-drop-over", "");
    over = zone;
  };
  const zoneOf = event => {
    const node = event.target.nodeType === 1 ? event.target : event.target.parentElement;
    return node ? node.closest(dropZones) : null;
  };
  const carriesFiles = event => Boolean(event.dataTransfer) && [...event.dataTransfer.types].includes("Files");
  document.addEventListener("dragover", event => {
    if (!carriesFiles(event)) return;
    // A file dropped beside a target must not replace the page and lose edits.
    event.preventDefault();
    const zone = zoneOf(event);
    event.dataTransfer.dropEffect = zone ? "copy" : "none";
    mark(zone);
  });
  document.addEventListener("dragleave", event => { if (!event.relatedTarget) mark(null); });
  document.addEventListener("drop", event => {
    if (!carriesFiles(event)) return;
    event.preventDefault();
    const zone = zoneOf(event);
    mark(null);
    const file = event.dataTransfer.files[0];
    if (!zone || !file) return;
    const onMovie = zone.hasAttribute("data-drop-number");
    const input = (onMovie ? dialog : zone).querySelector("input[type=file]");
    const files = input.multiple ? [...event.dataTransfer.files] : [file];
    if (input.accept.startsWith("image/") && files.some(item => !item.type.startsWith("image/"))) {
      window.alert(say("Drop a picture file."));
      return;
    }
    const kept = new DataTransfer();
    for (const item of files) kept.items.add(item);
    input.files = kept.files;
    if (!onMovie) {
      input.dispatchEvent(new Event("change", {bubbles:true}));
      return;
    }
    showCatalogPictureDrop(dialog, zone, file, false);
  });
  if (dialog) dialog.querySelector("[data-close]").onclick = () => dialog.close();
}
for (const form of document.querySelectorAll("[data-picture-form]")) {
  const file = form.querySelector("input[type=file]");
  const panel = form.querySelector("[data-crop-preview]");
  const image = panel.querySelector("img");
  const box = panel.querySelector("span");
  const sliders = [...panel.querySelectorAll("[data-crop]")];
  const numbers = sliders.map(slider => form.elements[slider.dataset.crop]);
  let url;
  const draw = () => {
    const [left, top, width, height] = sliders.map(slider => Number(slider.value));
    const w = image.naturalWidth;
    const h = image.naturalHeight;
    box.style.left = 100 * left / w + "%";
    box.style.top = 100 * top / h + "%";
    box.style.width = 100 * width / w + "%";
    box.style.height = 100 * height / h + "%";
  };
  file.addEventListener("change", () => {
    if (url) URL.revokeObjectURL(url);
    panel.hidden = true;
    sliders.forEach(slider => { slider.disabled = true; });
    numbers.forEach(input => { input.value = ""; });
    if (file.files.length) {
      url = URL.createObjectURL(file.files[0]);
      image.src = url;
    } else {
      image.removeAttribute("src");
    }
  });
  image.addEventListener("load", () => {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const limits = [image.naturalWidth - 1, image.naturalHeight - 1, image.naturalWidth, image.naturalHeight];
    sliders.forEach((slider, index) => {
      slider.min = index < 2 ? 0 : 1;
      slider.max = limits[index];
      slider.value = index < 2 ? 0 : limits[index];
      slider.disabled = false;
    });
    panel.hidden = false;
    draw();
  });
  sliders.forEach(slider => slider.addEventListener("input", () => {
    sliders[2].value = Math.min(Number(sliders[2].value), image.naturalWidth - Number(sliders[0].value));
    sliders[3].value = Math.min(Number(sliders[3].value), image.naturalHeight - Number(sliders[1].value));
    sliders.forEach((item, index) => { numbers[index].value = item.value; });
    draw();
  }));
}

"""
)


_REST_LIMIT, _REST_SECONDS = 1024**2, 1.0


def read_rest(connection: socket.socket, headers: Message | None) -> None:
    """Take in the form of a request that is answered already.

    Closing a connection with unread data makes the system reset it, most of all on Windows.
    The visitor then sees a connection error and not the answer. The limits keep a visitor who
    sends a lot, or slowly, from using the server.
    """
    text = (headers.get("Content-Length") or "") if headers is not None else ""
    if not (text.isascii() and text.isdecimal() and 0 < int(text[:20]) <= _REST_LIMIT):
        return
    # The start of the form can be in a buffer already, so the end may never come from here.
    # The visitor closes the connection after the answer, and that ends the wait.
    end = time.monotonic() + _REST_SECONDS
    try:
        connection.shutdown(socket.SHUT_WR)
        while (left := end - time.monotonic()) > 0:
            connection.settimeout(left)
            if not connection.recv(65536):
                return
    except OSError:
        return


def _background_import(form: dict[str, str]) -> bool:
    return form.get("background") == "1" and not any(
        field in form for field in ("inspect_tables", "revise", "scan")
    )


def handler_for(state: CatalogWebState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        error_message_format = BaseHTTPRequestHandler.error_message_format.replace(
            "<title>", "<title>AMC Python - ", 1
        )

        # A visitor who stops reading or sending must not hold up the others.
        catalog_state = state
        timeout = 60
        _sent: frozenset[str] = frozenset()
        _token_valid: bool | None = None
        _body_read = False
        _started = 0.0

        def handle_one_request(self) -> None:
            state = self.catalog_state
            self._started = time.monotonic()
            try:
                super().handle_one_request()
            except Exception:
                if hasattr(self, "path"):
                    state.requests.record(self.command or "", self.path, 500, self._started)
                raise

        def finish(self) -> None:
            super().finish()
            if not self._body_read:
                read_rest(self.connection, getattr(self, "headers", None))

        def version_string(self) -> str:
            # The version of Python is nobody's business.
            return "AMC-Python"

        def send_header(self, keyword: str, value: str) -> None:
            self._sent |= {keyword.casefold()}
            super().send_header(keyword, value)

        def end_headers(self) -> None:
            for name, value in (
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ):
                if name.casefold() not in self._sent:
                    self.send_header(name, value)
            super().end_headers()
            self._sent = frozenset()

        def _secure(self) -> bool:
            """Tell whether cookies need HTTPS: by choice, or because a local proxy uses it."""
            state = self.catalog_state
            scheme = self.headers.get("X-Forwarded-Proto", "").rpartition(",")[2].strip()
            https = scheme.casefold() == "https" and is_local_name(self.client_address[0])
            return https or (state.auth is not None and state.auth.secure)

        def _host_refused(self) -> bool:
            """Answer a page of another website that calls this server by its own name."""
            state = self.catalog_state
            address = cast(HTTPServer, self.server).server_address
            if state.auth and not is_local_name(str(address[0])):
                if editor_host_allowed(self.headers.get("Host", ""), state.lan_ip):
                    return False
            elif not rebound_host(self.headers, (str(address[0]), int(address[1]))):
                return False
            self.send_error(
                421,
                "Unknown host name",
                "Open this server with the address 127.0.0.1 or localhost. Behind a proxy, "
                "let the proxy listen on another port.",
            )
            return True

        def _client(self) -> str:
            state = self.catalog_state
            assert state.auth is not None
            known = state.auth.known(self.headers.get("Cookie", ""))
            peer, forwarded = self.client_address[0], self.headers.get("X-Forwarded-For", "")
            return f"known {known}" if known else client_name(peer, forwarded)

        def log_request(self, code="-", size="-"):
            # URLs can contain catalog searches, movie names and preview tokens.
            state = self.catalog_state
            self.log_message("HTTP %s %s", code, size)
            if isinstance(code, int) and hasattr(self, "path"):
                state.requests.record(self.command or "", self.path, int(code), self._started)

        def parse_request(self) -> bool:
            valid = super().parse_request()
            self.catalog_state = state
            if valid and state.auth and len(state.paths) > 1 and not self.path.startswith("/api/"):
                self.catalog_state = state.for_session(self._session())
            # Each visitor chooses the title that pages show.
            use_request_style(title_style_from(self._preferences()) if valid else STANDARD)
            html.use_language(self._language() if valid else "en")
            use_display(self._preferences() if valid else {})
            return valid

        def send_error(
            self, code: int, message: str | None = None, explain: str | None = None
        ) -> None:
            """Answer with an error page in the language of the visitor."""
            if html.language() == "en" or getattr(self, "path", "").startswith("/api/"):
                super().send_error(code, message, explain)
                return
            title, standard = self.responses.get(code, ("Error", ""))
            data = html.finish(
                f"<!doctype html><html lang='{html.language()}'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width'>"
                f"<title>AMC Python - {html.shown(message or title)}</title></head><body>"
                f"<h1>{html.shown(message or title)}</h1><p>{html.shown(explain or standard)}</p>"
                f"<p>Error {code}</p></body></html>"
            ).encode()
            self.log_error("code %d, message %s", code, message or title)
            self.send_response(code, message)
            self.send_header("Connection", "close")
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _session(self) -> str | None:
            state = self.catalog_state
            return state.auth.session(self.headers.get("Cookie", "")) if state.auth else None

        def _preferences(self) -> dict[str, str]:
            return read_preferences(self.headers.get("Cookie", ""))

        def _choices(self, form_name: str) -> dict[str, str]:
            return read_choices(self.headers.get("Cookie", ""), form_name)

        def _choices_cookie(self, form_name: str, form: dict[str, str]) -> str:
            return choices_cookie(form_name, form, secure=self._secure())

        def _language(self) -> str:
            chosen = self._preferences().get("lang")
            return chosen or editor_language(self.headers.get("Accept-Language", ""))

        def _redirect(self, location: str, *, cookie: str | tuple[str, ...] | None = None) -> None:
            self.send_response(303)
            self.send_header("Location", location)
            self.send_header("Cache-Control", "no-store")
            for item in (cookie,) if isinstance(cookie, str) else cookie or ():
                self.send_header("Set-Cookie", item)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _form(self, *, files: bool = True) -> tuple[dict[str, str], dict[str, Upload]]:
            content_type = self.headers.get_content_type()
            if content_type not in {"application/x-www-form-urlencoded", "multipart/form-data"}:
                raise ValueError("unsupported form encoding")
            length = int(self.headers.get("Content-Length", "0"))
            multipart = files and content_type == "multipart/form-data"
            limit = UPLOAD_LIMIT if multipart else FORM_LIMIT
            if not 0 < length <= limit:
                raise ValueError("invalid form size")
            self._body_read = True
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("incomplete form")
            if content_type == "multipart/form-data":
                return parse_upload(self.headers["Content-Type"], body)
            fields = parse_qs(body.decode(), keep_blank_values=True, max_num_fields=1000)
            if any(len(values) != 1 for values in fields.values()):
                raise ValueError("duplicate form value")
            return {key: values[0] for key, values in fields.items()}, {}

        def _download(
            self, name: str, content_type: str, data: bytes, *, cookie: str | None = None
        ) -> None:
            self.send_response(200)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _file_choices(self) -> web_history.FileChoices:
            return web_history.FileChoices.read(
                self.catalog_state.primary.paths, self.headers.get("Cookie", "")
            )

        def _navigation_actions(self, query: str) -> str:
            state = self.catalog_state
            auth, session = state.auth, self._session()
            links = "<a href='/share.png'>Phone QR</a>" if state.qr else ""
            if not auth:
                return links
            if not session:
                return links + '<a href="/login">Sign in to edit</a>'
            csrf = state.csrf(session)
            account = post_form("/logout", csrf, "<button>Sign out</button>")
            if auth.editor(session):
                if state.service.is_writable:
                    values = html.escape(urlencode(_catalog_query_values(query)), quote=True)
                    links += catalog_servers(os.environ.get("AMC_WEB_CATALOG_URLS", ""))
                    links += "<a href='/edit/new'>Add movie</a>"
                    links += f"<a href='/manage?{values}'>Manage catalog</a>"
                    account += post_form("/revoke", csrf, "<button>Sign out all browsers</button>")
                else:
                    links += "<a href='/bugs'>Read-only</a>"
            return (
                links
                + f"<details class='account-menu'><summary>Account</summary><div>{account}</div></details>"
            )

        def _navigation(self, *, actions: bool = True) -> str:
            state = self.catalog_state
            parsed = urlparse(self.path)
            if parsed.path == "/login" or (
                state.auth and state.auth.private and not self._session()
            ):
                return ""
            query = (
                parsed.query
                if parsed.path in {"/statistics", "/reports", "/loan-history", "/manage"}
                or parsed.path.startswith(("/edit/", "/movie/"))
                else ""
            )
            return _app_header(
                state.service.path.name,
                html.escape(urlencode(_catalog_query_values(query)), quote=True),
                _hidden_links(self._preferences()),
                self._navigation_actions(query) if actions else "",
                offline=state.auth is None,
                current=parsed.path,
            )

        def _editor_page(
            self,
            title: str,
            body: str,
            *,
            status: int = 200,
            back: str = "/",
            cookie: str | None = None,
        ) -> None:
            route = urlparse(self.path)
            management = route.path.startswith("/manage/")
            title_class = " class='manage-title'" if management or route.path == "/manage" else ""
            tools = ""
            if management and status < 400:
                suffix = urlencode(_catalog_query_values(route.query))
                href = "/manage" + ("?" + suffix if suffix else "")
                tools = (
                    f"<a class='all-tools' href='{html.escape(href, quote=True)}'>Catalog tools</a>"
                )
            self._html(
                _page(
                    title,
                    f"{self._navigation(actions=status < 400)}<header{title_class}><a href='{html.escape(back, quote=True)}'>← Catalog</a><h1>{html.shown(title)}</h1>{tools}</header><main>{page_help(urlparse(self.path).path)}{body}</main>",
                ),
                no_store=True,
                status=status,
                cookie=cookie,
            )

        def _editor_get(self, path: str, service: CatalogService, csrf: str) -> None:
            state = self.catalog_state
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[2] == "play":
                web_server_files.play_video(
                    self, state.media_root, service.path, service.catalog.get(int(parts[1]))
                )
                return
            if path == "/edit/new":
                from .schema_review import new_movie

                self._editor_page(
                    "Add movie",
                    movie_form(
                        new_movie(service.catalog.metadata, service.path, state.pictures.keeps),
                        service.catalog.metadata,
                        csrf=csrf,
                        adding=True,
                        catalog=service.catalog,
                        lists=state.entry.lists(),
                    ),
                )
                return
            if (
                len(parts) not in {2, 3, 4}
                or not parts[1].isascii()
                or not parts[1].isdecimal()
                or (len(parts) > 2 and parts[2] not in {"extras", web_extra_values.NAME})
            ):
                self.send_error(404)
                return
            movie = service.catalog.get(int(parts[1]))
            if parts[2:] == [web_extra_values.NAME]:
                body = web_extra_values.values_page(movie, service, csrf)
                self._editor_page("Extra Values", body)
                return
            if len(parts) == 3:
                query = urlparse(self.path).query
                self._editor_page(
                    "Manage Extras",
                    extras_page(movie, service, csrf, query, state.pictures, state.entry.lists()),
                )
                return
            if len(parts) == 4:
                position = extra_position(parts[3], movie)
                self._editor_page(
                    "Edit Extra",
                    extra_page(movie, position, service, csrf, state.pictures, state.entry.lists()),
                )
                return
            revision = f"<input type='hidden' name='revision' value='{movie_revision(movie)}'>"
            links = f"<p><a href='/edit/{movie.number}/extras'>Manage Extras</a></p>"
            links += web_extra_values.values_link(movie, service.catalog.metadata)
            actions = links + post_form(
                f"/edit/{movie.number}/checked",
                csrf,
                revision + f"<button>{'Uncheck' if movie.checked else 'Check'}</button>",
            )
            if movie.borrower:
                actions += post_form(
                    f"/edit/{movie.number}/in",
                    csrf,
                    revision
                    + f"<label>Borrower <input readonly value='{html.escape(movie.borrower, quote=True)}'></label>"
                    + "<button>Check in</button>",
                )
            else:
                suggestions = "".join(
                    f"<option value='{html.escape(value, quote=True)}'>"
                    for value in service.borrowers()
                )
                actions += post_form(
                    f"/edit/{movie.number}/out",
                    csrf,
                    revision
                    + "<label>Borrower <input name='borrower' list='borrowers' required></label>"
                    f"<datalist id='borrowers'>{suggestions}</datalist><button>Check out</button>",
                )
            actions += post_form(
                f"/edit/{movie.number}/number",
                csrf,
                revision
                + text_input("number", "Movie number", movie.number, inputmode="numeric")
                + "<label><input type='checkbox' name='swap' value='1'> "
                "Swap if another movie has this number</label><button>Change number</button>",
            )
            actions += post_form(
                f"/edit/{movie.number}/remove",
                csrf,
                revision
                + "<label><input type='checkbox' name='confirm' value='yes' required> Confirm removal</label>"
                "<button>Remove movie</button>",
            )
            actions += picture_form(movie.number, csrf, revision)
            actions += post_form(
                f"/edit/{movie.number}/picture",
                csrf,
                revision
                + text_input("picture_link", "Picture file in the catalog folder")
                + "<button>Link picture</button>",
            )
            if state.scripts_dir is not None:
                actions += (
                    f"<p class='movie-script-links'><a href='/manage/scripts?numbers={movie.number}'>Run a script</a> "
                    f"<a href='/manage/script-sources?numbers={movie.number}'>Script Sources</a></p>"
                )
            actions += post_form(
                f"/edit/{movie.number}/clear-picture",
                csrf,
                revision + "<button>Clear picture</button>",
            )
            if os.environ.get("OMDB_API_KEY"):
                actions += post_form(
                    f"/edit/{movie.number}/imdb",
                    csrf,
                    revision
                    + text_input("imdb", "IMDb ID or URL", movie.url)
                    + "<button>Preview IMDb update</button>",
                )
            context = _catalog_query_values(urlparse(self.path).query)
            query = urlencode(context)
            traversal = _movie_navigation(
                service,
                movie.number,
                context,
                False,
                editor=True,
                hidden_groups=frozenset(self.headers.get("X-AMC-Hidden-Groups", "").split(","))
                - {""},
            )
            self._editor_page(
                "Edit movie",
                traversal
                + movie_form(
                    movie,
                    service.catalog.metadata,
                    csrf=csrf,
                    adding=False,
                    catalog_query=query,
                    catalog=service.catalog,
                    lists=state.entry.lists(),
                )
                + actions,
                back=f"/?{query}#movie-{movie.number}" if query else f"/#movie-{movie.number}",
            )

        def _manage_get(self, path: str, query: str, service: CatalogService, csrf: str) -> None:
            state = self.catalog_state
            mark = file_mark(service.file_revision)
            with state._lock:
                pending_scan = state.scans.current(self._session() or "")
            if pending_scan and path == pending_scan.path:
                self._editor_page(web_scan.title(path), pending_scan.page(csrf))
                return
            if path == "/manage":
                links = catalog_tools(
                    query, state.scripts_dir is not None, self._has_readers(), home=True
                )
                if pending_scan:
                    history_actions = (
                        f"<p><a href='{pending_scan.path}'>Check progress</a> · "
                        f"{html.shown(web_scan.title(pending_scan.path))}</p>"
                    )
                else:
                    history_actions = post_form(
                        web_scan.HEALTH,
                        csrf,
                        mark
                        + "<button name='background' value='1'>Check catalog health in background</button>",
                    )
                if service.can_undo:
                    history_actions += post_form(
                        "/manage/undo",
                        csrf,
                        mark
                        + state.history.controls("undo", self._session() or "")
                        + "<button>Undo last change</button>",
                    )
                if service.can_redo:
                    history_actions += post_form(
                        "/manage/redo",
                        csrf,
                        mark
                        + state.history.controls("redo", self._session() or "")
                        + "<button>Redo last change</button>",
                    )
                history_actions += "<p><a href='/manage/backup#catalog-files'>Catalog files</a></p>"
                notice = _outside_notice(state.outside_pictures())
                self._editor_page(
                    "Manage catalog",
                    f"{notice}{links}<div class='tool-history'>{history_actions}</div>",
                )
            elif path == "/manage/collections":
                body = web_collections.collections_page(service.catalog, query, csrf, mark)
                self._editor_page("Smart Collections", body)
            elif path == "/manage/insights":
                body = web_collections.insights_page(service.catalog, query, csrf, mark)
                self._editor_page("Collection Insights", body)
            elif path in web_maintenance.TITLES:
                numbers = parse_qs(query).get("numbers", [""])[0]
                self._editor_page(
                    web_maintenance.TITLES[path], web_maintenance.page(path, service, csrf, numbers)
                )
            elif path == "/manage/readers":
                assert state.auth is not None
                self._editor_page("Reader accounts", readers_page(state.auth, csrf))
            elif path == "/manage/import":
                if parse_qs(query).get("from") == ["jellyfin"]:
                    self._editor_page("Import Jellyfin", jellyfin_form(csrf), back="/manage/import")
                    return
                self._editor_page(
                    "Import or merge catalog",
                    import_form(csrf, self._choices("import"), service.catalog.metadata),
                )
            elif path == "/manage/media-files":
                try:
                    options = web_server_files.listing(state.media_root, service.path, query)
                except (OSError, RuntimeError, ValueError):
                    self._json({}, status=422)
                else:
                    self._json(options)
            elif path == "/manage/media":
                self._editor_page(
                    "Import media folder",
                    media_form(csrf, self._choices("media"), state.media_root),
                )
            elif path == "/manage/template":
                self._editor_page(
                    "Preview HTML template",
                    template_page(
                        state.templates, self._session() or "", service.catalog, csrf, query
                    ),
                )
            elif path == "/manage/export":
                session = self._session() or ""
                saved_tpls = state.templates.all(session) if session else {}
                self._editor_page(
                    "Export catalog",
                    export_form(
                        csrf,
                        _catalog_query_values(query),
                        service.catalog.metadata,
                        numbers=parse_qs(query).get("numbers", [""])[0],
                        chosen=self._choices("export"),
                        saved_templates=saved_tpls or None,
                    ),
                )
            elif path == "/manage/backup":
                self._editor_page(
                    "Backups",
                    web_backups.backups_page(service, csrf, query)
                    + web_history.catalog_page(
                        service, state.primary.paths, csrf, self._file_choices()
                    ),
                )
            elif path == "/manage/restore":
                self._editor_page("Restore backup", web_backups.restore_page(service, csrf, query))
            elif path == "/manage/backup/report":
                self._editor_page("Archive report", web_backups.report_page(service))
            elif path == "/manage/backup/download":
                self._download(*web_backups.download(service, query))
            elif path == "/manage/pictures":
                self._editor_page(
                    "Clear pictures",
                    post_form(
                        path,
                        csrf,
                        mark
                        + text_input("numbers", "Movie numbers (comma-separated)")
                        + "<button>Clear pictures</button>",
                    ),
                )
            elif path == "/manage/convert-pictures":
                self._editor_page(
                    "Manage pictures",
                    convert_pictures_form(
                        csrf,
                        service.catalog.metadata,
                        mark,
                        parse_qs(query).get("numbers", [""])[0],
                    ),
                )
            elif path == "/manage/assign-pictures":
                self._assign_pictures_page(query, service, csrf)
            elif path == "/manage/duplicates":
                self._editor_page("Review duplicates", web_duplicates.groups_page(service, csrf))
            elif path == "/manage/health":
                options_health = parse_qs(query)
                if "thumbnail" in options_health:
                    token = options_health.get("preview", [""])[0]
                    repair_change = state.pending_change(self._session() or "", token)
                    if repair_change.action != "repair_links":
                        raise KeyError(token)
                    number = int(options_health["thumbnail"][0])
                    source, digest = repair_change.policy["plan"].matches[number]
                    self._poster(service, Movie(picture=str(source)), thumbnail_digest=digest)
                    return
                report = web_health.inspect(service.catalog, _pictures(service))
                self._editor_page("Catalog health check", web_health.page(report, csrf, mark))
            elif path == "/manage/html-export":
                catalog_dir = service.path.parent
                default_folder = str(catalog_dir / "Template")
                self._editor_page(
                    "Export HTML site",
                    post_form(
                        "/manage/html-export",
                        csrf,
                        "<p>Render a multi-page HTML site using AMC-style template files. "
                        "The folder must contain <code>full.html</code> (catalog page) "
                        "and/or <code>individual.html</code> (one page per movie).</p>"
                        + text_input("template_folder", "Template folder", default_folder)
                        + text_input(
                            "output_folder", "Output folder", str(catalog_dir / "html_export")
                        )
                        + text_input(
                            "filename", "Individual page filename pattern", "{number}.html"
                        )
                        + "<label><input type='checkbox' name='copy_pictures' value='1'> Copy pictures</label>"
                        + "<button>Export HTML site</button>",
                    ),
                )
            elif path == "/manage/custom-fields":
                self._custom_fields_page(service, csrf)
            elif path == "/manage/defaults":
                self._editor_page(
                    "Default values", defaults_form(service.catalog, csrf, state.entry.lists())
                )
            elif path == "/manage/lists":
                name = parse_qs(query).get("list", [""])[0]
                self._editor_page(
                    "Suggestion lists", lists_page(state.entry, service.catalog, csrf, name)
                )
            elif path == "/manage/name-rules":
                self._editor_page("File name replacements", rules_page(state.entry, csrf))
            elif path == "/manage/properties":
                self._editor_page(
                    "Catalog properties", properties_form(service.catalog, csrf, service.path)
                )
            elif path == "/manage/renumber":
                self._editor_page(
                    "Renumber movies",
                    renumber_form(
                        csrf,
                        len(service.catalog),
                        service.catalog.metadata,
                        self._choices("renumber"),
                        mark,
                    ),
                )
            elif path == "/manage/sort-extras":
                self._editor_page(
                    "Sort Extras", sort_form(csrf, _catalog_query_values(query), mark)
                )
            elif path == "/manage/script-sources":
                self._editor_page("Script Sources", script_sources_page(service, query, csrf))
            elif path == "/manage/scripts" and state.scripts_dir is not None:
                self._script_manager(query, csrf)
            elif path == "/manage/scripts/properties" and state.scripts_dir is not None:
                self._script_properties(parse_qs(query).get("script", [""])[0], csrf)
            elif path == "/manage/scripts/locks" and state.scripts_dir is not None:
                self._editor_page("Lock fields", locks_page(service.catalog.metadata, csrf))
            elif path == "/manage/scripts/versions" and state.scripts_dir is not None:
                self._script_versions(parse_qs(query), csrf)
            elif path == "/manage/scripts/edit" and state.scripts_dir is not None:
                selected = parse_qs(query).get("script", [""])[0]
                scripts = state.scripts()
                if selected not in scripts:
                    self.send_error(404)
                    return
                try:
                    source = _read_source(scripts[selected])
                except (OSError, ValueError) as error:
                    self._editor_page(
                        "Edit Script", f"<p role='alert'>{html.shown(error)}</p>", status=422
                    )
                    return
                self._script_editor(selected, source, source, csrf)
            elif path == "/manage/search-sites":
                sites_path = service.path.parent / "web-search-sites.json"
                sites = read_sites(sites_path) if sites_path.is_file() else state.search_sites
                self._editor_page(
                    "Search site links",
                    web_search_sites.editor(
                        sites, service.catalog.metadata, list_revision(sites), csrf
                    ),
                )
            elif path == "/manage/batch-edit":
                params = parse_qs(query, keep_blank_values=True)
                numbers_raw = params.get("numbers", [""])[0]
                catalog_query = params.get("catalog_query", [""])[0]
                selected_numbers = movie_numbers(numbers_raw) if numbers_raw else []
                if len(selected_numbers) > MAX_BATCH_MOVIES:
                    raise ValueError("Too many movies selected.")
                selected_movies = [service.catalog.get(n) for n in selected_numbers]
                if not selected_movies:
                    self._editor_page("Edit selection fields", "<p>No movies selected.</p>")
                    return
                self._editor_page(
                    "Edit selection fields",
                    web_batch.editor(service, csrf, selected_movies, catalog_query),
                    back="/?" + urlencode(_catalog_query_values(catalog_query))
                    if catalog_query
                    else "/",
                )
            elif path == "/manage/portable":
                catalog_dir = service.path.parent
                default_dest = str(catalog_dir / (service.path.stem + "_portable.zip"))
                template_dir = str(catalog_dir / "Template")
                self._editor_page(
                    "Pack portable ZIP",
                    post_form(
                        "/manage/portable",
                        csrf,
                        "<p>Pack the catalog and its pictures into a self-contained ZIP archive "
                        "that can be opened on any computer with AMC Python.</p>"
                        + text_input("destination", "Destination ZIP path", default_dest)
                        + text_input("template_folder", "Template folder (optional)", template_dir)
                        + "<label><input type='checkbox' name='leave_out_missing' value='1'> "
                        "Skip missing picture files (keep link, omit file)</label>"
                        + "<button>Pack archive</button>",
                    ),
                )
            elif path == web_nfo.PATH:
                self._editor_page("Import NFO folder", web_nfo.page(csrf, mark))
            elif path == "/manage/sync-start":
                catalog_dir = service.path.parent
                stem = service.path.stem
                self._editor_page(
                    "Prepare catalog for sync",
                    post_form(
                        "/manage/sync-start",
                        csrf,
                        mark + "<p>Assign persistent IDs to every movie and create the common copy "
                        "(and optionally a second working copy). Do this once before branching.</p>"
                        + text_input(
                            "common",
                            "Common copy path (new file)",
                            str(catalog_dir / f"{stem}_common{service.path.suffix}"),
                        )
                        + text_input("other", "Second working copy (optional, new file)", "")
                        + "<button>Prepare copies</button>",
                    ),
                )
            elif path == "/manage/sync":
                params = parse_qs(query, keep_blank_values=True)
                other_val = params.get("other", [""])[0]
                common_val = params.get("common", [""])[0]
                form_body = (
                    "<p>Compare this catalog against another working copy using the common base. "
                    "Review the differences and apply choices.</p>"
                    + text_input("other", "Other working copy path", other_val)
                    + text_input("common", "Common copy path", common_val)
                    + "<button name='action' value='compare'>Compare</button>"
                )
                body = upload_form(csrf) + post_form("/manage/sync", csrf, form_body)
                if other_val and common_val:
                    from .sync import SyncReview

                    try:
                        review = SyncReview(
                            service, Path(other_val), Path(common_val), allow_manual=True
                        )
                        body = comparison_form(review, csrf) + body
                    except (ValueError, OSError) as err:
                        body += f"<p role='alert'>{html.shown(err)}</p>"
                self._editor_page("Catalog sync", body)
            else:
                self.send_error(404)

        def _has_readers(self) -> bool:
            state = self.catalog_state
            return state.auth is not None and bool(state.auth.readers)

        def _assign_pictures_page(self, query: str, service: CatalogService, csrf: str) -> None:
            path = "/manage/assign-pictures"
            params = parse_qs(query, keep_blank_values=True)
            numbers = params.get("numbers", [""])[0]
            if not numbers:
                self._editor_page(
                    "Assign pictures",
                    f"<form method='get' action='{path}'>"
                    + text_input("numbers", "Movie numbers (comma-separated)")
                    + "<button>Choose movies</button></form>",
                )
                return
            try:
                requested = [int(value.strip()) for value in numbers.split(",")]
                if not 1 <= len(requested) <= MAX_BATCH_MOVIES or len(set(requested)) != len(
                    requested
                ):
                    raise ValueError(f"Choose between 1 and {MAX_BATCH_MOVIES} distinct movies.")
                movies = [service.catalog.get(number) for number in requested]
            except (KeyError, ValueError) as error:
                self._editor_page(
                    "Assign pictures", f"<p role='alert'>{html.shown(error)}</p>", status=422
                )
                return
            rows = "".join(
                f"<input type='hidden' name='revision_{movie.number}' value='{movie_revision(movie)}'>"
                f"<label>#{movie.number} {html.escape(shown_title(movie))} "
                f"<input type='file' name='picture_{movie.number}' accept='image/*'></label>"
                + f"<details><summary>Crop #{movie.number} in pixels</summary>"
                + "".join(
                    f"<label>{key.title()} <input type='number' min='0' name='{key}_{movie.number}'></label>"
                    for key in ("left", "top", "width", "height")
                )
                + "</details>"
                for movie in movies
            )
            catalog_query = urlencode(_catalog_query_values(params.get("catalog_query", [""])[0]))
            back = _catalog_back_link(catalog_query)
            form = post_form(
                path,
                csrf,
                f"<input type='hidden' name='catalog_query' value='{html.escape(catalog_query, quote=True)}'>"
                "<label>Picture for all selected movies <input type='file' name='shared' accept='image/*'></label>"
                "<label>Picture storage <select name='storage'>"
                + "".join(f"<option>{label}</option>" for label in UPLOAD_STORAGE)
                + "</select></label>"
                f"<fieldset class='picture-assignments'><legend>Or choose individual pictures</legend>{rows}</fieldset>"
                "<button>Save pictures</button>",
                attributes="enctype='multipart/form-data' class='workflow-form'",
            )
            self._editor_page(
                "Assign pictures",
                f"<p><a href='{back}'>Back to catalog</a></p><p>{len(movies)} selected. "
                f"Movies without a chosen picture keep their current picture.</p>{form}",
            )

        def _convert_pictures(self, service: CatalogService, form: dict[str, str]) -> None:
            text = form.get("numbers", "").strip()
            numbers = (
                [int(item.strip()) for item in text.split(",")]
                if text
                else [movie.number for movie in service.catalog]
            )
            preview = form.get("preflight") == "1"
            work = service.preview_pictures if preview else service.convert_pictures
            result = work(numbers, picture_job(form, service.picture_folders))
            problems = "".join(f"<li>{html.shown(item)}</li>" for item in result.problems[:100])
            self._editor_page(
                "Manage pictures",
                f"<p role='status'>{html.shown(result.summary(done=not preview))}</p>"
                + (f"<ul>{problems}</ul>" if problems else "")
                + "<p><a href='/manage/convert-pictures'>Back to Manage pictures</a></p>",
            )

        def _assign_pictures(
            self, service: CatalogService, form: dict[str, str], uploads: dict[str, Upload]
        ) -> str:
            requested = [
                int(name.removeprefix("revision_")) for name in form if name.startswith("revision_")
            ]
            if not 1 <= len(requested) <= MAX_BATCH_MOVIES or len(set(requested)) != len(requested):
                raise ValueError("Choose distinct movies before assigning pictures.")
            if set(uploads) - {"shared", *(f"picture_{number}" for number in requested)}:
                raise ValueError("An upload does not match the selected movies.")
            shared = uploads.get("shared")
            if shared is not None and len(uploads) != 1:
                raise ValueError("Choose either a shared picture or individual pictures.")
            assignments = {}
            crops = {}
            for number in requested:
                box = crop_from(
                    {k: form.get(f"{k}_{number}", "") for k in ("left", "top", "width", "height")}
                )
                if box is not None:
                    crops[number] = box
                upload = shared or uploads.get(f"picture_{number}")
                if upload is None:
                    continue
                movie = service.catalog.get(number)
                if movie_revision(movie) != form.get(f"revision_{number}"):
                    raise ValueError("A movie changed. Reopen Assign pictures and try again.")
                assignments[number] = upload.data
            if not assignments:
                raise ValueError("Choose at least one picture.")
            storage = form.get("storage", "Embedded")
            service.upload_pictures(
                assignments, **upload_storage(UPLOAD_STORAGE.get(storage, "")), crops=crops
            )
            query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
            return f"/?{query}" if query else "/"

        def _custom_fields_page(self, service: CatalogService, csrf: str) -> None:
            self._editor_page("Custom Field Definitions", definitions_page(service, csrf))

        def _review_definitions(self, plan: DefinitionsPlan, session: str, csrf: str) -> None:
            state = self.catalog_state
            token = state.stage(session, "fields", plan.catalog, {"confirm": plan.lost > 0})
            self._editor_page(
                "Review Field Change",
                plan_review(plan, token, csrf),
                back="/manage/custom-fields",
            )

        def _update_custom_fields(
            self,
            service: CatalogService,
            form: dict[str, str],
            uploads: dict[str, Upload],
            session: str,
            csrf: str,
        ) -> bool:
            """Apply a change. Return False after showing a preview or a file instead."""
            action = form.get("action")
            if action == "import":
                plan = plan_upload(service, uploads.get("definitions"))
                self._review_definitions(plan, session, csrf)
                return False
            if action == "clear":
                self._review_definitions(plan_clear(service.catalog), session, csrf)
                return False
            if action == "export":
                self._download("CustomFields.xml", "application/xml", definitions_file(service))
                return False
            label = form.get("label", "").strip()
            if action == "add":
                service.add_custom_field_definition(
                    namespace=form.get("namespace", ""),
                    tag=form.get("tag", "").strip(),
                    label=label,
                    field_type=form.get("field_type", ""),
                )
                return True
            if action not in {"edit", "structure"}:
                raise ValueError("Choose a custom-field action.")
            revision = form.get("definition", "")
            definition = next(
                (
                    item
                    for item in custom_field_definitions(service.catalog.metadata)
                    if definition_revision(item, service.catalog.metadata) == revision
                ),
                None,
            )
            if definition is None:
                raise ValueError("The definition changed. Reopen it before saving.")
            if action == "structure":
                self._preview_structure(service, definition, form, session, csrf)
                return False
            choices = None
            if definition.choices is not None and "choices" in form:
                value = form["choices"].replace("\r\n", "\n")
                choices = tuple(value.split("\n")) if value else ()
            service.edit_custom_field_definition(
                definition,
                label=label,
                choices=choices,
                options=options_from_form(definition, form),
            )
            return True

        def _preview_structure(
            self,
            service: CatalogService,
            definition: CustomFieldDefinition,
            form: dict[str, str],
            session: str,
            csrf: str,
        ) -> None:
            state = self.catalog_state
            position = form.get("position", "")
            if not position.isascii() or not position.isdecimal():
                raise ValueError("Choose a position within the field list.")
            form = {**form, "tag": form.get("tag", "").strip()}
            plan = plan_field_change(
                service.catalog,
                definition,
                tag=form["tag"],
                kind=form.get("field_type", ""),
                position=int(position),
                fill=form.get("fill", ""),
                default=form.get("default", ""),
                remove=form.get("remove") == "1",
            )
            token = state.stage(session, "fields", plan.catalog, {})
            self._editor_page(
                "Review Field Change",
                structure_summary(definition, plan, form)
                + post_form(
                    "/manage/apply",
                    csrf,
                    f"<input type='hidden' name='preview' value='{token}'>"
                    "<button>Apply changes</button>",
                ),
                back="/manage/custom-fields",
            )

        def _script_manager(self, query: str, csrf: str) -> None:
            state = self.catalog_state
            session = self._session()
            with state._lock:
                pending = next(
                    (
                        (token, job)
                        for token, job in state.jobs.items()
                        if job.session == session and not job.cancelled()
                    ),
                    None,
                )
            if pending:
                self._job_page(*pending, csrf)
                return
            scripts = state.scripts()
            params = parse_qs(query, keep_blank_values=True)
            selected = params.get("script", [""])[0]
            numbers = params.get("numbers", [""])[0]
            notice, state.script_notice = state.script_notice, ""
            tools = f"<p role='alert'>{html.shown(notice)}</p>" if notice else ""
            session_recent = state.recent_scripts.get(session or "", ())
            global_recent = state.startup_scripts
            combined_recent = tuple(dict.fromkeys((*session_recent, *global_recent)))
            auto = False
            setup = state.after_scripts.get(session or "")
            configured = params.get("open") == ["configured"]
            if not selected and (configured or params.get("open") == ["recent"]):
                selected = (
                    (setup.name if setup else "")
                    if configured
                    else next((name for name in combined_recent if name in scripts), "")
                )
                # Only a successful add can arm one preview for this session and movie.
                with state._lock:
                    ticket = state.auto_previews.pop(session or "", None)
                auto = bool(
                    ticket
                    and ticket[:2] == (numbers, selected)
                    and time.monotonic() - ticket[2] < 30
                    and params.get("scope") == ["Selected"]
                    and self._preferences().get("after_add")
                    == ("configured" if configured else "preview")
                )
                if configured and selected not in scripts:
                    tools += (
                        "<p role='alert'>Choose a script for automatic preview in this session.</p>"
                    )
            if state.script_folder.destination is not None:
                tools += post_form(
                    "/manage/scripts/new",
                    csrf,
                    "<p>These scripts and your edits are temporary until you save them "
                    "to the catalog’s Scripts folder.</p>"
                    "<button name='keep_bundle' value='1'>Keep these scripts</button>",
                )
            tools += "<p><a href='/manage/script-sources'>Script Sources</a></p>"
            tools += manager_tools(combined_recent, scripts, csrf)
            if not scripts:
                self._editor_page(
                    "Script Manager", f"<p>No scripts are installed on this server.</p>{tools}"
                )
                return
            preferences = state.manager_preferences.get(
                session or "", web_script_settings.ManagerPreferences()
            )
            languages = languages_of(scripts.values())
            names = language_names(languages.values())
            default_language = preferences.language if preferences.language in names else ""
            language = params.get("language", [default_language])[0]
            if preferences.recent and not {"open", "script", "language"}.intersection(params):
                selected = next(
                    (
                        name
                        for name in session_recent
                        if name in scripts and speaks(languages[scripts[name]], language)
                    ),
                    "",
                )
            scope, after, catalog_query = (
                params.get(name, [""])[0] for name in ("scope", "after", "catalog_query")
            )
            kept = {"scope": scope, "after": after, "catalog_query": catalog_query}
            browse = tools + browse_forms(scripts, selected, numbers, language, kept, languages)
            browse += preferences.panel(
                csrf,
                names,
                {"script": selected if selected in scripts else "", "numbers": numbers, **kept},
            )
            if selected not in scripts:
                self._editor_page("Script Manager", browse)
                return
            path = scripts[selected]
            target = html.escape(urlencode({"script": selected}), quote=True)
            edit_link = (
                f"<p><a href='/manage/scripts/properties?{target}'>Script properties</a> · "
                f"<a href='/manage/scripts/edit?{target}'>Edit script</a> · "
                f"<a href='/manage/scripts/versions?{target}'>Previous versions</a></p>"
            )
            try:
                info = inspect_script(path)
                operations = inspect_catalog_operations(path)
            except (OSError, ValueError, TypeError) as error:
                self._editor_page(
                    "Script Manager",
                    f"{browse}<p role='alert'>{html.shown(error)}</p>{edit_link}",
                )
                return
            defaults = params.get("defaults") == ["1"]
            if defaults:
                info = with_default_values(info)
            controls = ["<p role='status'>Default values restored.</p>"] if defaults else []
            revision = script_revision(read_script(path))
            saved = state.script_options.get((session or "", selected), {})
            public_parameters = {}
            active = setup is not None and setup.name == selected
            if configured and active and setup is not None:
                if setup.revision == revision and not web_script_settings.protected(info):
                    saved = setup.options
                    public_parameters = setup.parameters
                else:
                    auto = False
                    controls.append(
                        "<p role='alert'>The script changed. Configure automatic preview again.</p>"
                    )
            elif info.parameters:
                auto = False
            for option in info.options:
                selected_value = saved.get(option.name, option.value)
                if option.values:
                    items = "".join(
                        f"<option value='{value}'{' selected' if value == selected_value else ''}>"
                        f"{html.escape(label)}</option>"
                        for value, label in option.values
                    )
                    controls.append(
                        f"<label>{html.escape(option.name)} "
                        f"<select name='option_{html.escape(option.name, quote=True)}'>{items}</select></label>"
                    )
                else:
                    controls.append(
                        text_input(
                            f"option_{html.escape(option.name, quote=True)}",
                            html.Value(option.name),
                            selected_value,
                            kind="number",
                        )
                    )
            for parameter in info.parameters:
                secret = sensitive_parameter(parameter.name)
                controls.append(
                    text_input(
                        f"parameter_{html.escape(parameter.name, quote=True)}",
                        html.Value(parameter.description or parameter.name),
                        "" if secret else public_parameters.get(parameter.name, parameter.value),
                        kind="password" if secret else "text",
                    )
                )
            lookup = boxes = ""
            if "isextraselected" in operations:
                target_movie = None
                if scope in {"", "Selected"} and re.fullmatch(r"[0-9]{1,10}", numbers.strip()):
                    try:
                        target_movie = state.service.catalog.get(int(numbers))
                    except KeyError:
                        pass
                lookup, boxes = extra_picker(selected, language, target_movie)
            debug_settings = DebugSettings.read({"cursor": params.get("cursor", [""])[0]})
            preview = post_form(
                "/manage/scripts/preview",
                csrf,
                f"<input type='hidden' name='script' value='{html.escape(selected, quote=True)}'>"
                + scope_fields(scope, numbers, after, catalog_query)
                + boxes
                + text_input("fields", "Picker fields (comma-separated field names)")
                + "".join(controls)
                + "<label>Response recording <input type='file' name='responses' accept='.json'></label>"
                + "<details><summary>Files for the script</summary>"
                "<p>The script reads only the files you add here. It never writes to this server. "
                "You can download the files it creates after the preview.</p>"
                + "".join(
                    f"<label>File {slot} <input type='file' name='input_file_{slot}'></label>"
                    + text_input(
                        f"input_name_{slot}", f"Path the script uses for file {slot} (optional)"
                    )
                    for slot in range(1, SCRIPT_FILE_SLOTS + 1)
                )
                + "<label>Files the script may create, one per line"
                "<textarea name='output_files' rows='3'></textarea></label></details>"
                + "<label><input type='checkbox' name='remember' value='1'> Remember numeric options for this session</label>"
                + "<label><input type='checkbox' name='background' value='1' checked> Run in background with interactive prompts</label>"
                + f"<input type='hidden' name='language' value='{html.escape(language, quote=True)}'>"
                + _box(
                    "stop_messages",
                    "Pause at script messages (background)",
                    preferences.pause and not auto,
                )
                + "<label><input type='checkbox' name='debug' value='1'> Step through statements (background)</label>"
                + _box(
                    "protect_fields", "Protect non-empty fields from clearing", preferences.protect
                )
                + (
                    ("<details open>" if debug_settings.cursor else "<details>")
                    + "<summary>Debugger</summary>"
                )
                + debug_settings.fields()
                + "</details><button>Preview script</button>"
                + web_script_settings.controls(info, state.script_hosts, revision, active, auto)
                + (
                    "<button formaction='/manage/scripts/defaults' formnovalidate>"
                    "Restore default values</button>"
                    if info.options or info.parameters
                    else ""
                ),
                attributes="enctype='multipart/form-data'" + (" data-auto-preview" if auto else ""),
            )
            self._editor_page(
                "Script Manager",
                f"{browse}<h2>{html.escape(info.title)}</h2><p>{html.escape(info.description)}</p>"
                f"{script_compatibility(info, operations, live=bool(state.script_hosts) and not web_script_settings.protected(info))}"
                f"<p>Preview up to {SCRIPT_BATCH_LIMIT} movies at a time. More movies run in parts. "
                "By default, website scripts use a response recording. Messages of the script are shown with "
                "the preview.</p>"
                f"{lookup}{preview}{edit_link}",
            )

        def _script_versions(self, params: dict[str, list[str]], csrf: str) -> None:
            state = self.catalog_state
            name = params.get("script", [""])[0]
            session = self._session() or ""
            if name not in state.scripts() or state.scripts_dir is None:
                self.send_error(404)
                return
            try:
                body = versions_page(
                    state.scripts_dir,
                    name,
                    params.get("version", [""])[0],
                    csrf,
                    lambda policy: state.stage(session, "script-back", Catalog(), policy),
                )
            except (OSError, ValueError) as error:
                self._editor_page(
                    "Previous versions",
                    f"<p role='alert'>{html.shown(error)}</p>",
                    status=422,
                )
                return
            self._editor_page("Previous versions", body)

        def _script_properties(self, name: str, csrf: str) -> None:
            state = self.catalog_state
            scripts = state.scripts()
            if name not in scripts:
                self.send_error(404)
                return
            try:
                raw = read_script(scripts[name])
                body = properties_page(
                    name,
                    script_metadata(raw, scripts[name]),
                    script_revision(raw),
                    csrf,
                    language_names(languages_of(scripts.values()).values()),
                )
            except (OSError, ValueError) as error:
                self._editor_page(
                    "Script properties",
                    f"<p role='alert'>{html.shown(error)}</p>",
                    status=422,
                )
                return
            self._editor_page("Script properties", body)

        def _script_settings_post(self, path: str, form: dict[str, str], session: str) -> str:
            """Save script properties, or forget the option values of this session."""
            state = self.catalog_state
            name = form.get("script", "")
            scripts = state.scripts()
            if path.endswith("/defaults") and "manager_preferences" in form:
                if form["manager_preferences"] == "save":
                    preferences = web_script_settings.ManagerPreferences.from_form(scripts, form)
                    if (
                        session not in state.manager_preferences
                        and len(state.manager_preferences) >= 128
                    ):
                        state.manager_preferences.pop(next(iter(state.manager_preferences)))
                    state.manager_preferences[session] = preferences
                elif form["manager_preferences"] == "reset":
                    state.manager_preferences.pop(session, None)
                else:
                    raise ValueError("Choose one of the listed preferences.")
                context = {
                    key: form[key]
                    for key in ("numbers", "scope", "after", "catalog_query")
                    if form.get(key)
                }
                if name in scripts:
                    context["script"] = name
                return "/manage/scripts" + ("?" + urlencode(context) if context else "")
            destination = scripts[name]
            if path.endswith("/defaults") and form.get("after_script") in {"set", "clear"}:
                if form["after_script"] == "set":
                    setup = web_script_settings.AfterAdd.from_form(
                        destination, inspect_script(destination), form
                    )
                    if len(state.after_scripts) >= 128:
                        state.after_scripts.pop(next(iter(state.after_scripts)))
                    state.after_scripts[session] = setup
                else:
                    state.after_scripts.pop(session, None)
                state.auto_previews.pop(session, None)
                return script_page(name, open="configured")
            if path.endswith("/properties"):
                if save_properties(destination, form):
                    state.script_options.pop((session, name), None)
                return script_page(name)
            state.script_options.pop((session, name), None)
            return script_page(
                name,
                numbers=form.get("numbers", "")[:1000],
                language=form.get("language", "")[:100],
                defaults="1",
            )

        def _script_editor(
            self,
            name: str,
            original: str,
            source: str,
            csrf: str,
            *,
            notice: str = "",
            failed: dict[str, str] | None = None,
        ) -> None:
            revision = hashlib.sha256(original.encode()).hexdigest()
            if failed is not None:
                revision = html.escape(failed.get("revision", ""), quote=True)
            draft = " data-draft='1'" if failed is not None else ""
            hidden = (
                f"<input type='hidden' name='script' value='{html.escape(name, quote=True)}'>"
                f"<input type='hidden' name='revision' value='{revision}'>"
            )
            edit = post_form(
                "/manage/scripts/save",
                csrf,
                hidden
                + f"<label>Script source<textarea class='script-source' name='source' rows='18'{draft}>\n"
                f"{html.escape(source)}</textarea></label><button>Validate and save</button>"
                "<button type='button' class='script-copy'>Copy script</button>"
                "<button type='button' class='script-paste'>Paste script</button>"
                "<span hidden class='clipboard-help'>Use the keyboard to copy or paste.</span>"
                "<button type='button' class='cursor-run'>Run to cursor</button>"
                "<small>Preview uses the saved script.</small>"
                + text_input(
                    "copy_name", "File name of the script", (failed or {}).get("copy_name", "")
                )
                + "<button name='action' value='save_as'>Save As</button>",
            )
            update = post_form(
                "/manage/scripts/update",
                csrf,
                hidden + "<button>Check publisher for update</button>",
            )
            message = f"<p role='status'>{html.shown(notice)}</p>" if notice else ""
            self._editor_page(
                "Edit Script",
                f"<h2>{html.escape(name)}</h2>{message}{edit}{update}",
                status=422 if failed is not None else 200,
            )

        def _script_source_post(
            self, path: str, form: dict[str, str], session: str, csrf: str
        ) -> str | None:
            state = self.catalog_state
            name = form.get("script", "")
            destination = state.scripts()[name]
            original = _read_source(destination)
            if hashlib.sha256(original.encode()).hexdigest() != form.get("revision"):
                raise ValueError("The script changed on disk. Reopen it before saving or updating.")
            if path.endswith("/update"):
                review = review_update(
                    destination,
                    destination.parent,
                    download_script_update(name),
                    PublisherUnits().download,
                )
                if not review.is_new:
                    notice = "The publisher’s script matches the local source."
                    self._script_editor(name, original, original, csrf, notice=notice)
                    return None
                token = state.stage(session, "script-update", Catalog(), {"review": review})
                self._editor_page("Review script update", update_page(review, token, csrf))
                return None
            # Edited source keeps the companions installed with its earlier revision.
            companions = _pinned_units(destination, original)
            if form.get("action") == "save_as":
                name = make_script(
                    destination.parent,
                    {"name": form.get("copy_name", "")},
                    source=form.get("source", "").encode("utf-8"),
                    units=companions or None,
                )
                remember_recent(state.recent_scripts, session, name)
                return f"/manage/scripts/edit?{urlencode({'script': name})}"
            save_catalog_script(
                destination,
                form.get("source", "").encode("utf-8"),
                pinned_units=companions or None,
            )
            remember_recent(state.recent_scripts, session, name)
            return f"/manage/scripts?{urlencode({'script': name})}"

        def _script_files_post(self, path: str, form: dict[str, str], session: str) -> str:
            """Install a reviewed update, go back, save the locks or make a script."""
            state = self.catalog_state
            assert state.scripts_dir is not None
            if path.endswith("/locks"):
                save_locks(state.service, form)
                return "/manage/scripts"
            if path.endswith("/new"):
                if form.get("keep_bundle") == "1":
                    state.script_folder.keep()
                    return "/manage/scripts"
                name = make_script(state.scripts_dir, form)
                return f"/manage/scripts/edit?{urlencode({'script': name})}"
            name = form.get("script", "")
            action = "script-update" if path.endswith("/install") else "script-back"
            token = form.get("preview", "")
            expired = "This review expired. Open it again."
            review = state.staged(session, token, action, expired)["review"]
            if action == "script-update":
                if review.name != name:
                    raise ValueError(expired)
                install(review, form)
            else:
                if review.version.script.casefold() != name.casefold():
                    raise ValueError(expired)
                back(state.scripts_dir, name, review, form)
            del state.pending[token]
            return script_page(name)

        def _script_preview(
            self,
            service: CatalogService,
            form: dict[str, str],
            uploads: dict[str, Upload],
            session: str,
            csrf: str,
        ) -> None:
            state = self.catalog_state
            path = state.scripts()[form.get("script", "")]
            scope, following = form.get("scope", "Selected"), ("", 0)
            if scope == "Selected":
                numbers = [int(value.strip()) for value in form.get("numbers", "").split(",")]
                if not 1 <= len(numbers) <= MAX_BATCH_MOVIES or len(numbers) != len(set(numbers)):
                    raise ValueError(
                        f"Choose between 1 and {MAX_BATCH_MOVIES} distinct movie numbers."
                    )
                movies = [service.catalog.get(number) for number in numbers]
                if len(movies) > SCRIPT_BATCH_LIMIT:
                    remaining = numbers[SCRIPT_BATCH_LIMIT:]
                    address = script_page(
                        path.name, scope=scope, numbers=",".join(map(str, remaining))
                    )
                    following = address, len(remaining)
                    movies = movies[:SCRIPT_BATCH_LIMIT]
            else:
                shown = _catalog_query_values(form.get("catalog_query", ""))
                query = {f"query_{key}": value for key, value in shown.items()}
                chosen = self._export_scope(service, {**query, "scope": scope})
                movies, left = movie_part(
                    list(service.catalog) if chosen is None else chosen,
                    form.get("after", ""),
                    SCRIPT_BATCH_LIMIT,
                )
                if left:
                    address = next_page(path.name, scope, movies[-1].number, urlencode(shown))
                    following = address, left
            selected_extras = selected_script_extras(form, scope, movies)
            info = inspect_script(path)
            web_hosts = web_script_settings.live_hosts(
                state.script_hosts, path, info, form, has_uploads=bool(uploads), count=len(movies)
            )
            if "automatic" in form and form.get("script_revision") != script_revision(
                read_script(path)
            ):
                raise ValueError("The script changed. Configure automatic preview again.")
            options = {
                item.name: int(form[f"option_{item.name}"])
                for item in info.options
                if f"option_{item.name}" in form
            }
            parameters = {
                item.name: form[f"parameter_{item.name}"]
                for item in info.parameters
                if f"parameter_{item.name}" in form
            }
            selected_fields = tuple(
                value.strip() for value in form.get("fields", "").split(",") if value.strip()
            )
            if form.get("remember") == "1":
                if len(state.script_options) >= 128:
                    state.script_options.pop(next(iter(state.script_options)))
                state.script_options[session, path.name] = options
            metadata = service.catalog.metadata
            file_inputs = {}
            for slot in range(1, SCRIPT_FILE_SLOTS + 1):
                if upload := uploads.get(f"input_file_{slot}"):
                    alias = form.get(f"input_name_{slot}", "").strip() or upload.name
                    if alias in file_inputs:
                        raise ValueError("Give each script file a different name.")
                    file_inputs[alias] = upload.data
            file_outputs = tuple(
                line.strip() for line in form.get("output_files", "").splitlines() if line.strip()
            )
            ScriptFiles(file_inputs, file_outputs)  # Report a bad allowance once, before any movie.
            remember_recent(state.recent_scripts, session, path.name)
            state.persist_recent_script(path.name)

            settings = DebugSettings.read(form)
            step = form.get("debug") == "1"
            debug = step or bool(settings.lines or settings.watches or settings.cursor)
            stop_messages = form.get("stop_messages") == "1"

            def compute(job):
                previews: list[ScriptMergePreview] = []
                results = []
                with TemporaryDirectory(prefix="amc-script-preview-") as work:
                    response_file = None
                    if recording := uploads.get("responses"):
                        response_file = Path(work) / "responses.json"
                        response_file.write_bytes(recording.data)
                    stepping = step or bool(
                        settings.watches and not (settings.lines or settings.cursor)
                    )
                    if debug:
                        job.debug_settings = settings
                    step_depth = None
                    pausing = stop_messages

                    def trace(unit: str, line: int, token: str) -> None:
                        nonlocal stepping, step_depth
                        current = job.debug_settings
                        hit = not unit and line in (*current.lines, current.cursor)
                        over = step_depth is not None and script_session.call_depth <= step_depth
                        if not (stepping or over or hit):
                            return
                        if not unit and line == current.cursor:
                            current.cursor = 0
                        while True:
                            choice = job.ask(
                                html.translated("Debugger"),
                                f"#{job.completed + 1}/{job.total} · {unit or path.name}:{line} · {token[:100]}",
                                (
                                    html.translated("Step"),
                                    html.translated("Continue"),
                                    html.translated("Inspect variables"),
                                    html.translated("Step over"),
                                ),
                                inspection=script_session,
                            )
                            if choice != "2":
                                stepping = choice == "0"
                                step_depth = script_session.call_depth if choice == "3" else None
                                break

                    def notify(message: str) -> None:
                        nonlocal pausing
                        notices.append(message)
                        if pausing:
                            choice = job.ask(
                                html.translated("Script message"),
                                message[:1200],
                                (
                                    html.translated("Continue"),
                                    html.translated("Resume without pauses"),
                                ),
                            )
                            pausing = choice == "0"

                    script_session = ScriptSession(trace=trace if debug else None)
                    for index, movie in enumerate(movies):
                        if job:
                            if job.cancelled():
                                raise ScriptCancelled()
                            with job.lock:
                                job.completed = index
                                job.current_movie = shown_title(movie)
                        heading = f"<h2>#{movie.number} {html.escape(shown_title(movie))}</h2>"
                        notices: list[str] = []
                        try:
                            preview = preview_catalog_script(
                                path,
                                movie,
                                iteration=index,
                                iteration_count=len(movies),
                                session=script_session,
                                catalog_name=service.path.name if service.path else "",
                                file_inputs=file_inputs,
                                file_outputs=file_outputs,
                                notify=notify,
                                selected_fields=selected_fields,
                                selected_extras=selected_extras,
                                options=options,
                                parameters=parameters,
                                responses=response_file,
                                web_hosts=web_hosts,
                                public_web_only=True,
                                metadata=metadata,
                                cancelled=job.cancelled if job else None,
                                prompt_input=(
                                    lambda title, prompt, default: job.ask(
                                        title, prompt, default=default
                                    )
                                )
                                if job
                                else None,
                                choose_tree=(
                                    lambda title, prompt, items: int(job.ask(title, prompt, items))
                                )
                                if job
                                else None,
                                choose_field=(
                                    lambda items: int(
                                        job.ask(html.translated("Choose field"), "", items)
                                    )
                                )
                                if job
                                else None,
                                confirm=(
                                    lambda title, prompt: job.ask(title, prompt, _YES_NO) == "1"
                                )
                                if job
                                else None,
                            )
                        except ScriptMovieSkipped:
                            results.append(f"{heading}<p>Skipped. No changes.</p>")
                            continue
                        except (ScriptCancelled, OSError, TypeError, ValueError) as error:
                            message = (
                                str(error)
                                or "The script was cancelled or requires an interactive prompt."
                            )
                            results.append(
                                f"{heading}{_script_notices(notices)}"
                                f"<p>Failed: {html.shown(message)}</p>"
                            )
                            continue
                        heading += _script_notices(notices)
                        if form.get("protect_fields") == "1":
                            preview = protect_fields(movie, preview, metadata)
                        if not preview or not preview.changes:
                            results.append(f"{heading}<p>No changes</p>")
                            continue
                        if previews and previews[0].source_hash != preview.source_hash:
                            raise ValueError("Script changed during preview. Preview again.")
                        previews.append(preview)
                        results.append(movie_result(heading, preview))
                exports = script_session.exports
                archive = pack_script_export(exports) if exports else b""
                return previews, results, archive, following

            if form.get("background") != "1" and not (debug or stop_messages):
                self._preview_result(session, csrf, len(movies), compute(None))
                return
            state.jobs = {key: j for key, j in state.jobs.items() if not j.cancelled()}
            if len(state.jobs) >= 4 or any(j.session == session for j in state.jobs.values()):
                raise ValueError("A preview is already running. Finish or cancel it first.")
            token = secrets.token_urlsafe(24)
            job = ScriptJob(session, state._version, len(movies))
            state.jobs[token] = job

            def worker():
                try:
                    result = compute(job)
                    with job.lock:
                        job.completed = job.total
                        job.current_movie = ""
                        job.result = result
                except ScriptCancelled:
                    job.stop()
                except Exception:
                    job.error = "Preview failed. Check the script and recording."

            # The questions of the script are in the language of this request.
            Thread(target=copy_context().run, args=(worker,), daemon=True).start()
            self._job_page(token, job, csrf)

        def _job_page(self, token: str, job: ScriptJob, csrf: str) -> None:
            with job.lock:
                fields = f"<input type='hidden' name='job' value='{token}'>"
                controls = (
                    job.question + "<button>Answer</button>"
                    if job.question
                    else "<button>Check progress</button>"
                )
                ready = (
                    " data-ready='1'" if job.question or job.result is not None or job.error else ""
                )
                seconds = int(time.monotonic() - job.started)
                status = html.shown(
                    "{done} of {count} movies processed.", done=job.completed, count=job.total
                )
                body = (
                    f"<section class='job-status' data-done='{job.completed}' data-total='{job.total}'{ready}>"
                    f"<p id='processed' role='status'>{status}</p>"
                    f"<progress aria-labelledby='processed' value='{job.completed}' max='{job.total}'></progress>"
                    f"<div><bdi>{html.escape(job.current_movie)}</bdi><time data-elapsed='{seconds}'>{seconds} s</time></div></section>"
                )
                skip = (
                    f"<input type='hidden' name='nonce' value='{job.nonce}'>"
                    "<input type='hidden' name='skip' value='1'><button>Skip this movie</button>"
                )
                for buttons in (
                    controls,
                    *([skip] if job.question and job.total > 1 else ()),
                    "<input type='hidden' name='cancel' value='1'><button>Cancel preview</button>",
                ):
                    body += post_form(
                        "/manage/scripts/progress",
                        csrf,
                        fields + buttons,
                        attributes="data-poll" if buttons == controls and not job.question else "",
                    )
            self._editor_page("Script progress", body)

        def _job_post(self, session: str, csrf: str, form: dict[str, str]) -> None:
            state = self.catalog_state
            token = form.get("job", "")
            job = state.jobs.get(token)
            if job is None or session != job.session:
                raise KeyError(token)
            if (
                form.get("cancel") == "1"
                or job.cancelled()
                or state._version != job.version
                or (job.error and form.get("status_only") != "1")
            ):
                job.stop()
                del state.jobs[token]
                if form.get("cancel") == "1":
                    self._editor_page("Script preview", "Preview cancelled.")
                    return
                raise ValueError(job.error or "Preview expired or catalog changed. Preview again.")
            if form.get("status_only") == "1":
                self._job_page(token, job, csrf)
                return
            if job.result is not None:
                del state.jobs[token]
                self._preview_result(session, csrf, job.total, job.result)
                return
            if "nonce" in form:
                with job.lock:
                    if not job.question or form["nonce"] != job.nonce:
                        raise ValueError("Question has changed. Check progress again.")
                    answer = form.get("answer", "")
                    job.skip = form.get("skip") == "1"
                    if job.entries and not job.skip:
                        if answer not in map(str, range(job.entries)):
                            raise ValueError("Choose one of the answers.")
                    if job.inspecting and not job.skip and "breakpoints" in form:
                        job.debug_settings = DebugSettings.read(form)
                    job.answer = answer
                    job.question = ""
                    job.ready.set()
            self._job_page(token, job, csrf)

        def _preview_result(self, session: str, csrf: str, total: int, result) -> None:
            state = self.catalog_state
            previews, results, archive, following = result
            apply = "".join(results)
            if previews:
                token = state.stage(
                    session, "script", Catalog(), {"previews": previews, "next": following[0]}
                )
                pictures = picture_choice(state.service, previews)
                apply = result_form(token, csrf, results, pictures)
            if archive:
                token = state.stage(session, "script-files", Catalog(), {"archive": archive})
                apply += post_form(
                    "/manage/scripts/files",
                    csrf,
                    f"<input type='hidden' name='preview' value='{token}'>"
                    "<button>Download script files</button>",
                )
            self._editor_page(
                "Script preview",
                f"<p>{len(previews)} of {total} movies will change.</p>{apply}{next_part(*following)}",
            )

        def _preview_catalog(
            self,
            token: str,
            incoming: Catalog,
            csrf: str,
            summary: str,
            *,
            cookie: str | None = None,
            reload_options: dict[str, str] | None = None,
        ) -> None:
            state = self.catalog_state
            notes = "".join(
                f"<li>{html.shown(note.text, **dict(note.values))}</li>" for note in incoming.notes
            )
            if notes:
                notes = f"<section><h2>Notes about this file</h2><ul>{notes}</ul></section>"
            change = state.pending[token]
            table = web_import_review.table(
                incoming,
                csrf,
                token,
                change.policy.get("plan"),
                change.row_options is not None,
                state.service.catalog,
                web_picture_settings.import_controls(change.policy),
            )
            if reload_options is not None:
                kind = "media" if change.action == "media" else "import"
                table += web_import_review.reload_form(kind, csrf, token, reload_options)
            self._editor_page(
                "Preview catalog changes",
                f"<p>{summary}</p>{notes}{table}"
                + post_form(
                    "/manage/apply",
                    csrf,
                    f"<input type='hidden' name='preview' value='{token}'>"
                    "<button name='cancel' value='1'>Cancel preview</button>",
                    attributes="class='discard-preview'",
                ),
                cookie=cookie,
            )

        def _export_scope(
            self, service: CatalogService, form: dict[str, str]
        ) -> list[Movie] | None:
            scope = form.get("scope", "All")
            movies: list[Movie] | None = None
            if scope == "Checked":
                movies = [movie for movie in service.catalog if movie.checked]
            elif scope == "Selected":
                known = {movie.number: movie for movie in service.catalog}
                raw = form.get("numbers", "")
                if raw.startswith("review-"):
                    session = self._session() or ""
                    state = self.catalog_state
                    numbers = state.reviews.resolve(
                        service, session, state.csrf(session) if session else "", raw
                    )
                else:
                    numbers = movie_numbers(raw)
                if missing := [str(number) for number in numbers if number not in known]:
                    raise ValueError(f"These movies do not exist: {', '.join(missing[:10])}.")
                movies = [known[number] for number in numbers]
            elif scope == "Filtered":
                movies = _ordered_movies(
                    service.catalog,
                    query=form.get("query_q", ""),
                    view=form.get("query_view", "All"),
                    sort="number",
                    descending=False,
                    field=form.get("query_field") or None,
                    whole_field=form.get("query_whole_field") == "1",
                    reverse=form.get("query_reverse") == "1",
                )
                movies = search_movies(
                    movies,
                    form.get("query_expression", ""),
                    service.catalog.metadata,
                    catalog_name=service.path.stem,
                )
                values = {key: form.get(f"query_{key}", "") for key in GROUP_KEYS}
                chosen = group_view(
                    service,
                    movies,
                    values["group"],
                    values["group_value"],
                    read_group_options(values),
                ).selected
                if chosen is not None:
                    movies = list(chosen.movies)
            elif scope != "All":
                raise ValueError("Choose a valid export scope.")
            return movies

        def _manage_post(
            self,
            path: str,
            form: dict[str, str],
            uploads: dict[str, Upload],
            service: CatalogService,
            session: str,
            csrf: str,
            jellyfin: Catalog | None = None,
        ) -> str | None:
            state = self.catalog_state
            if path == "/manage/clipboard":
                assert state.auth is not None
                for owner in list(state.clipboards.sessions):
                    if not state.auth.editor(owner):
                        state.clipboards.forget(owner, everyone=False)
                self._json(
                    state.clipboards.perform(
                        service, session, form, approved=tuple(state.primary.paths.values())
                    )
                )
                return None
            if path in {"/manage/collections", "/manage/insights"}:
                return web_collections.save(service, path, form)
            if path in _WHOLE_CATALOG:
                check_file_mark(form, service.file_revision)
            maintenance = path in web_maintenance.TITLES or path == web_scan.HEALTH
            completed = None
            if (
                maintenance or path in {web_scan.NFO, web_scan.IMPORT, web_scan.MEDIA}
            ) and "scan" in form:
                job, collected = state.scans.poll(session, path, form, state._version)
                if form.get("cancel") == "1":
                    return "/manage" if path == web_scan.HEALTH else path
                if not collected:
                    self._editor_page(web_scan.title(path), job.page(csrf))
                    return None
                completed = job.result
                form = job.form
                if isinstance(completed, web_health.Report):
                    mark = file_mark(service.file_revision)
                    self._editor_page(web_scan.title(path), web_health.page(completed, csrf, mark))
                    return None
            elif (
                maintenance
                and form.get("background") == "1"
                and not form.get("action")
                and not (path == "/manage/rollback" and form.get("source") == "history")
            ):
                check_file_mark(form, service.file_revision)
                job = web_scan.Scan(state._version, form, path)
                snapshot = web_maintenance.Snapshot(service.path, service.catalog)
                health_pictures = _pictures(service)
                media_root = state.media_root

                def preview() -> web_maintenance.Review | web_health.Report:
                    if path == web_scan.HEALTH:
                        return web_health.inspect(snapshot.catalog, health_pictures, job.update)
                    return web_maintenance.preview(
                        path, snapshot, job.form, media_root, job=job, upload=uploads.get("catalog")
                    )

                state.scans.start(session, job, preview)
                self._editor_page(web_scan.title(path), job.page(csrf))
                return None
            if path in web_maintenance.TITLES:
                if path == "/manage/clean" and form.get("action") == "save":
                    data = json.dumps(web_maintenance.settings(form)).encode()
                    self._download("selection.cleanup", "application/json", data)
                    return None
                if path == "/manage/clean" and form.get("action") == "load":
                    upload = uploads.get("preset")
                    preset = web_maintenance.read_preset(upload.data if upload else b"")
                    body = web_maintenance.page(
                        path, service, csrf, form.get("numbers", ""), preset
                    )
                else:
                    plan = (
                        completed
                        if isinstance(completed, web_maintenance.Review)
                        else web_maintenance.preview(
                            path, service, form, state.media_root, upload=uploads.get("catalog")
                        )
                    )
                    token = state.stage(session, "maintenance", service.catalog, {"review": plan})
                    body = web_maintenance.confirmation(service.catalog, plan, csrf, token)
                self._editor_page(web_maintenance.TITLES[path], body)
                return None
            if path == "/manage/readers":
                assert state.auth is not None
                name = block_reader(state.auth, form)
                self._editor_page("Reader accounts", readers_page(state.auth, csrf, name))
                return None
            if path == "/manage/template":
                if form.get("action") == "archive":

                    def picture(movie: Movie, extra: int) -> tuple[bytes, str]:
                        if extra:
                            holder = extra_poster(
                                movie, supplementary_rows(movie)[extra - 1], _pictures(service)
                            )
                            if holder is None:
                                raise FileNotFoundError
                            movie = holder
                        return poster_response(service, movie)

                    full = form.get("catalog_page") == "1"
                    individual = form.get("individual_pages") == "1"
                    mode = (
                        "both"
                        if full and individual
                        else "catalog"
                        if full
                        else "individual"
                        if individual
                        else ""
                    )
                    archive = template_archive(
                        service.catalog, form.get("template", ""), mode, service.path.name, picture
                    )
                    self._download("movies.zip", "application/zip", archive)
                    return None
                body, status = template_post(
                    state.templates,
                    session,
                    service.catalog,
                    csrf,
                    form,
                    served=lambda movie, extra: _serves_picture(service, movie, extra),
                    source_name=service.path.name,
                )
                self._editor_page("HTML template preview", body, status=status)
                return None
            reload_token = form.get("reload_preview", "")
            if reload_token and path in {"/manage/import", "/manage/media"}:
                prior = state.pending_change(session, reload_token)
                permitted = {"media"} if path == "/manage/media" else {"merge", "import", "replace"}
                if prior.action not in permitted:
                    raise ValueError("This preview expired. Preview the changes again.")
            if path == web_scan.IMPORT:
                sqlite_source = form.get("sqlite_source", "")
                from_library = form.get("import_from") == "jellyfin"
                if completed is None and _background_import(form):
                    if from_library:
                        if uploads or form.keys() - {
                            "csrf",
                            "background",
                            "import_from",
                            "posters",
                            "update",
                        }:
                            raise ValueError("Invalid form submission")
                    elif sqlite_source and uploads:
                        raise ValueError("Choose either an upload or a SQLite source.")
                    elif not sqlite_source and "catalog" not in uploads:
                        raise ValueError("Choose a catalog file.")
                    import_job = web_scan.Scan(state._version, form, path)
                    # Writes publish a new Catalog. Pin this revision and avoid capturing the handler.
                    pinned = copy(service)
                    upload = uploads.get("catalog")
                    state.scans.start(
                        session, import_job, lambda: background_import(pinned, upload, import_job)
                    )
                    self._editor_page(web_scan.title(path), import_job.page(csrf))
                    return None
                if (
                    completed is None
                    and sqlite_source
                    and not sqlite_source.startswith(web_postgres.PREFIX)
                ):
                    if "catalog" in uploads or jellyfin is not None or form.get("revise") == "1":
                        raise ValueError("Choose either an upload or a SQLite source.")
                    uploads["catalog"] = Upload(
                        "source.sqlite", web_sqlite.read_source(sqlite_source)
                    )
                if form.get("inspect_tables") == "1":
                    if "catalog" not in uploads:
                        raise ValueError("Choose a catalog file.")
                    self._json({"tables": web_sqlite.inspect_tables(uploads["catalog"].data)})
                    return None
                if isinstance(completed, ImportPreview):
                    incoming, mode = completed.incoming, completed.mode
                    options, diff = completed.options, completed.diff
                    policy = jellyfin_policy(form.get("update") == "1") if from_library else form
                    cookie = None if from_library else self._choices_cookie("import", form)
                elif form.get("revise") == "1":
                    previous = form.get("preview", "")
                    staged = state.pending_change(session, previous)
                    policy = web_import_review.revise(staged.row_options, staged.incoming, form)
                    incoming, mode, options, diff = preview_catalog_import(
                        service, staged.incoming, policy
                    )
                    del state.pending[previous]
                    cookie = None
                elif jellyfin is not None:
                    policy = jellyfin_policy(form.get("update") == "1")
                    incoming, mode, options, diff = preview_catalog_import(
                        service, jellyfin, policy
                    )
                    cookie = None
                else:
                    policy = form
                    if "catalog" not in uploads:
                        raise ValueError("Choose a catalog file.")
                    incoming, mode, options, diff = preview_catalog_import(
                        service, uploads["catalog"], form
                    )
                    cookie = self._choices_cookie("import", form)
                summary = (
                    f"{diff['processed']} of {diff['incoming']} incoming movies will be imported or replaced."
                    if mode != "replace"
                    else f"Replace the current catalog with {diff['total']} movies."
                )
                if reload_token:
                    state.pending.pop(reload_token, None)
                token = state.stage(
                    session,
                    mode,
                    incoming,
                    options,
                    row_options=web_import_review.row_options(policy, incoming),
                )
                self._preview_catalog(
                    token,
                    incoming,
                    csrf,
                    summary,
                    cookie=cookie,
                    reload_options=form
                    if "catalog" in uploads
                    or (isinstance(completed, ImportPreview) and not from_library)
                    else None,
                )
                return None
            if path == "/manage/media":
                if isinstance(completed, list):
                    reload_token = form.get("reload_preview", "")
                    if reload_token:
                        state.pending_change(session, reload_token)
                    found = completed
                elif form.get("background") == "1":
                    media_choices(form)
                    rules = state.entry.rules()
                    metadata = deepcopy(service.catalog.metadata)
                    scan = web_scan.Scan(state._version, form)

                    def read() -> list[Movie]:
                        return discover_movies(
                            state.media_root,
                            scan.form,
                            rules,
                            metadata,
                            checkpoint=scan.checkpoint,
                            progress=scan.update,
                        )

                    state.scans.start(session, scan, read)
                    self._editor_page("Import media folder", scan.page(csrf))
                    return None
                else:
                    found = discover_movies(
                        state.media_root, form, state.entry.rules(), service.catalog.metadata
                    )
                if not found:
                    raise ValueError("No matching media files were found.")
                choices = media_choices(form)
                kept, left_out = new_movies(
                    service.catalog, service.path, found, choices.duplicates
                )
                if not kept:
                    raise ValueError("The catalog already has every movie in this folder.")
                incoming = Catalog(kept, metadata=without_identities(service.catalog.metadata))
                if reload_token:
                    state.pending.pop(reload_token, None)
                token = state.stage(session, "media", incoming, {"choices": choices})
                summary = f"Add {len(incoming)} movies from media."
                if left_out:
                    summary += f" Leave out {left_out} duplicates."
                cookie = self._choices_cookie("media", form)
                self._preview_catalog(
                    token,
                    incoming,
                    csrf,
                    summary,
                    cookie=cookie,
                    reload_options=form,
                )
                return None
            if path == "/manage/export":
                movies = self._export_scope(service, form)
                if form.get("preflight") == "1":
                    kind = form.get("format", "")
                    report = service.preview_export(
                        format=kind,
                        movies=movies,
                        **export_order(form, service.catalog.metadata),
                        xml_encoding=form.get("encoding", "utf-8") if kind == "xml" else "utf-8",
                        csv_amc_compatible=kind == "csv" and form.get("csv_dialect") == "AMC",
                        csv_layout=csv_layout(form),
                        pictures=export_pictures(form, service.picture_folders),
                    )
                    self._editor_page("Preview Export", "<pre>" + html.shown(report) + "</pre>")
                    return None
                tpl = uploads.get("template")
                if tpl is None and form.get("format") == "html":
                    saved_name = form.get("saved_template", "").strip()
                    if saved_name:
                        session = self._session() or ""
                        saved_tpls = state.templates.all(session)
                        if saved_name in saved_tpls:
                            tpl = Upload(
                                name=f"{saved_name}.html",
                                data=saved_tpls[saved_name].encode(),
                            )
                form["html_breaks"] = self._preferences().get("breaks", "")
                self._download(
                    *export_bytes(service, form, movies=movies, template=tpl),
                    cookie=self._choices_cookie("export", form),
                )
                return None
            if path in {"/manage/undo", "/manage/redo"}:
                state.history.reverse(path.rsplit("/", 1)[1], session, form)
                if "catalog_return" in form:
                    return "/?" + urlencode(_catalog_query_values(form["catalog_return"]))
                return "/manage"
            if path == "/manage/backup":
                if "operation" in form:
                    check_file_mark(form, service.file_revision)
                    if form["operation"] == "limits":
                        state.history.configure(form)
                        return "/manage/backup#catalog-files"
                    if form["operation"] in {"startup", "clear"}:
                        cookie = self._file_choices().cookie(
                            state.primary.paths, service.path, form, self._secure()
                        )
                        self._redirect("/manage/backup#file-startup", cookie=cookie)
                        return None
                    state.switch(session, web_history.prepare(service, state.primary.paths, form))
                    return "/"
                web_backups.make_backup(service, form)
                return "/manage/backup"
            if path == "/manage/restore":
                web_backups.restore_backup(service, form)
                state.reload_error = None
                return "/manage/backup"
            if path == "/manage/restore/copy":
                self._editor_page("Restore backup", web_backups.restore_copy(service, form))
                return None
            if path == "/manage/pictures":
                service.clear_picture_many(
                    int(item.strip()) for item in form.get("numbers", "").split(",")
                )
                return "/"
            if path == "/manage/convert-pictures":
                self._convert_pictures(service, form)
                return None
            if path == "/manage/assign-pictures":
                return self._assign_pictures(service, form, uploads)
            if path == "/manage/defaults":
                check_form(form, default_values(service.catalog.metadata))
                check_default_pictures(service.catalog, state.pictures, form)
                service.set_new_record_defaults(form)
                return path
            if path == "/manage/lists":
                return save_list(state.entry, service.catalog, form)
            if path == "/manage/name-rules":
                if form.get("action") == "test":
                    self._editor_page("File name replacements", rules_page(state.entry, csrf, form))
                    return None
                save_rules(state.entry, form)
                return path
            if path == "/manage/properties":
                values = {name: form.get(name, "") for name in PROPERTY_LABELS}
                if any(len(value) > 20_000 for value in values.values()):
                    raise ValueError("Catalog properties can hold up to 20,000 characters.")
                check_form(form, asdict(service.catalog.properties))
                service.set_catalog_properties(CatalogProperties(**values))
                return path
            if path == "/manage/duplicates":
                duplicate_page = web_duplicates.review(service, csrf, form)
                if duplicate_page is not None:
                    self._editor_page("Review duplicates", duplicate_page)
                    return None
                return "/manage/duplicates"
            if path == "/manage/html-export":
                folder = form.get("template_folder", "").strip()
                output = form.get("output_folder", "").strip()
                filename = form.get("filename", "{number}.html").strip() or "{number}.html"
                copy_pictures = form.get("copy_pictures") == "1"
                if not folder:
                    raise ValueError("Enter a template folder path.")
                if not output:
                    raise ValueError("Enter an output folder path.")
                tpl_dir = Path(folder)
                if not tpl_dir.is_dir():
                    raise ValueError(f"Template folder not found: {folder}")
                full_tpl = next(
                    (
                        tpl_dir / n
                        for n in ("full.html", "Full.html", "full.htm")
                        if (tpl_dir / n).is_file()
                    ),
                    None,
                )
                ind_tpl = next(
                    (
                        tpl_dir / n
                        for n in ("individual.html", "Individual.html", "individual.htm")
                        if (tpl_dir / n).is_file()
                    ),
                    None,
                )
                if full_tpl is None and ind_tpl is None:
                    raise ValueError("No full.html or individual.html found in that folder.")
                out_path = Path(output)
                out_path.mkdir(parents=True, exist_ok=True)
                written = service.export_html_template(
                    out_path / "index.html",
                    full_template=full_tpl,
                    individual_template=ind_tpl,
                    individual_dir=out_path,
                    individual_filename=filename,
                    line_break=html_separator(self._preferences().get("breaks", "")),
                    copy_pictures=copy_pictures,
                )
                count = len(written)
                self._editor_page(
                    "Export HTML site",
                    f"<p>Wrote {count} file{'s' if count != 1 else ''} to "
                    f"<code>{html.escape(output)}</code>.</p>"
                    + "<p><a href='/manage/html-export'>Export again</a></p>",
                )
                return None
            if path == "/manage/batch-edit":
                query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
                if form.get("action") in web_batch.DESTINATIONS:
                    return state.reviews.handoff(service, session, csrf, form)
                page = web_batch.process(service, csrf, form, query)
                if page is not None:
                    title = (
                        "Remove selection"
                        if form.get("action") == "review_remove"
                        else "Edit selection fields"
                    )
                    self._editor_page(title, page, back=f"/?{query}" if query else "/")
                    return None
                return f"/?{query}" if query else "/"
            if path == "/manage/portable":
                destination_raw = form.get("destination", "").strip()
                template_folder_raw = form.get("template_folder", "").strip()
                leave_out_missing = form.get("leave_out_missing") == "1"
                if not destination_raw:
                    raise ValueError("Enter a destination ZIP path.")
                dest_path = Path(destination_raw)
                if dest_path.suffix.lower() != ".zip":
                    raise ValueError("Destination must end with .zip")
                templates: tuple[Path, ...] = ()
                if template_folder_raw:
                    tpl_dir = Path(template_folder_raw)
                    if tpl_dir.is_dir():
                        tpl_files = [
                            tpl_dir / n
                            for n in ("full.html", "individual.html")
                            if (tpl_dir / n).is_file()
                        ]
                        templates = tuple(tpl_files)
                from .portable import pack_archive as _pack_archive

                _pack_archive(
                    service.path,
                    dest_path,
                    templates=templates,
                    leave_out_missing=leave_out_missing,
                )
                self._editor_page(
                    "Pack portable ZIP",
                    f"<p>Archive created: <code>{html.escape(destination_raw)}</code></p>"
                    + "<p><a href='/manage/portable'>Pack another</a></p>",
                )
                return None
            if path == web_nfo.PATH:
                check_file_mark(form, service.file_revision)
                action = form.get("action", "preview")
                if "preview" in form:
                    token = form["preview"]
                    staged_nfo = state.pending_change(session, token)
                    if staged_nfo.action != "nfo" or action not in {"import", "cancel"}:
                        raise ValueError("This preview expired. Preview the changes again.")
                    if action == "cancel":
                        del state.pending[token]
                        return web_nfo.PATH
                    nfo: web_nfo.NfoPreview = staged_nfo.policy["result"]
                elif isinstance(completed, web_nfo.NfoPreview):
                    nfo = completed
                    action = "preview"
                else:
                    if action not in {"import", "preview"}:
                        raise ValueError("This preview expired. Preview the changes again.")
                    directory = web_nfo.folder_for(
                        form.get("folder", ""), state.media_root, service.path
                    )
                    recursive = form.get("recursive") == "1"
                    if action == "preview" and form.get("background") == "1":
                        nfo_job = web_scan.Scan(state._version, form, path)
                        source_metadata = service.catalog.metadata
                        state.scans.start(
                            session,
                            nfo_job,
                            lambda: web_nfo.scan(directory, recursive, source_metadata, nfo_job),
                        )
                        self._editor_page("Import NFO folder", nfo_job.page(csrf))
                        return None
                    nfo = web_nfo.scan(directory, recursive, service.catalog.metadata)
                if action == "preview" or not nfo.incoming:
                    token = (
                        state.stage(session, "nfo", nfo.incoming, {"result": nfo})
                        if nfo.incoming
                        else ""
                    )
                    self._editor_page(
                        "Import NFO folder — preview",
                        web_nfo.review(nfo, csrf, token),
                        status=200 if token else 422,
                    )
                    return None
                imported = service.merge(nfo.incoming, collision="renumber")
                if "preview" in form:
                    del state.pending[form["preview"]]
                self._editor_page("Import NFO folder", web_nfo.summary(imported, nfo))
                return None
            if path == "/manage/health":
                if form.get("action") in {"preview_links", "apply_links"}:
                    check_file_mark(form, service.file_revision)

                    def link_plan(root: str, folder: str) -> web_health.Repairs:
                        return web_health.repairs(
                            service.catalog,
                            _pictures(service),
                            root,
                            folder,
                            lambda picture: poster_response(service, picture)[0],
                        )

                    if form["action"] == "preview_links":
                        link_repairs = link_plan(
                            form.get("repair_root", "0"), form.get("repair_folder", "")
                        )
                        token = (
                            state.stage(session, "repair_links", Catalog(), {"plan": link_repairs})
                            if link_repairs.matches
                            else ""
                        )
                        self._editor_page(
                            "Repair picture links",
                            web_health.review(link_repairs, service.catalog, csrf, token),
                        )
                        return None
                    token = form.get("preview", "")
                    change = state.pending_change(session, token)
                    if change.action != "repair_links":
                        raise ValueError("This preview expired. Preview the changes again.")
                    link_repairs = change.policy["plan"]
                    service.set_picture_many(
                        link_repairs.selected(
                            form, link_plan(link_repairs.root, link_repairs.folder)
                        )
                    )
                    del state.pending[token]
                    return "/manage/health"
                repair_num_raw = form.get("repair_number", "").strip()
                if not repair_num_raw.isdecimal():
                    raise ValueError("Invalid movie number.")
                repair_num = int(repair_num_raw)
                check_file_mark(form, service.file_revision)
                movie = service.catalog.get(repair_num)
                access = _pictures(service)
                if not movie.picture or access.source(movie) is not None:
                    raise ValueError("This picture link no longer needs repair.")
                link = form.get("new_picture", "").strip()
                if form.get("clear_picture") == "1":
                    service.clear_picture(repair_num)
                elif "picture" in uploads:
                    if link:
                        raise ValueError("Choose either a file or a replacement path.")
                    service.upload_picture(repair_num, uploads["picture"].data, embed=True)
                else:
                    source = access.find(link)
                    if source is None:
                        raise ValueError("Choose a picture in an allowed picture folder.")
                    poster_response(service, Movie(picture=link))
                    root = service.path.parent.resolve()
                    relative = source.relative_to(root) if source.is_relative_to(root) else source
                    service.set_picture(repair_num, relative)
                return "/manage/health"
            if path == "/manage/sync-start":
                common_raw = form.get("common", "").strip()
                other_raw = form.get("other", "").strip()
                if not common_raw:
                    raise ValueError("Enter a path for the common copy.")
                from .import_notes import short as _short
                from .sync import prepare_copies as _prepare_copies

                notes = _prepare_copies(
                    service,
                    Path(common_raw),
                    Path(other_raw) if other_raw else None,
                )
                note_items = "".join(f"<li>{html.escape(_short(str(n)))}</li>" for n in notes)
                sync_q = urlencode({"other": other_raw, "common": common_raw})
                body = (
                    "<p>Copies created. The catalog now has persistent IDs.</p>"
                    + (f"<ul>{note_items}</ul>" if note_items else "")
                    + (
                        f"<p><a href='/manage/sync?{sync_q}'>Review sync differences</a></p>"
                        if other_raw
                        else f"<p>Common copy created at <code>{html.escape(common_raw)}</code>.</p>"
                    )
                )
                self._editor_page("Prepare catalog for sync", body)
                return None
            if path == "/manage/sync":
                action = form.get("action", "")
                other_raw = form.get("other", "").strip()
                common_raw = form.get("common", "").strip()
                if action == "compare":
                    q = urlencode({"other": other_raw, "common": common_raw})
                    return f"/manage/sync?{q}"
                if action == "upload":
                    with uploaded_review(service, uploads) as comparison:
                        token = state.stage(session, "sync", Catalog(), {"uploads": uploads})
                        body = comparison_form(comparison, csrf, token)
                    self._editor_page("Catalog sync", body + upload_form(csrf))
                    return None
                browsing = action in {
                    "next",
                    "previous",
                    "go",
                    "filter",
                    "pair",
                    "unpair",
                    "suggest",
                }
                if action == "download" or (browsing and form.get("preview")):
                    token = form.get("preview", "")
                    change = state.pending_change(session, token)
                    if change.action != "sync":
                        raise ValueError("Compare the catalogs again.")
                    with uploaded_review(service, change.policy["uploads"]) as comparison:
                        sync_choices = review_choices(comparison, form)
                        if browsing:
                            self._editor_page(
                                "Catalog sync",
                                comparison_form(
                                    comparison, csrf, token, form=form, choices=sync_choices
                                ),
                            )
                            return None
                        archive = sync_archive(comparison, sync_choices)
                    del state.pending[token]
                    self._download("synchronized.zip", "application/zip", archive)
                    return None
                if action == "apply" or browsing:
                    if not other_raw or not common_raw:
                        raise ValueError("Enter paths for both the other copy and the common copy.")
                    from .sync import SyncReview as _SyncReview

                    review = _SyncReview(
                        service, Path(other_raw), Path(common_raw), allow_manual=True
                    )
                    check_form(form, review.revisions)
                    sync_choices = review_choices(review, form)
                    if browsing:
                        self._editor_page(
                            "Catalog sync",
                            comparison_form(review, csrf, form=form, choices=sync_choices),
                        )
                        return None
                    left_backup, right_backup = review.apply(sync_choices)
                    check_again_q = urlencode({"other": other_raw, "common": common_raw})
                    self._editor_page(
                        "Catalog sync",
                        f"<p>Sync applied. Backups at "
                        f"<code>{html.escape(str(left_backup))}</code> and "
                        f"<code>{html.escape(str(right_backup))}</code>.</p>"
                        + f"<p><a href='/manage/sync?{check_again_q}'>Check again</a></p>",
                    )
                    return None
                raise ValueError("Unknown action.")
            if path == "/manage/search-sites":
                raw_sites = web_search_sites.submitted(form)
                sites_path = service.path.parent / "web-search-sites.json"
                current = read_sites(sites_path) if sites_path.is_file() else state.search_sites
                revision = list_revision(current)
                if revision != form.get("revision"):
                    self._editor_page(
                        "Search site links",
                        "<p role='alert'>This list changed after the form was opened. Open it and try again.</p>"
                        "<label>Sites<textarea readonly rows='12' cols='80'>"
                        + html.escape(form.get("sites", web_search_sites.lines(raw_sites)))
                        + "</textarea></label><a href='/manage/search-sites'>Search site links</a>",
                        status=409,
                    )
                    return None
                try:
                    sites = check_sites(raw_sites)
                except ValueError as error:
                    self._editor_page(
                        "Search site links",
                        web_search_sites.editor(
                            raw_sites,
                            service.catalog.metadata,
                            revision,
                            csrf,
                            error=str(error),
                            form=form,
                        ),
                        status=422,
                    )
                    return None
                if form.get("site_action") == "preview":
                    self._editor_page(
                        "Search site links",
                        web_search_sites.editor(
                            sites, service.catalog.metadata, revision, csrf, preview=True, form=form
                        ),
                    )
                    return None
                with _atomic_text(sites_path) as stream:
                    json.dump(site_records(sites), stream, ensure_ascii=False, indent=2)
                state.search_sites = sites
                return path
            if path == "/manage/custom-fields":
                changed = self._update_custom_fields(service, form, uploads, session, csrf)
                return path if changed else None
            if path == "/manage/loans":
                return change_loans(service, form)
            if path == "/manage/renumber":
                start = form.get("start", "1")
                if not start.isascii() or not start.isdecimal():
                    raise ValueError("The first number must be a whole number.")
                keys = sort_keys(form, service.catalog.metadata)
                service.renumber(
                    int(start),
                    order=format_sort(keys),
                    reverse=not keys and form.get("descending") == "1",
                )
                return "/"
            if path == "/manage/sort-extras":
                movies = self._export_scope(service, form)
                self._editor_page("Sort Extras", sort_result(service, form, movies))
                return None
            if path == "/manage/script-sources":
                check_file_mark(form, service.file_revision)
                if form.get("enable") != "1":
                    raise ValueError("Confirm the change.")
                service.enable_identities()
                return path
            if path == "/manage/scripts/progress":
                self._job_post(session, csrf, form)
                return None
            if path == "/manage/scripts/files":
                created = state.staged(
                    session,
                    form.get("preview", ""),
                    "script-files",
                    "These files expired. Preview the script again.",
                )
                self._download("script-files.zip", "application/zip", created["archive"])
                return None
            if path == "/manage/scripts/preview" and state.scripts_dir is not None:
                self._script_preview(service, form, uploads, session, csrf)
                return None
            if (
                path in {"/manage/scripts/save", "/manage/scripts/update"}
                and state.scripts_dir is not None
            ):
                try:
                    return self._script_source_post(path, form, session, csrf)
                except (CatalogError, ValueError) as error:
                    if not path.endswith("/save"):
                        raise
                    self._script_editor(
                        form.get("script", ""),
                        "",
                        form.get("source", ""),
                        csrf,
                        notice=str(error),
                        failed=form,
                    )
                    return None
            if (
                path in {"/manage/scripts/properties", "/manage/scripts/defaults"}
                and state.scripts_dir is not None
            ):
                return self._script_settings_post(path, form, session)
            if (
                path.removeprefix("/manage/scripts/") in {"install", "back", "locks", "new"}
                and state.scripts_dir is not None
            ):
                if path.endswith("/new") and (script := uploads.get("open_script")):
                    if not script.name.lower().endswith(".ifs"):
                        raise ValueError("Choose an .ifs script.")
                    name = make_script(state.scripts_dir, {"name": script.name}, source=script.data)
                    remember_recent(state.recent_scripts, session, name)
                    return f"/manage/scripts/edit?{urlencode({'script': name})}"
                return self._script_files_post(path, form, session)
            if path == "/manage/selection":
                action = form.get("action", "")
                if action not in {
                    *("check", "uncheck", "duplicate", "bulk", "clean", "manage_pictures"),
                    *("script", "pictures", "export", "report", "loan", "batch_edit", "nfo"),
                    *("checkin", "stats", "remove"),
                }:
                    raise ValueError("Choose a selection action.")
                if "picked_numbers" in form:
                    if action not in {
                        "check",
                        "uncheck",
                        "bulk",
                        "loan",
                        "checkin",
                        "stats",
                        "report",
                        "export",
                        "batch_edit",
                        "remove",
                    }:
                        raise ValueError("Too many movies selected.")
                    ids = web_batch.packed_selection(service, form)
                    selected_movies = [service.catalog.get(n) for n in ids]
                    query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
                    if action == "batch_edit":
                        self._editor_page(
                            "Edit selection fields",
                            web_batch.editor(service, csrf, selected_movies, query),
                            back="/?" + query,
                        )
                        return None
                    if action in {"loan", "checkin", *web_batch.DESTINATIONS}:
                        token = state.reviews.store(service, session, csrf, ",".join(map(str, ids)))
                        if action in {"loan", "checkin"}:
                            key = "checkin" if action == "checkin" else "numbers"
                            return "/loans?" + urlencode({key: token})
                        return (
                            web_batch.DESTINATIONS[action]
                            + "?"
                            + urlencode({"scope": "Selected", "numbers": token})
                        )
                else:
                    selected_movies = [
                        service.catalog.get(int(name.removeprefix("select_")))
                        for name in form
                        if name.startswith("select_")
                    ]
                    if not 1 <= len(selected_movies) <= MAX_BATCH_MOVIES:
                        raise ValueError("Select one or more movies on the current page.")
                    if any(
                        movie_revision(movie) != form.get(f"select_{movie.number}")
                        for movie in selected_movies
                    ):
                        raise ValueError("The selection changed. Reload the catalog and try again.")
                if action == "script":
                    if state.scripts_dir is None:
                        raise KeyError("scripts")
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    return f"/manage/scripts?{urlencode({'numbers': numbers})}"
                if action == "manage_pictures":
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    return f"/manage/convert-pictures?{urlencode({'numbers': numbers})}"
                if action == "pictures":
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
                    return f"/manage/assign-pictures?{urlencode({'numbers': numbers, 'catalog_query': query})}"
                if action == "remove":
                    query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
                    self._editor_page(
                        "Remove selection",
                        web_batch.review_remove(service, csrf, selected_movies, query),
                        back=f"/?{query}" if query else "/",
                    )
                    return None
                if action in {"loan", "checkin", "stats"}:
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    if action == "stats":
                        return f"/statistics?{urlencode({'scope': 'Selected', 'numbers': numbers})}"
                    key = "checkin" if action == "checkin" else "numbers"
                    return f"/loans?{urlencode({key: numbers})}"
                if action in {"export", "report"}:
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    values = _catalog_query_values(form.get("catalog_query", ""))
                    target = "/manage/export" if action == "export" else "/reports"
                    return f"{target}?{urlencode({**values, 'numbers': numbers})}"
                if action == "clean":
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    return f"/manage/clean?{urlencode({'numbers': numbers})}"
                if action == "batch_edit":
                    numbers = ",".join(str(movie.number) for movie in selected_movies)
                    catalog_query = form.get("catalog_query", "")
                    return f"/manage/batch-edit?{urlencode({'numbers': numbers, 'catalog_query': catalog_query})}"
                if action == "nfo":
                    import io as _io
                    import zipfile as _zf

                    from .rescan import write_nfo as _write_nfo

                    buf = _io.BytesIO()
                    with _zf.ZipFile(buf, "w", _zf.ZIP_DEFLATED) as zf:
                        with TemporaryDirectory(prefix="amc-nfo-") as td:
                            for movie in selected_movies:
                                nfo_target = Path(td) / f"{movie.number}.nfo"
                                _write_nfo(movie, nfo_target)
                                zf.write(nfo_target, nfo_target.name)
                    self._download("nfo-export.zip", "application/zip", buf.getvalue())
                    return None
                if action == "duplicate":
                    service.add_many(selected_movies)
                elif action == "bulk":
                    field = form.get("bulk_field", "")
                    value = form.get("bulk_value", "").strip()
                    if field not in web_batch.FIELDS or field == "checked":
                        raise ValueError("Choose a supported field.")
                    if field == "color_tag":
                        try:
                            tag_int = int(value) if value else 0
                        except ValueError:
                            raise ValueError("Color tag must be a number.") from None
                        from .presentation import COLOR_TAGS as _CT

                        if not 0 <= tag_int < len(_CT):
                            raise ValueError("Choose a valid color tag.")
                        updated: object = tag_int
                    else:
                        if not value or len(value) > 1024:
                            raise ValueError("Enter a non-empty replacement (max 1024 chars).")
                        updated = value
                    service.replace_many(
                        [Movie.from_dict({**m.to_dict(), field: updated}) for m in selected_movies]
                    )
                else:
                    service.set_checked_many(
                        (movie.number for movie in selected_movies), action == "check"
                    )
                query = urlencode(_catalog_query_values(form.get("catalog_query", "")))
                return f"/?{query}" if query else "/"
            if path == "/manage/apply":
                token = form.get("preview", "")
                change = state.pending_change(session, token)
                if form.get("cancel") == "1":
                    del state.pending[token]
                    return "/manage/media" if change.action == "media" else "/manage/import"
                pictures, following = None, ""
                if change.action in {"merge", "import", "replace"}:
                    _, pictures = apply_catalog_import(
                        service,
                        change.action,
                        change.incoming,
                        web_picture_settings.with_settings(change.policy, form),
                    )
                elif change.action == "maintenance":
                    if "review_page" in form:
                        plan = change.policy["review"].turn(form)
                        # Rotate the token so stale tabs cannot overwrite another page's choices.
                        next_token = secrets.token_urlsafe(24)
                        body = web_maintenance.confirmation(service.catalog, plan, csrf, next_token)
                        del state.pending[token]
                        change.policy["review"] = plan
                        state.pending[next_token] = change
                        self._editor_page(web_maintenance.TITLES[plan.path], body)
                        return None
                    web_maintenance.apply(
                        service, change.incoming, change.policy["review"], form, state.media_root
                    )
                    following = "/manage"
                elif change.action == "fields":
                    if change.policy.get("confirm") and form.get("confirm") != "1":
                        raise ValueError("Confirm that these values will be deleted.")
                    service.replace_catalog(change.incoming)
                    del state.pending[token]
                    return "/manage/custom-fields"
                elif change.action == "media":
                    check_media_pictures(change.incoming, state.media_root)
                    _, _, pictures = service.import_media(
                        change.incoming,
                        change.policy["choices"],
                        settings=web_picture_settings.read_settings(form),
                    )
                elif change.action == "script":
                    pictures = apply_choices(service, change.policy["previews"], form)
                    following = change.policy["next"]
                elif change.action == "imdb":
                    number = int(change.policy["number"])
                    before = service.catalog.get(number)
                    changes = change.incoming.get(number).to_dict()
                    values = before.to_dict()
                    for key in changes:
                        if form.get(f"field_{key}") == "1" and key in change.policy["fields"].split(
                            ","
                        ):
                            values[key] = changes[key]
                    service.replace(number, Movie.from_dict(values))
                    del state.pending[token]
                    return f"/edit/{number}"
                else:
                    raise ValueError("Unknown preview operation.")
                del state.pending[token]
                if pictures is not None and pictures.problems:
                    lines = "".join(
                        f"<li>{html.shown(problem)}</li>" for problem in pictures.problems[:100]
                    )
                    self._editor_page(
                        "Import complete",
                        "<p role='status'>The movies are in the catalog. These pictures kept their"
                        f" link:</p><ul>{lines}</ul>",
                    )
                    return None
                return following or "/"
            raise KeyError(path)

        def _imdb_preview(
            self, service: CatalogService, path: str, form: dict[str, str], session: str, csrf: str
        ) -> None:
            state = self.catalog_state
            number = int(path.strip("/").split("/")[1])
            movie = service.catalog.get(number)
            if form.get("revision") != movie_revision(movie):
                raise ValueError("This movie changed after the form was opened.")
            api_key = os.environ.get("OMDB_API_KEY", "")
            if not api_key:
                raise ValueError("IMDb lookup requires an OMDb API key.")
            supplied = form.get("imdb", "").strip()
            imdb_id = imdb_id_from_url(supplied) if "://" in supplied else supplied
            record = fetch_omdb_record(
                imdb_id=imdb_id,
                api_key=api_key,
                title="" if imdb_id else movie.display_title(),
                year=None if imdb_id else movie.year,
            )
            preview = preview_omdb_update(movie, record)
            if not preview.changes:
                self._editor_page("IMDb update", "<p>No field changes were found.</p>")
                return
            token = state.stage(
                session,
                "imdb",
                Catalog([preview.movie]),
                {
                    "number": str(number),
                    "fields": ",".join(change.field for change in preview.changes),
                },
            )
            rows = "".join(
                f"<label><input type='checkbox' name='field_{change.field}' value='1' checked> "
                f"{html.shown(change.field.replace('_', ' ').capitalize())}: {html.escape(str(change.before))} → {html.escape(str(change.after))}</label>"
                for change in preview.changes
            )
            self._editor_page(
                "Preview IMDb update",
                post_form(
                    "/manage/apply",
                    csrf,
                    f"<input type='hidden' name='preview' value='{token}'>{rows}<button>Apply selected fields</button>",
                ),
            )

        def _api_body(self) -> dict[str, object]:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("expected an application/json body")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= FORM_LIMIT:
                raise ValueError("invalid JSON body size")
            self._body_read = True
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete JSON body")
            return decode_json(raw)

        def _bearer(self) -> bool | None:
            """Tell whether the request has the editor secret. None means: too many attempts."""
            state = self.catalog_state
            auth = state.auth
            scheme, _, secret = self.headers.get("Authorization", "").partition(" ")
            if auth is None or scheme.casefold() != "bearer":
                return False
            if self._token_valid is None:
                who = self._client()
                if not auth.limit.enter(who):
                    return None
                self._token_valid = auth.verify_secret(secret.strip())
                if not self._token_valid:
                    auth.limit.wrong(who)
            return self._token_valid

        def _api_authorized(self) -> bool:
            state = self.catalog_state
            auth = state.auth
            if auth is None:
                self._json({"error": "API editing is disabled"}, status=405)
                return False
            if (valid := self._bearer()) is None:
                self._json(
                    {"error": "too many attempts with a wrong secret; try again in a moment"},
                    status=429,
                    headers={"Retry-After": "5"},
                )
                return False
            if not valid:
                self._json(
                    {"error": "a valid editor bearer token is required"},
                    status=401,
                    headers={"WWW-Authenticate": 'Bearer realm="AMC Python"'},
                )
                return False
            return True

        def _api_catalog_read(self, service: CatalogService, path: str, query: str) -> None:
            if not self._api_authorized():
                return
            try:
                if path == "/api/v1/backups":
                    self._json({"backups": backup_names(service)})
                elif path == "/api/v1/duplicates":
                    self._json(
                        {
                            "groups": [
                                [_movie_detail(movie) for movie in group]
                                for group in service.duplicates()
                            ]
                        }
                    )
                else:
                    params = {
                        name: values[0]
                        for name, values in parse_qs(query, keep_blank_values=True).items()
                    }
                    field, whole_field, reverse = _search_options(
                        {name: [value] for name, value in params.items()}
                    )
                    if (
                        any(
                            params.get(name, "0") not in {"0", "1"}
                            for name in ("desc", *(f"desc{n}" for n in SORT_LEVELS))
                        )
                        or len(params.get("q", "")) > QUERY_LIMIT
                    ):
                        raise ValueError("invalid export query")
                    form = {
                        "format": path.removeprefix("/api/v1/export/"),
                        "scope": params.get("scope", "All"),
                        "numbers": params.get("numbers", ""),
                        "sort": params.get("sort", "number"),
                        "descending": params.get("desc", "0"),
                        **{f"sort{n}": params.get(f"sort{n}", "") for n in SORT_LEVELS},
                        **{f"descending{n}": params.get(f"desc{n}", "0") for n in SORT_LEVELS},
                        "encoding": params.get("encoding", "utf-8"),
                        "csv_dialect": params.get("csv_dialect", "Spreadsheet"),
                        "query_q": params.get("q", ""),
                        "query_view": params.get("view", "All"),
                        "query_field": field or "",
                        "query_whole_field": str(int(whole_field)),
                        "query_reverse": str(int(reverse)),
                    }
                    movies = self._export_scope(service, form)
                    self._download(*export_bytes(service, form, movies=movies, template=None))
            except (CatalogError, LookupError, TypeError, ValueError) as error:
                self._json({"error": str(error)}, status=422)
            except OSError:
                self._json({"error": "catalog data could not be read"}, status=500)

        def _api_catalog_write(
            self, service: CatalogService, path: str
        ) -> tuple[dict[str, object], int, str | None]:
            state = self.catalog_state
            if path == "/api/v1/import":
                options, uploads = self._form()
                if "catalog" not in uploads:
                    raise ValueError("Choose a catalog file.")
                incoming, mode, policies, diff = preview_catalog_import(
                    service, uploads["catalog"], options
                )
                token = state.stage("api", mode, incoming, policies)
                shown = "replace" if mode == "replace" else "merge"
                notes = [str(note) for note in incoming.notes]
                return {"preview": token, "mode": shown, "diff": diff, "notes": notes}, 200, None
            if path == "/api/v1/import/apply":
                supplied_token = self._api_body().get("preview")
                if not isinstance(supplied_token, str):
                    raise ValueError("provide a preview token")
                change = state.pending_change("api", supplied_token)
                if change.action not in {"merge", "import", "replace"}:
                    raise ValueError("invalid import preview")
                processed, pictures = apply_catalog_import(
                    service, change.action, change.incoming, change.policy
                )
                del state.pending[supplied_token]
                applied: dict[str, object] = {
                    "processed": processed,
                    "total": len(service.catalog),
                }
                if pictures.problems:
                    applied["picture_problems"] = pictures.problems[:100]
                return applied, 200, None
            if path == "/api/v1/backup":
                name = self._api_body().get("name")
                if not isinstance(name, str):
                    raise ValueError("provide a backup name")
                destination = backup_path(service, name)
                if destination.exists():
                    return {"error": "that backup already exists"}, 409, None
                service.backup(destination)
                return {"name": name}, 201, "/api/v1/backups"
            if path.startswith("/api/v1/restore/"):
                name = path.removeprefix("/api/v1/restore/")
                source = backup_path(service, name)
                if not source.is_file():
                    raise KeyError("backup")
                service.restore(source)
                return {"restored": name, "total": len(service.catalog)}, 200, None
            raise KeyError(path)

        def _api_write(self, method: str, path: str) -> None:
            state = self.catalog_state
            if self._host_refused():
                return
            if state.auth is not None and find_route(method, path) is None:
                self._json({"error": "movie or endpoint not found"}, status=404)
                return
            if not self._api_authorized():
                return
            try:
                with state._lock:
                    service = state.current()
                    if not service.is_writable or state.reload_error:
                        self._json({"error": "catalog is unavailable for editing"}, status=409)
                        return
                    payload, status, location = self._api_mutate(service, method, path)
                    state.history.record("", path)
                    state._version = service.file_revision
            except KeyError:
                self._json({"error": "movie or endpoint not found"}, status=404)
                return
            except (CatalogError, LookupError, TypeError, ValueError, RecursionError) as error:
                self._json({"error": str(error)}, status=422)
                return
            except OSError:
                self._json({"error": "catalog could not be saved"}, status=500)
                return
            if status == 204:
                self.send_response(204)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
            else:
                self._json(
                    payload, status=status, headers={"Location": location} if location else None
                )

        def _api_mutate(
            self, service: CatalogService, method: str, path: str
        ) -> tuple[dict[str, object], int, str | None]:
            if method == "POST" and (
                path in {"/api/v1/import", "/api/v1/import/apply", "/api/v1/backup"}
                or path.startswith("/api/v1/restore/")
            ):
                return self._api_catalog_write(service, path)
            if method == "POST" and path in {"/api/v1/movies", "/api/v1/movies/bulk"}:
                body = self._api_body()
                if path == "/api/v1/movies":
                    movie = service.add(movie_input(body))
                    return _movie_detail(movie), 201, f"/api/v1/movies/{movie.number}"
                records = body.get("movies")
                mode = body.get("mode", "add")
                if not isinstance(records, list) or not 1 <= len(records) <= MAX_BATCH_MOVIES:
                    raise ValueError(f"provide between 1 and {MAX_BATCH_MOVIES} movies")
                if set(body) - {"mode", "movies"}:
                    raise ValueError("bulk requests only accept mode and movies")
                if mode == "add":
                    movies = service.add_many(movie_input(record) for record in records)
                elif mode == "replace":
                    replacements = []
                    for record in records:
                        if not isinstance(record, dict) or type(record.get("number")) is not int:
                            raise ValueError("each replacement must include an integer number")
                        current = service.catalog.get(record["number"])
                        replacements.append(movie_input(record, current=current))
                    movies = service.replace_many(replacements)
                else:
                    raise ValueError("bulk mode must be add or replace")
                return {"movies": [_movie_detail(movie) for movie in movies]}, 200, None

            match = MOVIE_PATH.fullmatch(path)
            if match is None:
                raise KeyError(path)
            number = int(match[1])
            current = service.catalog.get(number)
            if match[2]:
                if method == "DELETE":
                    service.clear_picture(number)
                    return {}, 204, None
                if method == "POST":
                    form, uploads = self._form()
                    if "picture" not in uploads:
                        raise ValueError("choose a picture file")
                    storage = form.get("storage", "embedded")
                    picture = service.upload_picture(
                        number,
                        uploads["picture"].data,
                        **upload_storage(storage),
                        crop=crop_from(form),
                    )
                    return _movie_detail(picture), 200, None
                raise KeyError(path)
            if method == "DELETE":
                service.remove(number)
                return {}, 204, None
            if method in {"PUT", "PATCH"}:
                candidate = movie_input(self._api_body(), current=current, patch=method == "PATCH")
                return _movie_detail(service.replace(number, candidate)), 200, None
            raise KeyError(path)

        def do_PUT(self) -> None:
            self._api_write("PUT", urlparse(self.path).path)

        def do_PATCH(self) -> None:
            self._api_write("PATCH", urlparse(self.path).path)

        def do_DELETE(self) -> None:
            self._api_write("DELETE", urlparse(self.path).path)

        def do_POST(self) -> None:
            state = self.catalog_state
            path = urlparse(self.path).path
            if path.startswith("/api/"):
                self._api_write("POST", path)
                return
            if self._host_refused():
                return
            auth = state.auth
            if auth is None:
                self.send_error(405)
                return
            session = self._session()
            if foreign_form(self.headers):
                self.send_error(
                    403,
                    "This form came from another address",
                    "Open the page again and retry. Behind a proxy, let the proxy pass on the "
                    "Host header.",
                )
                return
            same_origin_movie_form = self.headers.get("Sec-Fetch-Site") == "same-origin" and bool(
                re.fullmatch(r"/edit/(?:new|[0-9]+)", path)
            )
            if path != "/login" and session is None and not same_origin_movie_form:
                self.send_error(403)
                return
            try:
                form, uploads = self._form(files=session is not None and auth.editor(session))
            except (UnicodeError, ValueError):
                self.send_error(400, "Invalid form submission")
                return
            if path == "/login":
                who = self._client()
                if not auth.limit.enter(who):
                    self._editor_page(
                        "Sign in",
                        "<p role='alert'>Too many attempts with a wrong secret. Wait a moment.</p>"
                        "<a href='/login'>Try again</a>",
                        status=429,
                    )
                    return
                token = auth.authenticate(form.get("secret", ""))
                if not token:
                    auth.limit.wrong(who)
                    self._editor_page(
                        "Sign in",
                        "<p role='alert'>Incorrect editor secret.</p><a href='/login'>Try again</a>",
                        status=403,
                    )
                else:
                    secure = self._secure()
                    root = state.primary
                    if auth.editor(token) and len(root.paths) > 1:
                        initial = self._file_choices().initial(root.paths)
                        if initial and initial != root.service.path:
                            with root._lock:
                                try:
                                    root.switch(token, initial)
                                except (CatalogError, ValueError, TypeError, OSError):
                                    pass  # An unavailable startup choice falls back to the server default.
                    self._redirect(
                        "/",
                        cookie=(
                            auth.known_cookie(token, secure=secure),
                            auth.cookie(token, secure=secure),
                        ),
                    )
                return
            submitted = form.get("csrf", "")
            if (
                session is None
                or not submitted.isascii()
                or not hmac.compare_digest(state.csrf(session), submitted)
            ):
                if same_origin_movie_form and re.fullmatch(r"[a-f0-9]{64}", submitted):
                    self._editor_page(
                        "Editor session ended",
                        "<p role='alert'>Your editor session ended or changed. "
                        "Copy your edits, then sign in again to continue.</p>"
                        "<p><a href='/login' target='_blank' rel='noopener'>Sign in in a new tab</a></p>"
                        + self._submitted_movie_draft(form),
                        status=403,
                        back="/",
                    )
                else:
                    self.send_error(403, "Invalid form token")
                return
            if path == "/logout" or (path == "/revoke" and auth.editor(session)):
                with state._lock:
                    auth.revoke(session, everyone=path == "/revoke")
                    root = state.primary
                    if path == "/revoke":
                        root.selected.clear()
                    else:
                        root.selected.pop(session, None)
                    for opened in root.catalogs.values():
                        opened.forget_session(session, everyone=path == "/revoke")
                self._redirect("/", cookie=auth.cookie(secure=self._secure()))
                return

            if path == "/about" and auth.editor(session):
                # Outside the lock, because GitHub can take several seconds to answer.
                self._editor_page("About AMC Python", update_notice() + about_page(submitted))
                return

            alias = form.get("sqlite_source", "")
            if (
                path == web_scan.IMPORT
                and not _background_import(form)
                and alias.startswith(web_postgres.PREFIX)
            ):
                if not auth.editor(session):
                    self.send_error(403)
                    return
                if uploads or "import_from" in form or "revise" in form:
                    self.send_error(400, "Invalid form submission")
                    return
                if not state.current().is_writable or state.reload_error:
                    self.send_error(409, "Catalog is unavailable for editing")
                    return
                # Metadata comes only from the operator. Fetch rows outside the catalog lock.
                try:
                    if form.get("inspect_tables") == "1":
                        self._json({"tables": web_postgres.inspect_tables(alias)})
                        return
                    uploads["catalog"] = Upload("source.csv", web_postgres.table_csv(alias, form))
                    form.update(
                        csv_quote='"', csv_encoding="utf-8", delimiter="Comma", csv_no_headings="0"
                    )
                except ValueError as error:
                    self._editor_page(
                        "Import catalog",
                        f"<p role='alert'>{html.shown(error)}</p>",
                        status=422,
                        back="/manage/import",
                    )
                    return
                if self._session() != session:
                    self.send_error(403)
                    return

            jellyfin = None
            if (
                path == web_scan.IMPORT
                and not _background_import(form)
                and form.get("import_from") == "jellyfin"
            ):
                if not auth.editor(session):
                    self.send_error(403)
                    return
                if uploads or form.keys() - {"csrf", "import_from", "posters", "update"}:
                    self.send_error(400, "Invalid form submission")
                    return
                if not state.current().is_writable or state.reload_error:
                    self.send_error(409, "Catalog is unavailable for editing")
                    return
                # Keep the catalog available while waiting for the remote library.
                try:
                    jellyfin = read_jellyfin(posters=form.get("posters") == "1")
                except ValueError as error:
                    self._editor_page(
                        "Import Jellyfin",
                        f"<p role='alert'>{html.shown(error)}</p>",
                        status=422,
                        back="/manage/import",
                    )
                    return
                if self._session() != session:
                    self.send_error(403)
                    return

            with state._lock:
                if not auth.editor(session):
                    self.send_error(403)
                    return
                if find_route("POST", path) is None:
                    self.send_error(404)
                    return
                service = state.current()
                # A damaged file on the disk can be restored, and the last movies exported.
                rescue = state.reload_error and path in {"/manage/restore", "/manage/export"}
                if not service.is_writable or (state.reload_error and not rescue):
                    if re.fullmatch(r"/edit/(?:new|[0-9]+)", path):
                        query = urlencode(_catalog_query_values(urlparse(self.path).query))
                        self._editor_page(
                            "Catalog unavailable",
                            "<p role='alert'>The catalog is unavailable for editing. Copy your "
                            "edits and try again when the catalog is available.</p>"
                            + self._submitted_movie_draft(form),
                            status=409,
                            back=f"/?{query}" if query else "/",
                        )
                    else:
                        self.send_error(409, "Catalog is unavailable for editing")
                    return
                before_edit = service.catalog
                try:
                    if path.startswith("/manage/"):
                        location = self._manage_post(
                            path, form, uploads, service, session, submitted, jellyfin
                        )
                    elif path.endswith("/imdb") and path.startswith("/edit/"):
                        self._imdb_preview(service, path, form, session, submitted)
                        location = None
                    else:
                        location = self._mutate(path, form, service, uploads)
                except KeyError:
                    self.send_error(404)
                    return
                except (CatalogError, LookupError, TypeError, ValueError) as error:
                    self._editor_page(
                        "Could not save changes",
                        f"<p role='alert'>{html.shown(error)}</p><p>Use your browser’s Back button to return to the form.</p>",
                        status=422,
                    )
                    return
                except OSError as error:
                    # Other system errors can name folders of the server.
                    known = isinstance(error, SaveProblem)
                    message = str(error) if known else "The catalog could not be saved."
                    self._editor_page(
                        "Could not save changes",
                        f"<p role='alert'>{html.shown(message)}</p><p>Use your browser’s Back button to return to the form.</p>",
                        status=500,
                    )
                    return
                if not state.reload_error:
                    state._version = service.file_revision
                    state.history.record(session, path, form)
                    state.recent_edits.remember(session, before_edit, service.catalog)
                # Capture the revision of this save before another session can edit the movie.
                inline = (
                    location is not None
                    and self.headers.get("X-AMC-Inline") == "1"
                    and re.fullmatch(r"/edit/[0-9]+", path)
                )
                result: dict[str, object] = {"saved": True}
                if inline:
                    result["revision"] = movie_revision(
                        service.catalog.get(int(path.split("/")[-1]))
                    )
            if location is not None:
                if inline:
                    self._json(result)
                    return
                cookie = None
                if path.endswith("/picture") and form.get("remember") == "1":
                    storage = UPLOAD_STORAGE[form.get("storage", "Embedded")]
                    cookie = preferences_cookie(
                        with_drop_choice(self._preferences(), storage), secure=self._secure()
                    )
                if path == "/manage/backup" and form.get("operation") in {
                    "open",
                    "new",
                    "copy",
                    "fields",
                }:
                    paths = state.primary.paths
                    cookie = self._file_choices().cookie(
                        paths,
                        paths[form["catalog_file"]],
                        form,
                        self._secure(),
                        previous=service.path,
                    )
                if path == "/manage/renumber":
                    cookie = self._choices_cookie("renumber", form)
                self._redirect(location, cookie=cookie)

        def _movie_form_post(
            self, movie: Movie, service: CatalogService, form: dict[str, str], *, adding: bool
        ) -> str | None:
            state = self.catalog_state
            metadata = service.catalog.metadata
            query = urlencode(_catalog_query_values(urlparse(self.path).query))
            back = f"/?{query}" if query else "/"
            reason = ""
            invalid_field = ""
            try:
                replacement = movie_from_post(movie, metadata, form)
            except (TypeError, ValueError) as error:
                status = 422
                message = str(error)
                if isinstance(error, MovieInputError):
                    invalid_field = error.field
            else:
                try:
                    if adding:
                        requested = form.get("number", "").strip()
                        if requested.isdecimal() and int(requested) >= 1:
                            free: int | None = int(requested)
                        else:
                            free = new_number({item.number for item in service.catalog})
                        number = service.add(replacement, number=free, learn=True).number
                    else:
                        service.replace(movie.number, replacement, learn=True)
                    state.entry.note_used(
                        {name: [str(getattr(replacement, name) or "")] for name in SUGGESTED_FIELDS}
                    )
                    if adding:
                        next_page = self._preferences().get("after_add")
                        if next_page and state.scripts_dir:
                            if next_page in {"preview", "configured"}:
                                owner = self._session() or ""
                                recent = state.recent_scripts.get(owner, ())
                                if next_page == "configured":
                                    setup = state.after_scripts.get(owner)
                                    recent = (setup.name,) if setup else ()
                                if recent:
                                    if len(state.auto_previews) >= 128:
                                        state.auto_previews.pop(next(iter(state.auto_previews)))
                                    state.auto_previews[owner] = (
                                        str(number),
                                        recent[0],
                                        time.monotonic(),
                                    )
                                if next_page == "preview":
                                    next_page = "recent"
                            return (
                                f"/manage/scripts?numbers={number}&scope=Selected&open={next_page}"
                            )
                        return f"/edit/{number}"
                except ConflictError:
                    if not adding:
                        self._stale_movie_draft(movie.number, form, query)
                        return None
                    status = 409
                    message = (
                        "The catalog changed during the save. Review your draft and try again."
                    )
                except OSError as error:
                    status = 500
                    message = (
                        "The catalog could not be written. Your draft is still here. Try again."
                    )
                    if isinstance(error, SaveProblem):
                        reason = f" {html.shown(error)}"
                else:
                    if query:
                        return f"/?{query}#movie-{movie.number}"
                    return f"/edit/{movie.number}"

            self._editor_page(
                "Add movie" if adding else "Edit movie",
                f"<p id='movie-error' role='alert'>{html.shown('Could not save movie')}. "
                f"{html.shown(message)}{reason}</p>"
                + movie_form(
                    movie,
                    metadata,
                    csrf=form["csrf"],
                    adding=adding,
                    catalog_query=query,
                    draft=form,
                    invalid_field=invalid_field,
                    catalog=service.catalog,
                    lists=state.entry.lists(),
                ),
                status=status,
                back=back if adding else f"{back}#movie-{movie.number}",
            )
            return None

        @staticmethod
        def _submitted_movie_draft(form: dict[str, str]) -> str:
            draft = "\n\n".join(
                f"{html.translated(name.replace('_', ' ').capitalize())}\n{value}"
                for name, value in form.items()
                if name not in {"csrf", "revision", "custom_revision"}
            )
            return (
                "<label>Submitted draft "
                f"<textarea rows='12' readonly>\n{html.escape(draft)}</textarea></label>"
            )

        def _stale_movie_draft(
            self, number: int, form: dict[str, str], query: str, *, missing: bool = False
        ) -> None:
            current = f"/edit/{number}" + (f"?{query}" if query else "")
            back = f"/?{query}" if query else "/"
            message = (
                "This movie is no longer in the catalog. You can copy your edits from the submitted draft."
                if missing
                else "This movie changed after the form was opened. Copy the edits you want to keep, then apply them to the current movie."
            )
            guidance = f"<p role='alert'>{message}</p>"
            if not missing:
                service = self.catalog_state.current()
                if not self.catalog_state.reload_error:
                    try:
                        latest = service.catalog.get(number)
                    except KeyError:
                        return self._stale_movie_draft(number, form, query, missing=True)
                    guidance += web_recovery.comparison(
                        latest, service.catalog.metadata, form, current
                    )
                guidance += (
                    f"<p><a href='{html.escape(current, quote=True)}' target='_blank' "
                    "rel='noopener'>Open current movie in a new tab</a></p>"
                )
            self._editor_page(
                "Movie unavailable" if missing else "Movie changed",
                guidance + self._submitted_movie_draft(form),
                status=404 if missing else 422,
                back=back if missing else f"{back}#movie-{number}",
            )

        def _mutate(
            self,
            path: str,
            form: dict[str, str],
            service: CatalogService,
            uploads: dict[str, Upload],
        ) -> str | None:
            state = self.catalog_state
            if path == "/edit/new":
                movie = movie_to_add(service.catalog.metadata, state.pictures)
                return self._movie_form_post(movie, service, form, adding=True)
            parts = path.strip("/").split("/")
            if (
                len(parts) not in {2, 3, 4}
                or (len(parts) == 4 and parts[2] != "extras")
                or parts[0] != "edit"
                or not parts[1].isascii()
                or not parts[1].isdecimal()
            ):
                raise KeyError(path)
            number = int(parts[1])
            action = parts[2] if len(parts) > 2 else ""
            submitted_revision = form.get("revision", "")
            try:
                movie = service.catalog.get(number)
            except KeyError:
                if action or not re.fullmatch(r"[a-f0-9]{64}", submitted_revision):
                    raise
                query = urlencode(_catalog_query_values(urlparse(self.path).query))
                self._stale_movie_draft(number, form, query, missing=True)
                return None
            if submitted_revision != movie_revision(movie):
                if not action:
                    query = urlencode(_catalog_query_values(urlparse(self.path).query))
                    self._stale_movie_draft(number, form, query)
                    return None
                raise ValueError(
                    "This movie changed after the form was opened. Reload it and try again."
                )
            if not action and form.get("recovery_review") == "1":
                query = urlencode(_catalog_query_values(urlparse(self.path).query))
                self._editor_page(
                    "Edit movie",
                    "<p role='status'>Review the restored fields before saving. Nothing has been saved yet.</p>"
                    + movie_form(
                        movie,
                        service.catalog.metadata,
                        csrf=form["csrf"],
                        adding=False,
                        catalog_query=query,
                        draft=form,
                        catalog=service.catalog,
                        lists=state.entry.lists(),
                    ),
                    back=f"/?{query}#movie-{movie.number}",
                )
                return None
            if action == "":
                return self._movie_form_post(movie, service, form, adding=False)
            elif action == "checked":
                service.set_checked(number, not movie.checked)
            elif action == "out":
                service.check_out(number, form.get("borrower", ""))
            elif action == "in":
                service.check_in(number)
            elif action == "number":
                text = form.get("number", "").strip()
                if not re.fullmatch(r"[0-9]{1,9}", text, re.ASCII):
                    raise ValueError("Enter a whole number.")
                service.change_number(number, int(text), swap="swap" in form)
                return f"/edit/{int(text)}"
            elif action == "picture":
                if "picture_link" in form:
                    link = form["picture_link"].strip()
                    source = _pictures(service).find(link) if link else None
                    if source is None or not source.is_relative_to(service.path.resolve().parent):
                        raise ValueError(
                            "Enter a picture file that is inside the catalog's folder."
                        )
                    try:
                        poster_response(service, Movie(picture=str(source)))
                    except (ValueError, OSError) as error:
                        raise ValueError("Picture unavailable") from error
                    service.set_picture(number, source, storage="relative")
                    return f"/edit/{number}"
                if "picture" not in uploads:
                    raise ValueError("Choose a picture file.")
                with upload_options_for(service, form):
                    service.upload_picture(
                        number,
                        uploads["picture"].data,
                        **upload_storage(UPLOAD_STORAGE.get(form.get("storage", "Embedded"), "")),
                        crop=crop_from(form),
                    )
                if "catalog_query" in form:  # Dropped on the catalog page.
                    query = urlencode(_catalog_query_values(form["catalog_query"]))
                    return f"/?{query}#movie-{number}"
            elif action == "clear-picture":
                service.clear_picture(number)
            elif action == "extras":
                position = extra_position(parts[3], movie) if len(parts) == 4 else None
                back = change_extras(service, movie, form, uploads, position)
                if form.get("action") in {"add", "edit"}:
                    state.entry.note_used(
                        {f"extra:{name}": [form.get(name, "")] for name in SUGGESTED_EXTRA_FIELDS}
                    )
                return back
            elif action == web_extra_values.NAME:
                return web_extra_values.move_value(service, movie, form)
            elif action == "remove":
                if form.get("confirm") != "yes":
                    raise ValueError("Confirm removal before continuing.")
                service.remove(number)
                if "catalog_query" not in form:
                    return "/"
            else:
                raise KeyError(path)
            if "catalog_query" in form and action in {"checked", "in", "out", "remove"}:
                query = urlencode(_catalog_query_values(form["catalog_query"]))
                return f"/?{query}" + ("" if action == "remove" else f"#movie-{number}")
            return f"/edit/{number}"

        def _preferences_get(self, service: CatalogService, query: str, editor: bool) -> None:
            state = self.catalog_state
            cards = state.templates.choices(self._session() or "") if editor else None
            params = parse_qs(query, keep_blank_values=True)
            action = params.get("save", [""])[0]
            if not action:
                self._editor_page(
                    "Preferences",
                    preferences_page(self._preferences(), service.catalog.metadata, cards),
                )
                return
            if foreign_form(self.headers):
                self.send_error(403)
                return
            if action == "restore":
                # Display backups must not alter local automation or storage choices.
                previous = self._preferences()
                for key in ("after_add", "card", "breaks", "break_text", "drop"):
                    params.pop(key, None)
                    if key in previous:
                        params[key] = [previous[key]]
            try:
                values = None if action == "reset" else preferences_from(params)
            except ValueError as error:
                self._editor_page(
                    "Preferences",
                    f"<p role='alert'>{html.shown(error)}</p>"
                    + preferences_page(self._preferences(), service.catalog.metadata, cards),
                    status=422,
                )
                return
            cookie = preferences_cookie(values, secure=self._secure())
            if action == "restore":
                self._json({"restored": True}, headers={"Set-Cookie": cookie})
                return
            self._redirect("/", cookie=cookie)

        def _print_report(self, service: CatalogService, query: str) -> None:
            try:
                # The report can hold separate catalog and print sort orders.
                fields = parse_qs(
                    query, keep_blank_values=True, max_num_fields=150 + 4 * len(SORT_LEVELS)
                )
                form = {key: values[0] for key, values in fields.items()}
                if form.get("checked") == "1":
                    form["scope"] = "Checked"
                chosen = self._export_scope(service, form)
                movies = list(service.catalog) if chosen is None else chosen
                metadata = service.catalog.metadata
                if keys := sort_keys(form, metadata):
                    movies = sort_by_keys(movies, metadata, keys)
                elif form.get("descending") == "1":
                    movies = movies[::-1]
                margin = form.get("margin", "14")
                if not margin.isdecimal() or len(margin) > 2:
                    raise ValueError("Invalid page size or margin")
                from .report_design import SLOTS, ReportStyle

                size = form.get("point_size", "")
                if size and (len(size) > 2 or not size.isdecimal()):
                    raise ValueError("Choose a font size from 8 to 18 points.")
                output = form.get("format", "html")
                if output == "html" and form.get("sample") == "1":
                    if form.get("template") == "Loans":
                        movies = [movie for movie in movies if movie.borrower]
                    movies = movies[:4]
                artwork_size = 0

                def thumbnail(movie: Movie) -> bytes:
                    nonlocal artwork_size
                    try:
                        data, _ = poster_response(service, stored_movie(service, movie))
                        with Image.open(io.BytesIO(data)) as image:
                            image.thumbnail((128, 160))
                            output_image = io.BytesIO()
                            image.convert("RGB").save(output_image, format="JPEG")
                    except (ValueError, OSError, Image.DecompressionBombError):
                        return b""
                    artwork_size += output_image.tell()
                    if artwork_size > 16 * 1024 * 1024:
                        raise ValueError(
                            "Too much report artwork. Select fewer movies or omit pictures."
                        )
                    return output_image.getvalue()

                report = render_report(
                    movies,
                    form.get("template", "Catalog"),
                    form.get("lang") or html.language(),
                    landscape=form.get("landscape") == "1",
                    paper=form.get("paper", ""),
                    margin=int(margin),
                    layout=form.get("layout", "table"),
                    output=output,
                    heading_text=form.get("heading", ""),
                    style=ReportStyle.from_form(form),
                    metadata=metadata,
                    columns=tuple(form[name] for name in SLOTS if form.get(name)),
                    group=form.get("report_group", ""),
                    group_pages=form.get("group_pages") == "1",
                    font_size=int(size) if size else None,
                    omit=tuple(
                        key[5:]
                        for key, value in form.items()
                        if key.startswith("omit_") and value == "1"
                    ),
                    poster=thumbnail if form.get("covers") == "1" else None,
                    online=form.get("download") != "1",
                )
            except ValueError as error:
                self._editor_page(
                    "Print reports",
                    f"<p role='alert'>{html.shown(error)}</p>",
                    status=422,
                    back="/reports",
                )
                return
            if output == "rtf":
                self._download("report.rtf", "application/rtf", report.encode("ascii"))
            elif form.get("download") == "1":
                self._download("report.html", "text/html; charset=utf-8", report.encode("utf-8"))
            else:
                self._html(report, no_store=True, embedded_posters=form.get("covers") == "1")

        def _statistics(
            self, service: CatalogService, path: str, query: str, reload_error: str | None
        ) -> None:
            try:
                params = parse_qs(
                    query, keep_blank_values=True, max_num_fields=150 + 2 * len(SORT_LEVELS)
                )
                extra = sum(
                    f"{prefix}{level}" in params
                    for level in SORT_LEVELS
                    if level > 5
                    for prefix in ("sort", "desc")
                )
                if sum(map(len, params.values())) > 50 + extra:
                    raise ValueError("Too many query fields.")
                form = {key: values[0] for key, values in params.items()}
                scope = {
                    f"query_{key}": value for key, value in _catalog_query_values(query).items()
                }
                scope |= {key: form[key] for key in ("scope", "numbers") if key in form}
                movies = self._export_scope(service, scope)
                catalog = service.catalog
                if movies is not None:
                    catalog = Catalog(sorted(movies, key=lambda movie: movie.number))
                    catalog.metadata = service.catalog.metadata
                if path in DOWNLOADS:
                    self._download(*statistics_download(catalog, path, form, service.path.name))
                    return
                page = render_statistics(
                    catalog,
                    app_header=self._navigation(),
                    catalog_query=query,
                    reload_error=reload_error,
                    form=form,
                    source=service.path.name,
                )
            except ValueError as error:
                self._editor_page(
                    "Statistics",
                    f"<p role='alert'>{html.shown(error)}</p>",
                    status=422,
                    back="/statistics",
                )
                return
            self._html(page)

        def do_GET(self) -> None:
            state = self.catalog_state
            if self._host_refused():
                return
            parsed = urlparse(self.path)
            is_api = parsed.path.startswith("/api/")
            service: CatalogService = state.current()
            session = self._session()
            auth = state.auth
            route = find_route("GET", parsed.path)
            if auth and auth.private and not session and (route is None or route.needs != OPEN):
                if is_api:
                    if not self._api_authorized():
                        return
                else:
                    self._redirect("/login")
                    return
            csrf = state.csrf(session) if auth and session and auth.editor(session) else ""
            if needs_editor(parsed.path) and (not csrf or not service.is_writable):
                self.send_error(403)
                return
            if route is None:
                if is_api:
                    self._json({"error": "movie resource not found"}, status=404)
                else:
                    self.send_error(404)
                return
            if (
                is_api
                and auth
                and self.headers.get("Authorization", "")[:7].casefold() == "bearer "
            ):
                # A program that sends a secret must know when it is wrong.
                if not self._api_authorized():
                    return
            # The full catalog is only for people and programs that can edit it.
            full = service
            if not csrf and not (is_api and self._token_valid):
                service = state.reader()
                full = state.service
            reload_error = state.reload_error
            if reload_error and not csrf:
                reload_error = "The person who runs the server can look at the file."
            try:
                if parsed.path in _APP_FILES or (parsed.path == "/share.png" and state.qr):
                    if parsed.path == "/share.png":
                        assert state.qr
                        data, content_type = state.qr, "image/png"
                    else:
                        data, content_type = app_asset(parsed.path)
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif parsed.path == "/reports":
                    self._editor_page(
                        "Print reports",
                        reports_form(
                            _catalog_query_values(parsed.query),
                            parse_qs(parsed.query).get("numbers", [""])[0],
                            html.language(),
                            service.catalog.metadata,
                        ),
                    )
                elif parsed.path == "/print":
                    self._print_report(service, parsed.query)
                elif parsed.path == "/bugs":
                    params = parse_qs(parsed.query)
                    if params.get("download") == ["1"]:
                        if not csrf:
                            self.send_error(403)
                            return
                        summary = "\n".join(f"{key}: {value}" for key, value in checks(state))
                        text = (
                            summary
                            + "\n\n"
                            + state.requests.snapshot(params.get("errors") == ["1"])
                            + "\n"
                        )
                        self._download("amc-bugs.txt", "text/plain; charset=utf-8", text.encode())
                    else:
                        self._editor_page(
                            "Bugs", bugs_page(state, bool(csrf), params.get("errors") == ["1"])
                        )
                elif parsed.path == "/preferences":
                    self._preferences_get(service, parsed.query, bool(csrf))
                elif parsed.path == "/help":
                    self._editor_page(
                        "Help",
                        help_page(
                            signed_in=bool(csrf) and service.is_writable,
                            can_sign_in=auth is not None and not session,
                        ),
                    )
                elif parsed.path == "/about":
                    self._editor_page("About AMC Python", about_page(csrf))
                elif parsed.path == "/shortcuts":
                    self._editor_page(
                        "Keyboard shortcuts",
                        "<p>Use Tab to focus the catalog area, then press a key below.</p>"
                        "<dl><dt>F10</dt><dd>Focus the menu bar</dd>"
                        "<dt>Ctrl+Shift+P / ⌘+Shift+P</dt><dd>Commands</dd>"
                        "<dt>/</dt><dd>Search</dd><dt>S</dt><dd>Statistics</dd>"
                        "<dt>L</dt><dd>Loan history</dd><dt>N</dt><dd>Add movie when signed in</dd></dl>"
                        "<p>Press ↓ in Search to focus the first movie. On a movie title:</p>"
                        "<dl><dt>↑ / ↓</dt><dd>Move between movies</dd>"
                        "<dt>F3 / Shift+F3</dt><dd>Find Next</dd><dd>Find Previous</dd>"
                        "<dt>F6 / Shift+F6</dt><dd>Cycle between search, movie list and preview</dd>"
                        "<dt>Page Up / Page Down</dt><dd>Move by one screen of movies</dd>"
                        "<dt>Home / End</dt><dd>First or last movie in the results</dd>"
                        "<dt>Enter</dt><dd>Open the movie or preview</dd>"
                        "<dt>Space</dt><dd>Toggle batch selection as an editor</dd>"
                        "<dt>Shift+F10</dt><dd>Show movie actions</dd>"
                        "<dt>F2</dt><dd>Edit the movie as an editor</dd>"
                        "<dt>Shift+F2</dt><dd>Edit a title in the table. Enter saves and Escape cancels.</dd></dl>",
                    )
                elif parsed.path == "/login" and state.auth:
                    self._editor_page(
                        "Sign in",
                        "<form method='post' action='/login'><label>Account secret "
                        "<input name='secret' type='password' autocomplete='current-password' required>"
                        "</label><button>Sign in</button></form>",
                    )
                elif parsed.path == "/manage" or parsed.path.startswith("/manage/"):
                    self._manage_get(parsed.path, parsed.query, service, csrf)
                elif parsed.path.startswith("/edit/"):
                    self._editor_get(parsed.path, service, csrf)
                elif parsed.path == "/api/v1/openapi.json":
                    self._json(
                        openapi_document(
                            views=VIEW_FILTERS,
                            sort_fields=SORT_FIELDS,
                            page_sizes=PAGE_SIZES,
                            query_limit=QUERY_LIMIT,
                        )
                    )
                elif parsed.path in {
                    "/api/v1/backups",
                    "/api/v1/duplicates",
                } or parsed.path.startswith("/api/v1/export/"):
                    self._api_catalog_read(service, parsed.path, parsed.query)
                elif parsed.path == "/api/v1/catalog":
                    self._json(_catalog_summary(service.catalog))
                elif parsed.path == "/api/v1/stats":
                    self._json(_catalog_statistics(service.catalog))
                elif parsed.path == "/api/v1/movies":
                    try:
                        payload = _movie_list(service.catalog, parsed.query, service.path.stem)
                    except ValueError as error:
                        self._json({"error": str(error)}, status=400)
                    else:
                        self._json(payload)
                elif parsed.path.startswith("/api/v1/movies/"):
                    number, separator, resource = parsed.path.removeprefix(
                        "/api/v1/movies/"
                    ).partition("/")
                    if (
                        not number.isascii()
                        or not number.isdecimal()
                        or (separator and resource != "picture")
                    ):
                        self._json({"error": "movie resource not found"}, status=404)
                        return
                    try:
                        movie = service.catalog.get(int(number))
                    except (KeyError, ValueError):
                        self._json({"error": "movie not found"}, status=404)
                    else:
                        if resource == "picture":
                            self._poster(full, full.catalog.get(movie.number), api=True)
                        else:
                            self._json(_movie_detail(movie))
                elif parsed.path == "/":
                    if parse_qs(parsed.query).get("offline") == ["1"]:
                        if auth is not None:
                            self.send_error(403)
                            return
                        self._download(
                            "catalog.html",
                            "text/html; charset=utf-8",
                            offline_copy(service.catalog, html.translated("Offline catalog")),
                        )
                        return
                    preferences = self._preferences()
                    params = with_preferences(
                        parse_qs(parsed.query, keep_blank_values=True), preferences
                    )
                    query = params.get("q", [""])[0]
                    if len(query) > QUERY_LIMIT:
                        self.send_error(400, "search query is too long")
                        return
                    try:
                        field, whole_field, reverse = _search_options(params)
                        page = render_catalog(
                            service,
                            offline=auth is None,
                            search_enabled=any(not site.separator for site in state.search_sites),
                            history_controls={
                                action: state.history.controls(action, session, compact=True)
                                for action in ("undo", "redo")
                            }
                            if session and csrf
                            else None,
                            running_jobs=state.running_jobs(session) if session and csrf else "",
                            recent_menu=(
                                state.recent_edits.menu(session, service.catalog)
                                if session and csrf and service.is_writable
                                else ""
                            ),
                            filter_scope=hmac.digest(
                                state.filter_key, (session or "").encode(), "sha256"
                            ).hex(),
                            movie_template=(
                                state.templates.movie_card(
                                    session or "", self._preferences().get("card", "")
                                )
                                if csrf and params.get("layout") == ["HTML"]
                                else ""
                            ),
                            query=query,
                            field=field,
                            whole_field=whole_field,
                            reverse=reverse,
                            view=params.get("view", ["All"])[0],
                            sort=params.get("sort", ["number"])[0],
                            descending=params.get("desc", ["0"])[0] == "1",
                            reload_error=reload_error,
                            page=int(params.get("page", ["1"])[0]),
                            page_size=int(params.get("size", ["100"])[0]),
                            layout=params.get("layout", ["Table"])[0],
                            editor_tools=(
                                catalog_tools(
                                    urlencode(_catalog_query_values(parsed.query)),
                                    state.scripts_dir is not None,
                                    self._has_readers(),
                                )
                                if csrf and service.is_writable
                                else ""
                            ),
                            file_commands=(
                                self._file_choices().menu(service, state.primary.paths, csrf)
                                if session
                                and csrf
                                and service.is_writable
                                and auth
                                and auth.editor(session)
                                else ""
                            ),
                            editor_links=self._navigation_actions(parsed.query),
                            csrf=csrf if service.is_writable else "",
                            borrower_names=tuple(service.borrowers())
                            if csrf and service.is_writable
                            else (),
                            expression=params.get("expression", [""])[0],
                            group=params.get("group", [""])[0],
                            group_value=params.get("group_value", [""])[0],
                            grouping=read_group_options(first_values(params)),
                            sort_all=params.get("sort_all", [""])[0] == "1",
                            secondary_sort=tuple(
                                (
                                    params[f"sort{level}"][0],
                                    params.get(f"desc{level}", [""])[0] == "1",
                                )
                                for level in SORT_LEVELS
                                if params.get(f"sort{level}", [""])[0]
                            ),
                            navigation=params.get("navigation", [""])[0],
                            row_group=params.get("row_group", [""])[0],
                            title_prefix=params.get("title_prefix", [""])[0],
                            jump=int(params["jump"][0]) if params.get("jump", [""])[0] else None,
                            scripts_enabled=state.scripts_dir is not None,
                            columns=catalog_columns(params),
                            widths=params.get("widths", [""])[0],
                            drop_storage=preferences.get("drop", ""),
                            preview_number=int(params["preview"][0])
                            if params.get("preview", [""])[0]
                            else None,
                            hidden_nav=_hidden_links(preferences),
                        )
                    except ValueError:
                        self.send_error(400, "invalid catalog query")
                    else:
                        self._html(page, no_store=bool(state.auth or preferences))
                elif parsed.path == "/statistics" or parsed.path in DOWNLOADS:
                    self._statistics(service, parsed.path, parsed.query, reload_error)
                elif parsed.path == "/loans":
                    params = parse_qs(parsed.query)
                    selected_loan_ids: list[int] = []
                    try:
                        for field_name in ("numbers", "checkin"):
                            value = params.get(field_name, [""])[0]
                            if value.startswith("review-"):
                                if selected_loan_ids:
                                    raise ValueError(
                                        "The selection changed. Reload the catalog and try again."
                                    )
                                selected_loan_ids = state.reviews.resolve(
                                    service, session or "", csrf, value
                                )
                    except ValueError as error:
                        self._editor_page(
                            "Loans", f"<p role='alert'>{html.shown(error)}</p>", status=422
                        )
                        return
                    self._editor_page(
                        "Loans",
                        _reload_notice(reload_error)
                        + loans_page(
                            service,
                            csrf=csrf if service.is_writable else "",
                            borrower=params.get("borrower", [""])[0].strip(),
                            numbers=params.get("numbers", [""])[0],
                            checkin=params.get("checkin", [""])[0],
                            page=params.get("loan_page", ["1"])[0],
                            loan_sort=params.get("loan_sort", [""])[0],
                            movie_sort=params.get("movie_sort", [""])[0],
                            borrower_sort=params.get("borrower_sort", ["name"])[0],
                            reviewed=selected_loan_ids,
                            movie_page=params.get("movie_page", ["1"])[0],
                            find=params.get("find", [""])[0].strip(),
                        ),
                    )
                elif parsed.path == "/loan-history":
                    params = parse_qs(parsed.query, keep_blank_values=True)
                    try:
                        history_page = int(params.get("history_page", ["1"])[0])
                        if history_page < 1:
                            raise ValueError
                    except ValueError:
                        self.send_error(400, "invalid history page")
                        return
                    try:
                        page_html = render_loan_history(
                            service,
                            app_header=self._navigation(),
                            catalog_query=parsed.query,
                            page=history_page,
                            reload_error=reload_error,
                        )
                    except (TypeError, ValueError):
                        self.send_error(422, "loan history could not be read")
                    else:
                        self._html(page_html, no_store=True)
                elif parsed.path == "/loan-history.tsv":
                    try:
                        data = service.loan_history_tsv().encode("utf-8")
                    except (TypeError, ValueError):
                        self.send_error(422, "loan history could not be exported")
                    else:
                        self._download(
                            "loan-history.tsv", "text/tab-separated-values; charset=utf-8", data
                        )
                elif parsed.path.startswith("/movie/"):
                    movie = service.catalog.get(int(parsed.path[7:]))
                    params = parse_qs(parsed.query)
                    if params.get("panel") == ["1"]:
                        layout = params.get("layout", ["Details"])[0]
                        if layout not in {"Poster", "HTML"}:
                            layout = "Details"
                        values = _catalog_query_values(parsed.query)
                        values.update(layout=layout, preview=str(movie.number))
                        editable = bool(csrf and service.is_writable)
                        panel = _preview_panel(
                            service,
                            movie,
                            layout,
                            state.templates.movie_card(
                                session or "", self._preferences().get("card", "")
                            )
                            if csrf and layout == "HTML"
                            else "",
                            html.escape(urlencode(values), quote=True),
                            editable,
                            layout != "HTML"
                            and _pictures(service).source(stored_movie(service, movie)) is not None,
                            _preview_drop(movie, movie_revision(movie)) if editable else "",
                        )
                        self._html(html.finish(panel), no_store=True)
                        return
                    query = urlencode(_catalog_query_values(parsed.query))
                    suffix = "?" + html.escape(query, quote=True) if query else ""
                    script = (
                        f"<a href='/manage/scripts?numbers={movie.number}&amp;scope=Selected'>Script Manager</a>"
                        if state.scripts_dir
                        else ""
                    )
                    editor = (
                        f"<a href='/edit/{movie.number}{suffix}'>Edit movie</a>{script}"
                        f"<a href='/manage/collections?number={movie.number}'>Smart Collections</a>"
                        f"<a href='/manage/insights?number={movie.number}'>Collection Insights</a>"
                        if csrf and service.is_writable
                        else ""
                    )
                    self._html(
                        render_movie(
                            service,
                            movie,
                            app_header=self._navigation(),
                            catalog_query=parsed.query,
                            editor=editor,
                            movie_template=(
                                state.templates.movie_card(
                                    session or "", self._preferences().get("card", "")
                                )
                                if csrf and parse_qs(parsed.query).get("movie_view") == ["template"]
                                else ""
                            ),
                            search_sites=state.search_sites,
                        ),
                        no_store=bool(editor),
                    )
                elif parsed.path.startswith("/poster/"):
                    number, _, extra = parsed.path[8:].partition("/extra/")
                    movie = full.catalog.get(int(number))
                    if extra:
                        rows = supplementary_rows(movie)
                        if not 1 <= int(extra) <= len(rows):
                            raise KeyError(extra)
                        picture = extra_poster(movie, rows[int(extra) - 1], state.pictures)
                        if picture is None:
                            raise KeyError(extra)
                        movie = picture
                    download = ""
                    if not extra and parsed.query == "download=1":
                        title = shown_title(service.catalog.get(int(number))).strip()
                        download = (
                            str(movie.number)
                            if title in {"", "(untitled)"}
                            else picture_stem(title)
                        )
                    self._poster(full, movie, download=download)
                else:
                    self.send_error(404)
            except (KeyError, ValueError):
                self.send_error(404)

        def _json(
            self,
            value: dict[str, object],
            *,
            status: int = 200,
            headers: dict[str, str] | None = None,
        ) -> None:
            data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            for name, item in (headers or {}).items():
                self.send_header(name, item)
            self.end_headers()
            self.wfile.write(data)

        def _html(
            self,
            value: str,
            *,
            no_store: bool = False,
            embedded_posters: bool = False,
            status: int = 200,
            cookie: str | None = None,
        ) -> None:
            state = self.catalog_state
            if len(state.primary.paths) > 1 and self._session() and "<title>" in value:
                name = html.finish(html.escape(state.service.path.name))
                value = value.replace("</title>", f" · {name}</title>", 1)
            data = value.encode("utf-8")
            self.send_response(status)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            private = no_store or state.auth
            self.send_header("Cache-Control", "no-store" if private else "private, no-cache")
            image_sources = "'self' blob: data:" if embedded_posters else "'self' blob:"
            self.send_header(
                "Content-Security-Policy",
                f"default-src 'none'; manifest-src 'self'; connect-src 'self'; img-src {image_sources}; media-src blob: 'self'; script-src 'self'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            # With "no-referrer", browsers also hide the origin of our own forms.
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _poster(
            self,
            service: CatalogService,
            movie: Movie,
            *,
            api: bool = False,
            thumbnail_digest: bytes | None = None,
            download: str = "",
        ) -> None:
            state = self.catalog_state
            try:
                data, content_type = poster_response(service, movie)
                if thumbnail_digest is not None:
                    data, content_type = web_health.thumbnail(data, thumbnail_digest), "image/jpeg"
            except FileNotFoundError:
                if api:
                    self._json({"error": "poster is not available"}, status=404)
                else:
                    self.send_error(404, "poster is not available")
                return
            except (OSError, ValueError):
                if api:
                    self._json({"error": "poster could not be served"}, status=422)
                else:
                    self.send_error(422, "poster could not be served")
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            if download:
                # The verified image format may differ from the linked file extension.
                suffix = {
                    "image/jpeg": "jpg",
                    "image/x-icon": "ico",
                    "image/vnd.microsoft.icon": "ico",
                }.get(content_type, content_type.removeprefix("image/"))
                safe = download.encode("utf-8")[:220].decode("utf-8", "ignore")
                self.send_header(
                    "Content-Disposition",
                    f"attachment; filename*=UTF-8''{quote(safe, safe='')}.{suffix}",
                )
            self.send_header("Cache-Control", "no-store" if state.auth else "private, max-age=300")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def run(
    path: Path,
    *,
    host: str = HOST,
    port: int = PORT,
    auth: EditorAuth | None = None,
    media_root: Path | None = None,
    scripts_dir: Path | None = None,
    share_origin: str = "",
    search_sites: tuple[SearchSite, ...] = DEFAULT_SITES,
    lists: Path | None = None,
    picture_folders: tuple[Path, ...] = (),
    container_editor: bool = False,
    script_defaults: Path | None = None,
) -> None:
    if container_editor:
        if host != "0.0.0.0" or auth is None or not auth.private:
            raise ValueError("Container editing requires private access and a container listener.")
    elif auth is not None and host not in {"127.0.0.1", "localhost"}:
        raise ValueError(
            "editing requires a loopback listener; use a TLS reverse proxy for remote access"
        )
    saved_sites_path = path.parent / "web-search-sites.json"
    if saved_sites_path.is_file():
        try:
            search_sites = read_sites(saved_sites_path)
        except (OSError, ValueError):
            pass
    state = CatalogWebState(
        path,
        auth=auth,
        media_root=media_root,
        scripts_dir=scripts_dir,
        script_defaults=script_defaults,
        share_origin=share_origin,
        search_sites=search_sites,
        lists=lists,
        picture_folders=picture_folders,
    )
    if container_editor:
        state.lan_ip = editor_lan_ip(os.getenv("AMC_LAN_IP", ""))
    server = ThreadingHTTPServer((host, port), handler_for(state))
    if count := state.outside_pictures():
        print(
            f"The pictures of {count} movie(s) are outside the catalog folder and are not shown. "
            f"To show them, allow their folder with {OPTION} FOLDER."
        )
    print(f"AMC Python web catalog: http://{host}:{port}/")
    server.serve_forever()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="amc-web", description="AMC Python web catalog with optional editing"
    )
    parser.add_argument("catalog", nargs="?", type=Path, default=default_catalog_path())
    parser.add_argument("--host", default=HOST)
    parser.add_argument(
        "--container-editor",
        action="store_true",
        help="private Docker editor on loopback or the configured LAN address",
    )
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--secure-cookies", action="store_true", help="require HTTPS for editor cookies"
    )
    parser.add_argument(
        "--media-root", type=Path, help="directory available to browser media import"
    )
    parser.add_argument(
        "--scripts-dir", type=Path, help="folder of scripts available to web editors"
    )
    parser.add_argument(
        "--script-defaults",
        type=Path,
        help="copy these scripts to temporary storage when the scripts folder is empty",
    )
    parser.add_argument(
        "--private", action="store_true", help="require sign-in to browse the catalog"
    )
    parser.add_argument("--share-origin", default="", help="HTTPS origin to share by QR code")
    parser.add_argument(
        "--search-sites",
        type=Path,
        metavar="FILE",
        help="JSON list of web search addresses, or a desktop preferences file that has one",
    )
    parser.add_argument(
        "--lists",
        type=Path,
        metavar="FILE",
        help="JSON file that keeps suggestion lists and file name replacements for web editors, "
        "or a desktop preferences file",
    )
    parser.add_argument(
        OPTION, type=Path, action="append", metavar="FOLDER", default=[], help=FOLDER_HELP
    )
    parser.add_argument("--proxy", metavar="PROXY", help=proxy.OPTION_HELP)
    args = parser.parse_args(argv)
    if args.lists:
        try:
            EntryFile(args.lists).check()
        except (OSError, ValueError) as error:
            parser.error(f"--lists: {error}")
    try:
        proxy.start(args.proxy)
    except ValueError as error:
        parser.error(str(error))
    try:
        sites = read_sites(args.search_sites) if args.search_sites else DEFAULT_SITES
    except (OSError, ValueError) as error:
        parser.error(f"--search-sites: {error}")
    try:
        folders = picture_folders(args.picture_folder)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    extra: dict[str, Any] = {"picture_folders": folders} if folders else {}
    secret = os.environ.get("AMC_WEB_EDITOR_SECRET")
    # The messages below must not repeat the values, because they hold secrets.
    try:
        readers = json.loads(os.environ.get("AMC_WEB_READERS", "").strip() or "{}")
    except (ValueError, RecursionError):
        parser.error('AMC_WEB_READERS is not valid JSON. Use {"name": "secret"}.')
    if not isinstance(readers, dict):
        parser.error("AMC_WEB_READERS must be a JSON object")
    if args.container_editor:
        if not args.private or args.host != "0.0.0.0":
            parser.error("--container-editor requires --private and --host 0.0.0.0")
        extra["container_editor"] = True
    if (args.private or readers) and not secret:
        parser.error("Private access and readers require AMC_WEB_EDITOR_SECRET")
    if secret:
        if args.script_defaults:
            extra["script_defaults"] = args.script_defaults
        if not args.container_editor and args.host not in {"127.0.0.1", "localhost"}:
            parser.error("AMC_WEB_EDITOR_SECRET requires --host 127.0.0.1")
        try:
            auth = EditorAuth(
                secret, secure=args.secure_cookies, readers=readers, private=args.private
            )
        except UnicodeError:
            parser.error("AMC_WEB_EDITOR_SECRET and AMC_WEB_READERS must be UTF-8 text")
        except ValueError as error:
            parser.error(f"AMC_WEB_READERS: {error}")
        run(
            args.catalog,
            host=args.host,
            port=args.port,
            auth=auth,
            media_root=args.media_root,
            scripts_dir=args.scripts_dir,
            share_origin=args.share_origin,
            search_sites=sites,
            **({"lists": args.lists} if args.lists else {}),
            **extra,
        )
    elif args.share_origin or args.search_sites:
        run(
            args.catalog,
            host=args.host,
            port=args.port,
            share_origin=args.share_origin,
            search_sites=sites,
            **extra,
        )
    else:
        run(args.catalog, host=args.host, port=args.port, **extra)


if __name__ == "__main__":
    main()
