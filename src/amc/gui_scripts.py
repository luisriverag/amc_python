"""AMC Script Manager."""

from __future__ import annotations

import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, BUNDLED_SCRIPTS, make_modal
from .gui_folders import pick
from .gui_layout import _wrap_toolbar
from .gui_preferences import proxy_ready
from .gui_script_debug import Debugger
from .gui_script_questions import ScriptInput, ScriptMessage, ScriptPicker
from .gui_script_tools import (
    LockFields,
    ask_script_name,
    bind_original_help,
    fill_recent,
    remember_script,
)
from .gui_script_updates import check_for_update, show_versions
from .gui_script_windows import ScriptBrowser, ScriptChoiceList, ScriptEditor, ScriptPropertiesForm
from .model import Movie
from .script_choices import keep_previews, protect_fields, script_choices
from .script_files import ScriptFiles, load_script_inputs, write_script_export
from .script_new import new_script
from .script_pictures import SCRIPT_PICTURES, apply_previews
from .script_properties import (
    NO_LANGUAGE,
    language_names,
    languages_of,
    speaks,
    with_default_values,
)
from .script_questions import ScriptMovieSkipped
from .script_runtime import (
    ScriptCancelled,
    ScriptDraft,
    ScriptSession,
    preview_catalog_script,
    save_catalog_script,
    validate_catalog_script,
)
from .script_versions import recover
from .script_web import SCRIPT_UPDATE_URL, PublisherUnits, download_script_update
from .scripts import (
    ScriptInfo,
    ScriptMergePreview,
    configure_script,
    inspect_script,
    load_script_configuration,
    save_script_configuration,
    script_metadata,
    sensitive_parameter,
)
from .texts import local_error
from .title_display import shown_title
from .translations import local
from .updates import GUIDE_URL

if TYPE_CHECKING:
    from .gui import CatalogWindow


_TITLE = "AMC Script Manager"
_SCOPES = {
    "selected": "Selected movies",
    "visible": "Shown movies",
    "checked": "Checked movies",
    "all": "All movies",
}


def run_catalog_script(self: CatalogWindow, *, lookup: bool = False) -> None:
    ScriptManager(self, lookup=lookup)


class ScriptManager:
    """Choose a script and the movies for it, preview the changes and apply them."""

    def __init__(self, window: CatalogWindow, *, lookup: bool = False) -> None:
        self.lookup = lookup
        self.window = window
        self.movies = window.selected_movies()
        self.paths: list[Path] = []
        # The scripts in the list, after the language filter.
        self.listed: list[Path] = []
        self.languages: dict[Path, tuple[str, ...]] = {}
        self.language_names: tuple[str, ...] = ()
        # Scripts that start from their declared defaults instead of the values in the file.
        self.restored: set[Path] = set()
        self.user_scripts = self.window.preferences_path.parent / "Scripts"
        self.response_file: Path | None = None
        self.current_previews: list[ScriptMergePreview] = []
        self.script_exports: tuple[tuple[str, bytes], ...] = ()
        self.input_files: dict[str, str] = {}
        self.output_names: tuple[str, ...] = ()
        self.preview_running = False
        self.cancel_requested = False
        self.approved_hosts: tuple[str, ...] = ()

        self.dialog = tk.Toplevel(self.window.winfo_toplevel())
        options = window._preferences.options
        self.allow_clear = tk.BooleanVar(
            self.dialog, options.lookup_allow_clear if lookup else options.script_allow_clear
        )
        self.watches: dict[Path, list[str]] = {}
        self.draft: ScriptDraft | None = None
        self.detailed = tk.BooleanVar(self.dialog, True)
        self.show_results = tk.BooleanVar(
            self.dialog, options.lookup_show_results if lookup else options.script_show_results
        )
        self.breakpoints: dict[Path, set[int]] = {}
        self.unit_stops: dict[Path, dict[str, set[int]]] = {}
        self.debug_editor: ScriptEditor | None = None
        self.debug_cursor = 0
        self.debug_run = False
        self.remember_options = tk.BooleanVar(self.dialog, value=False)
        self.dialog.title(
            _TITLE + (" — " + self.say("Get Information from Script") if lookup else "")
        )
        self.dialog.transient(self.window.winfo_toplevel())
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(5, weight=1)
        chooser = ttk.Frame(self.dialog)
        chooser.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        chooser.columnconfigure(0, weight=1)
        self.script_choice = ttk.Combobox(chooser, width=44, state="readonly")
        self.script_choice.grid(row=0, column=0, sticky="ew")
        ttk.Label(chooser, text=local(self.window, "Language")).grid(row=0, column=1, padx=6)
        self.language_choice = ttk.Combobox(chooser, width=14, state="readonly")
        self.language_choice.grid(row=0, column=2)
        self.list_button = ttk.Button(
            chooser, text=self.say("List") + "…", command=lambda: ScriptBrowser(self)
        )
        self.list_button.grid(row=0, column=3, padx=(6, 0))
        ttk.Button(
            chooser,
            text=self.say("Help"),
            width=-1,
            command=self.help,
        ).grid(row=0, column=4, padx=(6, 0))
        self._build_scope()
        self.sources = ttk.Frame(self.dialog)
        self.sources.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        self.details = tk.StringVar()
        ttk.Label(self.dialog, textvariable=self.details, wraplength=480, justify="left").grid(
            row=3, column=0, sticky="ew", padx=12, pady=4
        )
        self._build_results()
        self._build_toolbars()
        self._build_actions()
        self._open()

    def _build_scope(self) -> None:
        """Build the choices for the movies, and for the pictures that a script adds."""
        self.scope_bar = ttk.Frame(self.dialog)
        self.scope_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        movies = ttk.Frame(self.scope_bar)
        ttk.Label(movies, text=local(self.window, "Movies to include:")).pack(side="left")
        self.scope_choice = ttk.Combobox(movies, state="readonly", width=24)
        self.scope_choice.pack(side="left", padx=(6, 0))
        options = self.window._preferences.options
        scope = "selected" if self.lookup else options.script_scope
        if not self.lookup and scope == "selected" and not self.movies:
            scope = "visible"
        self.fill_scopes(scope)
        self.scope_choice.bind("<<ComboboxSelected>>", self.choose_scope)
        self.scope_title = ttk.Label(movies)
        self.scope_title.pack(side="left", padx=(6, 0))
        pictures = ttk.Frame(self.scope_bar)
        ttk.Label(pictures, text=local(self.window, "New pictures:")).pack(side="left")
        labels = [local(self.window, text) for text in SCRIPT_PICTURES.values()]
        self.picture_choice = ttk.Combobox(pictures, values=labels, state="readonly", width=30)
        self.picture_choice.current(
            tuple(SCRIPT_PICTURES).index(self.window._preferences.options.script_pictures)
        )
        self.picture_choice.bind("<<ComboboxSelected>>", self.choose_pictures)
        self.picture_choice.pack(side="left", padx=(6, 0))
        self.relative_picture = tk.BooleanVar(self.dialog)
        self.relative_box = ttk.Checkbutton(
            pictures,
            text=local(self.window, "Relative link"),
            variable=self.relative_picture,
            command=self.change_link,
        )
        self.relative_box.pack(side="left", padx=4)
        self.sync_link()
        self.close_after = tk.BooleanVar(
            self.dialog, value=options.lookup_close if self.lookup else options.script_close
        )
        close = ttk.Checkbutton(
            self.scope_bar,
            text=local(self.window, "Close after Apply"),
            variable=self.close_after,
            command=lambda: self.window._set_options(
                **{"lookup_close" if self.lookup else "script_close": self.close_after.get()}
            ),
        )
        self.arrange_scope = _wrap_toolbar(self.scope_bar, [movies, pictures, close])
        self.show_scope()

    def scope_movies(self, scope: str) -> list[Movie]:
        movies = self.window._movies_by_scope(scope)
        return list(self.window.service.catalog) if movies is None else movies

    def fill_scopes(self, scope: str) -> None:
        self.scope_choice.configure(
            values=[
                f"{local(self.window, text)} ({len(self.scope_movies(key))})"
                for key, text in _SCOPES.items()
            ]
        )
        self.scope_choice.current(tuple(_SCOPES).index(scope))

    def scope(self) -> str:
        return tuple(_SCOPES)[self.scope_choice.current()]

    def show_scope(self) -> None:
        """Read the movies of the choice. One movie is shown with its title."""
        self.movies = self.scope_movies(self.scope())
        title = shown_title(self.movies[0]) if len(self.movies) == 1 else ""
        self.scope_title.configure(text=title if len(title) <= 40 else title[:39] + "…")

    def choose_scope(self, _event: tk.Event | None = None) -> None:
        if not self.lookup:
            self.window._set_options(script_scope=self.scope())
        self.show_scope()
        self.arrange_scope()
        self.clear_preview()

    def change_link(self) -> None:
        self.picture_choice.current(
            tuple(SCRIPT_PICTURES).index(
                "pictures_folder" if self.relative_picture.get() else "link"
            )
        )
        self.choose_pictures()

    def sync_link(self) -> None:
        storage = self.picture_storage()
        self.relative_picture.set(storage in {"catalog_folder", "pictures_folder"})
        self.relative_box.state(
            ["!disabled" if storage in {"pictures_folder", "link"} else "disabled"]
        )

    def choose_pictures(self, _event: tk.Event | None = None) -> None:
        self.sync_link()
        self.window._set_options(script_pictures=self.picture_storage())

    def picture_storage(self) -> str:
        return tuple(SCRIPT_PICTURES)[self.picture_choice.current()]

    def _build_results(self) -> None:
        self.recording_label = tk.StringVar(value=local(self.window, "Local execution"))
        self.recording = ttk.Frame(self.dialog)
        self.recording.grid(row=4, column=0, sticky="ew", padx=12, pady=4)
        self.execution = ttk.Label(
            self.recording, textvariable=self.recording_label, wraplength=220
        )
        # The check boxes for a preview. They exist only while there is one to apply.
        self.choices: ScriptChoiceList | None = None
        self.result_summary = ""
        self.result_details = ""
        workspace = ttk.Frame(self.dialog)
        workspace.grid(row=5, column=0, sticky="nsew", padx=12, pady=4)
        workspace.rowconfigure(0, weight=1)
        workspace.columnconfigure(1, weight=1)
        library = ttk.LabelFrame(workspace, text=self.say("Scripts"))
        self.library = tk.Listbox(
            library, width=22, height=6, exportselection=False, activestyle="dotbox"
        )
        scroll = ttk.Scrollbar(library, command=self.library.yview)
        scroll.pack(side="right", fill="y")
        self.library.configure(yscrollcommand=scroll.set)
        self.library.pack(fill="both", expand=True)
        self.library.bind("<<ListboxSelect>>", self.pick_from_library)

        def fit_library(event: tk.Event | None = None) -> None:
            if self.listed and workspace.winfo_width() >= library.winfo_reqwidth() + 470:
                library.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
            else:
                library.grid_remove()

        self.fit_library = fit_library
        workspace.bind("<Configure>", fit_library)
        self.results_panel = results_panel = ttk.Frame(workspace)
        results_panel.grid(row=0, column=1, sticky="nsew")
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(1, weight=1)
        self.results = tk.Text(results_panel, width=55, height=10, state="disabled", wrap="word")
        self.results.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(results_panel, orient="vertical", command=self.results.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.results.configure(yscrollcommand=scrollbar.set)

    def _build_toolbars(self) -> None:
        self.open_button = ttk.Button(
            self.sources, text=local(self.window, "Open Script…"), command=self.open_script
        )
        recent = ttk.Menubutton(self.sources, text=local(self.window, "Recent Scripts"))
        menu = tk.Menu(recent, tearoff=False)
        menu.configure(postcommand=lambda: fill_recent(self, menu))
        recent.configure(menu=menu)
        sources: list[tk.Widget] = [
            ttk.Checkbutton(
                self.sources,
                text=local(self.window, "Remember options"),
                variable=self.remember_options,
            ),
            recent,
            self.open_button,
        ]
        commands = (
            ("New Script…", self.new_script),
            ("Open Folder…", self.open_folder),
            ("Edit Script…", self.edit_script),
            ("Properties…", self.edit_properties),
            ("Lock Fields…", self.lock_fields),
            ("Default Values", self.restore_defaults),
            ("Check for Update…", self.get_script_update),
            ("Previous Versions…", self.show_versions),
            ("Publisher’s Scripts", lambda: webbrowser.open(SCRIPT_UPDATE_URL)),
        )
        # Leave space for the result preview and bottom actions on scaled displays.
        compact = int(self.dialog.tk.call("font", "metrics", "TkDefaultFont", "-linespace")) >= 24
        if compact:
            tools = ttk.Menubutton(self.sources, text=self.say("Scripts"))
            options = tk.Menu(tools, tearoff=False)
            tools.configure(menu=options)
            sources.append(tools)
            for i, (label, command) in enumerate(commands):
                if i in (4, 6):
                    options.add_separator()
                options.add_command(label=self.say(label), command=command)
        else:
            for label, command in commands:
                sources.append(ttk.Button(self.sources, text=self.say(label), command=command))
        self.arrange_sources = _wrap_toolbar(self.sources, sources)
        self.protect_button = ttk.Checkbutton(
            self.recording,
            text=self.say("Allow clearing fields"),
            variable=self.allow_clear,
            command=self.change_clear,
        )
        self.arrange_recording = _wrap_toolbar(
            self.recording,
            [
                self.execution,
                self.protect_button,
                ttk.Checkbutton(
                    self.recording,
                    text=self.say("Show results"),
                    variable=self.show_results,
                    command=self.change_results,
                ),
                ttk.Button(
                    self.recording,
                    text=local(self.window, "Open Recording…"),
                    command=self.open_recording,
                ),
                ttk.Button(
                    self.recording,
                    text=local(self.window, "Live HTTPS…"),
                    command=self.choose_hosts,
                ),
                ttk.Button(
                    self.recording,
                    text=local(self.window, "Script Files…"),
                    command=self.choose_files,
                ),
                ttk.Button(
                    self.recording, text=local(self.window, "Clear"), command=self.clear_recording
                ),
            ],
        )
        self.recording_label.trace_add(
            "write", lambda *_: self.recording.after_idle(self.arrange_recording)
        )

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.dialog)
        actions.grid(row=6, column=0, sticky="e", padx=12, pady=4)
        self.progress = ttk.Progressbar(self.dialog, mode="determinate", length=90)
        self.progress.grid(row=8, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.progress.grid_remove()
        self.close_button = ttk.Button(actions, text="Close", command=self.cancel_or_close)
        self.close_button.pack(side="left")
        self.debug_button = ttk.Button(
            actions, text=self.say("Debugger"), command=lambda: self.preview_script(debug=True)
        )
        self.debug_button.pack(side="left", padx=(6, 0))
        self.preview_button = ttk.Button(actions, text="Preview", command=self.preview_script)
        self.preview_button.pack(side="left", padx=6)
        self.apply_button = ttk.Button(actions, text="Apply", command=self.apply, state="disabled")
        self.apply_button.pack(side="left")
        self.quick_button: ttk.Button | None = None
        self.arrange_quick_run()
        self.save_files_button = ttk.Button(
            actions,
            text=local(self.window, "Save Files…"),
            command=self.save_files,
            state="disabled",
        )
        self.save_files_button.pack(side="left", padx=6)
        for button in (
            self.close_button,
            self.debug_button,
            self.preview_button,
            self.apply_button,
            self.save_files_button,
        ):
            button.configure(width=-1)
        self.script_choice.bind("<<ComboboxSelected>>", self.select_script)
        self.language_choice.bind("<<ComboboxSelected>>", self.choose_language)
        self.dialog.bind("<Escape>", lambda _event: self.cancel_or_close())
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel_or_close)

        def script_file(action: Callable[[], None], _event: tk.Event) -> str:
            if not self.preview_running and self.open_button.instate(["!disabled"]):
                action()
            return "break"

        # getscript.dfm exposes the same File actions on the Scripts tab.
        for modifier in ("Control", "Command") if sys.platform == "darwin" else ("Control",):
            self.dialog.bind(f"<{modifier}-n>", partial(script_file, self.new_script))
            self.dialog.bind(f"<{modifier}-o>", partial(script_file, self.open_script))
        self.dialog.bind("<F9>", lambda _: self.run_saved())
        self.dialog.bind("<Shift-F9>", lambda _: self.quick_run())
        self.dialog.bind("<F5>", lambda _: self.reload_scripts())
        self.dialog.bind("<F1>", self.help)
        bind_original_help(self.dialog, technical=lambda: False)
        self.dialog.bind("<Shift-F1>", lambda _: self.guide())
        self.dialog.bind(
            "<Control-F2>", lambda _: self.cancel_or_close() if self.preview_running else None
        )
        self.dialog.bind(
            "<Control-Tab>", lambda _: self.edit_script() if not self.preview_running else None
        )

    def guide(self, section: str = "") -> str:
        page = GUIDE_URL.rsplit("/", 1)[0] + "/desktop-debugger.md"
        webbrowser.open(page + ("#" + section if section else ""))
        return "break"

    def help_keys(self) -> str:
        keys = self.say("Shift+F1") + "  " + self.say("User Guide")
        if sys.platform == "win32":
            keys += "\nCtrl+F1  " + self.say("Original AMC Help…")
        return keys

    def review_help(self, parent: tk.Toplevel) -> str:
        messagebox.showinfo(
            self.say("Review movies"),
            self.say(
                "Space checks or unchecks a change. Ctrl+Up and Ctrl+Down move between movies."
            )
            + "\n\n"
            + self.say(
                "Repeat checked fields selects matching nonempty fields on later movies. Review numbers, pictures, Extras and removals separately."
            )
            + "\n\n"
            + self.say("Finish review to see the entire batch before applying changes.")
            + "\n"
            + self.say(
                "With Show results off, Shift+F9 confirms the current preview or runs once if none is open."
            ),
            parent=parent,
        )
        return "break"

    def help(self, _event: tk.Event | None = None, *, parent: tk.Toplevel | None = None) -> str:
        if parent is None and self.choices is not None:
            return self.review_help(self.dialog)
        topic = (
            "Lookup lists scripts that get movie information. It starts with selected movies."
            if self.lookup
            else "Choose a script and movie scope. Preview changes and check protected fields before applying."
        )
        messagebox.showinfo(
            self.say("Help") + " · " + self.dialog.title(),
            self.say(topic)
            + "\n\n"
            + self.say("F5 refreshes the list. Ctrl+Tab opens the editor. F9 previews changes.")
            + "\n"
            + self.say("Finish review to see the entire batch before applying changes.")
            + "\n"
            + self.say(
                "With Show results off, Shift+F9 confirms the current preview or runs once if none is open."
            )
            + "\n\n"
            + self.help_keys(),
            parent=parent or self.dialog,
        )
        return "break"

    def change_results(self) -> None:
        key = "lookup_show_results" if self.lookup else "script_show_results"
        self.window._set_options(**{key: self.show_results.get()})
        self.toggle_results()
        self.arrange_quick_run()

    def arrange_quick_run(self) -> None:
        if self.show_results.get() or not self.window.service.is_writable:
            if self.quick_button is not None:
                self.quick_button.destroy()
                self.quick_button = None
        elif self.quick_button is None:
            # Give the optional command its own row at large display scales.
            self.quick_button = ttk.Button(
                self.dialog, text=self.say("Run and Apply…"), width=-1, command=self.quick_run
            )
            self.quick_button.grid(row=7, column=0, sticky="e", padx=18, pady=(0, 4))

        if self.quick_button is not None:
            action = "Confirm preview…" if self.choices else "Run and Apply…"
            self.quick_button.configure(text=self.say(action))

    def quick_run(self) -> str:
        """Confirm the visible snapshot, including an automatic lookup, without replaying it."""
        if (
            self.show_results.get()
            or self.preview_running
            or not self.window.service.is_writable
            or self.preview_button.instate(["disabled"])
        ):
            return "break"
        if self.choices is None:
            self.preview_script()
        choices = self.choices
        if not choices:
            return "break"
        labels = ", ".join(
            dict.fromkeys(label for names in choices.labels.values() for label in names)
        )
        if (
            not self.quick_safe
            or choices.single.get()
            or len(labels) > 400
            or any(
                len(checked) != len(choices.labels[number])
                or checked != set(choices.repeatable[number])
                for number, checked in choices.checked.items()
            )
        ):
            self.show(
                self.say("Review this batch before applying changes.")
                + "\n\n"
                + self.result_details
            )
            choices.table.focus_set()
            return "break"
        message = self.say(
            "Apply these fields to {count} movies in one edit?", count=len(self.current_previews)
        )
        choices.frame.grid_remove()
        try:
            if messagebox.askyesno(
                self.say("Confirm preview…"),
                f"{message}\n\n{self.script_choice.get()}\n{self.scope_choice.get()}\n{labels}",
                parent=self.dialog,
                default="no",
            ):
                self.apply()
        finally:
            # Declining, or failing the write, leaves the entire selection available.
            if self.dialog.winfo_exists() and self.choices is choices:
                choices.frame.grid()
        return "break"

    def change_clear(self) -> None:
        key = "lookup_allow_clear" if self.lookup else "script_allow_clear"
        self.window._set_options(**{key: self.allow_clear.get()})
        self.clear_preview()

    def toggle_results(self) -> None:
        if self.result_details:
            self.show(self.result_details if self.show_results.get() else self.result_summary)

    def run_saved(
        self, *, cursor: int = 0, step: bool = False, draft: ScriptDraft | None = None
    ) -> None:
        if self.preview_running:
            return
        self.draft = draft
        path = draft.path if draft else self.selected_path()
        self.debug_cursor = cursor
        self.debug_run = not step
        try:
            stops = path and (
                self.breakpoints.get(path) or any(self.unit_stops.get(path, {}).values())
            )
            self.preview_script(debug=bool(step or cursor or stops))
        finally:
            self.draft = None
            self.debug_cursor = 0
            self.debug_run = False

    def _open(self) -> None:
        self.finish_update()
        self.add_paths(
            [*sorted(BUNDLED_SCRIPTS.glob("*.ifs")), *sorted(self.user_scripts.glob("*.ifs"))]
        )
        if not self.paths:
            self.select_script()
        self.dialog.maxsize(
            max(480, self.dialog.winfo_screenwidth() - 48),
            max(380, self.dialog.winfo_screenheight() - 80),
        )
        make_modal(self.dialog, focus=self.script_choice if self.paths else self.open_button)
        self.arrange_scope()
        self.arrange_sources()
        self.arrange_recording()
        options = self.window._preferences.options
        last = Path(options.last_script if self.lookup else options.last_manager_script)
        if last in self.paths:
            self.list_scripts([last], self.window._preferences.script_language)
        if self.lookup and options.run_last_script and last in self.paths:

            def preview_last() -> None:
                if (
                    self.selected_path() == last
                    and self.scope() == "selected"
                    and not self.approved_hosts
                ):
                    self.run_saved()

            self.dialog.after_idle(preview_last)

    def remember_selection(self) -> None:
        path = self.selected_path()
        if path:
            key = "last_script" if self.lookup else "last_manager_script"
            self.window._set_options(**{key: str(path)})

    def reload_scripts(self) -> None:
        """Rescan the script folders and revalidate the current selection on F5."""
        if self.preview_running:
            return
        current = self.selected_path()
        folders = (BUNDLED_SCRIPTS, self.user_scripts)
        paths = [path for folder in folders for path in sorted(folder.glob("*.ifs"))]
        paths.extend(path for path in self.paths if path.parent not in folders and path.is_file())
        self.paths.clear()
        self.languages.clear()
        self.add_paths(paths, refresh=True)
        if current in self.paths and current is not None:
            self.list_scripts([current], self.window._preferences.script_language)

    def finish_update(self) -> None:
        """Take back an update that was interrupted, so the old files work again."""
        try:
            name = recover(self.user_scripts)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)
            return
        if name:
            text = local(
                self.window,
                "An update of {name} was interrupted. The files from before the update are back.",
            )
            messagebox.showinfo(_TITLE, text.format(name=name), parent=self.dialog)

    def say(self, text: str, **values: object) -> str:
        return local(self.window, text).format(**values)

    def take_grab(self) -> None:
        """Keep the main window locked after a window over this one closes."""
        if self.dialog.winfo_exists():
            self.dialog.grab_set()

    def cancel_or_close(self) -> None:
        if self.preview_running:
            self.cancel_requested = True
        else:
            self.remember_selection()
            self.dialog.destroy()

    def poll_cancel(self) -> bool:
        self.dialog.update()
        return self.cancel_requested

    def show(self, text: str) -> None:
        self.results.configure(state="normal")
        self.results.delete("1.0", "end")
        self.results.insert("1.0", text)
        self.results.configure(state="disabled")

    def clear_preview(self) -> None:
        self.quick_safe = False
        self.result_summary = self.result_details = ""
        self.current_previews.clear()
        self.script_exports = ()
        if self.choices is not None:
            self.choices.frame.destroy()
            self.choices = None
            self.arrange_quick_run()
            self.results_panel.rowconfigure(0, weight=0)
        self.apply_button.configure(state="disabled")
        self.save_files_button.configure(state="disabled")

    def selected_path(self) -> Path | None:
        index = self.script_choice.current()
        return self.listed[index] if index >= 0 else None

    def script_info(self, path: Path) -> ScriptInfo:
        info = inspect_script(path)
        return with_default_values(info) if path in self.restored else info

    def pick_from_library(self, _event: tk.Event) -> None:
        selected = self.library.curselection()
        if selected and selected[0] != self.script_choice.current() and not self.preview_running:
            self.script_choice.current(selected[0])
            self.select_script()

    def select_script(self, _event: tk.Event | None = None) -> None:
        self.library.selection_clear(0, "end")
        index = self.script_choice.current()
        if index >= 0:
            self.library.selection_set(index)
            self.library.activate(index)
            self.library.see(index)
        self.clear_preview()
        path = self.selected_path()
        self.debug_button.configure(state="disabled")
        self.preview_button.configure(state="disabled")
        if path is None:
            self.details.set(local(self.window, "Open a script file or folder to get started."))
            self.show("")
            return
        try:
            info = self.script_info(path)
            validate_catalog_script(path, fallback_units_dir=BUNDLED_SCRIPTS)
        except _SERVICE_ERRORS as error:
            self.details.set(path.name)
            self.show(
                f"{self.say('Script could not be loaded.')}\n{local_error(self.window, error)}"
            )
            return
        self.details.set(
            " · ".join(item for item in (info.title, info.version, info.description) if item)
        )
        evidence = "No provider verification for this copy."
        if path.parent == BUNDLED_SCRIPTS:
            evidence = {
                "SwapFields.ifs": "Offline field swap tested.",
                "Add Actor Extra.ifs": "Offline actor example tested.",
                "omdb.ifs": "Compatibility revision tested with a recording. Live provider unverified.",
            }.get(path.name, "Bundled for discovery. Provider and apply behavior unverified.")
        notes = [
            self.say("Syntax and shared units loaded."),
            self.say(evidence),
            *(
                self.say("Option {name} = {value}", name=option.name, value=option.value)
                for option in info.options
            ),
            *(
                self.say(
                    "Parameter {name}: {description}", name=item.name, description=item.description
                )
                for item in info.parameters
            ),
            *info.metadata_warnings,
        ]
        self.show("\n".join(notes))
        self.debug_button.configure(state="normal")
        self.preview_button.configure(state="normal")

    def add_paths(self, new_paths: list[Path], *, refresh: bool = False) -> None:
        if not new_paths and not refresh:
            return
        languages = languages_of(new_paths, lookup=self.lookup)
        if self.lookup:
            excluded = set(new_paths) - languages.keys()
            self.paths = [path for path in self.paths if path not in excluded]
            for path in excluded:
                self.languages.pop(path, None)
        new_paths = list(languages)
        for path in new_paths:
            if path not in self.paths:
                self.paths.append(path)
        self.languages.update(languages)
        self.language_names = language_names(self.languages.values())
        self.language_choice.configure(
            values=[
                local(self.window, "All languages"),
                *(
                    local(self.window, "Not stated") if name == NO_LANGUAGE else name
                    for name in self.language_names
                ),
            ]
        )
        wanted = self.window._preferences.script_language
        self.list_scripts(new_paths, wanted)

    def list_scripts(self, preferred: list[Path], wanted: str) -> None:
        """Fill the list for a language and select the first preferred script in it."""
        folded = [name.casefold() for name in self.language_names]
        index = folded.index(wanted.casefold()) + 1 if wanted.casefold() in folded else 0
        listed = [path for path in self.paths if not index or speaks(self.languages[path], wanted)]
        chosen = next((path for path in preferred if path in listed), None)
        if chosen is None and preferred:
            # A script that was just opened or saved must not be hidden by the filter.
            index, listed, chosen = 0, self.paths, preferred[0]
        self.listed = list(listed)
        self.library.delete(0, "end")
        if listed:
            self.library.insert("end", *(path.name for path in listed))
        self.fit_library()
        self.language_choice.current(index)
        self.script_choice.configure(
            values=[
                f"{path.name} — {'Bundled' if path.parent == BUNDLED_SCRIPTS else path.parent.name}"
                for path in self.listed
            ]
        )
        if self.listed:
            self.script_choice.current(self.listed.index(chosen) if chosen else 0)
        else:
            self.script_choice.set("")
        self.select_script()

    def choose_language(self, _event: tk.Event | None = None) -> None:
        """Limit the list to one site language, and remember the choice."""
        index = self.language_choice.current()
        wanted = self.language_names[index - 1] if index > 0 else ""
        current = self.selected_path()
        keep = current is not None and speaks(self.languages[current], wanted)
        self.list_scripts([current] if keep and current is not None else [], wanted)
        self.window._preferences = replace(self.window._preferences, script_language=wanted)
        self.window._save_preferences()

    def restore_defaults(self) -> None:
        """Set options and parameters back to the defaults that the script declares."""
        path = self.selected_path()
        if path is None:
            return
        try:
            info = with_default_values(inspect_script(path))
            settings = self.settings_path(path)
            if settings.is_file():
                save_script_configuration(replace(info, parameters=()), settings)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)
            return
        self.restored.add(path)
        self.select_script()
        self.show(
            local(self.window, "Default values restored.")
            + "\n"
            + self.results.get("1.0", "end-1c")
        )

    def settings_path(self, path: Path) -> Path:
        return self.window.preferences_path.parent / "script-options" / (path.name + ".json")

    def open_script(self) -> None:
        picked = pick(
            self.window,
            "scripts",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=local(self.window, "Open AMC script"),
            filetypes=[("AMC scripts", "*.ifs")],
        )
        if picked:
            self.open_recent(Path(picked))

    def open_recent(self, path: Path) -> None:
        if not path.is_file():
            messagebox.showerror(
                _TITLE,
                local(self.window, "The file {name} is not there any more.").format(name=path),
                parent=self.dialog,
            )
            return
        self.add_paths([path])
        remember_script(self.window, path)

    def new_script(self) -> None:
        """Ask for a name, then open the editor. The file is made when you save."""
        name = ask_script_name(self.window, self.dialog, "New Script")
        if name is None:
            return
        path = self.user_scripts / name
        if path.exists():
            messagebox.showerror(
                _TITLE,
                local(self.window, "A script with the name {name} already exists.").format(
                    name=name
                ),
                parent=self.dialog,
            )
            return
        ScriptEditor(self, path, new_script(name))

    def show_versions(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        try:
            show_versions(self, path.name)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)

    def files_changed(self, name: str) -> None:
        """Read a script again after its files changed. It can be gone now."""
        path = self.user_scripts / name
        if not path.is_file() and path in self.paths:
            self.paths.remove(path)
            path = BUNDLED_SCRIPTS / name
        if path in self.paths or path.is_file():
            self.add_paths([path])
        else:
            self.list_scripts([], self.window._preferences.script_language)

    def open_folder(self) -> None:
        picked = pick(
            self.window,
            "scripts",
            filedialog.askdirectory,
            parent=self.dialog,
            title=local(self.window, "Open scripts folder"),
        )
        if not picked:
            return
        try:
            candidates = sorted(Path(picked).glob("*.ifs"))
            if not candidates:
                messagebox.showinfo(
                    _TITLE,
                    local(self.window, "No .ifs scripts found in this folder."),
                    parent=self.dialog,
                )
                return
            self.add_paths(candidates)
        except OSError as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)

    def save_script(self, destination: Path, payload: bytes, units: dict[str, str]) -> None:
        save_catalog_script(
            destination,
            payload,
            fallback_units_dir=BUNDLED_SCRIPTS,
            pinned_units=units or None,
        )

    def is_bundled(self, path: Path) -> bool:
        return path.parent.resolve() == BUNDLED_SCRIPTS.resolve()

    def copy_path(self, path: Path) -> Path:
        """Return where edits of a script are saved. Bundled scripts stay unchanged."""
        return self.user_scripts / path.name if self.is_bundled(path) else path

    def save_copy(
        self, path: Path, payload: bytes, units: dict[str, str], parent: tk.Toplevel
    ) -> bool:
        """Save an edited script. Return False when the person or a check stopped it."""
        destination = self.copy_path(path)
        if (
            self.is_bundled(path)
            and destination.exists()
            and not messagebox.askyesno(
                local(self.window, "Save User Copy"),
                local(self.window, "Replace the existing user copy of {name}?").format(
                    name=path.name
                ),
                parent=parent,
            )
        ):
            return False
        try:
            self.save_script(destination, payload, units)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not save script"),
                local_error(parent, error),
                parent=parent,
            )
            return False
        return True

    def edit_script(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        try:
            ScriptEditor(self, path)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)

    def edit_properties(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        names = [name for name in self.language_names if name != NO_LANGUAGE]
        try:
            ScriptPropertiesForm(self, path, names)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, local_error(self.dialog, error), parent=self.dialog)

    def get_script_update(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        if not messagebox.askyesno(
            local(self.window, "Check for Script Update"),
            local(self.window, "Check the AMC publisher for {name}?").format(name=path.name),
            parent=self.dialog,
        ) or not proxy_ready(self.window, self.dialog):
            return
        installed = check_for_update(self, path, download_script_update, PublisherUnits().download)
        if installed is not None:
            self.add_paths([installed])

    def open_recording(self) -> None:
        picked = pick(
            self.window,
            "scripts",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=local(self.window, "Open response recording"),
            filetypes=[("JSON recordings", "*.json")],
        )
        if picked:
            self.response_file = Path(picked)
            self.recording_label.set(self.response_file.name)
            self.select_script()

    def clear_recording(self) -> None:
        self.response_file = None
        self.recording_label.set(local(self.window, "Local execution"))
        self.select_script()

    def choose_field(
        self,
        labels: tuple[str, ...],
        default: int = 0,
        caption: str = _TITLE,
        message: str = "",
    ) -> int | None:
        """Let the person choose one entry. None stops the run."""
        return ScriptPicker(
            self.window,
            self.dialog,
            caption,
            message,
            labels,
            default=default,
            several=self.preview_running and len(self.movies) > 1,
            running=self.preview_running,
        ).ask()

    def tell(self, caption: str, message: str, *, question: bool = False) -> bool | None:
        """Show a message of the script. None stops the run."""
        several = len(self.movies) > 1
        return ScriptMessage(
            self.window, self.dialog, caption, message, question=question, several=several
        ).ask()

    def ask_text(self, caption: str, message: str, default: str) -> str | None:
        several = len(self.movies) > 1
        return ScriptInput(
            self.window, self.dialog, caption, message, default, several=several
        ).ask()

    def choose_hosts(self) -> None:
        raw = simpledialog.askstring(
            local(self.window, "Live HTTPS"),
            local(
                self.window,
                "Approved hostnames for this preview, separated by commas. Scripts can send movie data to these hosts. Leave blank for offline use.",
            ),
            parent=self.dialog,
        )
        if raw is not None:
            self.clear_preview()
            self.approved_hosts = tuple(h.strip() for h in raw.split(",") if h.strip())
            self.recording_label.set(
                local(self.window, "Live HTTPS" if self.approved_hosts else "Local execution")
            )

    def choose_files(self) -> None:
        """Approve the files a script may read, and name those it may create."""
        window = tk.Toplevel(self.dialog)
        window.title(local(self.window, "Script Files"))
        window.transient(self.dialog)
        window.columnconfigure(0, weight=1)
        body = ttk.Frame(window, padding=12)
        body.grid(sticky="nsew")
        chosen = dict(self.input_files)
        ttk.Label(body, text=local(self.window, "Files the script may read")).grid(sticky="w")
        listing = tk.Listbox(body, width=70, height=5)
        listing.grid(sticky="ew")

        def refill() -> None:
            listing.delete(0, "end")
            for name, source in chosen.items():
                listing.insert("end", f"{name}  ←  {source}")

        def add_file() -> None:
            picked = filedialog.askopenfilename(
                parent=window, title=local(self.window, "Add a file for the script")
            )
            if not picked:
                return
            name = simpledialog.askstring(
                local(self.window, "Script Files"),
                local(self.window, "Path the script uses for this file."),
                initialvalue=Path(picked).name,
                parent=window,
            )
            if name and name.strip():
                chosen[name.strip()] = picked
                refill()

        def remove_file() -> None:
            if selection := listing.curselection():
                del chosen[list(chosen)[selection[0]]]
                refill()

        buttons = ttk.Frame(body)
        buttons.grid(sticky="w", pady=6)
        add_button = ttk.Button(buttons, text=local(self.window, "Add File…"), command=add_file)
        add_button.pack(side="left")
        ttk.Button(buttons, text=local(self.window, "Remove"), command=remove_file).pack(
            side="left", padx=6
        )
        ttk.Label(
            body, text=local(self.window, "Files the script may create, one path per line")
        ).grid(sticky="w")
        outputs = tk.Text(body, width=70, height=4)
        outputs.grid(sticky="ew")
        outputs.insert("1.0", "\n".join(self.output_names))
        ttk.Label(
            body,
            text="The script never writes to your folders. Use Save Files after the preview.",
            wraplength=520,
        ).grid(sticky="w", pady=6)

        def accept() -> None:
            names = tuple(
                line.strip() for line in outputs.get("1.0", "end").splitlines() if line.strip()
            )
            try:
                ScriptFiles(load_script_inputs(chosen.items()), names)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(self.window, "Script Files"), local_error(window, error), parent=window
                )
                return
            self.input_files.clear()
            self.input_files.update(chosen)
            self.output_names = names
            self.clear_preview()
            close()

        def close() -> None:
            window.destroy()
            self.dialog.grab_set()

        footer = ttk.Frame(body)
        footer.grid(sticky="e")
        ttk.Button(footer, text=local(self.window, "Cancel"), command=close).pack(side="left")
        ttk.Button(footer, text=local(self.window, "Use These Files"), command=accept).pack(
            side="left", padx=6
        )
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda _event: close())
        refill()
        make_modal(window, focus=add_button)

    def save_files(self) -> None:
        picked = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=local(self.window, "Save script files"),
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip")],
        )
        if not picked:
            return
        try:
            write_script_export(Path(picked), self.script_exports)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Save script files"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )

    def ask_options(self, info: ScriptInfo) -> dict[str, int] | None:
        """Ask for the value of every script option. None means Cancel."""
        options: dict[str, int] = {}
        for option in info.options:
            if option.values:
                default = next(
                    (i for i, (value, _) in enumerate(option.values) if value == option.value),
                    0,
                )
                index = self.choose_field(
                    tuple(label for _, label in option.values), default, option.name
                )
                if index is None:
                    return None
                options[option.name] = option.values[index][0]
            else:
                value = simpledialog.askinteger(
                    _TITLE, option.name, initialvalue=option.value, parent=self.dialog
                )
                if value is None:
                    return None
                options[option.name] = value
        return options

    def ask_parameters(self, info: ScriptInfo) -> dict[str, str] | None:
        """Ask for the value of every script parameter. None means Cancel."""
        parameters: dict[str, str] = {}
        for parameter in info.parameters:
            parameter_value = simpledialog.askstring(
                _TITLE,
                parameter.description or parameter.name,
                initialvalue="" if sensitive_parameter(parameter.name) else parameter.value,
                parent=self.dialog,
                **({"show": "*"} if sensitive_parameter(parameter.name) else {}),
            )
            if parameter_value is None:
                return None
            parameters[parameter.name] = parameter_value
        return parameters

    def set_running(self, running: bool) -> None:
        """Lock the controls during a preview. Close then cancels it."""
        self.preview_running = running
        self.library.configure(state="disabled" if running else "normal")
        if running:
            self.cancel_requested = False
            self.progress.configure(value=0, maximum=len(self.movies) or 1)
            self.progress.grid()
        else:
            self.progress.grid_remove()
        state = "disabled" if running else "!disabled"
        for control in (
            *self.sources.winfo_children(),
            *self.recording.winfo_children(),
            self.preview_button,
            self.quick_button,
            self.debug_button,
            self.list_button,
        ):
            if isinstance(control, (ttk.Button, ttk.Menubutton, ttk.Checkbutton)):
                control.state([state])
        for box in (self.script_choice, self.language_choice, self.scope_choice):
            box.state([state])
        self.close_button.configure(
            text=local(self.window, "Cancel Preview") if running else local(self.window, "Close")
        )

    def preview_script(self, *, debug: bool = False) -> None:
        self.clear_preview()
        path = self.draft.path if self.draft else self.selected_path()
        if path is None:
            return
        self.show_scope()
        try:
            info = (
                script_metadata(self.draft.payload, path) if self.draft else self.script_info(path)
            )
            if not info.requires_movies:
                # AMC gives these scripts a single temporary record, never a real movie.
                self.movies = []
            elif not self.movies:
                self.show(local(self.window, "There are no movies for this choice."))
                return
            if self.lookup and not info.get_info:
                self.show(
                    self.say(
                        "Open the Script Manager to run scripts that do not get movie information."
                    )
                )
                return
            if (
                self.approved_hosts
                and not self.response_file
                and not proxy_ready(self.window, self.dialog)
            ):
                return
            if self.approved_hosts and (
                self.response_file
                or not messagebox.askyesno(
                    local(self.window, "Live HTTPS"),
                    local(
                        self.window, "Allow {name} to send requests for {count} movies to {hosts}?"
                    ).format(
                        name=path.name, count=len(self.movies), hosts=", ".join(self.approved_hosts)
                    ),
                    parent=self.dialog,
                )
            ):
                if self.response_file:
                    self.show(local(self.window, "Clear the recording before using live HTTPS."))
                return
            settings = self.settings_path(path)
            if self.draft is None and self.remember_options.get() and settings.is_file():
                info = load_script_configuration(info, settings)
            options = self.ask_options(info)
            if options is None:
                return
            if self.draft is None and self.remember_options.get() and options:
                save_script_configuration(
                    replace(configure_script(info, options=options), parameters=()), settings
                )
            parameters = self.ask_parameters(info)
            if parameters is None:
                return
            if any(self.window.service.catalog.get(movie.number) != movie for movie in self.movies):
                self.show(
                    local(
                        self.window,
                        "The selected movies changed. Reopen the Script Manager and preview again.",
                    )
                )
                return
        except _SERVICE_ERRORS as error:
            self.show(local_error(self.window, error))
            return
        if self.draft is None:
            self.remember_selection()
            remember_script(self.window, path)
        self.set_running(True)
        try:
            self.preview_batch(path, options, parameters, debug=debug)
        finally:
            self.approved_hosts = ()
            if not self.response_file:
                self.recording_label.set(local(self.window, "Local execution"))
            self.set_running(False)

    def preview_movie(
        self,
        path: Path,
        index: int,
        session: ScriptSession,
        file_inputs: dict[str, bytes],
        options: dict[str, int],
        parameters: dict[str, str],
    ) -> ScriptMergePreview:
        catalog_path = self.window.service.path
        return preview_catalog_script(
            path,
            self.movies[index] if self.movies else Movie(),
            iteration=index,
            iteration_count=len(self.movies) or 1,
            session=session,
            draft=self.draft,
            catalog_name=catalog_path.name if catalog_path else "",
            file_inputs=file_inputs,
            file_outputs=self.output_names,
            web_hosts=self.approved_hosts,
            choose_field=self.choose_field,
            choose_tree=lambda caption, message, labels: self.choose_field(
                labels, caption=caption, message=message
            ),
            prompt_input=self.ask_text,
            options=options,
            parameters=parameters,
            responses=self.response_file,
            metadata=self.window.service.catalog.metadata,
            confirm=lambda caption, message: self.tell(caption, message, question=True),
            # Cancel stops the run, like Abort in AMC's own message window.
            notify=lambda message: self.tell(_TITLE, message) is not None,
            cancelled=self.poll_cancel,
            fallback_units_dir=BUNDLED_SCRIPTS,
        )

    def preview_batch(
        self,
        path: Path,
        options: dict[str, int],
        parameters: dict[str, str],
        *,
        debug: bool = False,
    ) -> None:
        session = ScriptSession()
        debugger = Debugger(self, session, path) if debug else None
        if debugger:
            session.trace = debugger.trace
        caption = self.dialog.title()
        try:
            self._run_batch(path, options, parameters, session, debugger, caption)
        finally:
            self.dialog.title(caption)
            if debugger:
                debugger.close()

    def _run_batch(
        self,
        path: Path,
        options: dict[str, int],
        parameters: dict[str, str],
        script_session: ScriptSession,
        debugger: Debugger | None,
        caption: str,
    ) -> None:
        outcomes = []
        before, after = self.say("Before"), self.say("After")
        failures = skipped = 0
        try:
            file_inputs = load_script_inputs(self.input_files.items())
        except _SERVICE_ERRORS as error:
            self.show(self.say("Failed: {error}", error=local_error(self.window, error)))
            return
        for index, movie in enumerate(self.movies or [Movie()], 1):
            self.progress.configure(value=index)
            self.dialog.title(f"{caption} ({index}/{len(self.movies) or 1})")
            if debugger:
                debugger.number = movie.number
            heading = f"#{movie.number} {shown_title(movie)}" if self.movies else path.name
            progress = self.say(
                "Previewing {index} of {total}", index=index, total=len(self.movies) or 1
            )
            self.show(f"{progress}\n{heading}")
            self.dialog.update_idletasks()
            try:
                preview: ScriptMergePreview | None = self.preview_movie(
                    path, index - 1, script_session, file_inputs, options, parameters
                )
                if not self.movies:
                    outcomes.append(
                        self.say("Ran once without a movie. The catalog has not changed.")
                    )
                    continue
                if preview and not self.allow_clear.get():
                    preview = protect_fields(movie, preview, self.window.service.catalog.metadata)
            except ScriptCancelled:
                self.clear_preview()
                self.show(local(self.window, "Preview cancelled. The catalog has not changed."))
                return
            except ScriptMovieSkipped:
                skipped += 1
                outcomes.append(f"{heading}\n{local(self.window, 'Skipped. No changes.')}")
                continue
            except _SERVICE_ERRORS as error:
                failures += 1
                error_text = local_error(self.window, error)
                if error_text.startswith("no recorded script"):
                    error_text += "\n" + self.say("Open a response recording for this script.")
                outcomes.append(heading + "\n" + self.say("Failed: {error}", error=error_text))
                continue
            if preview and preview.changes:
                self.current_previews.append(preview)
                changes = "\n\n".join(
                    f"{item.label}\n{before}: {item.before[:1200]}\n{after}: {item.after[:1200]}"
                    for item in script_choices(preview)
                )
                outcomes.append(f"{heading}\n{changes}")
            else:
                outcomes.append(heading + "\n" + self.say("The script made no changes."))
        if self.movies:
            unchanged = len(self.movies) - len(self.current_previews) - failures - skipped
            counts = self.say(
                "{changed} to change · {unchanged} unchanged · {failed} failed",
                changed=len(self.current_previews),
                unchanged=unchanged,
                failed=failures,
            )
            if skipped:
                counts += self.say(" · {count} skipped", count=skipped)
            if len(self.movies) > 1:
                outcomes.insert(0, counts)
            self.result_summary = counts
        if self.poll_cancel():
            self.clear_preview()
            self.show(local(self.window, "Preview cancelled. The catalog has not changed."))
            return
        self.script_exports = script_session.exports
        self.quick_safe = not (failures or skipped or self.script_exports)
        if self.script_exports:
            self.save_files_button.configure(state="normal")
            outcomes.append(
                self.say(
                    "Files to save: {names}", names=", ".join(n for n, _data in self.script_exports)
                )
            )
        self.result_details = "\n\n".join(outcomes)
        if failures or self.script_exports or not self.current_previews:
            self.result_summary = self.result_details
        self.toggle_results()
        if self.current_previews and self.window.service.is_writable:
            self.show_choices()

    def show_choices(self) -> None:
        """List the changes of the preview with check boxes, above the full text."""
        self.choices = ScriptChoiceList(
            self.results_panel,
            self.choices_changed,
            self.show_change,
            self.window,
            self.discard_results,
        )
        self.choices.load(
            self.current_previews, {movie.number: shown_title(movie) for movie in self.movies}
        )
        self.results_panel.rowconfigure(0, weight=1)
        self.choices.frame.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, 6))
        self.arrange_quick_run()
        if self.show_results.get() and not self.draft:
            if self.lookup and len(self.current_previews) > 1:
                self.choices.single.set(True)
                self.choices.change_mode()
            self.choices.table.focus_set()

    def discard_results(self) -> None:
        self.clear_preview()
        self.show(self.say("Preview cancelled. The catalog has not changed."))
        self.preview_button.focus_set()

    def choices_changed(self) -> None:
        chosen = (
            self.choices is not None
            and not self.choices.single.get()
            and any(self.choices.checked.values())
        )
        self.apply_button.configure(state="normal" if chosen else "disabled")

    def show_change(self, number: int, label: str) -> None:
        """Scroll the full preview text to a movie or to one of its changes."""
        if not self.show_results.get():
            return
        if place := self.results.search(f"#{number} ", "1.0", stopindex="end"):
            if label:
                place = self.results.search(f"\n{label}\n", place, stopindex="end") or place
            self.results.see("end")
            self.results.see(place)

    def apply(self) -> None:
        if self.choices is not None:
            self.apply_review(self.current_previews, self.choices, self.dialog)

    def apply_review(
        self, previews: list[ScriptMergePreview], choices: ScriptChoiceList, parent: tk.Toplevel
    ) -> bool:
        """Commit a reviewed snapshot, never re-running the script on Apply."""
        if not previews or choices.single.get() or not any(choices.checked.values()):
            return False
        from_editor = parent is not self.dialog
        try:
            if any(self.window.service.catalog.get(movie.number) != movie for movie in self.movies):
                reason = self.say(
                    "The selected movies changed. Reopen the Script Manager before applying."
                )
                if from_editor:
                    messagebox.showwarning(_TITLE, reason, parent=parent)
                else:
                    self.clear_preview()
                    self.show(reason)
                return False
            first = previews[0]
            if any(p.source_hash != first.source_hash for p in previews):
                raise ValueError("Script changed during preview. Preview again.")
            kept = keep_previews(
                self.window.service.catalog.get,
                previews,
                choices.checked,
                self.window.service.catalog.metadata,
            )
            numbers = ScriptSession.new_numbers(kept)
            # The script scope can be broader than the main window selection.
            table = self.window.table
            selected = table.selection()
            focus = table.focus()
            focused = int(focus) if focus in selected else None
            result = apply_previews(
                self.window.service,
                kept,
                self.picture_storage(),
                extra_storage=self.window._preferences.options.script_extra_pictures,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not save script changes"),
                local_error(parent, error),
                parent=parent,
            )
            return False
        total = len(self.movies)
        if not from_editor and self.close_after.get():
            self.dialog.destroy()
        reveal = numbers.get(focused, focused) if focused is not None else None
        self.window.refresh(reveal=reveal)
        if numbers:
            # Follow just the previously selected movies through swaps and filters.
            renumbered = [str(numbers.get(n, n)) for n in map(int, selected)]
            rows = [row for row in renumbered if table.exists(row)]
            table.selection_set(rows)
            if rows:
                target = str(reveal) if str(reveal) in rows else rows[0]
                table.focus(target)
                table.see(target)
            else:
                table.focus("")
        if total > 1:
            self.window._report_batch(len(kept), total)
        if self.dialog.winfo_exists():
            self.fill_scopes(self.scope())
            self.show_scope()
            self.clear_preview()
            self.show(
                local(self.window, "Changes saved in {count} movies.").format(count=len(kept))
            )
        if result.problems:
            owner = parent if parent.winfo_exists() else self.window.winfo_toplevel()
            messagebox.showwarning(
                _TITLE,
                local(self.window, "Some pictures stay in the catalog:")
                + "\n"
                + "\n".join(result.problems[:10]),
                parent=owner,
            )
        return True

    def lock_fields(self) -> None:
        LockFields(self)
