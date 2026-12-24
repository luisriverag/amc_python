"""AMC Script Manager."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from dataclasses import replace
from difflib import unified_diff
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, BUNDLED_SCRIPTS, make_modal
from .gui_layout import _wrap_toolbar
from .model import Movie
from .script_files import ScriptFiles, load_script_inputs, write_script_export
from .script_runtime import (
    ScriptCancelled,
    ScriptSession,
    _pinned_units,
    _read_source,
    decode_script_source,
    preview_catalog_script,
    review_script_update,
    save_catalog_script,
    validate_catalog_script,
)
from .script_web import SCRIPT_UPDATE_URL, PublisherUnits, download_script_update
from .scripts import (
    ScriptInfo,
    ScriptMergePreview,
    configure_script,
    inspect_script,
    load_script_configuration,
    save_script_configuration,
    sensitive_parameter,
)
from .translations import local
from .write_guard import revision, writing

if TYPE_CHECKING:
    from .gui import CatalogWindow


_TITLE = "AMC Script Manager"


def run_catalog_script(self: CatalogWindow) -> None:
    movies = self.selected_movies()
    if movies:
        ScriptManager(self, movies)
        return
    parent = self.winfo_toplevel()
    messagebox.showinfo(_TITLE, local(parent, "Select one or more movies first."), parent=parent)


class ScriptManager:
    """The Script Manager for the movies that were selected when it opened."""

    def __init__(self, window: CatalogWindow, movies: list[Movie]) -> None:
        self.window = window
        self.movies = movies
        self.paths: list[Path] = []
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
        self.remember_options = tk.BooleanVar(self.dialog, value=False)
        self.dialog.title(_TITLE)
        self.dialog.transient(self.window.winfo_toplevel())
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(5, weight=1)
        scope = (
            self.movies[0].display_title()
            if len(self.movies) == 1
            else f"{len(self.movies)} selected movies"
        )
        ttk.Label(self.dialog, text=scope).grid(row=0, column=0, sticky="w", padx=12, pady=4)

        self.script_choice = ttk.Combobox(self.dialog, width=52, state="readonly")
        self.script_choice.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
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

    def _build_results(self) -> None:
        self.recording_label = tk.StringVar(value="Local execution")
        self.recording = ttk.Frame(self.dialog)
        self.recording.grid(row=4, column=0, sticky="ew", padx=12, pady=4)
        self.execution = ttk.Label(
            self.recording, textvariable=self.recording_label, wraplength=220
        )
        results_panel = ttk.Frame(self.dialog)
        results_panel.grid(row=5, column=0, sticky="nsew", padx=12, pady=4)
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(0, weight=1)
        self.results = tk.Text(results_panel, width=55, height=10, state="disabled", wrap="word")
        self.results.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(results_panel, orient="vertical", command=self.results.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.results.configure(yscrollcommand=scrollbar.set)

    def _build_toolbars(self) -> None:
        ttk.Checkbutton(self.sources, text="Remember options", variable=self.remember_options).pack(
            side="left"
        )
        self.open_button = ttk.Button(
            self.sources, text=local(self.window, "Open Script…"), command=self.open_script
        )
        self.arrange_sources = _wrap_toolbar(
            self.sources,
            [
                ttk.Button(
                    self.sources, text=local(self.window, "Lock Fields…"), command=self.lock_fields
                ),
                self.open_button,
                ttk.Button(
                    self.sources, text=local(self.window, "Open Folder…"), command=self.open_folder
                ),
                ttk.Button(
                    self.sources, text=local(self.window, "Edit Script…"), command=self.edit_script
                ),
                ttk.Button(
                    self.sources,
                    text=local(self.window, "Check for Update…"),
                    command=self.get_script_update,
                ),
                ttk.Button(
                    self.sources,
                    text=local(self.window, "Publisher’s Scripts"),
                    command=lambda: webbrowser.open(SCRIPT_UPDATE_URL),
                ),
            ],
        )
        self.arrange_recording = _wrap_toolbar(
            self.recording,
            [
                self.execution,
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
        self.close_button = ttk.Button(actions, text="Close", command=self.cancel_or_close)
        self.close_button.pack(side="left")
        self.preview_button = ttk.Button(actions, text="Preview", command=self.preview_script)
        self.preview_button.pack(side="left", padx=6)
        self.apply_button = ttk.Button(actions, text="Apply", command=self.apply, state="disabled")
        self.apply_button.pack(side="left")
        self.save_files_button = ttk.Button(
            actions,
            text=local(self.window, "Save Files…"),
            command=self.save_files,
            state="disabled",
        )
        self.save_files_button.pack(side="left", padx=6)
        self.script_choice.bind("<<ComboboxSelected>>", self.select_script)
        self.dialog.bind("<Escape>", lambda _event: self.cancel_or_close())
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel_or_close)

    def _open(self) -> None:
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
        self.arrange_sources()
        self.arrange_recording()

    def cancel_or_close(self) -> None:
        if self.preview_running:
            self.cancel_requested = True
        else:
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
        self.current_previews.clear()
        self.script_exports = ()
        self.apply_button.configure(state="disabled")
        self.save_files_button.configure(state="disabled")

    def selected_path(self) -> Path | None:
        index = self.script_choice.current()
        return self.paths[index] if index >= 0 else None

    def select_script(self, _event: tk.Event | None = None) -> None:
        self.clear_preview()
        path = self.selected_path()
        self.preview_button.configure(state="disabled")
        if path is None:
            self.details.set("Open a script file or folder to get started.")
            self.show("")
            return
        try:
            info = inspect_script(path)
            validate_catalog_script(path, fallback_units_dir=BUNDLED_SCRIPTS)
        except _SERVICE_ERRORS as error:
            self.details.set(path.name)
            self.show(f"Script could not be loaded.\n{error}")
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
            "Syntax and shared units loaded.",
            evidence,
            *(f"Option {option.name} = {option.value}" for option in info.options),
            *(f"Parameter {item.name}: {item.description}" for item in info.parameters),
            *info.metadata_warnings,
        ]
        self.show("\n".join(notes))
        self.preview_button.configure(state="normal")

    def add_paths(self, new_paths: list[Path]) -> None:
        if not new_paths:
            return
        for path in new_paths:
            if path not in self.paths:
                self.paths.append(path)
        self.script_choice.configure(
            values=[
                f"{path.name} — {'Bundled' if path.parent == BUNDLED_SCRIPTS else path.parent.name}"
                for path in self.paths
            ]
        )
        self.script_choice.current(self.paths.index(new_paths[0]))
        self.select_script()

    def open_script(self) -> None:
        picked = filedialog.askopenfilename(
            parent=self.dialog,
            title=local(self.dialog, "Open AMC script"),
            filetypes=[("AMC scripts", "*.ifs")],
        )
        if picked:
            self.add_paths([Path(picked)])

    def open_folder(self) -> None:
        picked = filedialog.askdirectory(
            parent=self.dialog, title=local(self.dialog, "Open scripts folder")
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
            messagebox.showerror(_TITLE, str(error), parent=self.dialog)

    def save_script(self, destination: Path, payload: bytes, units: dict[str, str]) -> None:
        save_catalog_script(
            destination,
            payload,
            fallback_units_dir=BUNDLED_SCRIPTS,
            pinned_units=units or None,
        )

    def edit_script(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        try:
            source = _read_source(path)
            # An edited revision keeps the private companions of the one it started from.
            units = _pinned_units(path, source)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(_TITLE, str(error), parent=self.dialog)
            return
        bundled = path.parent.resolve() == BUNDLED_SCRIPTS.resolve()
        destination = self.user_scripts / path.name if bundled else path
        editor = tk.Toplevel(self.dialog)
        editor.title(f"Edit Script — {path.name}")
        editor.transient(self.dialog)
        editor.rowconfigure(0, weight=1)
        editor.columnconfigure(0, weight=1)
        code = tk.Text(editor, width=78, height=22, wrap="none", undo=True)
        code.grid(row=0, column=0, sticky="nsew")
        code.insert("1.0", source)
        scroll = ttk.Scrollbar(editor, command=code.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(editor, orient="horizontal", command=code.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        code.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        actions = ttk.Frame(editor, padding=8)
        actions.grid(row=2, column=0, columnspan=2, sticky="ew")

        def close_editor() -> None:
            editor.destroy()
            self.dialog.grab_set()

        def save_source() -> None:
            if (
                bundled
                and destination.exists()
                and not messagebox.askyesno(
                    local(editor, "Save User Copy"),
                    f"Replace the existing user copy of {path.name}?",
                    parent=editor,
                )
            ):
                return
            try:
                self.save_script(destination, code.get("1.0", "end-1c").encode("utf-8"), units)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(editor, "Could not save script"), str(error), parent=editor
                )
                return
            close_editor()
            self.add_paths([destination])

        ttk.Button(actions, text="Cancel", command=close_editor).pack(side="right")
        ttk.Button(
            actions, text="Save User Copy" if bundled else "Save Script", command=save_source
        ).pack(side="right", padx=4)
        editor.protocol("WM_DELETE_WINDOW", close_editor)
        editor.bind("<Escape>", lambda _event: close_editor())
        make_modal(editor, focus=code)

    def confirm_update(self, explanation: str, difference: str) -> bool:
        """Show the changes in a downloaded script. Return whether to install it."""
        review = tk.Toplevel(self.dialog)
        review.title(local(self.dialog, "Install Script Revision"))
        review.transient(self.dialog)
        ttk.Label(review, text=explanation, wraplength=620, padding=6).pack()
        diff = tk.Text(review, width=84, height=24, wrap="word")
        diff.pack(fill="both", expand=True)
        diff.insert("1.0", difference)
        diff.configure(state="disabled")
        confirmed = False

        def accept() -> None:
            nonlocal confirmed
            confirmed = True
            review.destroy()

        cancel = ttk.Button(review, text=local(self.dialog, "Cancel"), command=review.destroy)
        cancel.pack(side="left")
        ttk.Button(review, text=local(self.dialog, "Install Script Revision"), command=accept).pack(
            side="right"
        )
        review.bind("<Escape>", lambda event: review.destroy())
        make_modal(review, focus=cancel)
        review.wait_window()
        return confirmed

    def get_script_update(self) -> None:
        path = self.selected_path()
        if path is None:
            return
        if not messagebox.askyesno(
            local(self.dialog, "Check for Script Update"),
            f"Check the AMC publisher for {path.name}?",
            parent=self.dialog,
        ):
            return
        destination = self.user_scripts / path.name
        try:
            expected = revision(destination)
            payload = download_script_update(path.name)
            comparison = destination if destination.exists() else path
            previous = _read_source(comparison)
            downloaded: dict[str, str] = {}
            publisher = PublisherUnits()

            def fetch_unit(name: str) -> str:
                source = decode_script_source(publisher.download(name))
                downloaded[name] = source
                return source

            updated, units = review_script_update(
                destination, payload, BUNDLED_SCRIPTS, fetch_unit=fetch_unit
            )
            if previous == updated and not downloaded:
                self.show("The publisher's copy matches the local script.")
                return
            local_units = ", ".join(sorted(units.keys() - downloaded.keys())) or "none"
            bundled_units = ", ".join(sorted(downloaded)) or "none"
            explanation = (
                f"Publisher: update.antp.be • Destination: {destination}\n"
                f"Existing units: {local_units}\nPrivate companions for this revision: {bundled_units}\n"
                "Installing does not run code or grant network access. "
                "The previous user copy is saved as .ifs.bak."
            )
            difference = "\n".join(
                unified_diff(
                    previous.splitlines(),
                    updated.splitlines(),
                    fromfile=str(comparison),
                    tofile=path.name,
                    lineterm="",
                )
            )
            if not self.confirm_update(explanation, difference):
                return
            with writing(destination, expected):
                if (
                    review_script_update(
                        destination, payload, BUNDLED_SCRIPTS, pinned_units=downloaded or None
                    )[1]
                    != units
                ):
                    raise ValueError("Shared units changed. Review the update again.")
                save_catalog_script(
                    destination,
                    payload,
                    fallback_units_dir=BUNDLED_SCRIPTS,
                    pinned_units=downloaded or None,
                )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Could not install script update"),
                str(error),
                parent=self.dialog,
            )
            return
        self.add_paths([destination])

    def open_recording(self) -> None:
        picked = filedialog.askopenfilename(
            parent=self.dialog,
            title=local(self.dialog, "Open response recording"),
            filetypes=[("JSON recordings", "*.json")],
        )
        if picked:
            self.response_file = Path(picked)
            self.recording_label.set(self.response_file.name)
            self.select_script()

    def clear_recording(self) -> None:
        self.response_file = None
        self.recording_label.set("Local execution")
        self.select_script()

    def choose_field(
        self,
        labels: tuple[str, ...],
        default: int = 0,
        caption: str = _TITLE,
        message: str = "",
    ) -> int | None:
        options = "\n".join(f"{i}. {label}" for i, label in enumerate(labels, 1))
        index = simpledialog.askinteger(
            caption,
            f"{message}\n\n{options}" if message else options,
            initialvalue=default + 1,
            minvalue=1,
            maxvalue=len(labels),
            parent=self.dialog,
        )
        return index - 1 if index is not None else None

    def choose_hosts(self) -> None:
        raw = simpledialog.askstring(
            local(self.dialog, "Live HTTPS"),
            "Approved hostnames for this preview, separated by commas. Scripts can send movie data to these hosts. Leave blank for offline use.",
            parent=self.dialog,
        )
        if raw is not None:
            self.clear_preview()
            self.approved_hosts = tuple(h.strip() for h in raw.split(",") if h.strip())
            self.recording_label.set("Live HTTPS" if self.approved_hosts else "Local execution")

    def choose_files(self) -> None:
        """Approve the files a script may read, and name those it may create."""
        window = tk.Toplevel(self.dialog)
        window.title(local(self.dialog, "Script Files"))
        window.transient(self.dialog)
        window.columnconfigure(0, weight=1)
        body = ttk.Frame(window, padding=12)
        body.grid(sticky="nsew")
        chosen = dict(self.input_files)
        ttk.Label(body, text=local(self.dialog, "Files the script may read")).grid(sticky="w")
        listing = tk.Listbox(body, width=70, height=5)
        listing.grid(sticky="ew")

        def refill() -> None:
            listing.delete(0, "end")
            for name, source in chosen.items():
                listing.insert("end", f"{name}  ←  {source}")

        def add_file() -> None:
            picked = filedialog.askopenfilename(
                parent=window, title=local(self.dialog, "Add a file for the script")
            )
            if not picked:
                return
            name = simpledialog.askstring(
                local(self.dialog, "Script Files"),
                "Path the script uses for this file.",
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
        add_button = ttk.Button(buttons, text=local(self.dialog, "Add File…"), command=add_file)
        add_button.pack(side="left")
        ttk.Button(buttons, text=local(self.dialog, "Remove"), command=remove_file).pack(
            side="left", padx=6
        )
        ttk.Label(
            body, text=local(self.dialog, "Files the script may create, one path per line")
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
                messagebox.showerror(local(self.dialog, "Script Files"), str(error), parent=window)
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
        ttk.Button(footer, text=local(self.dialog, "Cancel"), command=close).pack(side="left")
        ttk.Button(footer, text=local(self.dialog, "Use These Files"), command=accept).pack(
            side="left", padx=6
        )
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda _event: close())
        refill()
        make_modal(window, focus=add_button)

    def save_files(self) -> None:
        picked = filedialog.asksaveasfilename(
            parent=self.dialog,
            title=local(self.dialog, "Save script files"),
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip")],
        )
        if not picked:
            return
        try:
            write_script_export(Path(picked), self.script_exports)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Save script files"), str(error), parent=self.dialog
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
        if running:
            self.cancel_requested = False
        state = "disabled" if running else "!disabled"
        for control in (
            *self.sources.winfo_children(),
            *self.recording.winfo_children(),
            self.preview_button,
        ):
            if isinstance(control, ttk.Button):
                control.state([state])
        self.script_choice.state([state])
        self.close_button.configure(text="Cancel Preview" if running else "Close")

    def preview_script(self) -> None:
        self.clear_preview()
        path = self.selected_path()
        if path is None:
            return
        try:
            info = inspect_script(path)
            if self.approved_hosts and (
                self.response_file
                or not messagebox.askyesno(
                    local(self.dialog, "Live HTTPS"),
                    f"Allow {path.name} to send requests for {len(self.movies)} movies to {', '.join(self.approved_hosts)}?",
                    parent=self.dialog,
                )
            ):
                if self.response_file:
                    self.show("Clear the recording before using live HTTPS.")
                return
            settings = (
                self.window.preferences_path.parent / "script-options" / (path.name + ".json")
            )
            if self.remember_options.get() and settings.is_file():
                info = load_script_configuration(info, settings)
            options = self.ask_options(info)
            if options is None:
                return
            if self.remember_options.get() and options:
                save_script_configuration(
                    replace(configure_script(info, options=options), parameters=()), settings
                )
            parameters = self.ask_parameters(info)
            if parameters is None:
                return
            if any(self.window.service.catalog.get(movie.number) != movie for movie in self.movies):
                self.show(
                    "The selected movies changed. Reopen the Script Manager and preview again."
                )
                return
        except _SERVICE_ERRORS as error:
            self.show(str(error))
            return
        self.set_running(True)
        try:
            self.preview_batch(path, options, parameters)
        finally:
            self.approved_hosts = ()
            if not self.response_file:
                self.recording_label.set("Local execution")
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
            self.movies[index],
            iteration=index,
            iteration_count=len(self.movies),
            session=session,
            catalog_name=catalog_path.name if catalog_path else "",
            file_inputs=file_inputs,
            file_outputs=self.output_names,
            web_hosts=self.approved_hosts,
            choose_field=self.choose_field,
            choose_tree=lambda caption, message, labels: self.choose_field(
                labels, caption=caption, message=message
            ),
            prompt_input=lambda caption, message, default: simpledialog.askstring(
                caption, message, initialvalue=default, parent=self.dialog
            ),
            options=options,
            parameters=parameters,
            responses=self.response_file,
            metadata=self.window.service.catalog.metadata,
            confirm=lambda caption, message: messagebox.askyesnocancel(
                caption, message, parent=self.dialog
            ),
            # Cancel stops the run, like Abort in AMC's own message window.
            notify=lambda message: messagebox.askokcancel(_TITLE, message, parent=self.dialog),
            cancelled=self.poll_cancel,
            fallback_units_dir=BUNDLED_SCRIPTS,
        )

    def preview_batch(
        self, path: Path, options: dict[str, int], parameters: dict[str, str]
    ) -> None:
        outcomes = []
        failures = 0
        script_session = ScriptSession()
        try:
            file_inputs = load_script_inputs(self.input_files.items())
        except _SERVICE_ERRORS as error:
            self.show(f"Failed: {error}")
            return
        for index, movie in enumerate(self.movies, 1):
            heading = f"#{movie.number} {movie.display_title()}"
            self.show(f"Previewing {index} of {len(self.movies)}\n{heading}")
            self.dialog.update_idletasks()
            try:
                preview = self.preview_movie(
                    path, index - 1, script_session, file_inputs, options, parameters
                )
            except ScriptCancelled:
                self.clear_preview()
                self.show("Preview cancelled. The catalog has not changed.")
                return
            except _SERVICE_ERRORS as error:
                failures += 1
                error_text = str(error)
                if error_text.startswith("no recorded script"):
                    error_text += "\nOpen a response recording for this script."
                outcomes.append(f"{heading}\nFailed: {error_text}")
                continue
            if preview.changes:
                self.current_previews.append(preview)
                changes = "\n\n".join(
                    f"{item.field.replace('_', ' ').title()}\n"
                    f"Before: {str(item.before)[:1200]}\nAfter: {str(item.after)[:1200]}"
                    for item in preview.changes
                )
                outcomes.append(f"{heading}\n{changes}")
            else:
                outcomes.append(f"{heading}\nThe script made no changes.")
        if len(self.movies) > 1:
            unchanged = len(self.movies) - len(self.current_previews) - failures
            outcomes.insert(
                0,
                f"{len(self.current_previews)} to change · {unchanged} unchanged · {failures} failed",
            )
        if self.poll_cancel():
            self.clear_preview()
            self.show("Preview cancelled. The catalog has not changed.")
            return
        self.script_exports = script_session.exports
        if self.script_exports:
            self.save_files_button.configure(state="normal")
            outcomes.append(
                "Files to save: " + ", ".join(name for name, _data in self.script_exports)
            )
        self.show("\n\n".join(outcomes))
        if self.current_previews and self.window.service.is_writable:
            self.apply_button.configure(state="normal")

    def apply(self) -> None:
        if not self.current_previews:
            return
        try:
            if any(self.window.service.catalog.get(movie.number) != movie for movie in self.movies):
                self.clear_preview()
                self.show("The selected movies changed. Reopen the Script Manager before applying.")
                return
            first = self.current_previews[0]
            if any(p.source_hash != first.source_hash for p in self.current_previews):
                raise ValueError("Script changed during preview. Preview again.")
            numbers = ScriptSession.new_numbers(self.current_previews)
            self.window.service.apply_script_movies(
                (preview.movie for preview in self.current_previews),
                script_name=first.script_name,
                source_hash=first.source_hash,
                numbers=numbers,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Could not save script changes"), str(error), parent=self.dialog
            )
            return
        self.dialog.destroy()
        self.window.refresh(reveal=numbers.get(self.movies[0].number, self.movies[0].number))
        if numbers:
            # Row IDs are movie numbers, so follow the same movies to their new rows.
            renumbered = [str(numbers.get(m.number, m.number)) for m in self.movies]
            rows = [row for row in renumbered if self.window.table.exists(row)]
            self.window.table.selection_set(rows)
            if rows:
                self.window.table.focus(rows[0])
                self.window.table.see(rows[0])
        if len(self.movies) > 1:
            self.window._report_batch(len(self.current_previews), len(self.movies))

    def lock_fields(self) -> None:
        old = self.window.service.catalog.metadata.get("script_field_locks", [])
        fields = simpledialog.askstring(
            local(self.dialog, "Catalog script locks"),
            "Comma-separated field names, e.g. original_title, rating, picture, extras. Empty clears locks.",
            initialvalue=", ".join(old) if isinstance(old, list) else "",
            parent=self.dialog,
        )
        if fields is not None:
            try:
                self.window.service.set_script_locks(fields.split(","))
                self.clear_preview()
                self.show("Locks saved. Preview the script again.")
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(self.dialog, "Catalog script locks"), str(error), parent=self.dialog
                )
