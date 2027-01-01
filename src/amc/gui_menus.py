"""Menu bar, context menu, shortcuts and command states of the main window."""

from __future__ import annotations

import functools
import sys
import time
import tkinter as tk
import webbrowser
from collections.abc import Callable
from typing import TYPE_CHECKING

from . import gui_classic, gui_commands
from .gui_classic_menus import ClassicMenus
from .gui_common import movie_web_url
from .gui_extra_values import ExtraValuesDialog
from .gui_shortcuts import use_list_keys
from .preferences import ICON_THEMES, MOVIE_TABLE_COLUMNS
from .presentation import COLOR_TAGS as _COLOR_TAGS
from .translations import local
from .updates import GUIDE_URL

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _bind_shortcuts(self: CatalogWindow) -> None:
    """Bind the keys that nobody can change. gui_shortcuts binds the others."""
    self.search_entry.bind("<FocusOut>", lambda _: self._remember_search())
    self.search_entry.bind("<Return>", lambda _: self._find_result(1))
    self._bind_results(self.table)
    self._bind_results(self.thumbnail_canvas)
    self.table.bind("<KeyPress>", self._type_title)


def _bind_results(self: CatalogWindow, widget: tk.Widget) -> None:
    """Add the keys of the movie list to a widget that shows movies."""
    use_list_keys(self, widget)
    for sequence, index in (("<Home>", 0), ("<End>", -1)):
        widget.bind(sequence, functools.partial(_go_to_edge, self, index))


def _go_to_edge(self: CatalogWindow, index: int, _event: tk.Event) -> str:
    self._edge(index)
    return "break"


def _edge(self: CatalogWindow, index: int) -> None:
    rows = self.table.get_children()
    if rows:
        self._reveal_movie_row(rows[index])


def _type_title(self: CatalogWindow, event: tk.Event) -> str | None:
    if int(event.state) & (4 | 8 | 64) or not event.char.isprintable() or not event.char:
        return None
    now = time.monotonic()
    self._typed = (self._typed if now - self._typed_at < 1 else "") + event.char.casefold()
    self._typed_at = now
    for row in self.table.get_children():
        if self.table.set(row, "title").casefold().startswith(self._typed):
            self._reveal_movie_row(row)
            break
    return "break"


def _selection_menu(self: CatalogWindow, menu: tk.Menu) -> None:
    for label, mode in (
        ("Select All", "all"),
        ("Select None", "none"),
        ("Invert Selection", "invert"),
        ("Select Checked", "checked"),
        ("Select Unchecked", "unchecked"),
    ):
        menu.add_command(
            label=label,
            command=functools.partial(self.select_results, mode),
        )
    self._add_tracked_menu_command(
        menu, "Select Whole Group", "Select Whole Group", lambda: self.select_results("group")
    )
    for label, value in (("Check All Results", True), ("Uncheck All Results", False)):
        self._add_tracked_menu_command(
            menu, label, label, functools.partial(self._check_results, value)
        )
    menu.add_separator()
    from .review import paste_fields_window

    for label, fn in (
        ("Copy Movies", self.copy_movies),
        ("Cut Movies", self.cut_movies),
        ("Paste Movies", self.paste_movies),
        ("Paste Selected Fields...", lambda: paste_fields_window(self)),
        ("Duplicate Movies", self.duplicate_movies),
        ("Edit Selected Movies...", self.edit_selection),
    ):
        self._add_tracked_menu_command(menu, label, label, fn)

    if sys.platform == "win32":
        from .movie_clipboard import exchange

        menu.add_checkbutton(
            label=local(self, "Share single movie copies with AMC 4.2 this session"),
            variable=self._share_movie,
            command=self.update_action_states,
        )
        for caption, copy in (("Copy for AMC 4.2", True), ("Paste from AMC 4.2...", False)):
            self._add_tracked_menu_command(
                menu, caption, caption, functools.partial(exchange, self, copy=copy)
            )


def _file_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    add_tracked = self._add_tracked_menu_command
    from .getting_started import assistant, welcome
    from .gui_database import DatabaseImport
    from .gui_transfer import import_wizard

    file_menu = tk.Menu(menubar, tearoff=False)
    file_menu.add_command(label="Get started...", command=lambda: welcome(self))
    file_menu.add_command(label="New Catalog...", command=self.new_catalog)
    file_menu.add_command(label="Open Catalog...", command=self.open_catalog)
    self.recent_catalog_menu = tk.Menu(file_menu, tearoff=False)
    file_menu.add_cascade(label="Recent Catalogs", menu=self.recent_catalog_menu)
    self._refresh_recent_catalogs()
    file_menu.add_command(label="Reload", command=self.reload_catalog)
    add_tracked(file_menu, "Save", "Save", lambda: gui_commands.save_catalog(self))
    file_menu.add_command(label="Save As...", command=self.save_as)
    file_menu.add_command(label="Catalog Properties...", command=self.edit_catalog_properties)
    add_tracked(file_menu, "Default Values", "Default Values...", self.edit_new_record_defaults)
    add_tracked(
        file_menu,
        "Custom Field Definitions...",
        "Custom Field Definitions",
        self.edit_custom_field_definitions,
    )
    add_tracked(
        file_menu, "Add Custom Field...", "Add Custom Field", self.add_custom_field_definition
    )
    file_menu.add_separator()
    file_menu.add_command(label="Migrate an AMC collection...", command=lambda: assistant(self))
    add_tracked(file_menu, "Import wizard...", "Import", lambda: import_wizard(self))
    add_tracked(file_menu, "Import Catalog...", "Import", self.import_catalog)
    add_tracked(file_menu, "Import DVD Profiler, GCstar or NFO...", "Import", self.import_external)

    def import_database() -> None:
        DatabaseImport(self)

    add_tracked(file_menu, "Import Database...", "Import", import_database)
    add_tracked(file_menu, "Import Jellyfin...", "Import", self.import_jellyfin)
    add_tracked(file_menu, "Import Media...", "Import Media", self.import_media)
    file_menu.add_separator()
    file_menu.add_command(label="HTML Template Editor...", command=self.edit_html_template)
    file_menu.add_command(label="Print Preview...", command=self.print_preview)
    file_menu.add_command(label="Recover from Snapshot...", command=self.recover_snapshot)
    file_menu.add_command(label="Export...", command=self.export_catalog)
    file_menu.add_command(label="Export HTML Template...", command=self.export_html_template_dialog)
    file_menu.add_separator()
    file_menu.add_command(label="Backups...", command=self.open_backups)
    file_menu.add_command(label="Backup...", command=self.backup_catalog)
    from .portable import migration_wizard

    file_menu.add_command(label="Portable Collection...", command=lambda: migration_wizard(self))
    add_tracked(file_menu, "Restore...", "Restore", self.restore_catalog)
    file_menu.add_separator()
    file_menu.add_command(label="Preferences...", command=self.open_preferences)
    file_menu.add_separator()
    file_menu.add_command(label="Exit", command=self._on_close)
    return file_menu


def _edit_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    add_action = self._add_menu_action
    add_tracked = self._add_tracked_menu_command
    edit_menu = tk.Menu(menubar, tearoff=False)
    add_action(edit_menu, "Add Movie", "Add")
    add_action(edit_menu, "Edit Movie", "Edit")
    add_action(edit_menu, "Remove Movie", "Remove")
    edit_menu.add_separator()
    add_action(edit_menu, "Undo", "Undo")
    add_action(edit_menu, "Redo", "Redo")
    edit_menu.add_separator()
    add_action(edit_menu, "Toggle Checked", "Toggle Checked")
    add_tracked(
        edit_menu,
        "Check Selection",
        "Check Selection",
        functools.partial(self.set_selection_checked, True),
    )
    add_tracked(
        edit_menu,
        "Uncheck Selection",
        "Uncheck Selection",
        functools.partial(self.set_selection_checked, False),
    )
    self._selection_menu(edit_menu)
    edit_menu.add_checkbutton(
        label="Show results only", variable=self.results_only, command=self.refresh
    )
    edit_menu.add_command(label="Find Next", command=lambda: self._find_result(1))
    edit_menu.add_command(label="Find Previous", command=lambda: self._find_result(-1))
    edit_menu.add_separator()
    edit_menu.add_command(label="Find", command=self.focus_search)
    edit_menu.add_command(label="Clear Search", command=self.clear_search)
    self._search_menu = tk.Menu(edit_menu, tearoff=False, postcommand=self._list_filters)
    edit_menu.add_cascade(label="Saved Filters and History", menu=self._search_menu)
    return edit_menu


def _movie_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    add_action = self._add_menu_action
    movie_menu = tk.Menu(menubar, tearoff=False)
    movie_menu.add_command(label="Previous Movie", command=self.select_previous)
    movie_menu.add_command(label="Next Movie", command=self.select_next)
    movie_menu.add_command(label="Go to Movie Number...", command=self.go_to_movie_number)
    movie_menu.add_command(label="Random Movie", command=self.select_random_movie)
    color_menu = tk.Menu(movie_menu, tearoff=False)
    for value, (label, _) in enumerate(_COLOR_TAGS):
        color_menu.add_command(
            label=label, command=functools.partial(self.set_selection_color_tag, value)
        )
    movie_menu.add_cascade(label="Color Tag", menu=color_menu)
    movie_menu.add_separator()
    add_action(movie_menu, "Loan Out...", "Loan Out")
    add_action(movie_menu, "Loan In", "Loan In")
    movie_menu.add_command(label="Loans...", command=self.manage_loans)
    movie_menu.add_command(label="Loan History...", command=self.show_loan_history)
    movie_menu.add_command(label="Extra Values...", command=lambda: ExtraValuesDialog(self))
    movie_menu.add_separator()
    add_action(movie_menu, "Set Pictures...", "Set Pictures")
    add_action(movie_menu, "Assign Pictures...", "Assign Pictures")
    add_action(movie_menu, "Clear Pictures", "Clear Pictures")
    movie_menu.add_separator()
    add_action(movie_menu, "Open URL", "Open URL")
    self._add_site_menu(movie_menu)
    self._link_commands(movie_menu)
    self._add_tracked_menu_command(
        movie_menu, "Export Artwork...", "Export Artwork", self.export_artwork
    )
    movie_menu.add_command(label="Choose Player...", command=self.choose_player)
    self._add_tracked_menu_command(movie_menu, "Export NFO...", "Export NFO", self.export_nfo)
    self._add_tracked_menu_command(
        movie_menu, "Play Media...", "Play Media", lambda: self.open_media(False)
    )
    self._add_tracked_menu_command(
        movie_menu, "Show Media Folder", "Show Media Folder", lambda: self.open_media(True)
    )
    pictures = tk.Menu(movie_menu, tearoff=False)
    movie_menu.add_cascade(label="Picture", menu=pictures)
    self.picture_menu = pictures
    pictures.add_checkbutton(
        label="Show Picture",
        variable=self.picture_visible,
        command=lambda: gui_commands.toggle_picture(self),
    )
    pictures.add_checkbutton(
        label="Undock Picture",
        variable=self.undocked,
        command=lambda: gui_commands.float_picture(self),
    )
    for label, callback in (
        ("View Picture...", self.view_picture),
        ("Copy Picture", self.copy_picture),
        ("Paste Picture", self.paste_picture),
        ("Paste System Image", lambda: self.paste_picture(system=True)),
        ("Repair Missing Links...", self.repair_links),
        ("Manage Pictures...", self.manage_pictures),
        ("Export Pictures...", self.export_pictures),
    ):
        self._add_tracked_menu_command(pictures, label, label, callback)
    movie_menu.add_separator()
    add_action(movie_menu, "Update from IMDb...", "Update from IMDb")
    self._add_tracked_menu_command(
        movie_menu,
        "Get Information from Script...",
        "Get Information",
        lambda: gui_commands.get_information(self),
    )
    movie_menu.add_command(label="AMC Script Manager...", command=self.run_catalog_script)
    movie_menu.add_separator()
    self._add_tracked_menu_command(movie_menu, "Change Number", "Change Number", self.change_number)
    add_action(movie_menu, "Renumber", "Renumber")
    return movie_menu


def _tools_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    from .gui_sync import sync_window
    from .review import (
        clean_window,
        collection_window,
        compare_window,
        duplicate_window,
        health_window,
        insights_window,
        media_window,
        script_sources_window,
    )

    tools_menu = tk.Menu(menubar, tearoff=False)
    # Maintenance commands share the selection and Undo history.
    tools_menu.add_command(label="Statistics...", command=self.show_statistics)
    tools_menu.add_command(label="Collection Insights...", command=lambda: insights_window(self))
    tools_menu.add_command(label="Rescan Media...", command=lambda: media_window(self))
    tools_menu.add_command(label="Smart Collections...", command=lambda: collection_window(self))

    tools_menu.add_command(label="Script Sources...", command=lambda: script_sources_window(self))

    tools_menu.add_command(
        label="Selective Rollback...", command=lambda: compare_window(self, True)
    )
    tools_menu.add_command(
        label="Sync from Catalog...", command=lambda: compare_window(self, False)
    )
    tools_menu.add_command(label="Three-Way Sync...", command=lambda: sync_window(self))
    tools_menu.add_command(label="Clean Selection...", command=lambda: clean_window(self))

    tools_menu.add_command(label="Duplicates...", command=self.show_duplicates)
    tools_menu.add_command(label="Review Duplicates...", command=lambda: duplicate_window(self))
    tools_menu.add_command(label="Catalog Health...", command=lambda: health_window(self))
    tools_menu.add_separator()
    tools_menu.add_command(
        label="Choose HTML Preview Template...", command=self.choose_html_preview_template
    )
    tools_menu.add_command(label="Use Built-in Movie Card", command=self.use_builtin_html_template)
    return tools_menu


def _view_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    view_menu = tk.Menu(menubar, tearoff=False)
    columns_menu = tk.Menu(view_menu, tearoff=False)
    for name, label, _ in MOVIE_TABLE_COLUMNS:
        if name != "title":
            columns_menu.add_checkbutton(
                label=label,
                variable=self.movie_column_visible[name],
                command=self._movie_columns_changed,
            )
    view_menu.add_cascade(label="Movie Columns", menu=columns_menu)
    self._show_custom = tk.BooleanVar(self, value=False)
    view_menu.add_checkbutton(
        label="Show Custom Fields",
        variable=self._show_custom,
        command=self._toggle_custom_columns,
    )
    view_menu.add_command(label="Fit Columns to Contents", command=self._fit_columns)
    view_menu.add_command(label="Arrange Movie Columns...", command=self._arrange_movie_columns)
    view_menu.add_command(label="Sort Movies...", command=self._sort_movies_dialog)
    groups_menu = tk.Menu(view_menu, tearoff=False)
    view_menu.add_cascade(label="Groups", menu=groups_menu)
    groups_menu.add_command(label="Group Options...", command=self.open_group_options)
    for label, opened in (("Open All Groups", True), ("Close All Groups", False)):
        groups_menu.add_command(
            label=label, command=functools.partial(self.open_movie_groups, opened)
        )
    view_menu.add_command(label="Grid Settings...", command=self._grid_settings_dialog)
    view_menu.add_command(
        label="Edit Preview Template...", command=lambda: self.edit_html_template(current=True)
    )
    view_menu.add_command(label="Classic AMC...", command=lambda: gui_classic.choose(self))
    view_menu.add_command(label="Customize Toolbars...", command=self._customize_toolbars)
    icon_menu = tk.Menu(view_menu, tearoff=False)
    for theme in ICON_THEMES:
        icon_menu.add_radiobutton(
            label=theme, value=theme, variable=self.icon_theme, command=self._change_icon_theme
        )
    view_menu.add_cascade(label="Toolbar Icon Theme", menu=icon_menu)
    view_menu.add_checkbutton(
        label="Show File Toolbar",
        variable=self.show_file_toolbar,
        command=self._toggle_file_toolbar,
    )
    for label, variable in (
        ("Show Movie Toolbar", self.show_movie_toolbar),
        ("Show Picture Toolbar", self.show_picture_toolbar),
        ("Show Extras Toolbar", self.show_extras_toolbar),
        ("Show Status Bar", self.show_status_bar),
    ):
        view_menu.add_checkbutton(
            label=label, variable=variable, command=self._toolbar_visibility_changed
        )
    view_menu.add_separator()
    view_menu.add_checkbutton(
        label="Stretch List",
        variable=self.stretched,
        command=lambda: gui_commands.stretch_list(self),
    )
    view_menu.add_command(
        label="Give Movie List More Space", command=lambda: self._resize_catalog_list(1)
    )
    view_menu.add_command(
        label="Give Preview More Space", command=lambda: self._resize_catalog_list(-1)
    )
    from .workspace import customize, recent, workspace

    view_menu.add_command(label="Customize Workspace...", command=lambda: customize(self))
    view_menu.add_command(label="Save Workspace...", command=lambda: workspace(self, True))
    view_menu.add_command(label="Load Workspace...", command=lambda: workspace(self, False))
    view_menu.add_command(label="Reset catalog layout", command=self._reset_catalog_layout)
    view_menu.add_command(label="Recently Edited...", command=lambda: recent(self))
    self.quick_menu = tk.Menu(view_menu, tearoff=False)
    view_menu.add_cascade(label="Quick Commands", menu=self.quick_menu)
    self._resize_menu_indices = (
        view_menu.index("Give Movie List More Space"),
        view_menu.index("Give Preview More Space"),
    )
    self.view_menu = view_menu
    return view_menu


def _help_menu(self: CatalogWindow, menubar: tk.Menu) -> tk.Menu:
    help_menu = tk.Menu(menubar, tearoff=False)
    from .accessibility import legacy_reference, palette

    help_menu.add_command(label="Find a Command...", command=lambda: palette(self))
    help_menu.add_command(label="Where is this feature?", command=lambda: legacy_reference(self))
    help_menu.add_command(label="User Guide", command=lambda: webbrowser.open(GUIDE_URL))
    help_menu.add_command(label="Check for Updates...", command=self.check_for_updates)
    help_menu.add_command(label="About AMC Python...", command=self.show_about)
    return help_menu


def _build_menu_bar(self: CatalogWindow, master: tk.Tk) -> None:
    """Group every action into a standard File/Edit/Movie/Tools menu bar.

    Before this, every action (24 of them) was a flat, ungrouped toolbar
    button row with no menu bar at all. Every entry here calls the same
    method the toolbar buttons and keyboard shortcuts already use — for
    actions backed by `action_buttons`, through `invoke_action` so a
    menu click respects the same disabled state a toolbar click would.
    `_menu_entries` records each such entry's `(menu, index)` pairs —
    a name can back more than one entry now that the right-click
    context menu (`_build_context_menu`) tracks some of the same
    action names — so `update_action_states` can gray them all out
    the same way it already grays out `action_buttons`.
    """
    self._menu_entries = {}
    menubar = tk.Menu(master, tearoff=False)

    for label, build in (
        ("File", _file_menu),
        ("Edit", _edit_menu),
        ("Movie", _movie_menu),
        ("Tools", _tools_menu),
        ("View", _view_menu),
        ("Help", _help_menu),
    ):
        menu = build(self, menubar)
        menubar.add_cascade(label=label, menu=menu)
    if self.classic:
        self.classic_menus = ClassicMenus(self, menubar)
        menubar = self.classic_menus.bar
    master.config(menu=menubar)
    self.menubar = menubar


def _add_menu_action(self: CatalogWindow, menu: tk.Menu, label: str, name: str) -> None:
    """Add a menu entry that invokes an `action_buttons` action, tracked
    for `update_action_states` under `name` alongside any other menu
    (menu bar, context menu) that already tracks the same name."""
    menu.add_command(
        label=label,
        command=lambda: self.invoke_action(name),
    )
    end_index = menu.index("end")
    assert end_index is not None  # add_command above always adds an entry
    self._menu_entries.setdefault(name, []).append((menu, end_index))


def _add_tracked_menu_command(
    self: CatalogWindow,
    menu: tk.Menu,
    label: str,
    name: str,
    command: Callable[[], None],
) -> None:
    """Like `_add_menu_action`, but for a command not in `action_buttons`
    (e.g. Import/Import Media/Restore, which have no toolbar button)."""
    menu.add_command(label=label, command=command)
    end_index = menu.index("end")
    assert end_index is not None  # add_command above always adds an entry
    self._menu_entries.setdefault(name, []).append((menu, end_index))


def _link_commands(self: CatalogWindow, menu: tk.Menu) -> None:
    self._add_tracked_menu_command(
        menu,
        "Choose Linked File...",
        "Choose Linked File",
        lambda: gui_commands.link_action(self, browse=True),
    )
    self._add_tracked_menu_command(
        menu,
        "Open Linked Folder",
        "Open Folder",
        lambda: gui_commands.link_action(self, browse=False),
    )
    self._add_tracked_menu_command(menu, "Copy URL", "Copy URL", lambda: self.copy_link(False))
    self._add_tracked_menu_command(
        menu, "Copy File Path", "Copy File Path", lambda: self.copy_link(True)
    )


def _build_context_menu(self: CatalogWindow) -> None:
    """Right-click the movie table for a selection-aware context menu.

    Mirrors the most commonly needed Edit/Movie menu entries rather than
    duplicating all of them, and shares their `_menu_entries` tracking —
    so e.g. Remove Movie is grayed out here in lockstep with the toolbar
    button and the Edit menu entry, not just one of them.
    """
    menu = tk.Menu(self, tearoff=False)
    if self.classic_menus:
        self.classic_menus.popup(menu)
    else:
        self._add_menu_action(menu, "Add Movie", "Add")
        self._add_menu_action(menu, "Edit Movie", "Edit")
        self._add_menu_action(menu, "Remove Movie", "Remove")
        menu.add_separator()
        self._add_menu_action(menu, "Toggle Checked", "Toggle Checked")
        menu.add_separator()
        self._add_menu_action(menu, "Loan Out...", "Loan Out")
        self._add_menu_action(menu, "Loan In", "Loan In")
        menu.add_separator()
        self._add_menu_action(menu, "Open URL", "Open URL")
        self._add_site_menu(menu)
        self._link_commands(menu)
        menu.add_separator()
        self._add_tracked_menu_command(menu, "Paste Picture", "Paste Picture", self.paste_picture)
        self._add_tracked_menu_command(
            menu,
            "Paste System Image",
            "Paste System Image",
            lambda: self.paste_picture(system=True),
        )
        self._add_tracked_menu_command(
            menu,
            "Get Information from Script...",
            "Get Information",
            lambda: gui_commands.get_information(self),
        )
        menu.add_separator()
        self._selection_menu(menu)
    self.context_menu = menu
    self.table.bind("<Button-3>", self._show_context_menu)

    def popup(event: tk.Event) -> str:
        table = self.table
        row = table.focus()
        x = y = 4
        if row and table.exists(row):
            table.see(row)
            if box := table.bbox(row):
                x, y = box[0] + 5, box[1] + box[3]
        try:
            menu.tk_popup(table.winfo_rootx() + x, table.winfo_rooty() + y)
        finally:
            menu.grab_release()
        return "break"

    self.table.bind("<Shift-F10>", popup)
    self.table.bind("<Menu>", popup)


def _show_context_menu(self: CatalogWindow, event: tk.Event) -> str | None:
    """Select the right-clicked row (if it isn't already selected) and
    pop up the context menu there, matching common file-manager UX."""
    row = self.table.identify_row(event.y)
    if (
        row
        and self.table.tag_checkboxes
        and self.service.is_writable
        and self.table.identify_region(event.x, event.y) == "cell"
        and self._column_at(event.x) == "checked"
    ):
        return self.cycle_checkbox_color(int(row))
    if row and row not in self.table.selection():
        self.table.selection_set(row)
        self.table.focus(row)
        self.selection_changed()
    try:
        self.context_menu.tk_popup(event.x_root, event.y_root)
    finally:
        self.context_menu.grab_release()
    return None


def invoke_action(self: CatalogWindow, name: str) -> str:
    """Invoke a toolbar action while respecting its disabled state."""
    self.action_buttons[name].invoke()
    return "break"


def update_action_states(self: CatalogWindow) -> None:
    """Disable actions that cannot succeed in the current GUI state."""
    movies = self.selected_movies()
    selected = len(movies)
    writable = self.service.is_writable
    can_open_url = False
    if selected == 1:
        try:
            movie_web_url(movies[0])
        except ValueError:
            pass
        else:
            can_open_url = True
    selection_actions = {
        "Edit": selected == 1 and writable,
        "Remove": selected > 0 and writable,
        "Loan Out": selected > 0 and writable,
        "Loan In": selected > 0 and all(movie.borrower for movie in movies) and writable,
        "Toggle Checked": selected > 0 and writable,
        "Set Pictures": selected > 0 and writable,
        "Assign Pictures": selected > 0 and writable,
        "Clear Pictures": selected > 0 and writable,
        "Open URL": can_open_url,
        "Update from IMDb": selected == 1 and writable,
    }
    for name, enabled in selection_actions.items():
        self._set_action_state(name, enabled)
    self._set_action_state("Add", writable)
    self._set_menu_state("Check Selection", writable and any(not movie.checked for movie in movies))
    self._set_menu_state("Uncheck Selection", writable and any(movie.checked for movie in movies))
    single = movies[0] if selected == 1 else None
    for label, allowed in (
        ("Save", writable),
        ("Choose Linked File", single is not None and writable),
        ("Open Folder", bool(single and single.url.strip() and "://" not in single.url)),
        ("Get Information", writable or bool(selected)),
        ("Custom Field Definitions", writable),
    ):
        self._set_menu_state(label, allowed)
        button = getattr(self, "_toolbar_controls", {}).get("File", {}).get(label)
        if button is not None:
            button.configure(state="normal" if allowed else "disabled")
    self._set_menu_state("Export NFO", selected == 1)
    self._set_menu_state("Copy URL", bool(single and single.url.strip()))
    for label in ("Copy File Path", "Play Media", "Show Media Folder"):
        self._set_menu_state(label, bool(single and single.file_path.strip()))
    for label in ("Copy Picture", "View Picture...", "Export Artwork"):
        self._set_menu_state(
            label,
            bool(single and (single.picture or single.extras.get("native_picture_base64"))),
        )
    self._set_menu_state(
        "Paste Picture",
        writable and selected == 1 and bool(getattr(self, "_picture_clipboard", None)),
    )
    self._set_menu_state("Paste System Image", writable and selected == 1)
    self._set_menu_state("Repair Missing Links...", writable)
    self._set_menu_state("Manage Pictures...", writable)
    if sys.platform == "win32":
        self._set_menu_state("Copy for AMC 4.2", bool(selected))
        self._set_menu_state("Paste from AMC 4.2...", writable and bool(selected))
    for command, enabled in (
        ("Copy Movies", bool(selected)),
        ("Paste Movies", writable and bool(getattr(self, "_clipboard", []))),
        (
            "Paste Selected Fields...",
            writable
            and bool(selected)
            and (
                len(getattr(self, "_clipboard", [])) == 1
                or (sys.platform == "win32" and self._share_movie.get())
            ),
        ),
    ):
        control = getattr(self, "_toolbar_controls", {}).get("Movie", {}).get(command.rstrip("."))
        if control is not None:
            control.configure(state="normal" if enabled else "disabled")
        self._set_menu_state(command, enabled)
    self._set_menu_state("Select Whole Group", bool(self.table.group_rows()))
    for name in ("Cut Movies", "Duplicate Movies", "Edit Selected Movies..."):
        self._set_menu_state(name, writable and bool(selected))
    for name in ("Check All Results", "Uncheck All Results"):
        self._set_menu_state(name, writable and bool(self.table.get_children()))
    self._set_menu_state("Import", writable)
    self._set_menu_state("Import Media", writable)
    self._set_menu_state("Restore", writable)
    self._set_menu_state("Add Custom Field", writable)
    if "Custom Field Definitions" in getattr(self, "_menu_entries", {}):
        self._set_menu_state("Custom Field Definitions", writable)
    self.import_button.configure(state="normal" if writable else "disabled")
    self.import_media_button.configure(state="normal" if writable else "disabled")
    self.restore_button.configure(state="normal" if writable else "disabled")
    self._set_menu_state("Default Values", writable)
    self._set_menu_state("Change Number", writable and selected == 1)
    self._set_menu_state("From files", writable and selected == 1)
    self._set_action_state("Renumber", writable and len(self.service.catalog) > 0)
    self._set_action_state("Undo", writable and self.service.can_undo)
    self._set_action_state("Redo", writable and self.service.can_redo)
    if bar := getattr(self, "classic_bar", None):
        bar.update_state()


def _set_action_state(self: CatalogWindow, name: str, enabled: bool) -> None:
    """Enable/disable a toolbar button and its matching menu entry together."""
    self.action_buttons[name].configure(state="normal" if enabled else "disabled")
    self._set_menu_state(name, enabled)


def _set_menu_state(self: CatalogWindow, name: str, enabled: bool) -> None:
    # getattr, not self._menu_entries directly: headless tests build a
    # CatalogWindow via object.__new__ and never run __init__/
    # _build_menu_bar, so there is no menu bar (or _menu_entries) to sync.
    for menu, index in getattr(self, "_menu_entries", {}).get(name, []):
        menu.entryconfigure(index, state="normal" if enabled else "disabled")
