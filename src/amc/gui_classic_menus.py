"""AMC 4.2 main menu and movie popup, sharing the regular commands and shortcut IDs."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from typing import TYPE_CHECKING

from . import gui_commands, gui_media_import
from .grouping import GROUP_FORMATS, GROUP_ROUNDINGS
from .gui_sort import sort_fields
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

Entry = tuple[tk.Menu, int]


def _branch(parent: tk.Menu, label: str, underline: int = -1) -> tk.Menu:
    child = tk.Menu(parent, tearoff=False)
    text = label.replace("&", "")
    parent.add_cascade(
        label=text, menu=child, underline=underline if underline >= 0 else label.find("&")
    )
    return child


def _indices(menu: tk.Menu) -> range:
    last = menu.index("end")
    return range(last + 1 if last is not None else 0)


class ClassicMenus:
    """Rearrange standard commands once, before translation and key assignment.

    The regular menu retains ownership of callbacks. Each visible copy uses the
    same Tcl command and Tk variable. Keep its original ID even when a caption
    or a parent changes, so custom shortcuts survive switching workspaces.
    """

    def __init__(self, window: CatalogWindow, source: tk.Menu) -> None:
        self.window = w = window
        self.ids: dict[Entry, str] = {}
        self.paths: dict[str, str] = {}
        self.fixed_commands: set[tk.Menu] = set()
        self.used: set[str] = set()
        self.originals: dict[str, Entry] = {}
        self.tracked = {pair: name for name, entries in w._menu_entries.items() for pair in entries}
        self._index(source, "")
        self.descending = tk.BooleanVar(w, w.sort_reverse)
        self.field = tk.StringVar(w, w.sort_field or "")
        self.template = tk.StringVar(w, w.html_preview_template)
        self.format = tk.StringVar(w, w._preferences.group_options.format)
        self.rounding = tk.StringVar(w, w._preferences.group_options.rounding)
        self.bar = tk.Menu(source.master, tearoff=False)
        file = _branch(self.bar, "&File")
        self.movie_menu = _branch(self.bar, "&Movie")
        display = _branch(self.bar, "&Display")
        tools = _branch(self.bar, "&Tools")
        help_menu = _branch(self.bar, "&Help")

        self._movie(self.movie_menu)
        self._display(display)
        self._tools(tools)
        self._file(file)
        self._help(help_menu)
        self._remaining(_branch(self.movie_menu, "Edit"), "Edit")
        self._remaining(_branch(self.movie_menu, "More"), "Movie")
        self._remaining(_branch(tools, "More"), "Tools")
        self._remaining(_branch(display, "Workspace"), "View")
        self._remaining(help_menu, "Help")
        w.view_menu = display

    def _index(self, menu: tk.Menu, prefix: str) -> None:
        for i in _indices(menu):
            if menu.type(i) == "separator":
                continue
            path = prefix + str(menu.entrycget(i, "label")).rstrip(".…")
            self.originals[path] = menu, i
            if menu.type(i) == "cascade":
                child = menu.nametowidget(menu.entrycget(i, "menu"))
                if not child.cget("postcommand") and child is not self.window.recent_catalog_menu:
                    self._index(child, path + "/")

    def _use(self, dest: tk.Menu, path: str, caption: str = "", underline: int = -1) -> None:
        w = self.window
        src, i = self.originals[path]
        self.used.add(path)
        kind = src.type(i)
        label = caption or str(src.entrycget(i, "label"))
        if kind == "cascade":
            branch = _branch(dest, label, underline)
            old = src.nametowidget(src.entrycget(i, "menu"))
            if old is w.quick_menu:
                w.quick_menu = branch
            elif old is w.recent_catalog_menu:
                w.recent_catalog_menu = branch
                w._refresh_recent_catalogs()
            elif old is w._search_menu:
                w._search_menu = branch
                branch.configure(postcommand=w._list_filters)
            elif path == "Movie/Search on the Web":
                branch.configure(postcommand=lambda: w._fill_site_menu(branch))
            else:
                self._remaining(branch, path)
            return
        attrs = {"command": src.entrycget(i, "command")}
        if kind in {"checkbutton", "radiobutton"}:
            attrs["variable"] = src.entrycget(i, "variable")
        if kind == "radiobutton":
            attrs["value"] = src.entrycget(i, "value")
        dest.add(
            kind,
            label=label.replace("&", ""),
            underline=underline if underline >= 0 else label.find("&"),
            **attrs,
        )
        index = dest.index("end")
        assert index is not None
        self.ids[dest, index] = path
        if key := self.tracked.get((src, i)):
            w._menu_entries[key].append((dest, index))

    def _remaining(self, dest: tk.Menu, parent: str) -> None:
        for name in self.originals:
            if name.rpartition("/")[0] == parent and name not in self.used:
                self._use(dest, name)

    def _file(self, menu: tk.Menu) -> None:
        self._use(menu, "File/New Catalog", "&New")
        self._use(menu, "File/Open Catalog", "&Open...")
        self._use(menu, "File/Save", "&Save")
        self._use(menu, "File/Save As", "Save as...", 5)
        menu.add_separator()
        self._use(menu, "File/Print Preview", "&Print...")
        self._use(menu, "File/Import wizard", "&Import...")
        self._use(menu, "File/Export", "&Export...")
        self._use(menu, "File/Catalog Properties", "P&roperties...")
        menu.add_separator()
        self._use(menu, "File/Recent Catalogs")
        self.used.add("File/Exit")
        self._remaining(_branch(menu, "More"), "File")
        menu.add_separator()
        self._use(menu, "File/Exit", "E&xit")

    def _lookup(self, menu: tk.Menu) -> tk.Menu:
        w = self.window
        branch = _branch(menu, "&Get information")

        def fill() -> None:
            if movie := w.selected():
                gui_media_import.fill_from_file(w, movie.number)

        w._add_tracked_menu_command(branch, "From files...", "From files", fill)
        self.ids[branch, 0] = "Movie/Get information/From files"
        self._use(
            branch, "Movie/Get Information from Script", "From internet using a script...", 22
        )
        self._use(branch, "Movie/Update from IMDb")
        return branch

    def _movie(self, menu: tk.Menu) -> None:
        w = self.window
        self._use(menu, "Edit/Add Movie", "&Add...")
        self._use(menu, "Edit/Remove Movie", "&Delete")
        self._use(menu, "Edit/Find", "&Find...")
        self._use(menu, "Movie/Random Movie", "&Random")
        menu.add_separator()
        self._use(menu, "Movie/Change Number", "Change number...", 7)
        pictures = w.picture_menu = _branch(menu, "P&icture")
        self.used.add("Movie/Picture")
        self._use(pictures, "Movie/Picture/Show Picture")
        self._use(pictures, "Movie/Picture/Undock Picture")
        pictures.add_separator()
        self._use(pictures, "Movie/Set Pictures", "&Select...")
        self._use(pictures, "Movie/Export Artwork", "Save as...")
        self._use(pictures, "Movie/Picture/Copy Picture", "Copy")
        self._use(pictures, "Movie/Picture/Paste Picture", "Paste")
        self._use(pictures, "Movie/Clear Pictures", "Delete")
        self._use(pictures, "Movie/Assign Pictures")
        self._use(pictures, "Movie/Picture/Manage Pictures")
        self._remaining(pictures, "Movie/Picture")
        assert w.extras_dock is not None
        menu.add_checkbutton(
            label="Display extras",
            underline=8,
            variable=w.extras_dock.visible,
            command=w.extras_dock.toggle,
        )
        url = _branch(menu, "&URL")
        self._use(url, "Movie/Open URL")
        self._use(url, "Movie/Open Linked Folder", "Open Folder")
        self._use(url, "Movie/Copy URL")
        self._use(url, "Movie/Choose Linked File", "Browse...")
        path = _branch(menu, "&File Path")
        self._use(path, "Movie/Play Media", "Open File")
        self._use(path, "Movie/Show Media Folder", "Open Folder")
        self._use(path, "Movie/Copy File Path")
        w._add_tracked_menu_command(
            path,
            "Browse...",
            "Choose Linked File",
            lambda: gui_commands.link_action(w, browse=True, file_path=True),
        )
        self.lookup_menu = self._lookup(menu)
        self._use(menu, "Movie/Search on the Web", "&Search on internet")
        menu.add_separator()
        self._use(menu, "Edit/Copy Movies", "&Copy")
        self._use(menu, "Edit/Paste Movies", "&Paste")
        self._use(menu, "Edit/Undo", "&Undo changes")

    def _tools(self, menu: tk.Menu) -> None:
        self._use(menu, "File/Custom Field Definitions", "Manage fields...", 7)
        self._use(menu, "Movie/Picture/Manage Pictures")
        self._use(menu, "Movie/AMC Script Manager", "S&cripting...")
        self._use(menu, "Movie/Renumber", "&Renumber...")
        self._use(menu, "Movie/Loans", "&Loans...")
        self._use(menu, "Tools/Statistics", "&Statistics...")
        self._use(menu, "File/HTML Template Editor", "&HTML editor...")
        menu.add_separator()
        self._use(menu, "File/Preferences", "&Preferences...")
        menu.add_command(
            label="Language...",
            underline=1,
            command=lambda: self.window.open_preferences("General"),
        )

    def _help(self, menu: tk.Menu) -> None:
        self._use(menu, "Help/User Guide", "&Help index")
        self._use(menu, "Help/About AMC Python", "&About...")
        menu.add_command(
            label="Versions...",
            underline=0,
            command=lambda: gui_commands.component_versions(self.window.winfo_toplevel()),
        )
        menu.add_separator()

    def _display(self, menu: tk.Menu) -> None:
        w = self.window
        self.sort_menu, self.group_menu = self._groups(menu)
        menu.add_separator()
        self._use(menu, "View/Stretch List")
        self._layout(menu, "Display as a grid", "Table")
        self._use(menu, "View/Movie Columns", "Grid fields", 5)
        self._layout(menu, "Display as thumbnails", "Thumbnails")
        menu.add_separator()
        self._layout(menu, "Display HTML", "HTML")
        html = _branch(menu, "S&elect HTML")
        self._use(html, "Tools/Choose HTML Preview Template", "Browse...")
        self._use(html, "Tools/Use Built-in Movie Card")
        self._use(html, "View/Edit Preview Template")
        self.fixed_commands.add(html)

        def templates() -> None:
            from .web_catalog_templates import catalog_templates

            if (html.index("end") or 0) >= 3:
                html.delete(3, "end")
            self.template.set(w.html_preview_template)
            choices = catalog_templates(w.path)
            if choices:
                html.add_separator()
            for name, path in choices.items():
                html.add_radiobutton(
                    label=name, variable=self.template, value=str(path), command=self._template
                )

        html.configure(postcommand=templates)
        menu.add_separator()
        self._layout(menu, "Details", "Details")
        self._use(menu, "View/Classic AMC")
        self._use(menu, "View/Give Movie List More Space")
        self._use(menu, "View/Give Preview More Space")
        w._resize_menu_indices = (
            menu.index("Give Movie List More Space"),
            menu.index("Give Preview More Space"),
        )

    def _template(self) -> None:
        w = self.window
        w.html_preview_template = self.template.get()
        w._save_preferences()
        gui_commands.display_html(w)

    def _layout(self, menu: tk.Menu, label: str, mode: str) -> None:
        w = self.window
        menu.add_radiobutton(label=label, variable=w.layout, value=mode, command=w._layout_changed)
        idx = menu.index("end")
        assert idx is not None
        self.ids[menu, idx] = "Window/Layout: " + mode

    def _groups(self, parent: tk.Menu) -> tuple[tk.Menu, tk.Menu]:
        w = self.window
        sort = _branch(parent, "&Sort by")
        for reverse, caption in enumerate(("Ascending", "Descending")):
            sort.add_radiobutton(
                label=caption, variable=self.descending, value=reverse, command=self._sort
            )
        sort.add_separator()
        self._use(sort, "View/Sort Movies", "Advanced...")
        sort.add_separator()

        def fields() -> None:
            self.descending.set(w.sort_reverse)
            self.field.set(w.sort_field or "")
            if (sort.index("end") or 0) >= 5:
                sort.delete(5, "end")
            for i, (name, label) in enumerate(sort_fields(w).items()):
                sort.add_radiobutton(
                    label=local(w, label),
                    variable=self.field,
                    value=name,
                    command=self._sort,
                    columnbreak=i % 18 == 13,
                )

        sort.configure(postcommand=fields)
        group = _branch(parent, "&Group by")

        def groups() -> None:
            group.delete(0, "end")
            for i, label in enumerate(w._group_choices()):
                if i == 1:
                    group.add_separator()
                group.add_radiobutton(
                    label=label,
                    variable=w.group_field,
                    value=label,
                    command=self._group,
                    columnbreak=bool(i and i % 18 == 0),
                )

        group.configure(postcommand=groups)
        fmt = _branch(parent, "Groups formatting", 8)
        for key, label in GROUP_FORMATS.items():
            if key in {"letters1", "year", "0.001"}:
                fmt.add_separator()
            fmt.add_radiobutton(
                label=label if key else "None",
                variable=self.format,
                value=key,
                command=self._format,
            )
        self.fixed_commands.update((fmt, sort))
        rounding = _branch(fmt, "Kind of rounding", 0)
        for key, label in GROUP_ROUNDINGS.items():
            rounding.add_radiobutton(
                label=label,
                variable=self.rounding,
                value=key,
                command=self._format,
                underline=label.rindex(" ") + 1,
            )

        def sync() -> None:
            self.format.set(w._preferences.group_options.format)
            self.rounding.set(w._preferences.group_options.rounding)

        fmt.configure(postcommand=sync)
        return sort, group

    def _sort(self) -> None:
        w = self.window
        w.sort_field = self.field.get() or "title"
        w.sort_reverse = self.descending.get()
        w._preferences = replace(
            w._preferences,
            movie_sort_field=w.sort_field,
            movie_sort_reverse=w.sort_reverse,
            movie_secondary_sort=(),
        )
        w._update_movie_sort_headings()
        w.refresh()
        w._save_preferences()

    def _group(self) -> None:
        self.window._active_movie_group = None
        self.window.refresh()
        self.window._save_preferences()

    def _format(self) -> None:
        w = self.window
        w._set_group_options(
            replace(
                w._preferences.group_options, format=self.format.get(), rounding=self.rounding.get()
            )
        )
        self._group()

    def popup(self, menu: tk.Menu) -> None:
        self._use(menu, "Edit/Add Movie", "&Add...")
        self._use(menu, "Edit/Remove Movie", "&Delete")
        self._use(menu, "Movie/Change Number", "Change number...", 7)
        self._lookup(menu)
        self._use(menu, "Movie/Search on the Web", "&Search on internet")
        menu.add_separator()
        self._use(menu, "Edit/Copy Movies", "&Copy")
        self._use(menu, "Edit/Paste Movies", "&Paste")
        menu.add_separator()
        checked = _branch(menu, "Selected movies")
        self._use(checked, "Edit/Check Selection", "Check")
        self._use(checked, "Edit/Uncheck Selection", "Uncheck")
        checked.add_separator()
        for name in (
            "Edit Selected Movies",
            "Duplicate Movies",
            "Paste Selected Fields",
            "Cut Movies",
        ):
            self._use(checked, "Edit/" + name)
        select = _branch(menu, "Select")
        self._use(select, "Edit/Select Whole Group", "Whole group")
        select.add_separator()
        self._use(select, "Edit/Select Checked", "Checked")
        self._use(select, "Edit/Select Unchecked", "Unchecked")
        select.add_separator()
        for name in ("Select All", "Select None", "Invert Selection"):
            self._use(select, "Edit/" + name)
        menu.add_separator()
        self._groups(menu)
