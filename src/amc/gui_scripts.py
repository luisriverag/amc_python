"""AMC Script Manager."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, BUNDLED_SCRIPTS, make_modal
from .gui_layout import _wrap_toolbar
from .script_files import ScriptFiles, load_script_inputs, write_script_export
from .script_web import SCRIPT_UPDATE_URL, PublisherUnits, download_script_update
from .scripts import (
    ScriptMergePreview,
    configure_script,
    inspect_script,
    load_script_configuration,
    save_script_configuration,
    sensitive_parameter,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def run_catalog_script(self: CatalogWindow) -> None:
    from .script_runtime import (
        ScriptCancelled,
        ScriptSession,
        _pinned_units,
        _read_source,
        preview_catalog_script,
        save_catalog_script,
        validate_catalog_script,
    )

    parent = self.winfo_toplevel()
    title = "AMC Script Manager"
    movies = self.selected_movies()
    if not movies:
        messagebox.showinfo(title, local(parent, "Select one or more movies first."), parent=parent)
        return

    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent)
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(5, weight=1)
    scope = movies[0].display_title() if len(movies) == 1 else f"{len(movies)} selected movies"
    ttk.Label(dialog, text=scope).grid(row=0, column=0, sticky="w", padx=12, pady=4)

    paths: list[Path] = []
    user_scripts = self.preferences_path.parent / "Scripts"
    script_choice = ttk.Combobox(dialog, width=52, state="readonly")
    script_choice.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
    sources = ttk.Frame(dialog)
    sources.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
    details = tk.StringVar()
    ttk.Label(dialog, textvariable=details, wraplength=480, justify="left").grid(
        row=3, column=0, sticky="ew", padx=12, pady=4
    )
    recording_label = tk.StringVar(value="Local execution")
    recording = ttk.Frame(dialog)
    recording.grid(row=4, column=0, sticky="ew", padx=12, pady=4)
    execution = ttk.Label(recording, textvariable=recording_label, wraplength=220)
    results_panel = ttk.Frame(dialog)
    results_panel.grid(row=5, column=0, sticky="nsew", padx=12, pady=4)
    results_panel.columnconfigure(0, weight=1)
    results_panel.rowconfigure(0, weight=1)
    results = tk.Text(results_panel, width=55, height=10, state="disabled", wrap="word")
    results.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(results_panel, orient="vertical", command=results.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    results.configure(yscrollcommand=scrollbar.set)

    response_file: Path | None = None
    current_previews: list[ScriptMergePreview] = []
    script_exports: tuple[tuple[str, bytes], ...] = ()
    input_files: dict[str, str] = {}
    output_names: tuple[str, ...] = ()
    preview_running = False
    cancel_requested = False

    def cancel_or_close() -> None:
        nonlocal cancel_requested
        if preview_running:
            cancel_requested = True
        else:
            dialog.destroy()

    def poll_cancel() -> bool:
        dialog.update()
        return cancel_requested

    def show(text: str) -> None:
        results.configure(state="normal")
        results.delete("1.0", "end")
        results.insert("1.0", text)
        results.configure(state="disabled")

    def clear_preview() -> None:
        nonlocal script_exports
        current_previews.clear()
        script_exports = ()
        apply_button.configure(state="disabled")
        save_files_button.configure(state="disabled")

    def selected_path() -> Path | None:
        index = script_choice.current()
        return paths[index] if index >= 0 else None

    def select_script(_event: tk.Event | None = None) -> None:
        clear_preview()
        path = selected_path()
        preview_button.configure(state="disabled")
        if path is None:
            details.set("Open a script file or folder to get started.")
            show("")
            return
        try:
            info = inspect_script(path)
            validate_catalog_script(path, fallback_units_dir=BUNDLED_SCRIPTS)
        except _SERVICE_ERRORS as error:
            details.set(path.name)
            show(f"Script could not be loaded.\n{error}")
            return
        details.set(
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
        show("\n".join(notes))
        preview_button.configure(state="normal")

    def add_paths(new_paths: list[Path]) -> None:
        if not new_paths:
            return
        for path in new_paths:
            if path not in paths:
                paths.append(path)
        script_choice.configure(
            values=[
                f"{path.name} — {'Bundled' if path.parent == BUNDLED_SCRIPTS else path.parent.name}"
                for path in paths
            ]
        )
        script_choice.current(paths.index(new_paths[0]))
        select_script()

    def open_script() -> None:
        picked = filedialog.askopenfilename(
            parent=dialog,
            title=local(dialog, "Open AMC script"),
            filetypes=[("AMC scripts", "*.ifs")],
        )
        if picked:
            add_paths([Path(picked)])

    def open_folder() -> None:
        picked = filedialog.askdirectory(parent=dialog, title=local(dialog, "Open scripts folder"))
        if not picked:
            return
        try:
            candidates = sorted(Path(picked).glob("*.ifs"))
            if not candidates:
                messagebox.showinfo(
                    title, local(self, "No .ifs scripts found in this folder."), parent=dialog
                )
                return
            add_paths(candidates)
        except OSError as error:
            messagebox.showerror(title, str(error), parent=dialog)

    def save_script(destination: Path, payload: bytes, units: dict[str, str]) -> None:
        save_catalog_script(
            destination,
            payload,
            fallback_units_dir=BUNDLED_SCRIPTS,
            pinned_units=units or None,
        )

    def edit_script() -> None:
        path = selected_path()
        if path is None:
            return
        try:
            source = _read_source(path)
            # An edited revision keeps the private companions of the one it started from.
            units = _pinned_units(path, source)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, str(error), parent=dialog)
            return
        bundled = path.parent.resolve() == BUNDLED_SCRIPTS.resolve()
        destination = user_scripts / path.name if bundled else path
        editor = tk.Toplevel(dialog)
        editor.title(f"Edit Script — {path.name}")
        editor.transient(dialog)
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
            dialog.grab_set()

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
                save_script(destination, code.get("1.0", "end-1c").encode("utf-8"), units)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(editor, "Could not save script"), str(error), parent=editor
                )
                return
            close_editor()
            add_paths([destination])

        ttk.Button(actions, text="Cancel", command=close_editor).pack(side="right")
        ttk.Button(
            actions, text="Save User Copy" if bundled else "Save Script", command=save_source
        ).pack(side="right", padx=4)
        editor.protocol("WM_DELETE_WINDOW", close_editor)
        editor.bind("<Escape>", lambda _event: close_editor())
        make_modal(editor, focus=code)

    def get_script_update() -> None:
        path = selected_path()
        if path is None:
            return
        if not messagebox.askyesno(
            local(dialog, "Check for Script Update"),
            f"Check the AMC publisher for {path.name}?",
            parent=dialog,
        ):
            return
        destination = user_scripts / path.name
        try:
            from difflib import unified_diff

            from .script_runtime import decode_script_source, review_script_update
            from .write_guard import revision, writing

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
                show("The publisher's copy matches the local script.")
                return
            review = tk.Toplevel(dialog)
            review.title(local(dialog, "Install Script Revision"))
            review.transient(dialog)
            local_units = ", ".join(sorted(units.keys() - downloaded.keys())) or "none"
            bundled_units = ", ".join(sorted(downloaded)) or "none"
            explanation = (
                f"Publisher: update.antp.be • Destination: {destination}\n"
                f"Existing units: {local_units}\nPrivate companions for this revision: {bundled_units}\n"
                "Installing does not run code or grant network access. "
                "The previous user copy is saved as .ifs.bak."
            )
            ttk.Label(review, text=explanation, wraplength=620, padding=6).pack()
            diff = tk.Text(review, width=84, height=24, wrap="word")
            diff.pack(fill="both", expand=True)
            diff.insert(
                "1.0",
                "\n".join(
                    unified_diff(
                        previous.splitlines(),
                        updated.splitlines(),
                        fromfile=str(comparison),
                        tofile=path.name,
                        lineterm="",
                    )
                ),
            )
            diff.configure(state="disabled")
            confirmed = False

            def accept():
                nonlocal confirmed
                confirmed = True
                review.destroy()

            cancel = ttk.Button(review, text=local(dialog, "Cancel"), command=review.destroy)
            cancel.pack(side="left")
            ttk.Button(review, text=local(dialog, "Install Script Revision"), command=accept).pack(
                side="right"
            )
            review.bind("<Escape>", lambda event: review.destroy())
            make_modal(review, focus=cancel)
            review.wait_window()
            if not confirmed:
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
                local(dialog, "Could not install script update"), str(error), parent=dialog
            )
            return
        add_paths([destination])

    def open_recording() -> None:
        nonlocal response_file
        picked = filedialog.askopenfilename(
            parent=dialog,
            title=local(dialog, "Open response recording"),
            filetypes=[("JSON recordings", "*.json")],
        )
        if picked:
            response_file = Path(picked)
            recording_label.set(response_file.name)
            select_script()

    def clear_recording() -> None:
        nonlocal response_file
        response_file = None
        recording_label.set("Local execution")
        select_script()

    def choose_field(
        labels: tuple[str, ...], default: int = 0, caption: str = title, message: str = ""
    ) -> int | None:
        options = "\n".join(f"{i}. {label}" for i, label in enumerate(labels, 1))
        index = simpledialog.askinteger(
            caption,
            f"{message}\n\n{options}" if message else options,
            initialvalue=default + 1,
            minvalue=1,
            maxvalue=len(labels),
            parent=dialog,
        )
        return index - 1 if index is not None else None

    remember_options = tk.BooleanVar(dialog, value=False)
    ttk.Checkbutton(sources, text="Remember options", variable=remember_options).pack(side="left")
    approved_hosts: tuple[str, ...] = ()

    def choose_hosts() -> None:
        nonlocal approved_hosts
        raw = simpledialog.askstring(
            local(dialog, "Live HTTPS"),
            "Approved hostnames for this preview, separated by commas. Scripts can send movie data to these hosts. Leave blank for offline use.",
            parent=dialog,
        )
        if raw is not None:
            clear_preview()
            approved_hosts = tuple(h.strip() for h in raw.split(",") if h.strip())
            recording_label.set("Live HTTPS" if approved_hosts else "Local execution")

    def choose_files() -> None:
        """Approve the files a script may read, and name those it may create."""
        window = tk.Toplevel(dialog)
        window.title(local(dialog, "Script Files"))
        window.transient(dialog)
        window.columnconfigure(0, weight=1)
        body = ttk.Frame(window, padding=12)
        body.grid(sticky="nsew")
        chosen = dict(input_files)
        ttk.Label(body, text=local(dialog, "Files the script may read")).grid(sticky="w")
        listing = tk.Listbox(body, width=70, height=5)
        listing.grid(sticky="ew")

        def refill() -> None:
            listing.delete(0, "end")
            for name, source in chosen.items():
                listing.insert("end", f"{name}  ←  {source}")

        def add_file() -> None:
            picked = filedialog.askopenfilename(
                parent=window, title=local(dialog, "Add a file for the script")
            )
            if not picked:
                return
            name = simpledialog.askstring(
                local(dialog, "Script Files"),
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
        add_button = ttk.Button(buttons, text=local(dialog, "Add File…"), command=add_file)
        add_button.pack(side="left")
        ttk.Button(buttons, text=local(dialog, "Remove"), command=remove_file).pack(
            side="left", padx=6
        )
        ttk.Label(body, text=local(dialog, "Files the script may create, one path per line")).grid(
            sticky="w"
        )
        outputs = tk.Text(body, width=70, height=4)
        outputs.grid(sticky="ew")
        outputs.insert("1.0", "\n".join(output_names))
        ttk.Label(
            body,
            text="The script never writes to your folders. Use Save Files after the preview.",
            wraplength=520,
        ).grid(sticky="w", pady=6)

        def accept() -> None:
            nonlocal output_names
            names = tuple(
                line.strip() for line in outputs.get("1.0", "end").splitlines() if line.strip()
            )
            try:
                ScriptFiles(load_script_inputs(chosen.items()), names)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(local(dialog, "Script Files"), str(error), parent=window)
                return
            input_files.clear()
            input_files.update(chosen)
            output_names = names
            clear_preview()
            close()

        def close() -> None:
            window.destroy()
            dialog.grab_set()

        footer = ttk.Frame(body)
        footer.grid(sticky="e")
        ttk.Button(footer, text=local(dialog, "Cancel"), command=close).pack(side="left")
        ttk.Button(footer, text=local(dialog, "Use These Files"), command=accept).pack(
            side="left", padx=6
        )
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda _event: close())
        refill()
        make_modal(window, focus=add_button)

    def save_files() -> None:
        picked = filedialog.asksaveasfilename(
            parent=dialog,
            title=local(dialog, "Save script files"),
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip")],
        )
        if not picked:
            return
        try:
            write_script_export(Path(picked), script_exports)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(dialog, "Save script files"), str(error), parent=dialog)

    def preview_script() -> None:
        nonlocal approved_hosts
        clear_preview()
        path = selected_path()
        if path is None:
            return
        try:
            info = inspect_script(path)
            if approved_hosts and (
                response_file
                or not messagebox.askyesno(
                    local(dialog, "Live HTTPS"),
                    f"Allow {path.name} to send requests for {len(movies)} movies to {', '.join(approved_hosts)}?",
                    parent=dialog,
                )
            ):
                if response_file:
                    show("Clear the recording before using live HTTPS.")
                return
            settings = self.preferences_path.parent / "script-options" / (path.name + ".json")
            if remember_options.get() and settings.is_file():
                info = load_script_configuration(info, settings)
            options = {}
            for option in info.options:
                if option.values:
                    default = next(
                        (i for i, (value, _) in enumerate(option.values) if value == option.value),
                        0,
                    )
                    index = choose_field(
                        tuple(label for _, label in option.values), default, option.name
                    )
                    if index is None:
                        return
                    options[option.name] = option.values[index][0]
                else:
                    value = simpledialog.askinteger(
                        title, option.name, initialvalue=option.value, parent=dialog
                    )
                    if value is None:
                        return
                    options[option.name] = value
            if remember_options.get() and options:
                save_script_configuration(
                    replace(configure_script(info, options=options), parameters=()), settings
                )
            parameters = {}
            for parameter in info.parameters:
                parameter_value = simpledialog.askstring(
                    title,
                    parameter.description or parameter.name,
                    initialvalue="" if sensitive_parameter(parameter.name) else parameter.value,
                    parent=dialog,
                    **({"show": "*"} if sensitive_parameter(parameter.name) else {}),
                )
                if parameter_value is None:
                    return
                parameters[parameter.name] = parameter_value
            if any(self.service.catalog.get(movie.number) != movie for movie in movies):
                show("The selected movies changed. Reopen the Script Manager and preview again.")
                return
        except _SERVICE_ERRORS as error:
            show(str(error))
            return
        nonlocal preview_running, cancel_requested
        preview_running = True
        cancel_requested = False
        controls = (
            *sources.winfo_children(),
            *recording.winfo_children(),
            preview_button,
        )
        for control in controls:
            if isinstance(control, ttk.Button):
                control.state(["disabled"])
        script_choice.state(["disabled"])
        close_button.configure(text="Cancel Preview")
        try:
            preview_batch(path, options, parameters)
        finally:
            approved_hosts = ()
            if not response_file:
                recording_label.set("Local execution")
            preview_running = False
            close_button.configure(text="Close")
            script_choice.state(["!disabled"])
            for control in controls:
                if isinstance(control, ttk.Button):
                    control.state(["!disabled"])

    def preview_batch(path: Path, options: dict[str, int], parameters: dict[str, str]) -> None:
        nonlocal script_exports
        outcomes = []
        failures = 0
        script_session = ScriptSession()
        catalog_path = self.service.path
        try:
            file_inputs = load_script_inputs(input_files.items())
        except _SERVICE_ERRORS as error:
            show(f"Failed: {error}")
            return
        for index, movie in enumerate(movies, 1):
            heading = f"#{movie.number} {movie.display_title()}"
            show(f"Previewing {index} of {len(movies)}\n{heading}")
            dialog.update_idletasks()
            try:
                preview = preview_catalog_script(
                    path,
                    movie,
                    iteration=index - 1,
                    iteration_count=len(movies),
                    session=script_session,
                    catalog_name=catalog_path.name if catalog_path else "",
                    file_inputs=file_inputs,
                    file_outputs=output_names,
                    web_hosts=approved_hosts,
                    choose_field=choose_field,
                    choose_tree=lambda caption, message, labels: choose_field(
                        labels, caption=caption, message=message
                    ),
                    prompt_input=lambda caption, message, default: simpledialog.askstring(
                        caption, message, initialvalue=default, parent=dialog
                    ),
                    options=options,
                    parameters=parameters,
                    responses=response_file,
                    metadata=self.service.catalog.metadata,
                    confirm=lambda caption, message: messagebox.askyesnocancel(
                        caption, message, parent=dialog
                    ),
                    # Cancel stops the run, like Abort in AMC's own message window.
                    notify=lambda message: messagebox.askokcancel(title, message, parent=dialog),
                    cancelled=poll_cancel,
                    fallback_units_dir=BUNDLED_SCRIPTS,
                )
            except ScriptCancelled:
                clear_preview()
                show("Preview cancelled. The catalog has not changed.")
                return
            except _SERVICE_ERRORS as error:
                failures += 1
                error_text = str(error)
                if error_text.startswith("no recorded script"):
                    error_text += "\nOpen a response recording for this script."
                outcomes.append(f"{heading}\nFailed: {error_text}")
                continue
            if preview.changes:
                current_previews.append(preview)
                changes = "\n\n".join(
                    f"{item.field.replace('_', ' ').title()}\n"
                    f"Before: {str(item.before)[:1200]}\nAfter: {str(item.after)[:1200]}"
                    for item in preview.changes
                )
                outcomes.append(f"{heading}\n{changes}")
            else:
                outcomes.append(f"{heading}\nThe script made no changes.")
        if len(movies) > 1:
            unchanged = len(movies) - len(current_previews) - failures
            outcomes.insert(
                0,
                f"{len(current_previews)} to change · {unchanged} unchanged · {failures} failed",
            )
        if poll_cancel():
            clear_preview()
            show("Preview cancelled. The catalog has not changed.")
            return
        script_exports = script_session.exports
        if script_exports:
            save_files_button.configure(state="normal")
            outcomes.append("Files to save: " + ", ".join(name for name, _data in script_exports))
        show("\n\n".join(outcomes))
        if current_previews and self.service.is_writable:
            apply_button.configure(state="normal")

    def apply() -> None:
        if not current_previews:
            return
        try:
            if any(self.service.catalog.get(movie.number) != movie for movie in movies):
                clear_preview()
                show("The selected movies changed. Reopen the Script Manager before applying.")
                return
            first = current_previews[0]
            if any(p.source_hash != first.source_hash for p in current_previews):
                raise ValueError("Script changed during preview. Preview again.")
            numbers = ScriptSession.new_numbers(current_previews)
            self.service.apply_script_movies(
                (preview.movie for preview in current_previews),
                script_name=first.script_name,
                source_hash=first.source_hash,
                numbers=numbers,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not save script changes"), str(error), parent=dialog
            )
            return
        dialog.destroy()
        self.refresh(reveal=numbers.get(movies[0].number, movies[0].number))
        if numbers:
            # Row IDs are movie numbers, so follow the same movies to their new rows.
            renumbered = [str(numbers.get(m.number, m.number)) for m in movies]
            rows = [row for row in renumbered if self.table.exists(row)]
            self.table.selection_set(rows)
            if rows:
                self.table.focus(rows[0])
                self.table.see(rows[0])
        if len(movies) > 1:
            self._report_batch(len(current_previews), len(movies))

    def lock_fields():
        old = self.service.catalog.metadata.get("script_field_locks", [])
        fields = simpledialog.askstring(
            local(dialog, "Catalog script locks"),
            "Comma-separated field names, e.g. original_title, rating, picture, extras. Empty clears locks.",
            initialvalue=", ".join(old) if isinstance(old, list) else "",
            parent=dialog,
        )
        if fields is not None:
            try:
                self.service.set_script_locks(fields.split(","))
                clear_preview()
                show("Locks saved. Preview the script again.")
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Catalog script locks"), str(error), parent=dialog
                )

    open_button = ttk.Button(sources, text=local(self, "Open Script…"), command=open_script)
    arrange_sources = _wrap_toolbar(
        sources,
        [
            ttk.Button(sources, text=local(self, "Lock Fields…"), command=lock_fields),
            open_button,
            ttk.Button(sources, text=local(self, "Open Folder…"), command=open_folder),
            ttk.Button(sources, text=local(self, "Edit Script…"), command=edit_script),
            ttk.Button(sources, text=local(self, "Check for Update…"), command=get_script_update),
            ttk.Button(
                sources,
                text=local(self, "Publisher’s Scripts"),
                command=lambda: webbrowser.open(SCRIPT_UPDATE_URL),
            ),
        ],
    )
    arrange_recording = _wrap_toolbar(
        recording,
        [
            execution,
            ttk.Button(recording, text=local(self, "Open Recording…"), command=open_recording),
            ttk.Button(recording, text=local(self, "Live HTTPS…"), command=choose_hosts),
            ttk.Button(recording, text=local(self, "Script Files…"), command=choose_files),
            ttk.Button(recording, text=local(self, "Clear"), command=clear_recording),
        ],
    )
    recording_label.trace_add("write", lambda *_: recording.after_idle(arrange_recording))
    actions = ttk.Frame(dialog)
    actions.grid(row=6, column=0, sticky="e", padx=12, pady=4)
    close_button = ttk.Button(actions, text="Close", command=cancel_or_close)
    close_button.pack(side="left")
    preview_button = ttk.Button(actions, text="Preview", command=preview_script)
    preview_button.pack(side="left", padx=6)
    apply_button = ttk.Button(actions, text="Apply", command=apply, state="disabled")
    apply_button.pack(side="left")
    save_files_button = ttk.Button(
        actions, text=local(self, "Save Files…"), command=save_files, state="disabled"
    )
    save_files_button.pack(side="left", padx=6)
    script_choice.bind("<<ComboboxSelected>>", select_script)
    dialog.bind("<Escape>", lambda _event: cancel_or_close())
    dialog.protocol("WM_DELETE_WINDOW", cancel_or_close)

    add_paths([*sorted(BUNDLED_SCRIPTS.glob("*.ifs")), *sorted(user_scripts.glob("*.ifs"))])
    if not paths:
        select_script()
    dialog.maxsize(
        max(480, dialog.winfo_screenwidth() - 48), max(380, dialog.winfo_screenheight() - 80)
    )
    make_modal(dialog, focus=script_choice if paths else open_button)
    arrange_sources()
    arrange_recording()
