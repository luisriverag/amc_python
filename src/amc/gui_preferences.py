"""The Preferences window. Each page is one class.

To add a page, write a subclass of Page with a title, build() and save(), and put it in
PAGES. The window calls save() on every page. The first ValueError stops saving and shows
the page that raised it.
"""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Any

from . import proxy
from .desktop_options import (
    DOUBLE_CLICK,
    MAX_PICTURE_SIDE,
    MAX_RECENT,
    PICTURE_BACKGROUNDS,
    START_WITH,
    DesktopOptions,
)
from .folders import KINDS, MODES, FolderRule, FolderSettings
from .gui_common import make_modal, parse_history_limit
from .gui_shortcuts import ShortcutEditor
from .picture_tools import STORAGE, PictureJob
from .preferences import MAX_HISTORY_LIMIT, MIN_HISTORY_LIMIT, GuiPreferences
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

LANGUAGES = {"en": "English", "es": "Español", "fr": "Français"}
_CATALOG_TYPES = (("Catalogs", "*.amc *.json *.xml"), ("All files", "*"))


class Page:
    """One page of the window, with helpers for common controls."""

    title = ""

    def __init__(self, window: CatalogWindow, frame: ttk.Frame) -> None:
        self.window = window
        self.frame = frame
        self.preferences = window._preferences
        self.options: DesktopOptions = window._preferences.options
        self.build()

    def build(self) -> None:
        """Create the controls in self.frame."""
        raise NotImplementedError

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        """Return the preferences with the choices of this page, or raise ValueError."""
        raise NotImplementedError

    def say(self, text: str) -> str:
        return local(self.window, text)

    def heading(self, text: str) -> None:
        above = 14 if self.frame.winfo_children() else 0
        ttk.Label(self.frame, text=self.say(text), font="TkHeadingFont").pack(
            anchor="w", pady=(above, 4)
        )

    def note(self, text: str) -> ttk.Label:
        label = ttk.Label(self.frame, text=self.say(text), wraplength=540, justify="left")
        label.pack(anchor="w", pady=(4, 0))
        return label

    def row(self, label: str = "") -> ttk.Frame:
        """Return a line for controls, with a label before them."""
        line = ttk.Frame(self.frame)
        line.pack(fill="x", pady=2)
        if label:
            ttk.Label(line, text=self.say(label)).pack(side="left", padx=(0, 8))
        return line

    def check(self, label: str, value: bool) -> tk.BooleanVar:
        variable = tk.BooleanVar(self.frame, value=value)
        ttk.Checkbutton(self.frame, text=self.say(label), variable=variable).pack(
            anchor="w", pady=2
        )
        return variable

    def number(self, label: str, value: int, low: int, high: int) -> tk.StringVar:
        variable = tk.StringVar(self.frame, value=str(value))
        ttk.Spinbox(self.row(label), from_=low, to=high, textvariable=variable, width=8).pack(
            side="left"
        )
        return variable

    def choice(self, label: str, values: Mapping[str, str], value: str) -> Choice:
        box = Choice(self, self.row(label), values, value)
        box.pack(side="left")
        return box

    def file(self, line: ttk.Frame, value: str, ask: Callable[[], Any]) -> tk.StringVar:
        """Add a path field and a Browse button."""
        variable = tk.StringVar(self.frame, value=value)

        def browse() -> None:
            if chosen := ask():
                variable.set(str(chosen))

        entry = ttk.Entry(line, textvariable=variable)
        entry.pack(side="left", fill="x", expand=True)
        ttk.Button(line, text=self.say("Browse..."), command=browse).pack(side="left", padx=4)
        return variable

    def ask_catalog(self) -> str:
        return filedialog.askopenfilename(parent=self.frame, filetypes=_CATALOG_TYPES) or ""


class Choice(ttk.Combobox):
    """A list that shows translated labels and returns the stored value."""

    def __init__(self, page: Page, parent: ttk.Frame, values: Mapping[str, str], value: str):
        self.keys_shown = list(values)
        labels = [page.say(label) for label in values.values()]
        super().__init__(
            parent, values=labels, state="readonly", width=max(12, *(len(text) for text in labels))
        )
        self.choose(value)
        # Scrolling a page must not change the value under the pointer.
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(event, lambda _event: "break")

    def choose(self, value: str) -> None:
        self.current(self.keys_shown.index(value) if value in self.keys_shown else 0)

    def value(self) -> str:
        return self.keys_shown[self.current()]


def whole_number(text: str, low: int, high: int, message: str) -> int:
    """Read a whole number, or raise ValueError with the message."""
    try:
        number = int(text)
    except ValueError:
        raise ValueError(message) from None
    if not low <= number <= high:
        raise ValueError(message)
    return number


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
        self.confirm_remove = self.check("Removing movies and Extras", options.confirm_remove)
        self.confirm_undo = self.check("Undoing a change", options.confirm_undo)
        self.heading("Movie list")
        self.double_click = self.choice(
            "Double-click on a movie", DOUBLE_CLICK, options.double_click
        )
        self.remember = self.check(
            "Remember searches, selection and layout per catalog", self.preferences.remember_views
        )
        self.whole = self.check(
            "Show ratings without decimals in the movie details", options.whole_ratings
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
                confirm_undo=self.confirm_undo.get(),
                double_click=self.double_click.value(),
                whole_ratings=self.whole.get(),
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
        self.note("Set default values for new movies in File → Default Values.")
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
        self.heading("Picture viewer")
        self.background = self.choice("Background", PICTURE_BACKGROUNDS, options.picture_background)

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
                picture_width=width,
                picture_height=height,
                picture_jpeg=self.jpeg.get(),
                picture_background=self.background.value(),
            ),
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
        self.note(
            "The password is never saved. You can also set AMC_PYTHON_PROXY_PASSWORD, or save it"
            " in the system keyring as amc-python, account proxy."
        )
        self.heading("Scripts")
        self.run_last = self.check(
            "Select and preview the last script when the Script Manager opens",
            self.options.run_last_script,
        )
        self.enable()

    def enable(self) -> None:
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
        if password := self.password.get():
            proxy.set_password(password)
        elif settings != preferences.proxy:
            # Never send the password of one server to another one.
            proxy.set_password("")
        return replace(
            preferences,
            proxy=settings,
            options=replace(preferences.options, run_last_script=self.run_last.get()),
        )


# New pages go here. The order is the order in the window.
PAGES: tuple[type[Page], ...] = (
    GeneralPage,
    CatalogsPage,
    MoviesPage,
    FoldersPage,
    ShortcutsPage,
    NetworkPage,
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
            dialog, exportselection=False, activestyle="dotbox", width=20, height=10
        )
        self.page_list.grid(row=0, column=0, sticky="ns", padx=(10, 6), pady=10)
        self.pages = []
        for kind in PAGES:
            frame = ttk.Frame(dialog, padding=(6, 10, 12, 0))
            frame.grid(row=0, column=1, sticky="nsew")
            self.pages.append(kind(window, frame))
            self.page_list.insert("end", local(window, kind.title))
        # The window keeps one size, whichever page is shown.
        dialog.update_idletasks()
        frames = [page.frame for page in self.pages]
        dialog.columnconfigure(1, minsize=max(frame.winfo_reqwidth() for frame in frames))
        dialog.rowconfigure(0, minsize=max(frame.winfo_reqheight() for frame in frames))
        buttons = ttk.Frame(dialog, padding=10)
        buttons.grid(row=1, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(
            side="left", padx=(0, 4)
        )
        self.save_button = ttk.Button(buttons, text=local(window, "Save"), command=self.accept)
        self.save_button.pack(side="left")
        self.page_list.bind("<<ListboxSelect>>", lambda _event: self.show())
        dialog.bind("<Control-Next>", lambda _event: self.step(1))
        dialog.bind("<Control-Prior>", lambda _event: self.step(-1))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", self.pressed_return)
        self.open([kind.title for kind in PAGES].index(page) if page else 0)
        dialog.resizable(False, False)
        make_modal(dialog, focus=self.page_list)

    def open(self, index: int) -> None:
        self.page_list.selection_clear(0, "end")
        self.page_list.selection_set(index)
        self.page_list.activate(index)
        self.show()

    def show(self) -> None:
        """Show the chosen page. The others leave the Tab order."""
        chosen = self.page_list.curselection()
        for index, page in enumerate(self.pages):
            if chosen and index == chosen[0]:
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
                    local(window, "Preferences"), local(window, str(error)), parent=self.dialog
                )
                return
        window._preferences = preferences
        window._use_preferences()
        from .workspace import bind_keys

        bind_keys(window)
        window._refresh_recent_catalogs()
        window._save_preferences()
        self.dialog.destroy()
        window.show_selected()


def open_preferences(self: CatalogWindow, page: str = "") -> None:
    """Edit the desktop preferences, starting with a page when its title is given."""
    PreferencesWindow(self, page)


def _use_preferences(self: CatalogWindow) -> None:
    """Pass the preferences on to the catalog service and to network requests."""
    preferences = self._preferences
    options = preferences.options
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
    # The standard choice also listens to AMC_PYTHON_PROXY.
    standard = preferences.proxy.mode == "standard"
    proxy.configure(None if standard else preferences.proxy)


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
        messagebox.showerror(title, str(error), parent=parent)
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
