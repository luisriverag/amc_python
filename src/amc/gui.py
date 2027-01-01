"""Small standard-library desktop interface for AMC Python."""

from __future__ import annotations

import argparse
import base64
import functools
import io
import re
import subprocess
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from dataclasses import replace
from html import escape
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from PIL import Image, ImageTk, UnidentifiedImageError
from tkinterweb import HtmlFrame

from . import (
    __version__,
    gui_advanced_search,
    gui_backups,
    gui_classic,
    gui_commands,
    gui_detail_docks,
    gui_editor,
    gui_export,
    gui_export_html,
    gui_extras,
    gui_field_options,
    gui_fields,
    gui_grouping,
    gui_import,
    gui_jellyfin,
    gui_layout,
    gui_loan_manager,
    gui_loans,
    gui_media_import,
    gui_menus,
    gui_picture_files,
    gui_pictures,
    gui_preferences,
    gui_print,
    gui_scripts,
    gui_search,
    gui_search_sites,
    gui_shortcuts,
    gui_sort,
    gui_statistics,
    gui_thumbnails,
    gui_titles,
    gui_transfer,
    identity,
    updates,
)
from .advanced_search import Predicate
from .application import CatalogService
from .catalog import SEARCH_FIELDS
from .custom_fields import (
    CustomFieldReader,
    shown_custom_fields,
)
from .dialog_keys import children as dialog_children
from .gui_common import (
    _SEARCH_FIELD_BY_LABEL,
    _SERVICE_ERRORS,
    _tk_photo,
    make_modal,
    movie_row,
    movie_web_url,
    open_with_default,
    show_context_help,
    translate_choices,
)
from .gui_extra_view import ExtraTiles
from .gui_folders import pick
from .gui_layout import _wrap_toolbar
from .gui_movie_table import Heading, MovieTable, track_rows
from .html_template import _read_template, render_individual_template, render_movie_card
from .library_tools import (
    media_file,
)
from .model import Movie
from .movie_clipboard import PublishedMovie
from .new_catalogs import startup_path, unused_path, with_fields_of
from .preferences import (
    DEFAULT_TOOLBAR_COMMANDS,
    MAX_HISTORY_LIMIT,
    MOVIE_TABLE_COLUMNS,
    RECENT_CATALOG_LIMIT,
    VALID_LAYOUTS,
    VALID_VIEW_FILTERS,
    CatalogView,
    default_preferences_path,
    load_preferences,
    save_preferences,
)
from .presentation import COLOR_TAGS as _COLOR_TAGS
from .presentation import color_tint, filter_movies, poster_source
from .rescan import ThumbnailCache
from .sorting import sort_by_keys
from .storage import default_catalog_path
from .texts import local_error
from .title_display import shown_title
from .translations import local


class CatalogWindow(ttk.Frame):
    """Browse and edit a catalog without third-party GUI dependencies."""

    # These are set while the menus and the layout are built.
    _key_entries: dict[str, list[tuple[tk.Menu, int]]]
    _focus_names: dict[tk.Widget, str]
    _reflow_thumbnail_bar: Callable[[], None]
    _thumbnail_buttons: dict[str, tk.Button]
    _thumbnail_cache: ThumbnailCache
    _thumbnail_page: int
    _thumbnail_state: gui_thumbnails.ThumbnailState
    _thumbnail_window: int
    thumbnail_boxes: dict[str, tk.BooleanVar]
    thumbnail_canvas: tk.Canvas
    thumbnail_count: ttk.Label
    thumbnail_next: ttk.Button
    thumbnail_previous: ttk.Button
    thumbnail_scale: ttk.Scale
    thumbnail_size: tk.IntVar
    thumbnail_tiles: ttk.Frame
    thumbnail_view: ttk.Frame
    _menu_entries: dict[str, list[tuple[tk.Menu, int]]]
    _resize_menu_indices: tuple[int | None, int | None]
    _show_custom: tk.BooleanVar
    _grid_font: tkfont.Font
    _search_menu: tk.Menu
    context_menu: tk.Menu
    menubar: tk.Menu
    quick_menu: tk.Menu
    recent_catalog_menu: tk.Menu
    view_menu: tk.Menu
    classic = False
    classic_menus: gui_menus.ClassicMenus | None = None
    _extra_tool_needs: list[tuple[ttk.Button | ttk.Menubutton, str]]
    overview: gui_detail_docks.Overview | None = None
    floating_picture: tk.Toplevel | None = None
    picture_menu: tk.Menu
    html_menu: tk.Menu
    extra_menu: tk.Menu
    extra_list: ttk.Treeview
    extra_details: tk.Text
    extras_toolbar: ttk.Frame
    add_extra_button: ttk.Button
    edit_extra_button: ttk.Button
    remove_extra_button: ttk.Button
    move_extra_up: ttk.Button
    move_extra_down: ttk.Button
    _extra_menu_needs: list[tuple[tk.Menu, int, str]]
    _extra_movie_number: int | None
    extra_tiles: ExtraTiles
    _extra_group_names: list[str]
    _extra_groups_open: dict[tuple[str, str], bool]
    _extra_view_choice: tk.StringVar
    _extra_group_choice: tk.StringVar
    _extra_order_choice: tk.StringVar
    _extra_order_reverse: tk.BooleanVar
    _extra_clipboard: list[dict[str, object]]
    _extra_clipboard_dir: Path

    # The commands live in one module for each part of the window.

    _bind_shortcuts = gui_menus._bind_shortcuts
    _bind_results = gui_menus._bind_results
    _edge = gui_menus._edge
    _type_title = gui_menus._type_title
    _selection_menu = gui_menus._selection_menu
    _build_menu_bar = gui_menus._build_menu_bar
    _add_menu_action = gui_menus._add_menu_action
    _add_tracked_menu_command = gui_menus._add_tracked_menu_command
    _link_commands = gui_menus._link_commands
    _build_context_menu = gui_menus._build_context_menu
    _show_context_menu = gui_menus._show_context_menu
    invoke_action = gui_menus.invoke_action
    update_action_states = gui_menus.update_action_states
    _set_action_state = gui_menus._set_action_state
    _set_menu_state = gui_menus._set_menu_state

    _configure_style = gui_layout._configure_style
    _toolbar_button = gui_layout._toolbar_button
    _set_toolbar_icon = gui_layout._set_toolbar_icon
    _configure_toolbar = gui_layout._configure_toolbar
    _refresh_toolbar_commands = gui_layout._refresh_toolbar_commands
    _change_icon_theme = gui_layout._change_icon_theme
    _customize_toolbars = gui_layout._customize_toolbars
    _grid_settings_dialog = gui_layout._grid_settings_dialog
    _build_thumbnails = gui_thumbnails._build_thumbnails
    _build_thumbnail_bar = gui_thumbnails._build_thumbnail_bar
    _render_thumbnails = gui_thumbnails._render_thumbnails
    _sync_thumbnail_selection = gui_thumbnails._sync_thumbnail_selection
    _thumbnail_step = gui_thumbnails._thumbnail_step
    _thumbnail_button = gui_thumbnails._thumbnail_button
    apply_layout = gui_layout.apply_layout
    _view_filter_changed = gui_layout._view_filter_changed
    _keep_results_visible = gui_layout._keep_results_visible
    _resize_catalog_list = gui_layout._resize_catalog_list
    _layout_changed = gui_layout._layout_changed
    _apply_movie_columns = gui_layout._apply_movie_columns
    _movie_columns_changed = gui_layout._movie_columns_changed
    _fit_columns = gui_layout._fit_columns
    _toggle_custom_columns = gui_layout._toggle_custom_columns
    _column_at = gui_layout._column_at
    _start_movie_column_resize = gui_layout._start_movie_column_resize
    _finish_movie_column_resize = gui_layout._finish_movie_column_resize
    _arrange_movie_columns = gui_layout._arrange_movie_columns
    _toggle_file_toolbar = gui_layout._toggle_file_toolbar
    _apply_toolbar_visibility = gui_layout._apply_toolbar_visibility
    _toolbar_visibility_changed = gui_layout._toolbar_visibility_changed
    _update_movie_sort_headings = gui_layout._update_movie_sort_headings
    _sort_movies_dialog = gui_sort._sort_movies_dialog

    _remember_search = gui_search._remember_search
    _filter_record = gui_search._filter_record
    _parse_filter = staticmethod(gui_search._parse_filter)
    _save_filter = gui_search._save_filter
    _list_filters = gui_search._list_filters
    _clear_history = gui_search._clear_history
    _load_filter = gui_search._load_filter
    _find_result = gui_search._find_result
    focus_search = gui_search.focus_search
    clear_search = gui_search.clear_search
    _focus_catalog_results = gui_search._focus_catalog_results
    clear_filters = gui_search.clear_filters
    open_advanced_search = gui_advanced_search.open_advanced_search
    _advanced_matches = gui_advanced_search._advanced_matches
    _change_movie_group_field = gui_grouping._change_movie_group_field
    _change_movie_group = gui_grouping._change_movie_group
    _filter_movie_group = gui_grouping._filter_movie_group
    _group_choices = gui_grouping._group_choices
    _group_name = gui_grouping._group_name
    _set_group_name = gui_grouping._set_group_name
    _set_group_options = gui_grouping._set_group_options
    open_group_options = gui_grouping.open_group_options
    open_movie_groups = gui_grouping.open_movie_groups
    _add_site_menu = gui_search_sites.add_site_menu
    _fill_site_menu = gui_search_sites._fill_site_menu
    search_site = gui_search_sites.search_site
    edit_search_sites = gui_search_sites.edit_search_sites
    go_to_movie_number = gui_search.go_to_movie_number
    select_random_movie = gui_search.select_random_movie
    select_current_results = gui_search.select_current_results
    select_results = gui_search.select_results

    edit_catalog_properties = gui_fields.edit_catalog_properties
    edit_new_record_defaults = gui_fields.edit_new_record_defaults
    add_custom_field_definition = gui_fields.add_custom_field_definition
    edit_custom_field_definitions = gui_field_options.edit_custom_field_definitions

    renumber = gui_titles.renumber

    edit_selection = gui_editor.edit_selection
    _dialog = gui_editor._dialog

    _build_extras_tab = gui_extras._build_extras_tab
    _show_extras = gui_extras._show_extras
    _extra_selection_changed = gui_extras._extra_selection_changed
    _update_extra_actions = gui_extras._update_extra_actions
    _save_extras = gui_extras._save_extras
    selected_extras = gui_extras.selected_extras
    toggle_extras = gui_extras.toggle_extras
    sort_extras = gui_extras.sort_extras
    copy_extra = gui_extras.copy_extra
    paste_extra = gui_extras.paste_extra
    import_extra_files = gui_extras.import_extra_files
    check_extra = gui_extras.check_extra
    open_extra_link = gui_extras.open_extra_link
    open_extra_folder = gui_extras.open_extra_folder
    choose_extra_file = gui_extras.choose_extra_file
    copy_extra_link = gui_extras.copy_extra_link
    view_extra_picture = gui_extras.view_extra_picture
    copy_extra_picture = gui_extras.copy_extra_picture
    paste_extra_picture = gui_extras.paste_extra_picture
    save_extra_picture = gui_extras.save_extra_picture
    add_extra = gui_extras.add_extra
    remove_extra = gui_extras.remove_extra
    move_extra = gui_extras.move_extra
    edit_extra = gui_extras.edit_extra

    import_external = gui_transfer.import_external
    import_jellyfin = gui_jellyfin.import_jellyfin
    import_catalog = gui_transfer.import_catalog
    _show_import_preview = gui_import._show_import_preview
    import_media = gui_transfer.import_media
    _import_media_paths = gui_transfer._import_media_paths
    export_catalog = gui_transfer.export_catalog
    export_html_template_dialog = gui_transfer.export_html_template_dialog
    _movies_by_scope = gui_transfer._movies_by_scope
    _build_export_scope_controls = gui_export._build_export_scope_controls
    _export_with_scope = gui_export._export_with_scope
    _export_html_template = gui_export_html._export_html_template
    backup_catalog = gui_transfer.backup_catalog
    restore_catalog = gui_transfer.restore_catalog
    recover_snapshot = gui_transfer.recover_snapshot
    open_backups = gui_backups.open_backups
    update_from_imdb = gui_transfer.update_from_imdb
    export_nfo = gui_transfer.export_nfo

    loan_out = gui_loans.loan_out
    loan_in = gui_loans.loan_in
    manage_loans = gui_loan_manager.manage_loans
    show_loan_history = gui_loans.show_loan_history
    export_loan_history = gui_loans.export_loan_history

    _drop_picture = gui_pictures._drop_picture
    copy_picture = gui_pictures.copy_picture
    paste_picture = gui_pictures.paste_picture
    view_picture = gui_pictures.view_picture
    show_picture = gui_pictures.show_picture
    repair_links = gui_pictures.repair_links
    manage_pictures = gui_pictures.manage_pictures
    export_artwork = gui_pictures.export_artwork
    export_pictures = gui_picture_files.export_pictures
    set_pictures = gui_pictures.set_pictures
    assign_pictures = gui_pictures.assign_pictures
    clear_pictures = gui_pictures.clear_pictures

    edit_html_template = gui_print.edit_html_template
    print_preview = gui_print.print_preview

    run_catalog_script = gui_scripts.run_catalog_script

    show_statistics = gui_statistics.show_statistics

    open_preferences = gui_preferences.open_preferences
    _set_options = gui_preferences._set_options
    _use_preferences = gui_preferences._use_preferences
    _refresh_recent_catalogs = gui_preferences._refresh_recent_catalogs
    _clear_recent_catalogs = gui_preferences._clear_recent_catalogs
    _forget_recent = gui_preferences._forget_recent

    def __init__(self, master: tk.Tk, path: Path, *, preferences_path: Path | None = None) -> None:
        super().__init__(master, padding=10)
        self.path = path
        self.preferences_path = (
            default_preferences_path() if preferences_path is None else preferences_path
        )
        self._preferences = load_preferences(self.preferences_path)
        self.classic = self._preferences.options.classic_amc
        self._compact_list = False
        self._normal_widths: dict[str, int] = {}
        self._classic_ratio = self._preferences.options.classic_divider or 300
        self.classic_bar: gui_classic.ClassicBar | None = None
        self.service = CatalogService(path, history_limit=self._preferences.history_limit)
        self._row_ids: dict[str, str] = {}
        self._row_revision = ""
        self.service.backup_limit = self._preferences.backup_limit
        # The place and the event name of every key that preferences can change.
        self._bound_keys: list[tuple[str, str]] = []
        self._use_preferences()
        self._clipboard: list[Movie] = []
        self._published_movie: PublishedMovie | None = None
        self._copied_custom: dict[str, str] = {}
        self._share_movie = tk.BooleanVar(self, value=False)
        self._clipboard_dir = path.resolve().parent
        self._typed = ""
        self._typed_at = 0.0
        self.results_only = tk.BooleanVar(self, value=not self.classic)
        initial_layout = "Details" if self.classic else self._preferences.layout
        self.stretched = tk.BooleanVar(
            self,
            value=initial_layout == "Thumbnails" and self._preferences.options.expand_thumbnails,
        )
        self.last_pane_layout = initial_layout
        self.saved_sash = 0
        self.picture_visible = tk.BooleanVar(self, value=initial_layout in {"Poster", "Details"})
        self.undocked = tk.BooleanVar(self)
        self.floating_picture = None
        self.floating_label: tk.Label
        self.search_text = tk.StringVar()
        self._advanced_search = ""
        self._collection_rule = ""
        self._advanced_predicate: Predicate | None = None
        self.view_filter = tk.StringVar(value=self._preferences.view_filter)
        self.layout = tk.StringVar(value=initial_layout)
        self.html_preview_template = self._preferences.html_preview_template
        self._checking_updates = False
        self.sort_field = self._preferences.movie_sort_field
        self.sort_reverse = self._preferences.movie_sort_reverse
        self._restore_window(master)
        self._create_toolbar_state()
        self._build_file_toolbar()
        self._build_search_bar()
        self._build_action_toolbars()
        self._build_movie_table()
        self._build_details(master)
        if self.classic:
            self.classic_bar = gui_classic.ClassicBar(self)
            # Reserve the bottom commands before giving the list its requested height.
            self.find_options.pack(side="bottom", before=self.catalog_panes, fill="x", pady=(2, 0))
            self.find_bar.pack(side="bottom", before=self.catalog_panes, fill="x", pady=(4, 0))
        self._apply_toolbar_visibility()
        self._bind_shortcuts()
        self._build_menu_bar(master)
        self._build_context_menu()
        gui_shortcuts.collect_commands(self)
        self._localize_menus()
        from .accessibility import install

        install(self)
        from .workspace import bind_keys, theme

        theme(self)
        bind_keys(self)
        self._restore_movie()
        self._bind_window(master)

    def _restore_window(self, master: tk.Tk) -> None:
        master.geometry(f"{self._preferences.window_width}x{self._preferences.window_height}")
        pos = re.fullmatch(r"[+](\d{1,5})[+](\d{1,5})", self._preferences.position)
        if (
            pos
            and int(pos[1]) < master.winfo_screenwidth() - 80
            and int(pos[2]) < master.winfo_screenheight() - 80
        ):
            master.geometry(self._preferences.position)
        if self._preferences.maximized:
            if sys.platform.startswith("linux"):
                master.attributes("-zoomed", True)
            else:
                master.state("zoomed")
        self.pack(fill="both", expand=True)

    def _create_toolbar_state(self) -> None:
        self._system_theme = ttk.Style(self).theme_use()
        self._configure_style()
        self._toolbar_icons: dict[str, ImageTk.PhotoImage | tk.PhotoImage] = {}
        self._icon_buttons: dict[ttk.Button, str] = {}
        self._toolbar_controls: dict[str, dict[str, ttk.Button]] = {}
        self._toolbar_layouts: dict[str, tuple[list[tk.Widget], Callable[[], None]]] = {}
        self.icon_theme = tk.StringVar(self, value=self._preferences.icon_theme)
        self.show_movie_toolbar = tk.BooleanVar(self, value=self._preferences.show_movie_toolbar)
        self.show_picture_toolbar = tk.BooleanVar(
            self, value=self._preferences.show_picture_toolbar
        )
        self.show_extras_toolbar = tk.BooleanVar(self, value=self._preferences.show_extras_toolbar)
        self.show_status_bar = tk.BooleanVar(self, value=self._preferences.show_status_bar)

    def _build_file_toolbar(self) -> None:
        files = ttk.Frame(self)
        self.file_toolbar = files
        self.show_file_toolbar = tk.BooleanVar(self, value=self._preferences.show_file_toolbar)
        if self.show_file_toolbar.get() and not self.classic:
            files.pack(fill="x", pady=(0, 8))
        open_button = self._toolbar_button(files, "Open", self.open_catalog)
        save_button = self._toolbar_button(files, "Save As", self.save_as)
        self.import_button = self._toolbar_button(
            files, "Import", lambda: gui_transfer.import_wizard(self)
        )
        self.import_media_button = self._toolbar_button(files, "Import Media", self.import_media)
        export_button = self._toolbar_button(files, "Export", self.export_catalog)
        backup_button = self._toolbar_button(files, "Backup", self.backup_catalog)
        self.restore_button = self._toolbar_button(files, "Restore", self.restore_catalog)
        file_buttons = [
            open_button,
            save_button,
            self.import_button,
            self.import_media_button,
            export_button,
            backup_button,
            self.restore_button,
            self._toolbar_button(files, "Preferences", self.open_preferences),
        ]
        for label, callback in (
            ("Save", lambda: gui_commands.save_catalog(self)),
            ("Stretch List", lambda: self.view_menu.invoke(local(self, "Stretch List"))),
            ("Print Preview", self.print_preview),
            ("HTML Template Editor", self.edit_html_template),
            ("HTML", lambda: gui_commands.display_html(self)),
            ("Custom Field Definitions", self.edit_custom_field_definitions),
            ("AMC Script Manager", self.run_catalog_script),
            ("Get Information", lambda: gui_commands.get_information(self)),
            ("Choose Linked File", lambda: gui_commands.link_action(self, browse=True)),
            ("Open Folder", lambda: gui_commands.link_action(self, browse=False)),
        ):
            file_buttons.append(self._toolbar_button(files, label, callback))
        self._configure_toolbar("File", files, file_buttons)
        self.location_label = ttk.Label(self, text=str(self.path))
        if not self.classic:
            self.location_label.pack(fill="x", pady=(0, 8))

    def _build_search_bar(self) -> None:
        bar = ttk.Frame(self)
        self.find_bar = bar
        if not self.classic:
            bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.search_entry = ttk.Entry(bar, textvariable=self.search_text)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=6)
        self._setting_filters = False

        self.search_text.trace_add("write", self._search_changed)
        ttk.Label(bar, text="View:").pack(side="left")
        view = ttk.Combobox(
            bar,
            textvariable=self.view_filter,
            values=VALID_VIEW_FILTERS,
            state="readonly",
            width=10,
        )
        translate_choices(self, view, self.view_filter).pack(side="left", padx=(0, 6))
        view.bind("<<ComboboxSelected>>", lambda _event: self._view_filter_changed())
        ttk.Label(bar, text="Layout:").pack(side="left")
        layout = ttk.Combobox(
            bar,
            textvariable=self.layout,
            values=VALID_LAYOUTS,
            state="readonly",
            width=8,
        )
        translate_choices(self, layout, self.layout).pack(side="left", padx=(0, 6))
        layout.bind("<<ComboboxSelected>>", lambda _event: self._layout_changed())

        self._build_filters()
        self.search_controls |= {view: "View", layout: "Layout"}

    def _search_changed(self, *_args) -> None:
        if not self._setting_filters:
            self.refresh()

    def _build_filters(self) -> None:
        search_options = ttk.Frame(self)
        self.find_options = search_options
        if not self.classic:
            search_options.pack(fill="x", pady=(0, 8))
        extra_filters = ttk.Frame(self)
        field_group = ttk.Frame(extra_filters)
        ttk.Label(field_group, text="Search in field:").pack(side="left", padx=(0, 4))
        self.search_field = tk.StringVar(value=SEARCH_FIELDS[0][0])
        field_combo = ttk.Combobox(
            field_group,
            textvariable=self.search_field,
            values=[label for label, _ in SEARCH_FIELDS],
            state="readonly",
            width=16,
        )
        translate_choices(self, field_combo, self.search_field).pack(side="left")
        self.search_field.trace_add("write", self._search_changed)
        self.search_whole_field = tk.BooleanVar(value=False)
        whole_field_check = ttk.Checkbutton(
            extra_filters, text="Whole field only", variable=self.search_whole_field
        )
        self.search_whole_field.trace_add("write", self._search_changed)
        self.search_reverse = tk.BooleanVar(value=False)
        reverse_check = ttk.Checkbutton(
            extra_filters, text="Reverse results", variable=self.search_reverse
        )
        self.search_reverse.trace_add("write", self._search_changed)
        clear_filters_button = ttk.Button(
            search_options, text="Clear filters", command=self.clear_filters
        )
        advanced_search_button = ttk.Button(
            search_options, text="Advanced Search...", command=self.open_advanced_search
        )
        grouping_controls = ttk.Frame(extra_filters)
        ttk.Label(grouping_controls, text="Group by:").pack(side="left", padx=(0, 4))
        self.group_field = tk.StringVar(value=local(self, "None"))
        self.group_field_picker = ttk.Combobox(
            grouping_controls,
            textvariable=self.group_field,
            postcommand=lambda: self.group_field_picker.configure(
                values=list(self._group_choices())
            ),
            state="readonly",
            width=16,
        )
        self.group_field_picker.pack(side="left")
        ttk.Button(grouping_controls, text="Group options…", command=self.open_group_options).pack(
            side="left", padx=(4, 0)
        )
        self.group_field_picker.bind("<<ComboboxSelected>>", self._change_movie_group_field)
        self.group_picker = ttk.Combobox(extra_filters, state="disabled", width=22)
        self.group_picker.bind("<<ComboboxSelected>>", self._change_movie_group)
        self._active_movie_group: str | None = None
        self._movie_group_keys: list[str] = []
        self._group_headings: list[Heading] | None = None
        self._shown_grouping: object = None
        _wrap_toolbar(
            extra_filters,
            [
                field_group,
                ttk.Checkbutton(
                    extra_filters,
                    text=local(self, "Show results only"),
                    variable=self.results_only,
                    command=self.refresh,
                ),
                whole_field_check,
                reverse_check,
                grouping_controls,
                self.group_picker,
            ],
        )

        def toggle_filters() -> None:
            if extra_filters.winfo_manager():
                extra_filters.pack_forget()
                more.configure(text=local(self, "More filters"))
                more.focus_set()
            else:
                if self.classic:
                    extra_filters.pack(side="bottom", before=search_options, fill="x")
                else:
                    extra_filters.pack(after=search_options, fill="x", pady=(0, 8))
                more.configure(text=local(self, "Fewer filters"))
                field_combo.focus_set()
            arrange_filters()

        more = ttk.Button(search_options, text="More filters", command=toggle_filters)
        self.filter_summary = ttk.Label(search_options)
        arrange_filters = _wrap_toolbar(
            search_options,
            [more, advanced_search_button, clear_filters_button, self.filter_summary],
        )
        if self.classic:

            def return_to_list(_event: tk.Event) -> str:
                self._focus_catalog_results()
                return "break"

            self.search_entry.bind("<Escape>", return_to_list)
            for label, direction in (("Find Previous", -1), ("Find Next", 1)):
                ttk.Button(
                    self.find_bar,
                    text=local(self, label),
                    width=-3,
                    command=functools.partial(self._find_result, direction),
                ).pack(side="left")
        self._arrange_filters = arrange_filters
        self.search_controls: dict[tk.Widget, str] = {
            field_combo: "Search in field",
            self.group_field_picker: "Group by",
            self.group_picker: "Group",
        }

    def _build_action_toolbars(self) -> None:
        # Keep catalog actions on their own row. Putting every action beside the
        # search field clipped the right-most controls on common 760px displays.
        # Every action below also has a menu entry (_build_menu_bar, grouped by
        # File/Edit/Movie/Tools) now that there is a menu bar; only the tightest
        # add/edit/remove/undo-redo loop — the buttons clicked over and over
        # while browsing — stays as a one-click toolbar button too. The rest are
        # still created (just not packed) so action_buttons/invoke_action/
        # update_action_states keep working unchanged for their keyboard
        # shortcuts and menu entries.
        from .review import paste_fields_window

        actions = ttk.Frame(self)
        self.movie_toolbar = actions
        self.picture_toolbar = ttk.Frame(self)
        self.action_buttons: dict[str, ttk.Button] = {}
        picture_actions = (*DEFAULT_TOOLBAR_COMMANDS["Picture"], "Show Picture", "Undock Picture")
        movie_buttons: list[ttk.Button] = []
        picture_buttons: list[ttk.Button] = []
        for text, command in (
            ("Add", self.add),
            ("Edit", self.edit),
            ("Remove", self.remove),
            ("Loan Out", self.loan_out),
            ("Loan In", self.loan_in),
            ("Toggle Checked", self.toggle_checked),
            ("Copy Movies", self.copy_movies),
            ("Paste Movies", self.paste_movies),
            ("Paste Selected Fields", lambda: paste_fields_window(self)),
            ("Show Picture", lambda: self.picture_menu.invoke(local(self, "Show Picture"))),
            ("Undock Picture", lambda: self.picture_menu.invoke(local(self, "Undock Picture"))),
            ("Set Pictures", self.set_pictures),
            ("Assign Pictures", self.assign_pictures),
            ("Clear Pictures", self.clear_pictures),
            ("Undo", self.undo),
            ("Redo", self.redo),
            ("Open URL", self.open_url),
            ("Update from IMDb", self.update_from_imdb),
            ("Stats", self.show_statistics),
            ("Loan History", self.show_loan_history),
            ("Duplicates", self.show_duplicates),
            ("Renumber", self.renumber),
        ):
            parent = self.picture_toolbar if text in picture_actions else actions
            if self.classic:
                parent = self.file_toolbar
            button = self._toolbar_button(parent, text, command)
            if text in picture_actions:
                picture_buttons.append(button)
            else:
                movie_buttons.append(button)
            self.action_buttons[text] = button
        if sys.platform == "win32":
            from .movie_clipboard import bind_exchange_menu

            bind_exchange_menu(self, self.action_buttons["Copy Movies"])
            bind_exchange_menu(self, self.action_buttons["Paste Selected Fields"])
        self._configure_toolbar("Movie", actions, movie_buttons)
        self._configure_toolbar("Picture", self.picture_toolbar, picture_buttons)

    def _build_movie_table(self) -> None:
        self.movie_column_visible = {
            name: tk.BooleanVar(self, value=name not in self._preferences.hidden_movie_columns)
            for name, _, _ in MOVIE_TABLE_COLUMNS
        }
        self.catalog_panes = ttk.Panedwindow(
            self,
            orient="horizontal"
            if self.classic or self._preferences.options.side_by_side
            else "vertical",
        )
        self.catalog_panes.pack(fill="both", expand=True)
        table_frame = ttk.Frame(self.catalog_panes)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.catalog_panes.add(table_frame, weight=1)
        self.table = MovieTable(
            table_frame,
            columns=tuple(name for name, _, _ in MOVIE_TABLE_COLUMNS),
            show="headings",
            selectmode="extended",
        )
        track_rows(self.table, self)
        saved_widths = dict(self._preferences.movie_column_widths)
        heading_font = tkfont.nametofont("TkHeadingFont", root=self)
        for key, label, width in MOVIE_TABLE_COLUMNS:
            self.table.heading(key, text=label, command=functools.partial(self.sort, key))
            self.table.column(
                key,
                width=saved_widths.get(
                    key, max(width, heading_font.measure(local(self, label) + " ▼") + 16)
                ),
                stretch=key == "title" or self._preferences.options.stretch_columns,
                minwidth=20,
                anchor="e" if key in {"number", "year"} else "w",
            )
        for tag, (_, color) in enumerate(_COLOR_TAGS[1:], 1):
            self.table.tag_configure(
                f"color-{tag}", background=self._color_tag_tint(color), foreground="#17212b"
            )
        self._custom_columns: dict[str, str] = {}
        self._drag_column = ""
        self._update_movie_sort_headings()
        self._apply_movie_columns()
        self._resizing_movie_column = False
        self.table.bind("<ButtonPress-1>", self._start_movie_column_resize)
        self.table.bind("<ButtonRelease-1>", self._finish_movie_column_resize)
        vertical_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal_scroll = ttk.Scrollbar(
            table_frame, orient="horizontal", command=self.table.xview
        )
        self.table.configure(
            yscrollcommand=self.table.watch_scroll(vertical_scroll),
            xscrollcommand=self.table.watch_scroll(horizontal_scroll),
        )
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self._table_widgets = (self.table, vertical_scroll, horizontal_scroll)
        self.catalog_panes.bind("<Configure>", self._keep_results_visible)
        if self.classic:
            self.catalog_panes.bind(
                "<Configure>", lambda _: gui_classic.restore_split(self), add="+"
            )
        self.catalog_panes.bind("<ButtonRelease-1>", self._keep_results_visible)
        self._build_thumbnails(table_frame)
        self.table.bind(
            "<Double-1>",
            lambda event: "break" if self.table.heading_at(event.y) else self._double_click(),
        )
        self.table.bind("<Return>", lambda _: self.edit() if self.table.selection() else None)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.selection_changed())

    def _build_details(self, master: tk.Tk) -> None:
        details_frame = ttk.LabelFrame(
            self.catalog_panes, text=local(self, "Movie details"), padding=6
        )
        self.details_frame = details_frame
        self.poster = gui_detail_docks.Cover(self)
        self.poster.bind("<Double-1>", lambda _: self.view_picture())
        self._picture_clipboard: bytes | None = None
        if getattr(master, "TkdndVersion", None):
            from tkinterdnd2 import DND_FILES

            for target in (self.poster, self.table):
                target.drop_target_register(DND_FILES)  # type: ignore[union-attr]
                target.dnd_bind("<<Drop>>", self._drop_picture)  # type: ignore[union-attr]
        self.details_tabs = ttk.Notebook(details_frame)
        self.overview = gui_detail_docks.Overview(self) if self.classic else None
        self.details = (
            self.overview.body
            if self.overview
            else tk.Text(self.details_tabs, height=6, wrap="word", state="disabled")
        )
        self.custom_details = tk.Text(self.details_tabs, height=6, wrap="word", state="disabled")
        extra_tab = self._build_extras_tab()
        self.details_tabs.add(self.overview or self.details, text=local(self, "Overview"))
        self.details_tabs.add(self.custom_details, text=local(self, "Custom Fields"))
        self.details_tabs.add(extra_tab, text=local(self, "Extras"))
        self.extras_dock = gui_detail_docks.ExtrasDock(self, extra_tab) if self.classic else None
        self.details_tabs.enable_traversal()
        self.html_view = HtmlFrame(details_frame, messages_enabled=False)
        gui_commands.preview_menu(self)
        self._action_result = ""
        self.status_row = ttk.Frame(self)
        self.status = ttk.Label(self.status_row if self.classic else self, anchor="w")
        if self.classic:
            self.classic_checked, self.classic_selected, self.classic_current = (
                ttk.Label(self.status_row, anchor="center", padding=(6, 1), relief="sunken")
                for _ in range(3)
            )
            for field in (self.classic_checked, self.classic_selected, self.classic_current):
                field.pack(side="right", padx=(3, 0))
            self.status.pack(fill="x", expand=True)

    def _restore_movie(self) -> None:
        if not self._restore_view():
            self.refresh()
            self.apply_layout()
        if (
            not self._preferences.remember_views
            and str(self.path.resolve()) == self._preferences.last_catalog
        ):
            rows = self._resolve_rows(
                (str(self._preferences.last_movie),), (self._preferences.last_movie_key,)
            )
            if rows and self.table.exists(row := rows[0]):
                self.table.selection_set(row)
                self.table.focus(row)
            self.table.yview_moveto(self._preferences.last_scroll / 1000000)

    def _bind_window(self, master: tk.Tk) -> None:
        master.protocol("WM_DELETE_WINDOW", self._on_close)
        if sys.platform == "darwin":
            master.createcommand("tk::mac::Quit", self._on_close)
            master.createcommand("tk::mac::ShowPreferences", self.open_preferences)
            master.createcommand(
                "tk::mac::OpenDocument", lambda filename, *_: self._open_catalog_path(filename)
            )

    def _localize_menus(self) -> None:
        from .translations import command_label, menu_label

        language = self._preferences.language
        if language == "en":
            return

        def translate(menu: tk.Menu) -> None:
            for i in range((menu.index("end") or 0) + 1):
                if menu.type(i) not in ("command", "cascade", "checkbutton", "radiobutton"):
                    continue
                if menu.type(i) == "cascade":
                    child = menu.nametowidget(menu.entrycget(i, "menu"))
                    if isinstance(child, tk.Menu) and child is not self.recent_catalog_menu:
                        translate(child)
                label = menu.entrycget(i, "label")
                translated = menu_label(language, label)
                if label != translated:
                    menu.entryconfigure(i, label=translated)

        translate(self.menubar)
        translate(self.context_menu)

        def localize_controls(parent: tk.Misc) -> None:
            for child in parent.winfo_children():
                if isinstance(child, (ttk.Label, ttk.Button, ttk.Checkbutton)) and not child.cget(
                    "textvariable"
                ):
                    original = str(child.cget("text"))
                    translated = command_label(language, original)
                    if translated != original:
                        child.configure(text=translated)
                if isinstance(
                    child, (ttk.Frame, ttk.LabelFrame, tk.Frame, ttk.Panedwindow, ttk.Notebook)
                ):
                    localize_controls(child)

        localize_controls(self)
        for column in self.table["columns"]:
            self.table.heading(
                column, text=command_label(language, self.table.heading(column, "text"))
            )

    @staticmethod
    def _color_tag_tint(color: str) -> str:
        return color_tint(color)

    def _save_preferences(self) -> None:
        """Persist the current view/layout and window size, best-effort.

        A write failure here must not block using or closing the window, so
        it is deliberately swallowed rather than shown to the user; the
        catalog itself is unaffected either way.
        """
        toplevel = self.winfo_toplevel()
        width = toplevel.winfo_width()
        height = toplevel.winfo_height()
        preferences = replace(
            self._preferences,
            view_filter=self.view_filter.get(),
            layout=self._preferences.layout if self.classic else self.layout.get(),
            window_width=width if width > 1 else self._preferences.window_width,
            window_height=height if height > 1 else self._preferences.window_height,
            history_limit=self.service.history_limit,
            html_preview_template=self.html_preview_template,
        )
        self._preferences = preferences
        try:
            save_preferences(preferences, self.preferences_path)
        except OSError:
            pass

    def _row_keys(self, rows: tuple[str, ...]) -> tuple[str, ...]:
        """Use the displayed catalog, even while the service switches to another file."""
        if self._row_ids:
            return tuple(self._row_ids.get(row, "") for row in rows)
        return (self._row_revision,)

    def _resolve_rows(self, rows: tuple[str, ...], keys: tuple[str, ...]) -> tuple[str, ...]:
        if not rows or not keys:
            return ()
        if not self._row_ids:
            return rows if self._row_revision and keys == (self._row_revision,) else ()
        if len(keys) != len(rows):
            return ()
        if all(self._row_ids.get(row) == key for row, key in zip(rows, keys, strict=True)):
            return rows
        wanted = set(keys)
        current = {key: row for row, key in self._row_ids.items() if key in wanted}
        # Never turn a saved batch into a different or partial batch.
        if not wanted.issubset(current):
            return ()
        return tuple(current[key] for key in keys)

    def _discard_untracked_selection(self) -> None:
        if not getattr(self, "_row_ids", None):
            self.table.selection_set()
            self.table.focus("")

    def _remember_view(self) -> None:
        if not self._preferences.remember_views:
            return
        path = str(self.path.resolve())
        panes = self.catalog_panes
        divider = 0
        if len(panes.panes()) == 2 and gui_layout.pane_extent(self) > 1:
            divider = round(1000 * panes.sashpos(0) / gui_layout.pane_extent(self))
        target = self.thumbnail_canvas if self.layout.get() == "Thumbnails" else self.table
        rows = self.table.selection()
        if len(rows) > MAX_HISTORY_LIMIT:
            rows = ()
        focus = self.table.focus()
        if focus not in rows:
            focus = rows[0] if rows else ""
        view = CatalogView(
            path,
            self.layout.get(),
            self._filter_record(""),
            tuple(map(int, rows)),
            int(focus or 0),
            round(target.yview()[0] * 1000000),
            self.details_tabs.index("current"),
            divider,
            self._thumbnail_page,
            self._row_keys(rows),
            self.classic,
        )
        older = tuple(
            v
            for v in self._preferences.catalog_views
            if v.path != path or v.classic != self.classic
        )
        self._preferences = replace(
            self._preferences, catalog_views=(view, *older)[:RECENT_CATALOG_LIMIT]
        )

    def _reset_catalog_layout(self) -> None:
        self.layout.set("Details")
        self.stretched.set(False)
        self.saved_sash = 0
        self.details_tabs.select(0)
        self.apply_layout()
        self.update_idletasks()
        if len(self.catalog_panes.panes()) == 2:
            self.catalog_panes.sashpos(
                0, round(gui_layout.pane_extent(self) * (0.30 if self.classic else 0.50))
            )
            self._keep_results_visible()
        self._save_preferences()

    def _restore_view(self) -> bool:
        if not self._preferences.remember_views:
            return False
        path = str(self.path.resolve())
        view = next(
            (
                v
                for v in self._preferences.catalog_views
                if v.path == path and v.classic == self.classic
            ),
            None,
        )
        data = self._parse_filter(view.filters) if view else None
        self.layout.set(view.layout if view else "Details")
        self._thumbnail_page = view.page if view else 0
        self.details_tabs.select(
            view.tab if view and view.tab < len(self.details_tabs.tabs()) else 0
        )
        if data:
            self._load_filter(*data[1:], restoring=True)
        else:
            self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
        if view:
            saved = tuple(map(str, view.selection))
            rows = self._resolve_rows(saved, view.row_keys)
            if not all(self.table.exists(row) for row in rows):
                rows = ()
            self.table.selection_set(rows)
            index = saved.index(str(view.focus)) if str(view.focus) in saved else 0
            self.table.focus(rows[index] if rows else "")
        self.apply_layout()
        self.update_idletasks()
        if len(self.catalog_panes.panes()) == 2:
            ratio = (
                view.divider
                if view and view.divider
                else (self._preferences.options.classic_divider if self.classic else 500)
            )
            self.catalog_panes.sashpos(
                0, round(gui_layout.pane_extent(self) * max(100, min(900, ratio)) / 1000)
            )
            self._keep_results_visible()
            self.update_idletasks()
        target = self.thumbnail_canvas if self.layout.get() == "Thumbnails" else self.table
        target.yview_moveto(view.scroll / 1000000 if view else 0)
        return True

    def _on_close(self) -> None:
        if hasattr(self, "table"):
            self._remember_view()
            if (
                self.classic
                and len(self.catalog_panes.panes()) == 2
                and self.catalog_panes.winfo_width() > 1
            ):
                ratio = round(
                    1000 * self.catalog_panes.sashpos(0) / self.catalog_panes.winfo_width()
                )
                self._preferences = replace(
                    self._preferences,
                    options=replace(
                        self._preferences.options, classic_divider=max(100, min(900, ratio))
                    ),
                )
            root = self.winfo_toplevel()
            zoom = root.state() == "zoomed" or (
                sys.platform.startswith("linux") and bool(root.attributes("-zoomed"))
            )
            last = next(iter(self.table.selection()), "0")
            self._preferences = replace(
                self._preferences,
                last_catalog=str(self.path.resolve()),
                last_movie=int(last),
                last_movie_key=self._row_keys((last,))[0] if last != "0" else "",
                last_scroll=round(self.table.yview()[0] * 1000000),
                maximized=zoom,
                position=f"+{max(0, root.winfo_x())}+{max(0, root.winfo_y())}",
            )
        self._save_preferences()
        self.winfo_toplevel().destroy()

    def copy_link(self, file_path: bool) -> None:
        movies = self.selected_movies()
        if len(movies) != 1:
            return
        text = movies[0].file_path if file_path else movies[0].url
        if not text.strip():
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status.configure(
                text=local(self, "File path copied") if file_path else local(self, "URL copied")
            )
        except tk.TclError as error:
            messagebox.showerror(local(self, "Clipboard"), local_error(self, error), parent=self)

    def selection_changed(self) -> None:
        """Refresh selection-dependent details and action availability."""
        if self.layout.get() == "Thumbnails":
            self._sync_thumbnail_selection()
        self.show_selected()
        self._update_counts()
        self.update_action_states()

    def refresh(self, *, reveal: int | None = None) -> None:
        self._action_result = ""
        selection = self.table.selection()
        focused = self.table.focus()
        # Follow a visible movie when sorting or Undo moves it to another page.
        # Leave the viewport alone if the user had scrolled away from it.
        follow_focus = focused in selection and bool(self.table.bbox(focused))
        metadata = self.service.catalog.metadata
        ids = identity.identity_maps(metadata)[0] if identity.KEY in metadata else {}
        if self._row_ids and self._row_ids is not ids and selection:
            row_keys = self._row_keys(selection)
            self._row_ids = ids
            index = selection.index(focused) if focused in selection else 0
            selection = self._resolve_rows(selection, row_keys)
            if not selection:
                # Reused numbers may now identify different movies in retained Tk rows.
                self.table.selection_set()
                self.table.focus("")
            focused = selection[index] if selection else ""
        self._row_ids = ids
        revision = self.service.file_revision
        self._row_revision = repr(revision) if revision else ""
        scroll_position = self.table.yview()[0]
        movies = self.service.catalog.search(
            self.search_text.get() if self.results_only.get() else "",
            field=_SEARCH_FIELD_BY_LABEL.get(self.search_field.get()),
            whole_field=self.search_whole_field.get(),
            reverse=self.search_reverse.get() and not self.sort_field,
        )
        movies = filter_movies(movies, self.view_filter.get())
        if self._collection_rule:
            from .identity import matches

            movies = [
                m
                for m in movies
                if matches(self.service.catalog.metadata, m.number, self._collection_rule)
            ]
        movies = self._advanced_matches(movies)
        if self.sort_field:
            keys = ((self.sort_field, self.sort_reverse), *self._preferences.movie_secondary_sort)
            movies = sort_by_keys(movies, metadata, keys, reverse=self.search_reverse.get())
        movies = self._filter_movie_group(movies)
        custom_fields = CustomFieldReader(metadata)
        shown = {str(movie.number): movie for movie in movies}

        def row(number: str) -> tuple[list[object], tuple[str, ...]]:
            movie = shown[number]
            tags = (
                (f"color-{movie.color_tag}",)
                if self._preferences.show_color_tags and movie.color_tag
                else ()
            )
            values = list(movie_row(movie))
            if self.classic:
                values[4] = "[x]" if movie.checked else "[ ]"
            else:
                values[4] = "☑" if movie.checked else "☐"
            if self._custom_columns:
                custom = {field.tag: field.value for field in custom_fields.fields(movie)}
                values.extend(custom.get(tag, "") for tag in self._custom_columns.values())
            limit = self._preferences.options.cell_text_limit
            if limit:
                for index, value in enumerate(values):
                    if isinstance(value, str) and len(value) > limit:
                        values[index] = value[: limit - 1] + "…"
            return values, tags

        grouping = (self._group_name(), self._preferences.group_options)
        self.table.tag_checkboxes = self._preferences.tag_checkboxes
        self.table.check_colors = {
            key: self._color_tag_tint(color) for key, (_, color) in enumerate(_COLOR_TAGS) if key
        }
        self.table.tagged_rows = (
            {n: m.color_tag for n, m in shown.items() if m.color_tag}
            if self.table.tag_checkboxes
            else {}
        )
        self.table.show_rows(
            shown,
            row,
            self._group_headings,
            opened=not self._preferences.group_options.collapsed,
            keep=grouping == self._shown_grouping,
            stripes=self._preferences.stripes,
        )
        self._shown_grouping = grouping
        retained = [item for item in selection if item in shown]
        if retained:
            self.table.selection_set(retained)
            self.table.focus(focused if focused in retained else retained[0])
        if retained or reveal is not None:
            self.table.yview_moveto(scroll_position)
        target = str(reveal) if reveal is not None else focused if follow_focus else ""
        if target in retained and not self.table.bbox(target):
            self.table.see(target)
        active = sum(
            (
                self.search_field.get() != SEARCH_FIELDS[0][0],
                self.search_whole_field.get(),
                self.search_reverse.get(),
                self._group_name() != "None",
                bool(self._advanced_search),
                bool(self._collection_rule),
            )
        )
        summary = local(self, "Active options {count}").format(count=active) if active else ""
        if not movies:
            summary = local(self, "No matches" if len(self.service.catalog) else "Empty catalog")
        if summary != self.filter_summary.cget("text"):
            self.filter_summary.configure(text=summary)
            self._arrange_filters()
        self._checked_count = sum(m.checked for m in self.service.catalog)
        self._update_counts()
        if self.layout.get() == "Thumbnails":
            self._render_thumbnails()
        self.update_action_states()

    def _update_counts(self) -> None:
        mode = self.view_filter.get()
        language = self._preferences.language
        summary = local(
            self,
            "Showing {visible} of {total} movie(s) — {mode} view"
            " — {selected} selected · {checked} checked overall",
        ).format(
            visible=len(self.table.get_children()),
            total=len(self.service.catalog),
            mode=local(self, mode) if language in {"es", "fr"} else mode.lower(),
            selected=len(self.table.selection()),
            checked=self._checked_count,
        )
        self.status.configure(
            text=self._action_result
            + (gui_classic.counts(self) if self.classic else summary)
            + (f" — {self._collection_rule}" if self._collection_rule else "")
            + (
                f" — {local(self, 'advanced search active')}"
                if self._advanced_predicate is not None
                else ""
            )
            + (
                f" — {local(self, 'read-only; use Save As to edit')}"
                if not self.service.is_writable
                else ""
            )
        )

    def selected(self) -> Movie | None:
        selection = self.table.selection()
        return self.service.catalog.get(int(selection[0])) if selection else None

    def selected_movies(self) -> list[Movie]:
        """Return every selected table movie in selection order."""
        return [self.service.catalog.get(int(item)) for item in self.table.selection()]

    def select_next(self) -> None:
        """Select the next row, matching upstream's ActionMovieNext."""
        self._step_selection(1)

    def select_previous(self) -> None:
        """Select the previous row, matching upstream's ActionMoviePrevious."""
        self._step_selection(-1)

    def _check_results(self, value: bool) -> None:
        if not self.service.is_writable:
            return
        rows = set(self.table.get_children())
        changes = [m for m in self.service.catalog if str(m.number) in rows and m.checked != value]
        if changes:
            self._set_checked_movies(changes, value)

    def copy_movies(self) -> None:
        selected = self.selected_movies()
        if selected:
            self._remember_custom(selected)
            self._published_movie = None
            self._clipboard = [Movie.from_dict(m.to_dict()) for m in selected]
            self._clipboard_dir = self.path.resolve().parent
            self.update_action_states()
            if self._share_movie.get():
                from .movie_clipboard import exchange

                exchange(self, copy=True)

    def _remember_custom(self, selected: list[Movie]) -> None:
        from .custom_fields import editable_custom_fields

        self._copied_custom = (
            {
                f.tag: f.value
                for f in editable_custom_fields(selected[0], self.service.catalog.metadata)
            }
            if len(selected) == 1
            else {}
        )

    def cut_movies(self) -> None:
        movies = self.selected_movies()
        if (
            not movies
            or not self.service.is_writable
            or not messagebox.askyesno(
                local(self, "Cut Movies"),
                local(
                    self,
                    "Remove {count} movies and keep them in the AMC clipboard until you copy again or close AMC?",
                ).format(count=len(movies)),
                parent=self,
            )
        ):
            return
        copies = [Movie.from_dict(m.to_dict()) for m in movies]
        try:
            self.service.remove_many(m.number for m in movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not cut movies"), local_error(self, error), parent=self
            )
            return
        self._remember_custom(copies)
        self._published_movie = None
        self._clipboard = copies
        self._clipboard_dir = self.path.resolve().parent
        self.refresh()

    def paste_movies(self) -> None:
        from .movie_clipboard import expand_links

        movies = self._clipboard
        if not movies:
            return
        if self._clipboard_dir != self.path.resolve().parent:
            movies = [expand_links(movie, self._clipboard_dir) for movie in movies]
        self._insert_movies(movies)

    def duplicate_movies(self) -> None:
        self._insert_movies(self.selected_movies())

    def _insert_movies(self, movies: list[Movie]) -> None:
        if not movies or not self.service.is_writable:
            return
        try:
            added = self.service.add_many(movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not add movies"), local_error(self, error), parent=self
            )
            return
        self.refresh()
        visible = [str(m.number) for m in added if self.table.exists(str(m.number))]
        self.table.selection_set(visible)
        if visible:
            self.table.focus(visible[0])
            self.table.see(visible[0])
        else:
            messagebox.showinfo(
                local(self, "Movies added"),
                local(self, "The added movies are outside the current filters."),
                parent=self,
            )

    def _report_batch(self, changed: int, total: int) -> None:
        self._action_result = (
            local(self, "Updated {changed} of {total} selected.").format(
                changed=changed, total=total
            )
            + " "
        )
        if self.service.can_undo:
            self._action_result += local(self, "Undo reverses the entire batch.") + " "
        self._update_counts()

    def _report_catalog_action(self, caption: str, **details: str) -> None:
        self._action_result = local(self, caption).format(**details) + " "
        self._update_counts()

    def _reveal_movie_row(self, target: str) -> None:
        self.table.selection_set(target)
        self.table.focus(target)
        self.table.see(target)
        if self.layout.get() == "Thumbnails":
            self._sync_thumbnail_selection()
            gui_thumbnails.show_movie(self, target)
        else:
            self.table.focus_set()

    def cycle_checkbox_color(self, number: int) -> str:
        """AMC's right-click color picker changes only the movie under the pointer."""
        if self._preferences.tag_checkboxes and self.service.is_writable:
            movie = self.service.catalog.get(number)
            self._set_color_tags([movie], ((movie.color_tag or 0) + 1) % len(_COLOR_TAGS))
        return "break"

    def set_selection_color_tag(self, value: int) -> None:
        self._set_color_tags(self.selected_movies(), value)

    def _set_color_tags(self, movies: list[Movie], value: int) -> None:
        if not self.service.is_writable:
            return
        replacements = [
            replace(movie, color_tag=value) for movie in movies if (movie.color_tag or 0) != value
        ]
        if not replacements:
            return
        try:
            self.service.replace_many(replacements)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not save color tags"), local_error(self, error), parent=self
            )
            return
        self.refresh()

    def _step_selection(self, delta: int) -> None:
        """Move the current row selection by one, matching upstream
        (`main.pas`'s `ActionMovieNext`/`ActionMoviePreviousExecute`): with
        nothing selected, Next starts at the first row and Previous at the
        last; otherwise each steps by exactly one row with no wraparound —
        stepping past either end clears the selection instead of wrapping.
        """
        children = self.table.get_children()
        if not children:
            return
        current = self.table.selection()
        if current:
            try:
                index = children.index(current[0]) + delta
            except ValueError:
                index = 0 if delta > 0 else len(children) - 1
        else:
            index = 0 if delta > 0 else len(children) - 1
        if 0 <= index < len(children):
            target = children[index]
            self.table.selection_set(target)
            self.table.focus(target)
            self.table.see(target)
        else:
            self.table.selection_set()

    def show_selected(self) -> None:
        """Render the selected movie's useful summary fields read-only."""
        movie = self.selected()
        lines: list[str] = []
        if movie is not None:
            values = (
                ("Title", shown_title(movie)),
                ("Original title", movie.original_title),
                ("Director", movie.director),
                ("Category", movie.category),
                (
                    "Color tag",
                    _COLOR_TAGS[movie.color_tag][0]
                    if movie.color_tag and 0 < movie.color_tag < len(_COLOR_TAGS)
                    else movie.color_tag,
                ),
                ("Actors", movie.actors),
                ("Borrower", movie.borrower),
                ("URL", movie.url),
                ("Description", movie.description),
                ("Comments", movie.comments),
            )
            from .translations import command_label

            mapping: dict[str, object] = dict(values)
            mapping.update(
                {
                    "Year": movie.year,
                    "Country": movie.country,
                    "Rating": self._shown_rating(movie),
                    "Languages": movie.languages,
                    "Source": movie.source,
                    "File path": movie.file_path,
                }
            )
            prefs = getattr(self, "_preferences", None)
            labels = (prefs.detail_fields if prefs else ()) or tuple(key for key, _ in values)
            if self.overview and not (prefs and prefs.detail_fields):
                labels = (
                    "Original title",
                    "Director",
                    "Year",
                    "Rating",
                    "Category",
                    "Country",
                    "Actors",
                    "Languages",
                    "Source",
                    "Borrower",
                    "Color tag",
                    "URL",
                    "Description",
                    "Comments",
                )
            lines = [
                f"{command_label(prefs.language if prefs else 'en', label)}: {mapping[label]}"
                for label in labels
                if mapping.get(label)
            ]
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        if self.overview:
            self.overview.render(
                f"#{movie.number} · {shown_title(movie)}" if movie else "",
                lines,
                movie is not None and self.service.is_writable,
            )
        else:
            self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state="disabled")
        if self.layout.get() == "Details" or (self.overview and self.layout.get() == "Thumbnails"):
            self._show_retained_details(movie)
        self._show_poster(movie)
        if self.layout.get() == "HTML":
            self._show_html_preview(movie)

    def _shown_rating(self, movie: Movie) -> float | int | None:
        prefs = getattr(self, "_preferences", None)
        if movie.rating is None or prefs is None or not prefs.options.whole_ratings:
            return movie.rating
        return int(movie.rating)

    def _show_retained_details(self, movie: Movie | None) -> None:
        custom = (
            [
                f"{field.label}: {field.value or '—'}"
                for field in shown_custom_fields(movie, self.service.catalog.metadata)
            ]
            if movie is not None
            else []
        )
        self._show_extras(movie)
        self.custom_details.configure(state="normal")
        self.custom_details.delete("1.0", tk.END)
        self.custom_details.insert(
            "1.0", "\n".join(custom) or local(self, "No custom fields to display.")
        )
        self.custom_details.configure(state="disabled")

    def _show_poster(self, movie: Movie | None) -> None:
        source = poster_source(movie, self.service.path) if movie is not None else None
        image = None
        thumbnail = None
        status = local(self, "No poster assigned")
        if source is not None:
            try:
                raw = (
                    io.BytesIO(base64.b64decode(source[1], validate=True))
                    if source[0] == "data"
                    else source[1]
                )
                with Image.open(raw) as opened:
                    # Let libjpeg decode at the closest scale above the preview size.
                    # Pillow keeps the original aspect ratio for odd dimensions.
                    opened.thumbnail(
                        (320, 420),
                        Image.Resampling.LANCZOS,
                        reducing_gap=1.0 if opened.format == "JPEG" else 2.0,
                    )
                    thumbnail = opened.copy()
                    image = _tk_photo(thumbnail, master=self)
            except (OSError, ValueError, UnidentifiedImageError, tk.TclError) as error:
                image = thumbnail = None
                status = local(self, "Poster could not be displayed: {error}").format(
                    error=local_error(self, error)
                )
        elif movie is not None and movie.picture:
            status = local(self, "Poster file not found: {name}").format(name=movie.picture)
        if self.floating_picture is not None:
            self.floating_picture.title(shown_title(movie) if movie else local(self, "Picture"))
            background, foreground = gui_pictures.picture_colors(self)
            self.floating_label.configure(
                image=image or "",
                text="" if image else status,
                background=background,
                foreground=foreground,
            )
        self.poster_image = image
        self.poster.source = thumbnail
        self.poster.fitted = image
        self.poster.configure(image=image or "", text="" if image is not None else status)
        self.poster.fit()

    def _show_html_preview(self, movie: Movie | None) -> None:
        """Render the selected movie through the chosen Individual template.

        Matches upstream's own main window, which shows the selected movie's
        page live in a pane next to the list. `base_url` is set to the
        template's own directory so its relative CSS/image references
        resolve the same way they would in a real HTML export.
        """
        if movie is None:
            self.html_view.load_html(f"<p>{local(self, 'No movie selected.')}</p>")
            return
        if not self.html_preview_template:
            self.html_view.load_html(render_movie_card(movie))
            return
        template_path = Path(self.html_preview_template)
        try:
            source = _read_template(template_path, 1024 * 1024)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            reason = escape(local_error(self, error))
            self.html_view.load_html(
                "<p>"
                + local(self, "Could not read template: {error}").format(error=reason)
                + "</p>"
            )
            return
        record_number = next(
            (
                index
                for index, candidate in enumerate(self.service.catalog, start=1)
                if candidate.number == movie.number
            ),
            1,
        )
        rendered = render_individual_template(
            movie,
            self.service.catalog,
            source,
            source_name=self.service.path.name,
            record_number=record_number,
        )
        directory_url = template_path.resolve().parent.as_uri()
        if not directory_url.endswith("/"):
            directory_url += "/"
        self.html_view.load_html(rendered, base_url=directory_url)

    def use_builtin_html_template(self) -> None:
        self.html_preview_template = ""
        self._save_preferences()
        self.layout.set("HTML")
        self._layout_changed()

    def choose_html_preview_template(self) -> None:
        """Pick the Individual-template file the HTML layout renders live."""
        chosen = pick(
            self,
            "templates",
            filedialog.askopenfilename,
            parent=self.winfo_toplevel(),
            title=local(self, "Choose an individual-movie template for the HTML preview"),
            filetypes=(("HTML template", "*.html *.htm"), ("All files", "*")),
        )
        if not chosen:
            return
        self.html_preview_template = chosen
        self._save_preferences()
        if self.layout.get() == "HTML":
            self.show_selected()

    def new_catalog(self) -> None:
        selected = pick(
            self,
            "catalogs",
            filedialog.asksaveasfilename,
            title=local(self, "New Catalog"),
            defaultextension=".amc",
            filetypes=(("AMC 4.2", "*.amc"), ("JSON", "*.json")),
            parent=self,
        )
        if not selected:
            return
        target = Path(selected)
        try:
            if target.exists() or target.is_symlink():
                raise ValueError(
                    "Choose a new filename. Existing catalogs are never replaced here."
                )
            service = CatalogService(target, history_limit=self.service.history_limit)
            service.backup_limit = self.service.backup_limit
            if source := self._preferences.options.field_catalog:
                service.catalog = with_fields_of(Path(source), target)
            service.save()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not create catalog"), local_error(self, error), parent=self
            )
            return
        self.service = service
        self._use_preferences()
        if not self._preferences.remember_views:
            self.clear_filters()
        self._path_changed()

    def open_catalog(self) -> None:
        selected = pick(
            self,
            "catalogs",
            filedialog.askopenfilename,
            parent=self.winfo_toplevel(),
            title=local(self, "Open catalog"),
            filetypes=(("Catalogs", "*.json *.xml *.csv *.amc"), ("All files", "*")),
        )
        if not selected:
            return
        self._open_catalog_path(selected)

    def _open_catalog_path(self, selected: str) -> None:
        try:
            self.service.open(selected)
        except _SERVICE_ERRORS as error:
            title = local(self, "Could not open catalog")
            gui_backups.offer_backups(self, Path(selected), title, error)
            return
        self._path_changed()
        if not self.service.is_writable:
            messagebox.showinfo(
                local(self, "Catalog opened read-only"),
                local(self, "Use Save As to create an editable AMC 4.2 or JSON copy."),
                parent=self,
            )

    def reload_catalog(self) -> None:
        try:
            self.service.reload()
        except _SERVICE_ERRORS as error:
            title = local(self, "Could not reload catalog")
            gui_backups.offer_backups(self, self.service.path, title, error)
            return
        self._discard_untracked_selection()
        self.refresh()

    def save_as(self) -> None:
        selected = pick(
            self,
            "catalogs",
            filedialog.asksaveasfilename,
            parent=self.winfo_toplevel(),
            title=local(self, "Save catalog as"),
            defaultextension=".amc",
            filetypes=(
                ("Ant Movie Catalog", "*.amc"),
                ("AMC Python JSON", "*.json"),
                ("All files", "*"),
            ),
        )
        if not selected:
            return
        try:
            self.service.save_as(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not save catalog"), local_error(self, error), parent=self
            )
            return
        self._path_changed()

    def _path_changed(self) -> None:
        self._remember_view()
        self._advanced_search = ""
        self._collection_rule = ""
        self._advanced_predicate = None
        self.path = self.service.path
        self.table.selection_set()
        path = str(self.path.resolve())
        recent = tuple(item for item in self._preferences.recent_catalogs if item != path)
        self._preferences = replace(
            self._preferences,
            recent_catalogs=(path, *recent)[: self._preferences.options.recent_catalogs],
        )
        self._refresh_recent_catalogs()
        if self._show_custom.get():
            self._toggle_custom_columns()
        self.location_label.configure(text=str(self.path))
        self.winfo_toplevel().title(f"AMC Python — {self.path.name}")
        if not self._restore_view():
            self.refresh()
        self._save_preferences()

    def add(self, *, get_information: bool = False) -> None:
        from .schema_review import new_movie

        try:
            movie = new_movie(self.service.catalog.metadata, self.path)
        except ValueError as exc:
            messagebox.showerror(local(self, "Add movie"), local_error(self, exc), parent=self)
            return
        choice = self._number_for_new_movie()
        if choice is None:
            return
        if isinstance(choice, tuple):
            gui_editor.MovieEditor(
                self,
                replace(movie, number=choice[0]),
                is_new=True,
                run_script_after_add=get_information,
                shift=choice[1],
                displace_to=choice[2] if len(choice) == 3 else None,
            )
        elif get_information:
            gui_editor.MovieEditor(
                self, replace(movie, number=choice), is_new=True, run_script_after_add=True
            )
        else:
            self._dialog(replace(movie, number=choice), is_new=True)

    def _number_for_new_movie(self) -> int | tuple[int, bool] | tuple[int, bool, int] | None:
        """Return a free number, 0 for automatic, a collision choice or None to cancel."""
        options = self._preferences.options
        if not options.ask_number and not options.first_free_number:
            return 0
        used = {movie.number for movie in self.service.catalog}
        number = max(used, default=0) + 1
        if options.first_free_number:
            number = next(n for n in range(1, len(used) + 2) if n not in used)
        if not options.ask_number:
            return number
        answer = gui_commands.ask_number(self, initialvalue=number)
        return answer if answer is None or answer[0] in used else answer[0]

    def _movie_added(self, number: int, *, run_script: bool = False) -> None:
        """Continue with a media file or the Script Manager, when that is chosen."""
        if self._preferences.options.file_after_add:
            gui_media_import.fill_from_file(self, number)
        if (run_script or self._preferences.options.script_after_add) and self.table.exists(
            str(number)
        ):
            self._reveal_movie_row(str(number))
            self.run_catalog_script(lookup=True)

    def _double_click(self) -> None:
        """Do what Preferences sets for a double-click on a movie."""
        if self.table.selection():
            action = self._preferences.options.double_click
            if action == "media":
                self.open_media(False)
            elif action == "url":
                self.invoke_action("Open URL")
            elif action != "none":
                (self.view_picture if action == "picture" else self.edit)()

    def edit(self) -> None:
        movie = self.selected()
        if movie:
            self._dialog(movie, is_new=False)

    def remove(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        description = (
            shown_title(movies[0])
            if len(movies) == 1
            else local(self, "these {count} selected movies").format(count=len(movies))
        )
        if not self._preferences.options.confirm_remove or messagebox.askyesno(
            local(self, "Remove movie"),
            local(self, "Remove {description}?").format(description=description),
        ):
            try:
                self.service.remove_many(movie.number for movie in movies)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(self, "Could not remove movie"), local_error(self, error), parent=self
                )
                return
            self.refresh()

    def toggle_checked(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        checked = not all(movie.checked for movie in movies)
        self._set_checked_movies(movies, checked)

    def set_selection_checked(self, checked: bool) -> None:
        movies = [movie for movie in self.selected_movies() if movie.checked != checked]
        if movies:
            self._set_checked_movies(movies, checked)

    def _set_checked_movies(self, movies: list[Movie], checked: bool) -> None:
        try:
            self.service.set_checked_many((movie.number for movie in movies), checked)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not update checked state"), local_error(self, error), parent=self
            )
            return
        self.refresh()

    def _single_movie(self) -> Movie:
        movies = self.selected_movies()
        if len(movies) != 1:
            raise ValueError("Select exactly one movie.")
        return movies[0]

    def choose_player(self) -> None:
        choice = messagebox.askyesnocancel(
            local(self, "Choose Player"),
            local(self, "Yes to choose an executable, No to use the system default."),
            parent=self,
        )
        if choice is None:
            return
        player = (
            filedialog.askopenfilename(parent=self, title=local(self, "Player executable"))
            if choice
            else ""
        )
        if choice and not player:
            return
        self._preferences = replace(self._preferences, player=str(player))
        self._save_preferences()

    def open_media(self, folder: bool) -> None:
        try:
            path = media_file(self._single_movie(), self.path)
            player = self._preferences.player
            if folder:
                path = path.parent
            elif not messagebox.askyesno(
                local(self, "Play Media"),
                local(self, "Open {path} with {player}?").format(
                    path=path, player=player or local(self, "the default player")
                ),
                parent=self,
            ):
                return
            if player and not folder:
                if not Path(player).is_absolute() or not Path(player).is_file():
                    raise ValueError("Choose an existing player executable.")
                subprocess.Popen([player, str(path.resolve())])
            else:
                open_with_default(path)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Media"), local_error(self, error), parent=self)

    def undo(self) -> None:
        if self._preferences.options.confirm_undo and not messagebox.askyesno(
            local(self, "Undo"), local(self, "Undo the last change?"), parent=self
        ):
            return
        try:
            self.service.undo()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not undo change"), local_error(self, error), parent=self
            )
            return
        self.refresh()
        self._report_catalog_action("Last change undone.")

    def redo(self) -> None:
        try:
            self.service.redo()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not redo change"), local_error(self, error), parent=self
            )
            return
        self.refresh()
        self._report_catalog_action("Last change reapplied.")

    def open_url(self) -> None:
        movie = self.selected()
        if movie is None:
            return
        try:
            url = movie_web_url(movie)
            opened = webbrowser.open(url)
            if not opened:
                raise OSError("no web browser accepted the movie URL")
        except (OSError, ValueError) as error:
            messagebox.showerror(
                local(self, "Could not open movie URL"), local_error(self, error), parent=self
            )

    def show_duplicates(self) -> None:
        groups = self.service.duplicates()
        if not groups:
            messagebox.showinfo(
                local(self, "Duplicate movies"),
                local(self, "No duplicate title/year groups found."),
                parent=self,
            )
            return
        lines = []
        for group in groups:
            lines.append(
                ", ".join(
                    f"#{movie.number} {shown_title(movie)}"
                    + (f" ({movie.year})" if movie.year else "")
                    for movie in group
                )
            )
        messagebox.showinfo(local(self, "Duplicate movies"), "\n".join(lines), parent=self)

    def check_for_updates(self) -> None:
        """Check release metadata off the Tk thread and offer a browser download."""
        if self._checking_updates or not gui_preferences.proxy_ready(self):
            return
        self._checking_updates = True
        parent = self.winfo_toplevel()
        result: Queue[updates.AvailableUpdate | updates.UpdateCheckError | None] = Queue()

        def request() -> None:
            try:
                result.put(
                    updates.check_for_update(
                        __version__, native_package=bool(getattr(sys, "frozen", False))
                    )
                )
            except updates.UpdateCheckError as error:
                result.put(error)

        def finish() -> None:
            try:
                update = result.get_nowait()
            except Empty:
                self.after(100, finish)
                return
            self._checking_updates = False
            title = local(parent, "AMC Python Updates")
            if isinstance(update, updates.UpdateCheckError):
                notice = local_error(parent, update)
                target = updates.RELEASES_URL
                prompt = "Open GitHub Releases in your browser?"
            elif update is not None:
                notice = local(parent, "AMC Python {version} is available.").format(
                    version=update.tag
                )
                target = update.download_url or update.release_url
                prompt = (
                    "Download the installer from GitHub in your browser?"
                    if update.download_url
                    else "Open the GitHub release for downloads and installation instructions?"
                )
            if update is None:
                messagebox.showinfo(
                    title,
                    local(parent, "No newer stable release is available for {version}.").format(
                        version=__version__
                    ),
                    parent=parent,
                )
                return
            else:
                if not messagebox.askyesno(
                    title, f"{notice}\n\n{local(parent, prompt)}", parent=parent
                ):
                    return
                try:
                    opened = webbrowser.open(target)
                except (OSError, webbrowser.Error):
                    opened = False
                if not opened:
                    messagebox.showwarning(
                        title,
                        local(parent, "Could not open your browser. Visit {target}").format(
                            target=target
                        ),
                        parent=parent,
                    )

        Thread(target=request, daemon=True).start()
        self.after(100, finish)

    def show_about(self) -> None:
        """Version, license, and a project link, matching upstream's own
        Help menu (`main.dfm`) — this port previously had neither a Help
        menu nor an About dialog anywhere in the desktop GUI."""
        dialog = tk.Toplevel(self)
        dialog.title("About AMC Python")
        dialog.transient(self.winfo_toplevel())
        ttk.Label(dialog, text="AMC Python", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 0)
        )
        ttk.Label(dialog, text=local(self, "Version {version}").format(version=__version__)).grid(
            row=1, column=0, sticky="w", padx=12
        )
        ttk.Label(
            dialog,
            text=local(self, "A portable Python port of Ant Movie Catalog."),
            wraplength=320,
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(4, 0))
        ttk.Label(dialog, text=local(self, "License: GPL-2.0-or-later")).grid(
            row=3, column=0, sticky="w", padx=12, pady=(8, 0)
        )
        link = ttk.Label(
            dialog,
            text="github.com/luisriverag/amc_python",
            foreground="blue",
            cursor="hand2",
            takefocus=True,
        )
        link.grid(row=4, column=0, sticky="w", padx=12, pady=(0, 12))
        # Show which control has the focus, as buttons do.
        link.bind("<FocusIn>", lambda _event: link.configure(relief="solid"))
        link.bind("<FocusOut>", lambda _event: link.configure(relief="flat"))
        for key in ("<Button-1>", "<Return>", "<space>"):
            link.bind(
                key, lambda _event: webbrowser.open("https://github.com/luisriverag/amc_python")
            )
        ttk.Button(
            dialog,
            text=local(self, "Component versions"),
            command=lambda: gui_commands.component_versions(dialog),
        ).grid(row=5, column=0, sticky="w", padx=12, pady=(0, 12))
        ttk.Button(
            dialog,
            text=local(self, "Help"),
            command=lambda: show_context_help(dialog, "About AMC Python"),
        ).grid(row=6, column=0, sticky="w", padx=12, pady=(0, 8))
        close = ttk.Button(dialog, text="Close", command=dialog.destroy)
        close.grid(row=5, column=0, sticky="e", padx=12, pady=(0, 12))
        make_modal(dialog, focus=close)

    def change_number(self) -> None:
        """Ask for the selected movie's new number, and offer to swap when it is taken."""
        movie = self.selected()
        if movie is None or not self.service.is_writable:
            return
        title = local(self, "Change Number")
        answer = gui_commands.ask_number(self, initialvalue=movie.number, current=movie.number)
        if not answer or answer[0] == movie.number:
            return
        try:
            if len(answer) == 3:
                self.service.change_number(movie.number, answer[0], displace_to=answer[2])
            else:
                number, shift = answer
                self.service.change_number(movie.number, number, swap=not shift, shift=shift)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, local_error(self, error), parent=self)
            return
        self._discard_untracked_selection()
        self.refresh()
        if self.table.exists(str(answer[0])):
            self._reveal_movie_row(str(answer[0]))

    def sort(self, field: str) -> None:
        reverse = self.sort_field == field and not self.sort_reverse
        try:
            if self.service.is_writable and not field.startswith("custom_"):
                self.service.sort(field, reverse=reverse)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not sort movies"), local_error(self, error), parent=self
            )
            return
        self.sort_field = field
        self.sort_reverse = reverse
        self._preferences = replace(
            self._preferences,
            movie_sort_field=field,
            movie_sort_reverse=reverse,
            movie_secondary_sort=(),
        )
        self._update_movie_sort_headings()
        self.refresh()
        self._save_preferences()


def set_app_icon(root: tk.Tk) -> None:
    """Apply the shared application mark to the desktop window."""
    icon = tk.PhotoImage(
        master=root, file=str(Path(__file__).with_name("assets") / "amc-python.png")
    )
    root.iconphoto(True, icon)


def _first_window(root: tk.Tk, path: Path) -> CatalogWindow:
    """Open the main window. A damaged catalog opens an empty one, with its backups."""
    try:
        return CatalogWindow(root, path)
    except _SERVICE_ERRORS as error:
        problem = error
    for child in dialog_children(root):
        child.destroy()
    window = CatalogWindow(root, unused_path(path))
    title = local(window, "Could not open catalog")
    root.after_idle(lambda: gui_backups.offer_backups(window, path, title, problem))
    return window


def run(path: Path) -> None:
    root = tk.Tk()
    try:
        from tkinterdnd2 import TkinterDnD

        root.TkdndVersion = TkinterDnD._require(root)  # type: ignore[attr-defined]
    except (ImportError, RuntimeError, tk.TclError):
        pass
    set_app_icon(root)
    root.title(f"AMC Python — {path.name}")
    root.minsize(760, 480)
    window = _first_window(root, path)
    if (
        path in (default_catalog_path(), default_catalog_path(default_preferences_path().parent))
        and not path.exists()
        and not window.preferences_path.exists()
    ):
        from .getting_started import welcome

        root.after_idle(lambda: welcome(window))
    root.mainloop()


def startup_catalog(default: Path) -> Path:
    return startup_path(load_preferences(default_preferences_path()), default)


def main(argv: list[str] | None = None) -> None:
    """Launch the installed desktop entry point."""
    parser = argparse.ArgumentParser(prog="amc-gui", description="AMC Python desktop")
    parser.add_argument(
        "catalog", nargs="?", type=Path, default=startup_catalog(default_catalog_path())
    )
    args = parser.parse_args(argv)
    run(args.catalog)
