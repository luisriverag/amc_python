"""The Preferences window. Each page is one class.

To add a page, write a subclass of Page with a title, build() and save(), and put it in
PAGES. The window calls save() on every page. The first ValueError stops saving and shows
the page that raised it.
"""

from __future__ import annotations

import functools
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Any

from . import proxy
from .accessibility import choose as choose_setting
from .desktop_options import (
    DOUBLE_CLICK,
    MAX_PICTURE_SIDE,
    MAX_RECENT,
    PICTURE_BACKGROUNDS,
    START_WITH,
)
from .dialog_keys import ask_before_close
from .folders import KINDS, MODES, FolderRule, FolderSettings
from .gui_common import make_modal, parse_history_limit, show_context_help
from .gui_media_import import MediaPage
from .gui_preference_page import Choice, Page, whole_number
from .gui_shortcuts import ShortcutEditor
from .gui_suggestions import SuggestionsPage
from .gui_titles import TitlesPage
from .picture_tools import STORAGE, PictureJob
from .preferences import ICON_THEMES, MAX_HISTORY_LIMIT, MIN_HISTORY_LIMIT, GuiPreferences
from .texts import local_error
from .title_display import use_title_style
from .translations import local

if TYPE_CHECKING:
    from .catalog import Catalog
    from .gui import CatalogWindow

LANGUAGES = {"en": "English", "es": "Español", "fr": "Français"}


class GeneralPage(Page):
    title = "General"

    def build(self) -> None:
        options = self.options
        self.heading("Language")
        self.language = self.choice(
            "Menu language (restart required)", LANGUAGES, self.preferences.language
        )
        self.heading("Undo")
        self.limit = self.number(
            "Undo/redo history limit",
            self.window.service.history_limit,
            MIN_HISTORY_LIMIT,
            MAX_HISTORY_LIMIT,
        )
        self.heading("Ask before")
        self.confirm_remove = self.check("Removing movies", options.confirm_remove)
        self.confirm_extra = self.check("Removing Extras", options.confirm_remove_extra)
        self.confirm_undo = self.check("Undoing a change", options.confirm_undo)
        self.heading("Movie list")
        self.double_click = self.choice(
            "Double-click on a movie", DOUBLE_CLICK, options.double_click
        )
        self.remember = self.check(
            "Remember searches, selection and layout per catalog", self.preferences.remember_views
        )
        self.whole = self.check(
            "Show ratings without decimals in details and the editor", options.whole_ratings
        )

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        message = f"history limit must be between {MIN_HISTORY_LIMIT} and {MAX_HISTORY_LIMIT}"
        limit = whole_number(self.limit.get(), MIN_HISTORY_LIMIT, MAX_HISTORY_LIMIT, message)
        return replace(
            preferences,
            language=self.language.value(),
            history_limit=parse_history_limit(limit),
            remember_views=self.remember.get(),
            catalog_views=preferences.catalog_views if self.remember.get() else (),
            options=replace(
                preferences.options,
                confirm_remove=self.confirm_remove.get(),
                confirm_remove_extra=self.confirm_extra.get(),
                confirm_undo=self.confirm_undo.get(),
                double_click=self.double_click.value(),
                whole_ratings=self.whole.get(),
            ),
        )


def _background(page: Page, label: str, value: str) -> Choice:
    """Offer the theme, common swatches and a native color chooser."""
    row = page.row(label)
    choices = dict(PICTURE_BACKGROUNDS)
    if value:
        choices.setdefault(value, value)
    box = Choice(page, row, choices, value)
    box.pack(side="left")
    default = ttk.Style(row).lookup("TLabel", "background") or "#ffffff"
    sample = tk.Label(row, width=3, relief="sunken", background=value or default)
    sample.pack(side="left", padx=5)

    def update(event: tk.Event | None = None) -> None:
        sample.configure(background=box.value() or default)

    def choose() -> None:
        _, picked = colorchooser.askcolor(
            color=box.value() or default, parent=row.winfo_toplevel(), title=page.say(label)
        )
        if not picked:
            return
        if picked not in box.keys_shown:
            box.keys_shown.append(picked)
            box.configure(values=(*box.cget("values"), picked))
        box.choose(picked)
        update()

    box.bind("<<ComboboxSelected>>", update)
    ttk.Button(row, text=page.say("Custom…"), command=choose).pack(side="left")
    return box


class DisplayPage(Page):
    title = "Movie list"

    def build(self) -> None:
        self.icon_set = self.choice(
            "Toolbar Icon Theme", {key: key for key in ICON_THEMES}, self.preferences.icon_theme
        )
        self.icon_folder = self.file(
            self.row("Custom PNG icon folder"),
            self.options.icon_folder,
            lambda: filedialog.askdirectory(parent=self.frame, mustexist=True),
        )
        self.bitmap = self.file(
            self.row("AMC toolbar bitmap"),
            self.options.toolbar_bitmap,
            lambda: filedialog.askopenfilename(parent=self.frame, filetypes=(("BMP", "*.bmp"),)),
        )
        self.live = self.check("Refresh the row while editing", self.options.live_movie_row)
        self.heading("Movie Columns")
        self.checked = self.check(
            "Show checkboxes", "checked" not in self.preferences.hidden_movie_columns
        )
        self.hot_track = self.check("Hot track", self.options.hot_track)
        self.stretch = self.check("Stretch columns to fill the list", self.options.stretch_columns)
        self.limit = self.number(
            "Text limit per cell (0 for all)", self.options.cell_text_limit, 0, 10000
        )
        self.heading("Movie details")
        self.classic = self.check("Classic AMC (restart required)", self.options.classic_amc)
        self.side_by_side = self.check(
            "List and details side by side at startup", self.options.side_by_side
        )
        self.inline_edit = self.check("Edit in the details pane", self.options.inline_edit)
        self.details_background = _background(self, "Background", self.options.details_background)
        self.expand_grid = self.check(
            "Stretch the list in Classic grid view", self.options.classic_expand_grid
        )
        self.heading("Thumbnails")
        self.expand = self.check(
            "Stretch the list in thumbnail view", self.options.expand_thumbnails
        )
        self.thumbs = self.check(
            "Spread thumbnails across the list", self.options.stretch_thumbnails
        )

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        hidden = [key for key in preferences.hidden_movie_columns if key != "checked"]
        if not self.checked.get():
            hidden.append("checked")
        limit = whole_number(self.limit.get(), 0, 10000, "Choose a text limit from 0 to 10000.")
        return replace(
            preferences,
            hidden_movie_columns=tuple(hidden),
            icon_theme=self.icon_set.value(),
            options=replace(
                preferences.options,
                stretch_columns=self.stretch.get(),
                hot_track=self.hot_track.get(),
                live_movie_row=self.live.get(),
                icon_folder=self.icon_folder.get().strip(),
                toolbar_bitmap=self.bitmap.get().strip(),
                expand_thumbnails=self.expand.get(),
                classic_expand_grid=self.expand_grid.get(),
                classic_amc=self.classic.get(),
                side_by_side=self.side_by_side.get(),
                inline_edit=self.inline_edit.get(),
                details_background=self.details_background.value(),
                stretch_thumbnails=self.thumbs.get(),
                cell_text_limit=limit,
            ),
        )


class ScriptDestination(ttk.LabelFrame):
    """The three AMC script storage modes, plus an opt-in managed full path."""

    def __init__(self, page: Page, title: str, selected: str, *, inherit: bool = False):
        from .script_pictures import SCRIPT_PICTURES

        super().__init__(page.frame, text=page.say(title), padding=6)
        self.pack(fill="x", pady=4)
        self.selected = tk.StringVar(self, value=selected)
        choices = {"": "Same as movies", **SCRIPT_PICTURES} if inherit else SCRIPT_PICTURES
        for key, label in choices.items():
            button = ttk.Radiobutton(self, text=page.say(label), variable=self.selected, value=key)
            if key == "link":
                self.full_path = button
            else:
                button.pack(anchor="w", pady=1)
        self.show_link(selected == "link")

    def value(self) -> str:
        return self.selected.get()

    def choose(self, value: str) -> None:
        self.selected.set(value)

    def show_link(self, show: bool) -> None:
        if show:
            self.full_path.state(["!disabled"])
            self.full_path.pack(anchor="w", pady=1)
        else:
            self.full_path.state(["disabled"])
            self.full_path.pack_forget()


class ScriptPicturesPage(Page):
    title = "Script pictures"

    def build(self) -> None:
        self.heading("New pictures:")
        self.movies = ScriptDestination(self, "Movies", self.options.script_pictures)
        self.extras = ScriptDestination(
            self, "Extras", self.options.script_extra_pictures, inherit=True
        )
        self.full_paths = tk.BooleanVar(self.frame)
        self.paths_check = ttk.Checkbutton(
            self.frame, text=self.say("Show full-path options"), variable=self.full_paths
        )
        self.paths_check.pack(anchor="w", pady=2)
        for group in (self.movies, self.extras):
            group.selected.trace_add("write", self.toggle_paths)
        self.full_paths.trace_add("write", self.toggle_paths)
        self.toggle_paths()
        self.note(
            "The Script Manager changes the movie setting. Extras can use a separate location."
        )

    def toggle_paths(self, *_: object) -> None:
        # Keep an existing full path visible until a replacement is chosen.
        linked = "link" in (self.movies.value(), self.extras.value())
        self.paths_check.state(["disabled" if linked else "!disabled"])
        if linked and not self.full_paths.get():
            self.full_paths.set(True)
        for destination in (self.movies, self.extras):
            destination.show_link(self.full_paths.get())

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        return replace(
            preferences,
            options=replace(
                preferences.options,
                script_pictures=self.movies.value(),
                script_extra_pictures=self.extras.value(),
            ),
        )


class LoanPage(Page):
    title = "Loans"

    def build(self) -> None:
        self.heading("Loan history")
        self.enabled = self.check("Append new loans and returns to a file", self.options.log_loans)
        row = self.row("File")
        self.path = self.file(
            row,
            self.options.loan_file,
            lambda: filedialog.asksaveasfilename(
                parent=self.frame.winfo_toplevel(),
                confirmoverwrite=False,
                defaultextension=".tsv",
                filetypes=(("TSV", "*.tsv"), ("Text", "*.txt"), ("All files", "*")),
            ),
        )

        def sync(*args: object) -> None:
            for widget in row.winfo_children():
                if isinstance(widget, (ttk.Entry, ttk.Button)):
                    widget.state(["!disabled" if self.enabled.get() else "disabled"])

        self.enabled.trace_add("write", sync)
        sync()
        self.note("The log includes borrower names. Undo does not erase the file.")

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        path = Path(self.path.get().strip())
        if self.enabled.get() and (
            not path.is_absolute()
            or path.resolve() == self.window.path.resolve()
            or not path.parent.is_dir()
            or path.is_symlink()
            or (path.exists() and not path.is_file())
        ):
            raise ValueError("Choose a separate file for the export.")
        return replace(
            preferences,
            options=replace(
                preferences.options, log_loans=self.enabled.get(), loan_file=self.path.get().strip()
            ),
        )


class CatalogsPage(Page):
    title = "Catalogs"

    def build(self) -> None:
        options = self.options
        self.heading("At startup, open")
        start = "last" if self.preferences.reopen_last else options.start_with
        self.start = tk.StringVar(self.frame, value=start)
        for key, label in START_WITH.items():
            line = self.row()
            ttk.Radiobutton(line, text=self.say(label), value=key, variable=self.start).pack(
                side="left", padx=(0, 8)
            )
            if key == "chosen":
                self.start_file = self.file(line, options.start_catalog, self.ask_catalog)
        self.note("A missing file opens the standard catalog instead.")
        self.heading("Recent catalogs")
        line = self.row("Number of recent catalogs")
        self.recent = tk.StringVar(self.frame, value=str(options.recent_catalogs))
        ttk.Spinbox(line, from_=0, to=MAX_RECENT, textvariable=self.recent, width=8).pack(
            side="left"
        )
        self.clear_button = ttk.Button(
            line, text=self.say("Clear the List"), command=self.clear_recent
        )
        self.clear_button.pack(side="left", padx=8)
        if not self.preferences.recent_catalogs:
            self.clear_button.state(["disabled"])
        self.note("This only changes the list. No catalog file is deleted.")
        self.heading("Backups")
        self.backups = self.number(
            "Automatic backups per catalog (0 disables)", self.window.service.backup_limit, 0, 100
        )
        self.heading("New catalogs")
        line = self.row("Copy custom fields from")
        self.fields = self.file(line, options.field_catalog, self.ask_catalog)
        self.note("Blank starts without custom fields. No movies are copied.")

    def clear_recent(self) -> None:
        self.window._clear_recent_catalogs()
        self.clear_button.state(["disabled"])

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        start, chosen = self.start.get(), self.start_file.get().strip()
        if start == "chosen" and not Path(chosen).is_file():
            raise ValueError("Choose an existing catalog to open at startup.")
        source = self.fields.get().strip()
        if source and not Path(source).is_file():
            raise ValueError("Choose an existing catalog to copy custom fields from.")
        recent = whole_number(
            self.recent.get(), 0, MAX_RECENT, f"Choose 0 to {MAX_RECENT} recent catalogs."
        )
        backups = whole_number(self.backups.get(), 0, 100, "Choose 0 to 100 backups.")
        return replace(
            preferences,
            backup_limit=backups,
            reopen_last=start == "last",
            recent_catalogs=preferences.recent_catalogs[:recent],
            options=replace(
                preferences.options,
                start_with=start,
                start_catalog=chosen,
                recent_catalogs=recent,
                field_catalog=source,
            ),
        )


class MoviesPage(Page):
    title = "Movies and pictures"

    def build(self) -> None:
        options = self.options
        self.heading("New movies")
        self.first_free = self.check(
            "Use the first free number, not the highest number plus one", options.first_free_number
        )
        self.ask_number = self.check("Ask for the number", options.ask_number)
        self.script = self.check(
            "Open the Script Manager after adding a movie", options.script_after_add
        )
        defaults = self.row("Default Values")
        for text, extra in (("New movies", False), ("New Extras", True)):
            ttk.Button(
                defaults,
                text=self.say(text),
                command=functools.partial(self.defaults, extra),
                state="normal" if self.window.service.is_writable else "disabled",
            ).pack(side="left", padx=2)
        self.heading("New pictures")
        self.storage = self.choice(
            "Offer this choice first", STORAGE, self.preferences.picture_storage
        )
        self.ask_storage = self.check(
            "Ask how to keep dropped pictures", self.preferences.ask_picture_storage
        )
        line = self.row("Make stored and copied pictures fit in")
        self.sides: list[tk.StringVar] = []
        for value in (options.picture_width, options.picture_height):
            if self.sides:
                ttk.Label(line, text="×").pack(side="left", padx=4)
            side = tk.StringVar(self.frame, value=str(value or ""))
            ttk.Entry(line, textvariable=side, width=7).pack(side="left")
            self.sides.append(side)
        self.note("Pixels. Blank keeps the size.")
        self.jpeg = self.check("Convert stored and copied pictures to JPEG", options.picture_jpeg)
        self.heading("Extra pictures")
        row = self.row("Make stored and copied pictures fit in")
        self.extra_sides: list[tk.StringVar] = []
        for value in (options.extra_width, options.extra_height):
            if self.extra_sides:
                ttk.Label(row, text="×").pack(side="left", padx=4)
            side = tk.StringVar(self.frame, value=str(value or ""))
            ttk.Entry(row, textvariable=side, width=7).pack(side="left")
            self.extra_sides.append(side)
        self.extra_jpeg = self.check(
            "Convert stored and copied pictures to JPEG", options.extra_jpeg
        )
        self.heading("Picture viewer")
        self.background = _background(self, "Background", options.picture_background)
        self.fit = self.check("Fit to window", options.fit_picture)

    def defaults(self, extra: bool) -> None:
        self.window.edit_new_record_defaults(extra=extra, parent=self.frame.winfo_toplevel())

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        message = f"Enter a picture size from 1 to {MAX_PICTURE_SIDE} pixels, or leave it blank."
        width, height = (
            whole_number(side.get().strip() or "0", 0, MAX_PICTURE_SIDE, message)
            for side in self.sides
        )
        return replace(
            preferences,
            picture_storage=self.storage.value(),
            ask_picture_storage=self.ask_storage.get(),
            options=replace(
                preferences.options,
                first_free_number=self.first_free.get(),
                ask_number=self.ask_number.get(),
                script_after_add=self.script.get(),
                extra_width=whole_number(
                    self.extra_sides[0].get().strip() or "0", 0, MAX_PICTURE_SIDE, message
                ),
                extra_height=whole_number(
                    self.extra_sides[1].get().strip() or "0", 0, MAX_PICTURE_SIDE, message
                ),
                extra_jpeg=self.extra_jpeg.get(),
                picture_width=width,
                picture_height=height,
                picture_jpeg=self.jpeg.get(),
                picture_background=self.background.value(),
                fit_picture=self.fit.get(),
            ),
        )


class DropPage(Page):
    title = "Drag and drop"

    def build(self) -> None:
        prefs = self.preferences
        self.heading("Get information from files")
        self.volume_label = self.check("Volume label", self.options.drop_volume_label)
        self.languages = self.check("Languages", self.options.drop_languages)
        self.subtitles = self.check("Subtitles", self.options.drop_subtitles)
        self.channels = self.check("Audio channels", self.options.drop_channels)
        self.parts = self.check("Keep file sizes as a sum such as 650+530", prefs.drop_size_parts)
        self.clear = self.check(
            "Allow missing media information to clear fields", prefs.drop_allow_clear
        )
        self.note("Drop media files on a movie to review the changes before saving.")
        self.heading("Extras")
        self.storage = self.choice(
            "New pictures",
            STORAGE,
            prefs.extra_storage if prefs.extra_storage in STORAGE else "store",
        )
        self.ask = self.check("Ask how to keep Extra pictures", prefs.ask_extra_storage)
        self.heading("Movie list")
        self.tags = self.check("Color checkboxes by movie tag", prefs.tag_checkboxes)

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        return replace(
            preferences,
            ask_extra_storage=self.ask.get(),
            extra_storage=self.storage.value(),
            options=replace(
                preferences.options,
                drop_volume_label=self.volume_label.get(),
                drop_languages=self.languages.get(),
                drop_subtitles=self.subtitles.get(),
                drop_channels=self.channels.get(),
            ),
            drop_allow_clear=self.clear.get(),
            drop_size_parts=self.parts.get(),
            tag_checkboxes=self.tags.get(),
        )


class FoldersPage(Page):
    title = "Folders"

    def build(self) -> None:
        self.heading("Where file windows start")
        folders = self.preferences.folders
        self.same = tk.BooleanVar(self.frame, value=folders.same_for_all)
        ttk.Checkbutton(
            self.frame,
            text=self.say("Same folder for all windows"),
            variable=self.same,
            command=self.enable,
        ).pack(anchor="w", pady=(0, 6))
        table = ttk.Frame(self.frame)
        table.pack(fill="x")
        table.columnconfigure(2, weight=1)
        self.rows: dict[str, tuple[Choice, tk.StringVar, list[ttk.Widget]]] = {}
        rules = dict(folders.rules)
        for index, (kind, label) in enumerate({"": "All windows", **KINDS}.items()):
            rule = rules.get(kind, FolderRule())
            ttk.Label(table, text=self.say(label)).grid(
                row=index, column=0, sticky="w", padx=(0, 8), pady=3
            )
            mode = Choice(self, table, MODES, rule.mode)
            mode.grid(row=index, column=1, sticky="w")
            path = tk.StringVar(self.frame, value=rule.fixed)
            entry = ttk.Entry(table, textvariable=path, width=12)
            entry.grid(row=index, column=2, sticky="ew", padx=4)
            button = ttk.Button(
                table, text=self.say("Browse..."), command=functools.partial(self.browse, path)
            )
            button.grid(row=index, column=3)
            mode.bind("<<ComboboxSelected>>", lambda _event: self.enable())
            self.rows[kind] = (mode, path, [entry, button])
        self.note("When a folder is gone, the system chooses one.")
        self.enable()

    def browse(self, path: tk.StringVar) -> None:
        if chosen := filedialog.askdirectory(parent=self.frame, mustexist=True):
            path.set(str(chosen))

    def enable(self) -> None:
        for kind, (mode, _path, controls) in self.rows.items():
            used = self.same.get() == (not kind)
            mode.state(["!disabled" if used else "disabled"])
            fixed = used and mode.value() == "fixed"
            for control in controls:
                control.state(["!disabled" if fixed else "disabled"])

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        old = dict(preferences.folders.rules)
        same = self.same.get()
        rules = {}
        for kind, (mode, path, _controls) in self.rows.items():
            folder = path.get().strip()
            choice = mode.value()
            if choice == "fixed" and not Path(folder or "?").is_dir():
                if same == (not kind):
                    raise ValueError("Choose an existing folder for every “Always this folder”.")
                choice = "standard"
            rules[kind] = FolderRule(choice, folder, old.get(kind, FolderRule()).last)
        rules = {kind: rule for kind, rule in rules.items() if rule != FolderRule()}
        return replace(preferences, folders=FolderSettings(tuple(rules.items()), same))


class ExportPage(Page):
    title = "Export"

    def build(self) -> None:
        from .export_settings import find_setting

        self.heading("File")
        self.remember_name = self.check(
            "Remember the last export filename", self.preferences.options.remember_export_name
        )

        def previous(kind: str) -> dict[str, str]:
            saved = find_setting(self.preferences.export_settings, kind, "")
            return dict(saved.values) if saved else {}

        self.html = previous("html_template")
        self.sql = previous("sql")
        self.heading("HTML")
        self.line_break = tk.StringVar(self.frame, value=self.html.get("line_break", "<br>"))
        ttk.Entry(
            self.row("Replace line breaks with"), textvariable=self.line_break, width=26
        ).pack(side="left")
        self.copy_pictures = self.check("Copy pictures", self.html.get("copy_pictures") == "1")
        self.only_missing = self.check(
            "Copy only missing pictures", self.html.get("pictures_only_if_missing") == "1"
        )
        self.open_html = self.check("Open the exported file", self.html.get("open") == "1")
        self.heading("SQL")
        self.date_format = ttk.Combobox(
            self.row("Date format"),
            values=("yyyy-mm-dd", "yyyymmdd", "dd/mm/yyyy", "mm/dd/yyyy"),
            width=20,
        )
        self.date_format.set(self.sql.get("date_format", "yyyy-mm-dd"))
        self.date_format.pack(side="left")
        self.open_sql = self.check("Open the exported file", self.sql.get("open") == "1")
        self.note(
            "These choices update the last used export settings. Named presets stay unchanged."
        )
        self.initial = self.values()

    def values(self) -> dict[str, dict[str, str]]:
        return {
            "html_template": {
                "line_break": self.line_break.get(),
                "copy_pictures": str(int(self.copy_pictures.get())),
                "pictures_only_if_missing": str(int(self.only_missing.get())),
                "open": str(int(self.open_html.get())),
            },
            "sql": {"date_format": self.date_format.get(), "open": str(int(self.open_sql.get()))},
        }

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        from .export_settings import make_setting, with_setting
        from .sql_export import date_writer

        remember = self.remember_name.get()
        settings = preferences.export_settings
        date_writer(self.date_format.get())
        for kind, values in self.values().items():
            if values != self.initial[kind]:
                previous = self.html if kind == "html_template" else self.sql
                setting = make_setting(kind, "", {**previous, **values})
                if not values.keys() <= dict(setting.values).keys():
                    raise ValueError("Check the length of the export settings.")
                settings = with_setting(settings, setting)
        return replace(
            preferences,
            export_settings=settings,
            options=replace(
                preferences.options,
                remember_export_name=remember,
                last_export_name=preferences.options.last_export_name if remember else "",
            ),
        )


class ShortcutsPage(Page):
    title = "Shortcuts"

    def build(self) -> None:
        self.editor = ShortcutEditor(self.window, self.frame)

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        from .workspace import KEYS

        quick = [
            "Unused" if index < len(KEYS) and KEYS[index] in self.editor.freed else name
            for index, name in enumerate(preferences.shortcuts)
        ]
        return replace(preferences, keys=tuple(self.editor.changed.items()), shortcuts=tuple(quick))


class NetworkPage(Page):
    title = "Network and scripts"

    def build(self) -> None:
        settings = self.preferences.proxy
        self.heading("Proxy for scripts, OMDb, pictures and updates")
        self.mode = tk.StringVar(self.frame, value=settings.mode)
        for key, label in proxy.MODES.items():
            ttk.Radiobutton(
                self.frame,
                text=self.say(label),
                value=key,
                variable=self.mode,
                command=self.enable,
            ).pack(anchor="w", pady=1)
        grid = ttk.Frame(self.frame, padding=(20, 4, 0, 0))
        grid.pack(anchor="w")
        self.host = tk.StringVar(self.frame, value=settings.host)
        self.port = tk.StringVar(self.frame, value=str(settings.port or ""))
        self.user = tk.StringVar(self.frame, value=settings.username)
        self.password = tk.StringVar(self.frame)
        self.fields = []
        for index, (label, variable, width) in enumerate(
            (
                ("Server", self.host, 32),
                ("Port", self.port, 8),
                ("User name (optional)", self.user, 32),
                ("Password for this session", self.password, 32),
            )
        ):
            ttk.Label(grid, text=self.say(label)).grid(
                row=index, column=0, sticky="w", padx=(0, 8), pady=2
            )
            show = "•" if variable is self.password else ""
            entry = ttk.Entry(grid, textvariable=variable, width=width, show=show)
            entry.grid(row=index, column=1, sticky="w")
            self.fields.append(entry)
        self.reveal = tk.BooleanVar(grid)
        self.reveal_box = ttk.Checkbutton(
            grid, text=self.say("Show password"), variable=self.reveal, command=self.mask
        )
        self.reveal_box.grid(row=4, column=1, sticky="w")
        self.fields[-1].bind("<FocusOut>", lambda e: self.mask(True))
        self.remember = tk.BooleanVar(grid, value=self.options.proxy_keyring)
        self.keyring_box = ttk.Checkbutton(
            grid, text=self.say("Remember in system keyring"), variable=self.remember
        )
        self.keyring_box.grid(row=5, column=1, sticky="w")
        self.note(
            "The keyring stores the password for this server and user. Preferences never contain the password."
        )
        self.heading("Scripts")
        self.run_last = self.check(
            "Preview the last script when looking up movie information",
            self.options.run_last_script,
        )
        self.enable()

    def mask(self, hide: bool = False) -> None:
        if hide:
            self.reveal.set(False)
        self.fields[-1].configure(show="" if self.reveal.get() else "•")

    def enable(self) -> None:
        self.mask(True)
        self.reveal_box.state(["!disabled" if self.mode.get() == "manual" else "disabled"])
        self.keyring_box.state(["!disabled" if self.mode.get() == "manual" else "disabled"])
        for entry in self.fields:
            entry.state(["!disabled" if self.mode.get() == "manual" else "disabled"])

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        port = self.port.get().strip()
        message = "Enter a proxy port from 1 to 65535."
        settings = proxy.checked(
            proxy.ProxySettings(
                self.mode.get(),
                self.host.get().strip(),
                whole_number(port, 1, 65535, message) if port else 0,
                self.user.get().strip(),
            )
        )
        return replace(
            preferences,
            proxy=settings,
            options=replace(
                preferences.options,
                run_last_script=self.run_last.get(),
                proxy_keyring=self.remember.get() and settings.mode == "manual",
            ),
        )


class GroupPage(Page):
    title = "Group Options"

    def build(self) -> None:
        from .gui_grouping import GroupOptionsDialog

        self.editor = GroupOptionsDialog(self.window, parent=self.frame)

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        return replace(preferences, group_options=self.editor.options())

    def group_name(self) -> str:
        return self.editor.choices[self.editor.field.get()]


class SitesPage(Page):
    title = "Search Addresses"

    def build(self) -> None:
        from .gui_search_sites import SearchSitesDialog

        self.editor = SearchSitesDialog(self.window, parent=self.frame)

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        from .search_sites import check_sites

        return replace(preferences, search_sites=check_sites(self.editor.sites))


# New pages go here. The order is the order in the window.
PAGES: tuple[type[Page], ...] = (
    GeneralPage,
    ShortcutsPage,
    CatalogsPage,
    DisplayPage,
    TitlesPage,
    GroupPage,
    LoanPage,
    MoviesPage,
    SuggestionsPage,
    MediaPage,
    DropPage,
    ScriptPicturesPage,
    SitesPage,
    NetworkPage,
    ExportPage,
    FoldersPage,
)


class PreferencesWindow:
    """A list of pages on the left, and the chosen page on the right."""

    def __init__(self, window: CatalogWindow, page: str = "") -> None:
        self.window = window
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Preferences"))
        dialog.transient(window.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(0, weight=1)
        self.page_list = tk.Listbox(
            dialog, exportselection=False, activestyle="dotbox", width=22, height=len(PAGES)
        )
        if window.classic:
            # One logical pixel separates the list and the active page in options.dfm.
            category_width = round(172 * dialog.winfo_fpixels("1i") / 96)
            self.page_list.configure(width=1, relief="sunken", borderwidth=1, highlightthickness=1)
            dialog.columnconfigure(0, minsize=category_width + 1)
        self.category = ttk.Label(dialog, anchor="w", padding=(6, 4), relief="groove")
        self.category.grid(row=0, column=1, sticky="new", padx=(6, 10), pady=(6, 0))
        self.page_list.grid(row=0, column=0, sticky="ns", padx=(10, 6), pady=10)
        if window.classic:
            self.page_list.grid_configure(sticky="nsew", padx=(0, 1), pady=0)
            self.category.grid_configure(padx=0, pady=0)
            self.category.configure(relief="ridge")
        self.pages = []
        for kind in PAGES:
            frame = ttk.Frame(dialog, padding=(6, 10, 12, 0))
            frame.grid(
                row=0, column=1, sticky="nsew", pady=(self.category.winfo_reqheight() + 8, 0)
            )
            self.pages.append(kind(window, frame))
            self.page_list.insert("end", local(window, kind.title))
        # Keep the older Folders shortcut in sync with the Export category.
        folders = next(item for item in self.pages if isinstance(item, FoldersPage))
        export = next(item for item in self.pages if isinstance(item, ExportPage))
        ttk.Checkbutton(
            folders.frame,
            text=folders.say("Remember the last export filename"),
            variable=export.remember_name,
        ).pack(anchor="w", pady=2)
        # The window keeps one size, whichever page is shown.
        dialog.update_idletasks()
        frames = [page.frame for page in self.pages]
        width = max(frame.winfo_reqwidth() for frame in frames)
        room = (
            dialog.winfo_screenwidth()
            - (category_width if window.classic else self.page_list.winfo_reqwidth())
            - 16
        )
        dialog.columnconfigure(1, minsize=min(width, room))
        height = max(frame.winfo_reqheight() for frame in frames)
        if window.classic:
            height = max(
                height,
                min(
                    round(474 * dialog.winfo_fpixels("1i") / 96), dialog.winfo_screenheight() - 140
                ),
            )
        dialog.rowconfigure(0, minsize=height)
        buttons = ttk.Frame(dialog, padding=10)
        buttons.grid(row=1, column=0, columnspan=2, sticky="e")
        ttk.Button(
            buttons,
            text=local(window, "Help"),
            command=lambda: show_context_help(dialog, "Preferences"),
        ).pack(side="left", padx=(0, 12))
        ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(
            side="left", padx=(0, 4)
        )
        self.save_button = ttk.Button(buttons, text=local(window, "Save"), command=self.accept)
        self.save_button.pack(side="left")
        self.page_list.bind("<KeyPress>", self.jump)
        ttk.Button(buttons, text=local(window, "Find setting"), command=self.find).pack(
            side="left", before=self.save_button, padx=6
        )
        dialog.bind("<Control-f>", self.find)
        self.page_list.bind("<<ListboxSelect>>", lambda _event: self.show())
        dialog.bind("<Control-Next>", lambda _event: self.step(1))
        dialog.bind("<Control-Prior>", lambda _event: self.step(-1))
        ask_before_close(window, dialog)
        dialog.bind("<Return>", self.pressed_return)
        self.open([kind.title for kind in PAGES].index(page) if page else 0)
        dialog.resizable(False, False)
        make_modal(dialog, focus=self.page_list)

    def find(self, _event: tk.Event | None = None) -> str:
        def show(index: int, widget: tk.Misc) -> None:
            self.open(index)
            self.dialog.update_idletasks()
            target = widget.tk_focusNext() if isinstance(widget, ttk.Label) else widget
            if target:
                target.focus_set()

        commands = []
        for index, page in enumerate(self.pages):
            widgets: list[tk.Misc] = [page.frame]
            for widget in widgets:
                widgets.extend(widget.winfo_children())
                if isinstance(widget, (ttk.Label, ttk.Checkbutton, ttk.Radiobutton, ttk.Button)):
                    label = str(widget.cget("text"))
                    if label and len(label) < 100:
                        commands.append(
                            (
                                self.page_list.get(index) + " · " + label,
                                functools.partial(show, index, widget),
                            )
                        )
        choose_setting(self.dialog, "Find setting", commands)
        return "break"

    def jump(self, event: tk.Event) -> str | None:
        """Cycle among categories starting with the typed letter."""
        if event.char.isalpha():
            for offset in range(1, len(self.pages) + 1):
                index = (self.page_list.index("active") + offset) % len(self.pages)
                if self.page_list.get(index).casefold().startswith(event.char.casefold()):
                    self.open(index)
                    break
            return "break"
        return None

    def open(self, index: int) -> None:
        self.page_list.selection_clear(0, "end")
        self.page_list.selection_set(index)
        self.page_list.activate(index)
        self.page_list.see(index)
        self.show()

    def show(self) -> None:
        """Show the chosen page. The others leave the Tab order."""
        chosen = self.page_list.curselection()
        for index, page in enumerate(self.pages):
            if chosen and index == chosen[0]:
                self.category.configure(text=self.page_list.get(index))
                page.frame.grid()
                page.frame.tkraise()
            elif chosen:
                page.frame.grid_remove()

    def step(self, delta: int) -> str:
        chosen = self.page_list.curselection()
        self.open(((chosen[0] if chosen else 0) + delta) % len(self.pages))
        self.page_list.focus_set()
        return "break"

    def pressed_return(self, event: tk.Event) -> str:
        """Press the button with the focus, or save."""
        if isinstance(event.widget, ttk.Button):
            event.widget.invoke()
        else:
            self.accept()
        return "break"

    def accept(self) -> None:
        window = self.window
        preferences = window._preferences
        for index, page in enumerate(self.pages):
            try:
                preferences = page.save(preferences)
            except ValueError as error:
                self.open(index)
                messagebox.showerror(
                    local(window, "Preferences"),
                    local_error(self.dialog, error),
                    parent=self.dialog,
                )
                return
        old = window._preferences
        network = next(page for page in self.pages if isinstance(page, NetworkPage))
        password = network.password.get() if preferences.proxy.mode == "manual" else ""
        try:
            if preferences.options.proxy_keyring:
                proxy.remember(preferences.proxy, password)
            proxy.validate_password(password)
        except ValueError as error:
            self.open(self.pages.index(network))
            messagebox.showerror(
                local(window, "Preferences"), local_error(self.dialog, error), parent=self.dialog
            )
            return
        group = next(page for page in self.pages if isinstance(page, GroupPage))
        group_name = group.group_name()
        grouping_changed = (
            old.group_options != preferences.group_options or group_name != window._group_name()
        )
        display_changed = (
            preferences.options.cell_text_limit != old.options.cell_text_limit
            or preferences.options.stretch_thumbnails != old.options.stretch_thumbnails
        )
        title_changed = preferences.title_style != window._preferences.title_style
        window._preferences = preferences
        window._use_preferences()
        if grouping_changed:
            window._active_movie_group = None
            window._set_group_name(group_name)
        if (
            password
            or preferences.proxy != old.proxy
            or preferences.options.proxy_keyring != old.options.proxy_keyring
        ):
            proxy.set_password(password)
        if (
            old.icon_theme != preferences.icon_theme
            or old.options.icon_folder != preferences.options.icon_folder
            or old.options.toolbar_bitmap != preferences.options.toolbar_bitmap
        ):
            window.icon_theme.set(preferences.icon_theme)
            window._change_icon_theme()
        if (
            window.layout.get() == "Thumbnails"
            and old.options.expand_thumbnails != preferences.options.expand_thumbnails
        ):
            window.stretched.set(preferences.options.expand_thumbnails)
            window.apply_layout()
        if (
            window.classic
            and window.layout.get() == "Table"
            and old.options.classic_expand_grid != preferences.options.classic_expand_grid
        ):
            window.stretched.set(preferences.options.classic_expand_grid)
            window.apply_layout()
        if (
            preferences.hidden_movie_columns != old.hidden_movie_columns
            or preferences.options.stretch_columns != old.options.stretch_columns
        ):
            window.movie_column_visible["checked"].set(
                "checked" not in preferences.hidden_movie_columns
            )
            window._apply_movie_columns()
        if (
            display_changed
            or grouping_changed
            or title_changed
            or preferences.tag_checkboxes != window.table.tag_checkboxes
        ):
            movie = window.selected()
            window.refresh(reveal=movie.number if movie is not None else None)
        from .gui_pictures import apply_backgrounds
        from .workspace import bind_keys

        apply_backgrounds(window)
        bind_keys(window)
        window._refresh_recent_catalogs()
        window._save_preferences()
        self.dialog.destroy()
        window.show_selected()
        if window.classic and window.table.winfo_viewable():
            window.table.focus_set()


def open_preferences(self: CatalogWindow, page: str = "") -> None:
    """Edit the desktop preferences, starting with a page when its title is given."""
    PreferencesWindow(self, page)


def _use_preferences(self: CatalogWindow) -> None:
    """Pass the preferences on to the catalog service and to network requests."""
    preferences = self._preferences
    options = preferences.options
    use_title_style(preferences.title_style)

    def log(previous: Catalog, current: Catalog) -> None:
        from .loans import append_legacy_history

        try:
            append_legacy_history(previous, current, Path(options.loan_file), self.service.path)
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            messagebox.showwarning(
                local(self, "The catalog was saved but the loan log could not be updated."),
                local_error(self, error),
                parent=self,
            )

    self.service.loan_listener = log if options.log_loans else None
    self.service.history_limit = preferences.history_limit
    self.service.backup_limit = preferences.backup_limit
    width, height = options.picture_width, options.picture_height
    self.service.picture_job = (
        PictureJob(
            "resize",
            max_width=width or None,
            max_height=height or None,
            jpeg=options.picture_jpeg,
        )
        if width or height or options.picture_jpeg
        else None
    )
    self.service.extra_picture_job = PictureJob(
        "resize",
        max_width=options.extra_width or None,
        max_height=options.extra_height or None,
        jpeg=options.extra_jpeg,
    )
    # The standard choice also listens to AMC_PYTHON_PROXY.
    standard = preferences.proxy.mode == "standard"
    proxy.configure(
        None if standard else preferences.proxy, scoped=preferences.options.proxy_keyring
    )


def _set_options(self: CatalogWindow, **changes: Any) -> None:
    """Remember some choices at once."""
    options = replace(self._preferences.options, **changes)
    if options != self._preferences.options:
        self._preferences = replace(self._preferences, options=options)
        self._save_preferences()


def proxy_ready(window: CatalogWindow, parent: tk.Misc | None = None) -> bool:
    """Ask for a missing proxy password once per session. False means cancelled."""
    parent = parent or window.winfo_toplevel()
    title = local(window, "Proxy password")
    try:
        if not proxy.needs_password():
            return True
        settings = proxy.current()
        answer = simpledialog.askstring(
            title,
            local(window, "Password of {user} for {server}. It is not saved.").format(
                user=settings.username, server=settings.host
            ),
            show="•",
            parent=parent,
        )
        if answer is None:
            return False
        proxy.set_password(answer)
    except ValueError as error:
        messagebox.showerror(title, local_error(parent, error), parent=parent)
        return False
    return True


def _refresh_recent_catalogs(self: CatalogWindow) -> None:
    menu = self.recent_catalog_menu
    menu.delete(0, "end")
    recent = self._preferences.recent_catalogs
    if not recent:
        menu.add_command(label=local(self, "No recent catalogs"), state="disabled")
        return
    for path in recent:
        menu.add_command(label=path, command=functools.partial(self._open_catalog_path, path))
    menu.add_separator()
    remove = tk.Menu(menu, tearoff=False)
    for item in recent:
        remove.add_command(label=item, command=functools.partial(self._forget_recent, item))
    menu.add_cascade(label=local(self, "Remove from Recent"), menu=remove)
    menu.add_command(
        label=local(self, "Clear Recent Catalogs"), command=self._clear_recent_catalogs
    )


def _clear_recent_catalogs(self: CatalogWindow) -> None:
    self._preferences = replace(self._preferences, recent_catalogs=(), catalog_views=())
    self._refresh_recent_catalogs()
    self._save_preferences()


def _forget_recent(self: CatalogWindow, path: str) -> None:
    self._preferences = replace(
        self._preferences,
        recent_catalogs=tuple(p for p in self._preferences.recent_catalogs if p != path),
        catalog_views=tuple(v for v in self._preferences.catalog_views if v.path != path),
    )
    self._refresh_recent_catalogs()
    self._save_preferences()
