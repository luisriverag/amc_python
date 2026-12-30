"""Python-owned desktop GUI preferences, stored separately from catalog data.

These preferences (last-used view filter, layout, window geometry, and the
undo/redo history depth) are an AMC Python convenience with no upstream
counterpart. They are deliberately kept out of the catalog JSON so they are
never confused with retained Ant Movie Catalog properties, and a missing or
corrupt preferences file is treated as "use the defaults" rather than an
error: unlike catalog data, losing a saved window size is not data loss
worth blocking the desktop interface over.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, TypeGuard

from .desktop_options import DesktopOptions, option_record, stored_options
from .entry_file import web_values
from .export_settings import (
    ColumnMap,
    ExportSetting,
    maps_from,
    maps_records,
    settings_from,
    settings_records,
)
from .extras_view import ExtrasView, view_from_record
from .filename_rules import STANDARD_RULES, FilenameRule, rules_from
from .folders import FolderSettings, folder_records, stored_folders
from .grouping import GroupOptions, stored_group_options
from .presentation import VIEW_FILTERS as VALID_VIEW_FILTERS
from .proxy import ProxySettings, proxy_record, stored_proxy
from .search_sites import DEFAULT_SITES, SearchSite, site_records, stored_sites
from .shortcuts import stored_keys
from .sorting import MAX_SORT_FIELDS, sort_choices
from .storage import _atomic_binary, _atomic_text
from .suggestion_lists import SuggestionLists, lists_from_record, lists_record
from .title_display import TitleStyle, stored_style, style_record

_FORMAT = "amc-python-gui-preferences"
_VERSION = 1

VALID_LAYOUTS = ("Table", "Details", "Poster", "HTML", "Thumbnails")
ICON_THEMES = ("Outline", "Color", "Text only")
THUMBNAIL_SIZES = ("Small", "Medium", "Large")
GRID_DENSITIES = ("Compact", "Standard", "Spacious")
DEFAULT_TOOLBAR_COMMANDS = {
    "File": (
        "Open",
        "Save As",
        "Import",
        "Import Media",
        "Export",
        "Backup",
        "Restore",
        "Preferences",
    ),
    "Movie": ("Add", "Edit", "Remove", "Toggle Checked", "Undo", "Redo"),
    "Picture": ("Set Pictures", "Assign Pictures", "Clear Pictures"),
}
AVAILABLE_TOOLBAR_COMMANDS = {
    **DEFAULT_TOOLBAR_COMMANDS,
    "File": DEFAULT_TOOLBAR_COMMANDS["File"]
    + (
        "Save",
        "Stretch List",
        "Print Preview",
        "HTML Template Editor",
        "HTML",
        "Custom Field Definitions",
        "AMC Script Manager",
        "Get Information",
        "Choose Linked File",
        "Open Folder",
    ),
    "Picture": DEFAULT_TOOLBAR_COMMANDS["Picture"] + ("Show Picture", "Undock Picture"),
    "Movie": DEFAULT_TOOLBAR_COMMANDS["Movie"]
    + (
        "Copy Movies",
        "Paste Movies",
        "Paste Selected Fields",
        "Loan Out",
        "Loan In",
        "Open URL",
        "Update from IMDb",
        "Stats",
        "Loan History",
        "Duplicates",
        "Renumber",
    ),
}
MOVIE_TABLE_COLUMNS = (
    ("number", "Movie number", 90),
    ("title", "Title", 300),
    ("year", "Year", 70),
    ("director", "Director", 180),
    ("checked", "Checked", 70),
    ("borrower", "Borrower", 150),
)
MOVIE_COLUMN_NAMES = tuple(name for name, _, _ in MOVIE_TABLE_COLUMNS)
MIN_WINDOW_SIZE = (760, 480)
MIN_HISTORY_LIMIT = 1
MAX_HISTORY_LIMIT = 1000
RECENT_CATALOG_LIMIT = 8
RECENT_TEMPLATE_LIMIT = 8
RECENT_SCRIPT_LIMIT = 8
# Older versions keep the first three fields.
MOVIE_SORT_LIMIT = MAX_SORT_FIELDS
_SORT_FIELDS = frozenset(sort_choices({}))
PRINT_PAPERS = ("A4", "Letter", "A5")
PRINT_MARGINS = (14, 5, 10, 20, 25)
PRINT_PRESET_LIMIT = 24
PRINT_PRESET_NAME_LIMIT = 60


@dataclass(frozen=True, slots=True)
class FieldPlacement:
    tag: str
    kind: str
    width: int = 0  # Zero stretches to the available width.
    height: int = 3  # Zero fits the text.
    new_row: bool = False
    full_width: bool = False
    bounds: tuple[int, int, int, int] | None = None


@dataclass(frozen=True, slots=True)
class FieldLayout:
    name: str  # The empty name is the current layout for this set of fields.
    columns: int
    fields: tuple[FieldPlacement, ...]

    def matches(self, other: FieldLayout) -> bool:
        return {(f.tag, f.kind) for f in self.fields} == {(f.tag, f.kind) for f in other.fields}


def _field_layouts(records: object) -> tuple[FieldLayout, ...]:
    if not isinstance(records, list):
        return ()
    result = []
    for record in records[:64]:
        if not isinstance(record, dict):
            continue
        name, columns, items = record.get("name"), record.get("columns"), record.get("fields")
        if not (
            isinstance(name, str)
            and len(name) <= 60
            and type(columns) is int
            and 1 <= columns <= 4
            and isinstance(items, list)
            and items
        ):
            continue
        fields = []
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, dict):
                break
            tag, kind = item.get("tag"), item.get("kind")
            width, height = item.get("width"), item.get("height")
            if not (
                isinstance(tag, str)
                and tag
                and tag not in seen
                and isinstance(kind, str)
                and type(width) is int
                and (width == 0 or 4 <= width <= 100)
                and type(height) is int
                and 0 <= height <= 20
            ):
                break
            bounds = item.get("bounds")
            if bounds is not None and not (
                isinstance(bounds, list)
                and len(bounds) == 4
                and all(type(n) is int for n in bounds)
                and 0 <= bounds[0] <= 8192
                and 0 <= bounds[1] <= 30000
                and 120 <= bounds[2] <= 8192
                and 24 <= bounds[3] <= 2048
            ):
                break
            seen.add(tag)
            fields.append(
                FieldPlacement(
                    tag,
                    kind,
                    width,
                    height,
                    item.get("new_row") is True,
                    item.get("full_width") is True,
                    tuple(bounds) if bounds is not None else None,
                )
            )
        else:
            result.append(FieldLayout(name, columns, tuple(fields)))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class PrintPreset:
    name: str
    paper: str
    landscape: bool
    margin: int
    design: tuple[tuple[str, str], ...] = ()


def _print_design(value: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list) or len(value) > 80:
        return ()
    return tuple(
        (pair[0], pair[1])
        for pair in value
        if isinstance(pair, list)
        and len(pair) == 2
        and all(isinstance(s, str) and len(s) <= 256 for s in pair)
    )


def _print_presets(records: object) -> tuple[PrintPreset, ...]:
    presets: dict[str, PrintPreset] = {}
    if isinstance(records, list):
        for record in records[:PRINT_PRESET_LIMIT]:
            if not isinstance(record, dict):
                continue
            name, paper, landscape, margin = (
                record.get(key) for key in ("name", "paper", "landscape", "margin")
            )
            if (
                isinstance(name, str)
                and 0 < len(name.strip()) <= PRINT_PRESET_NAME_LIMIT
                and paper in PRINT_PAPERS
                and type(landscape) is bool
                and type(margin) is int
                and margin in PRINT_MARGINS
            ):
                presets.setdefault(
                    name.strip().casefold(),
                    PrintPreset(
                        name.strip(), paper, landscape, margin, _print_design(record.get("design"))
                    ),
                )
    return tuple(presets.values())


@dataclass(frozen=True, slots=True)
class CatalogView:
    path: str
    layout: str
    filters: str
    selection: tuple[int, ...]
    focus: int
    scroll: int
    tab: int
    divider: int
    page: int
    row_keys: tuple[str, ...] = ()
    classic: bool = False


def _catalog_views(records: object) -> tuple[CatalogView, ...]:
    views = []
    if isinstance(records, list):
        for item in records[:RECENT_CATALOG_LIMIT]:
            if not isinstance(item, dict):
                continue
            rows = item.get("selection")
            keys = item.get("row_keys", [])
            if not (
                isinstance(keys, list)
                and len(keys) <= MAX_HISTORY_LIMIT + 1
                and all(isinstance(k, str) and len(k) <= 256 for k in keys)
            ):
                keys = []
            if (
                isinstance(item.get("path"), str)
                and item.get("layout") in VALID_LAYOUTS
                and isinstance(item.get("filters"), str)
                and isinstance(rows, list)
                and len(rows) <= MAX_HISTORY_LIMIT
                and all(type(n) is int and 0 < n <= 2**63 for n in rows)
                and all(
                    type(item.get(k)) is int and 0 <= item[k] <= limit
                    for k, limit in (
                        ("focus", 2**63),
                        ("scroll", 1000000),
                        ("tab", 10),
                        ("divider", 1000),
                        ("page", 1000000),
                    )
                )
            ):
                views.append(
                    CatalogView(
                        item["path"],
                        item["layout"],
                        item["filters"],
                        tuple(rows),
                        item["focus"],
                        item["scroll"],
                        item["tab"],
                        item["divider"],
                        item["page"],
                        tuple(keys),
                        item.get("classic") is True,
                    )
                )
    return tuple(views)


@dataclass(frozen=True, slots=True)
class GuiPreferences:
    """Last-used desktop GUI state, independent of any specific catalog."""

    view_filter: str = "All"
    layout: str = "Details"
    window_width: int = 1100
    window_height: int = 720
    history_limit: int = 100
    html_preview_template: str = ""
    hidden_movie_columns: tuple[str, ...] = ()
    movie_column_widths: tuple[tuple[str, int], ...] = ()
    movie_column_order: tuple[str, ...] = MOVIE_COLUMN_NAMES
    movie_sort_field: str | None = None
    movie_sort_reverse: bool = False
    movie_secondary_sort: tuple[tuple[str, bool], ...] = ()
    show_file_toolbar: bool = True
    show_movie_toolbar: bool = True
    show_picture_toolbar: bool = False
    show_extras_toolbar: bool = True
    show_status_bar: bool = True
    icon_theme: str = "Outline"
    toolbar_commands: tuple[tuple[str, tuple[str, ...]], ...] = ()
    thumbnail_size: str = "Medium"
    grid_density: str = "Standard"
    show_color_tags: bool = True
    player: str = ""
    csv_delimiter: str = ","
    csv_encoding: str = "utf-8-sig"
    desktop_theme: str = "System"
    detail_fields: tuple[str, ...] = ()
    paste_fields: tuple[str, ...] = ()
    shortcuts: tuple[str, ...] = ()
    language: str = "en"
    backup_limit: int = 0
    grid_font_size: int = 0
    grid_font: str = ""
    stripes: bool = False
    # How the last added picture was kept, and whether dropped pictures ask again.
    picture_storage: str = "store"
    ask_picture_storage: bool = True
    ask_extra_storage: bool = True
    extra_storage: str = "store"
    drop_allow_clear: bool = False
    drop_size_parts: bool = False
    tag_checkboxes: bool = False
    loan_same_label: bool = False
    loan_same_number: bool = False
    remember_views: bool = False
    catalog_views: tuple[CatalogView, ...] = ()
    reopen_last: bool = False
    last_catalog: str = ""
    last_movie: int = 0
    last_movie_key: str = ""
    last_scroll: int = 0
    position: str = ""
    maximized: bool = False
    saved_filters: tuple[str, ...] = ()
    search_history: tuple[str, ...] = ()
    recent_catalogs: tuple[str, ...] = ()
    recent_templates: tuple[str, ...] = ()
    recent_scripts: tuple[str, ...] = ()
    print_presets: tuple[PrintPreset, ...] = ()
    print_scope: str = "all"
    print_order: str = ""
    database_query: tuple[tuple[str, str], ...] = ()
    field_layouts: tuple[FieldLayout, ...] = ()
    # Last and named choices of the export dialogs, and CSV column maps.
    export_settings: tuple[ExportSetting, ...] = ()
    column_maps: tuple[ColumnMap, ...] = ()
    # The site language that the Script Manager list is limited to. Empty shows every script.
    script_language: str = ""
    group_options: GroupOptions = GroupOptions()
    search_sites: tuple[SearchSite, ...] = DEFAULT_SITES
    extras_view: ExtrasView = ExtrasView()
    title_style: TitleStyle = TitleStyle()
    suggestion_lists: SuggestionLists = SuggestionLists()
    # Replacements that turn a file name into a title.
    filename_rules: tuple[FilenameRule, ...] = STANDARD_RULES
    options: DesktopOptions = DesktopOptions()
    folders: FolderSettings = FolderSettings()
    proxy: ProxySettings = ProxySettings()
    # Only the commands whose keys were changed. See shortcuts.py.
    keys: tuple[tuple[str, tuple[str, ...]], ...] = ()


def default_preferences_path() -> Path:
    """Return the platform-appropriate per-user preferences file path.

    ``AMC_PYTHON_CONFIG_DIR`` overrides the location entirely (primarily for
    tests and portable installs). Otherwise this follows each platform's
    usual per-user settings location: ``%APPDATA%`` on Windows, Application
    Support on macOS, and ``XDG_CONFIG_HOME`` (or ``~/.config``) elsewhere.
    """
    override = os.environ.get("AMC_PYTHON_CONFIG_DIR")
    if override:
        return Path(override) / "gui-preferences.json"
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_CONFIG_HOME")
        root = Path(base) if base else Path.home() / ".config"
    return root / "amc-python" / "gui-preferences.json"


def _is_preferences(document: object) -> TypeGuard[dict[str, Any]]:
    return (
        isinstance(document, dict)
        and document.get("format") == _FORMAT
        and document.get("version") == _VERSION
    )


def _keep_unreadable(path: Path) -> None:
    """Copy a file that did not load, because the next save replaces it."""
    copy = path.with_name(f"{path.stem}.damaged{path.suffix}")
    try:
        data = path.read_bytes()
        if data.strip() and not copy.exists():
            with _atomic_binary(copy) as stream:
                stream.write(data)
    except OSError:
        return


def load_preferences(path: str | Path) -> GuiPreferences:
    """Load saved preferences, falling back to defaults for any problem.

    A missing file, unreadable file, corrupt JSON, unrecognized envelope, or
    an individual field with an invalid value all fall back to that field's
    default rather than raising. This file is a non-critical convenience,
    and the desktop interface must still start normally without it.
    """
    defaults = GuiPreferences()
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as stream:
            document = json.load(stream)
    except OSError:
        return defaults
    except (RecursionError, ValueError):
        document = None
    if not _is_preferences(document):
        _keep_unreadable(path)
        return defaults
    view_filter = document.get("view_filter")
    layout = document.get("layout")
    width = document.get("window_width")
    height = document.get("window_height")
    history_limit = document.get("history_limit")
    html_preview_template = document.get("html_preview_template")
    hidden_columns = document.get("hidden_movie_columns")
    widths = document.get("movie_column_widths")
    order = document.get("movie_column_order")

    def sortable(name: object) -> bool:
        return isinstance(name, str) and (
            name in _SORT_FIELDS or bool(re.fullmatch(r"custom_[^\W\d][\w.-]*", name))
        )

    sort_field = document.get("movie_sort_field")
    secondary = document.get("movie_secondary_sort")
    recent = document.get("recent_catalogs")
    icon_theme = document.get("icon_theme")
    commands = document.get("toolbar_commands")
    thumbnail_size = document.get("thumbnail_size")
    grid_density = document.get("grid_density")

    def integer(key: str, low: int, high: int, fallback: int) -> int:
        n = document.get(key)
        return n if type(n) is int and low <= n <= high else fallback

    def string(key: str) -> str:
        v = document.get(key)
        return v if isinstance(v, str) else ""

    def strings(key: str, limit: int = 20) -> tuple[str, ...]:
        values = document.get(key)
        return (
            tuple(v for v in values if isinstance(v, str) and v)[:limit]
            if isinstance(values, list)
            else ()
        )

    query = document.get("database_query")
    if (
        not isinstance(query, dict)
        or len(query) > 20
        or not all(
            isinstance(value, str) and len(value) <= 65536 and "\0" not in value
            for value in query.values()
        )
    ):
        query = {}
    options = stored_options(document.get("options"))
    return GuiPreferences(
        options=options,
        folders=stored_folders(document.get("folders")),
        proxy=stored_proxy(document.get("proxy")),
        keys=tuple(stored_keys(document.get("keys")).items()),
        print_presets=_print_presets(document.get("print_presets")),
        database_query=tuple(sorted(query.items())),
        print_scope=string("print_scope")
        if string("print_scope") in ("checked", "visible", "selected")
        else "all",
        print_order=string("print_order")[:2048],
        field_layouts=_field_layouts(document.get("field_layouts")),
        group_options=stored_group_options(document.get("group_options")),
        search_sites=stored_sites(document.get("search_sites")),
        title_style=stored_style(document.get("title_style")),
        suggestion_lists=lists_from_record(document.get("suggestion_lists")),
        filename_rules=rules_from(document.get("filename_rules")),
        export_settings=settings_from(document.get("export_settings")),
        column_maps=maps_from(document.get("column_maps")),
        player=string("player"),
        script_language=string("script_language"),
        extras_view=view_from_record(document.get("extras_view")),
        csv_delimiter=string("csv_delimiter") or ",",
        csv_encoding=string("csv_encoding") or "utf-8-sig",
        desktop_theme=string("desktop_theme")
        if string("desktop_theme") in ("Light", "Dark")
        else "System",
        detail_fields=strings("detail_fields"),
        paste_fields=strings("paste_fields", 512),
        shortcuts=strings("shortcuts"),
        language=string("language") if string("language") in ("es", "fr") else "en",
        backup_limit=integer("backup_limit", 0, 100, 0),
        grid_font_size=integer("grid_font_size", 0, 32, 0),
        grid_font=string("grid_font"),
        stripes=document.get("stripes") is True,
        picture_storage=str(document.get("picture_storage", "store")),
        ask_picture_storage=document.get("ask_picture_storage") is not False,
        ask_extra_storage=document.get("ask_extra_storage") is not False,
        extra_storage=str(document.get("extra_storage", "store")),
        drop_allow_clear=document.get("drop_allow_clear") is True,
        drop_size_parts=document.get("drop_size_parts") is True,
        tag_checkboxes=document.get("tag_checkboxes") is True,
        loan_same_label=document.get("loan_same_label") is True,
        loan_same_number=document.get("loan_same_number") is True,
        remember_views=document.get("remember_views") is True,
        catalog_views=_catalog_views(document.get("catalog_views"))
        if document.get("remember_views") is True
        else (),
        reopen_last=document.get("reopen_last") is True,
        last_catalog=string("last_catalog"),
        last_movie_key=string("last_movie_key"),
        last_movie=integer("last_movie", 0, 2**63, 0),
        last_scroll=integer("last_scroll", 0, 1000000, 0),
        position=string("position"),
        maximized=document.get("maximized") is True,
        saved_filters=strings("saved_filters"),
        search_history=strings("search_history"),
        recent_templates=tuple(dict.fromkeys(strings("recent_templates")))[:RECENT_TEMPLATE_LIMIT],
        recent_scripts=tuple(dict.fromkeys(strings("recent_scripts")))[:RECENT_SCRIPT_LIMIT],
        view_filter=(view_filter if view_filter in VALID_VIEW_FILTERS else defaults.view_filter),
        layout=layout if layout in VALID_LAYOUTS else defaults.layout,
        window_width=(
            width
            if isinstance(width, int)
            and not isinstance(width, bool)
            and width >= MIN_WINDOW_SIZE[0]
            else defaults.window_width
        ),
        window_height=(
            height
            if isinstance(height, int)
            and not isinstance(height, bool)
            and height >= MIN_WINDOW_SIZE[1]
            else defaults.window_height
        ),
        history_limit=(
            history_limit
            if isinstance(history_limit, int)
            and not isinstance(history_limit, bool)
            and MIN_HISTORY_LIMIT <= history_limit <= MAX_HISTORY_LIMIT
            else defaults.history_limit
        ),
        html_preview_template=(
            html_preview_template
            if isinstance(html_preview_template, str)
            else defaults.html_preview_template
        ),
        hidden_movie_columns=(
            tuple(
                name
                for name, _, _ in MOVIE_TABLE_COLUMNS
                if name != "title" and name in hidden_columns
            )
            if isinstance(hidden_columns, list)
            else defaults.hidden_movie_columns
        ),
        movie_column_widths=(
            tuple(
                (name, width)
                for name, width in widths.items()
                if name in MOVIE_COLUMN_NAMES and type(width) is int and 20 <= width <= 8192
            )
            if isinstance(widths, dict)
            else defaults.movie_column_widths
        ),
        movie_column_order=(
            tuple(order)
            if isinstance(order, list)
            and all(name in MOVIE_COLUMN_NAMES for name in order)
            and len(order) == len(MOVIE_COLUMN_NAMES)
            and len(set(order)) == len(MOVIE_COLUMN_NAMES)
            else defaults.movie_column_order
        ),
        movie_sort_field=sort_field if sortable(sort_field) else None,
        movie_sort_reverse=document.get("movie_sort_reverse") is True,
        movie_secondary_sort=(
            tuple(
                (name, reverse)
                for name, reverse in secondary.items()
                if sortable(name) and name != sort_field and isinstance(reverse, bool)
            )[: MOVIE_SORT_LIMIT - 1]
            if isinstance(secondary, dict) and sortable(sort_field)
            else ()
        ),
        show_file_toolbar=document.get("show_file_toolbar") is not False,
        show_movie_toolbar=document.get("show_movie_toolbar") is not False,
        show_picture_toolbar=document.get("show_picture_toolbar") is True,
        show_extras_toolbar=document.get("show_extras_toolbar") is not False,
        show_status_bar=document.get("show_status_bar") is not False,
        icon_theme=icon_theme if icon_theme in ICON_THEMES else defaults.icon_theme,
        toolbar_commands=(
            tuple(
                (
                    area,
                    tuple(
                        dict.fromkeys(
                            label for label in labels if label in AVAILABLE_TOOLBAR_COMMANDS[area]
                        )
                    ),
                )
                for area, labels in commands.items()
                if area in AVAILABLE_TOOLBAR_COMMANDS and isinstance(labels, list)
            )
            if isinstance(commands, dict)
            else ()
        ),
        thumbnail_size=thumbnail_size
        if thumbnail_size in THUMBNAIL_SIZES
        else defaults.thumbnail_size,
        grid_density=grid_density if grid_density in GRID_DENSITIES else defaults.grid_density,
        show_color_tags=document.get("show_color_tags") is not False,
        recent_catalogs=(
            tuple(dict.fromkeys(item for item in recent if isinstance(item, str) and item.strip()))[
                : options.recent_catalogs
            ]
            if isinstance(recent, list)
            else ()
        ),
    )


def save_preferences(preferences: GuiPreferences, path: str | Path) -> None:
    """Atomically persist preferences, creating parent directories as needed."""
    document = {
        "format": _FORMAT,
        "version": _VERSION,
        "options": option_record(preferences.options),
        "folders": folder_records(preferences.folders),
        "proxy": proxy_record(preferences.proxy),
        "keys": dict(preferences.keys),
        "print_presets": [asdict(preset) for preset in preferences.print_presets],
        "print_order": preferences.print_order,
        "print_scope": preferences.print_scope,
        "database_query": dict(preferences.database_query),
        "field_layouts": [asdict(layout) for layout in preferences.field_layouts],
        "group_options": asdict(preferences.group_options),
        "search_sites": site_records(preferences.search_sites),
        "title_style": style_record(preferences.title_style),
        "suggestion_lists": lists_record(preferences.suggestion_lists),
        "filename_rules": [asdict(rule) for rule in preferences.filename_rules],
        "export_settings": settings_records(preferences.export_settings),
        "column_maps": maps_records(preferences.column_maps),
        "view_filter": preferences.view_filter,
        "layout": preferences.layout,
        "desktop_theme": preferences.desktop_theme,
        "player": preferences.player,
        "script_language": preferences.script_language,
        "extras_view": asdict(preferences.extras_view),
        "csv_delimiter": preferences.csv_delimiter,
        "csv_encoding": preferences.csv_encoding,
        "detail_fields": preferences.detail_fields,
        "paste_fields": preferences.paste_fields,
        "shortcuts": preferences.shortcuts,
        "window_width": preferences.window_width,
        "window_height": preferences.window_height,
        "history_limit": preferences.history_limit,
        "html_preview_template": preferences.html_preview_template,
        "hidden_movie_columns": preferences.hidden_movie_columns,
        "movie_column_widths": dict(preferences.movie_column_widths),
        "movie_column_order": preferences.movie_column_order,
        "movie_sort_field": preferences.movie_sort_field,
        "movie_sort_reverse": preferences.movie_sort_reverse,
        "movie_secondary_sort": dict(preferences.movie_secondary_sort),
        "show_file_toolbar": preferences.show_file_toolbar,
        "show_movie_toolbar": preferences.show_movie_toolbar,
        "show_picture_toolbar": preferences.show_picture_toolbar,
        "show_extras_toolbar": preferences.show_extras_toolbar,
        "show_status_bar": preferences.show_status_bar,
        "icon_theme": preferences.icon_theme,
        "toolbar_commands": dict(preferences.toolbar_commands),
        "thumbnail_size": preferences.thumbnail_size,
        "grid_density": preferences.grid_density,
        "show_color_tags": preferences.show_color_tags,
        "language": preferences.language,
        "backup_limit": preferences.backup_limit,
        "grid_font_size": preferences.grid_font_size,
        "grid_font": preferences.grid_font,
        "stripes": preferences.stripes,
        "picture_storage": preferences.picture_storage,
        "ask_picture_storage": preferences.ask_picture_storage,
        "ask_extra_storage": preferences.ask_extra_storage,
        "extra_storage": preferences.extra_storage,
        "drop_allow_clear": preferences.drop_allow_clear,
        "drop_size_parts": preferences.drop_size_parts,
        "tag_checkboxes": preferences.tag_checkboxes,
        "loan_same_label": preferences.loan_same_label,
        "loan_same_number": preferences.loan_same_number,
        "remember_views": preferences.remember_views,
        "catalog_views": [asdict(v) for v in preferences.catalog_views]
        if preferences.remember_views
        else [],
        "reopen_last": preferences.reopen_last,
        "last_catalog": preferences.last_catalog,
        "last_movie": preferences.last_movie,
        "last_movie_key": preferences.last_movie_key,
        "last_scroll": preferences.last_scroll,
        "position": preferences.position,
        "maximized": preferences.maximized,
        "saved_filters": preferences.saved_filters,
        "search_history": preferences.search_history,
        "recent_catalogs": preferences.recent_catalogs,
        "recent_templates": preferences.recent_templates,
        "recent_scripts": preferences.recent_scripts,
        **web_values(Path(path)),
    }
    text = json.dumps(document, ensure_ascii=False, indent=2)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        # A Linux path can hold bytes that are not UTF-8.
        text = json.dumps(document, indent=2)
    with _atomic_text(Path(path)) as stream:
        stream.write(text + "\n")
