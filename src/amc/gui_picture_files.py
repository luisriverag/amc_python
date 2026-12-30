"""Choose where pictures are kept, how files are named, and export pictures."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, make_modal, show_context_help
from .gui_folders import pick
from .gui_saved_choices import SettingsBar
from .picture_names import EXTRA_PARTS, PREFIXES, PictureNaming, movie_parts
from .picture_tools import INCLUDE, STORAGE, PictureResult, PictureWorkCancelled
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def ask_storage(
    window: CatalogWindow,
    question: str,
    *,
    parent: tk.Misc | None = None,
    dropped: bool = False,
    extra: bool = False,
) -> str | None:
    """Ask how to keep a new picture. Returns a storage key, or None when cancelled.

    The last choice is offered first. Dropped pictures can use it without asking.
    """
    preferences = window._preferences
    previous = preferences.extra_storage if extra else preferences.picture_storage
    last = previous if previous in STORAGE else "store"
    if extra and not preferences.ask_extra_storage:
        return last
    if dropped and not preferences.ask_picture_storage:
        return last
    parent = parent or window
    dialog = tk.Toplevel(parent)
    dialog.title(local(window, "Set Picture"))
    dialog.transient(parent.winfo_toplevel())
    ttk.Label(dialog, text=question, wraplength=420, justify="left").pack(
        anchor="w", padx=12, pady=8
    )
    choice = tk.StringVar(dialog, value=last)
    for key, label in STORAGE.items():
        ttk.Radiobutton(dialog, text=local(window, label), value=key, variable=choice).pack(
            anchor="w", padx=24
        )
    always = tk.BooleanVar(dialog, value=False)
    if dropped:
        ttk.Checkbutton(
            dialog, text=local(window, "Do not ask again for dropped pictures"), variable=always
        ).pack(anchor="w", padx=12, pady=(8, 0))
    chosen: list[str] = []

    def accept(_event: tk.Event | None = None) -> None:
        chosen.append(choice.get())
        window._preferences = replace(
            window._preferences,
            picture_storage=preferences.picture_storage if extra else choice.get(),
            extra_storage=choice.get() if extra else preferences.extra_storage,
            ask_picture_storage=preferences.ask_picture_storage and not always.get(),
        )
        window._save_preferences()
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.pack(anchor="e", padx=12, pady=12)
    ttk.Button(
        buttons,
        text=local(window, "Help"),
        command=lambda: show_context_help(dialog, "Set Picture"),
    ).pack(side="left", padx=(0, 12))
    use = ttk.Button(buttons, text=local(window, "Set Picture"), command=accept)
    use.pack(side="left")
    ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(
        side="left", padx=(4, 0)
    )
    dialog.bind("<Return>", accept)
    make_modal(dialog, focus=use)
    dialog.wait_window()
    return chosen[0] if chosen else None


class NamingFields:
    """The controls that build file names from movie and Extra fields."""

    def __init__(self, frame: ttk.Widget, window: CatalogWindow, *, folder: bool) -> None:
        self.controls: list[ttk.Widget] = []
        prefixes = {key: label for key, label in PREFIXES.items() if folder or key != "export"}
        self.prefixes = {local(window, label): key for key, label in prefixes.items()}
        # A custom field can share the name of a built-in choice.
        self.movies: dict[str, str] = {}
        for key, label in movie_parts(window.service.catalog.metadata).items():
            text = local(window, label)
            self.movies[text if text not in self.movies else f"{text} ({key[7:]})"] = key
        self.extras = {local(window, label): key for key, label in EXTRA_PARTS.items()}
        self.prefix = self._choice(frame, window, 0, "Start with", self.prefixes, 0)
        self.prefix_separator = self._separator(frame, window, 0)
        self.movie = self._choice(frame, window, 1, "Movie", self.movies, 2)
        self.extra = self._choice(frame, window, 2, "Extra", self.extras, 1)
        self.extra_separator = self._separator(frame, window, 2)
        self.zeros = tk.BooleanVar(frame, value=False)
        zeros = ttk.Checkbutton(
            frame, text=local(window, "Add leading zeros to movie numbers"), variable=self.zeros
        )
        zeros.grid(row=3, column=0, columnspan=4, sticky="w", padx=6, pady=2)
        self.extra_zeros = tk.BooleanVar(frame)
        extra_zeros = ttk.Checkbutton(
            frame,
            text=local(window, "Add leading zeros to Extra numbers"),
            variable=self.extra_zeros,
        )
        extra_zeros.grid(row=4, column=0, columnspan=4, sticky="w", padx=6, pady=2)
        self.controls.extend((zeros, extra_zeros))

    def _choice(
        self,
        frame: ttk.Widget,
        window: CatalogWindow,
        row: int,
        label: str,
        values: dict[str, str],
        current: int,
    ) -> ttk.Combobox:
        ttk.Label(frame, text=local(window, label)).grid(row=row, column=0, sticky="w", padx=6)
        box = ttk.Combobox(frame, values=tuple(values), state="readonly", width=22)
        box.current(current)
        box.grid(row=row, column=1, sticky="w", pady=2)
        self.controls.append(box)
        return box

    def _separator(self, frame: ttk.Widget, window: CatalogWindow, row: int) -> ttk.Entry:
        ttk.Label(frame, text=local(window, "Separator")).grid(row=row, column=2, padx=6)
        entry = ttk.Entry(frame, width=5)
        entry.insert(0, "_")
        entry.grid(row=row, column=3, padx=(0, 6))
        self.controls.append(entry)
        return entry

    def enable(self, enabled: bool) -> None:
        for control in self.controls:
            control.state(["!disabled" if enabled else "disabled"])

    def values(self) -> dict[str, str]:
        """Return the choices as text that apply() takes."""
        naming = self.read()
        return {
            "prefix": naming.prefix,
            "movie": naming.movie,
            "extra": naming.extra,
            "prefix_separator": naming.prefix_separator,
            "extra_separator": naming.extra_separator,
            "zeros": "1" if naming.leading_zeros else "0",
            "extra_zeros": "1" if self.extra_zeros.get() else "0",
        }

    def apply(self, values: Mapping[str, str]) -> list[str]:
        """Set the choices. Return custom fields that this catalog does not have."""
        missing = []
        for box, choices, name in (
            (self.prefix, self.prefixes, "prefix"),
            (self.movie, self.movies, "movie"),
            (self.extra, self.extras, "extra"),
        ):
            keys, value = list(choices.values()), values.get(name, "")
            if value in keys:
                box.current(keys.index(value))
            else:
                box.current(keys.index("number") if "number" in keys else 0)
                missing.append(value)
        for entry, name in (
            (self.prefix_separator, "prefix_separator"),
            (self.extra_separator, "extra_separator"),
        ):
            entry.delete(0, "end")
            entry.insert(0, values.get(name, "_"))
        self.zeros.set(values.get("zeros") == "1")
        self.extra_zeros.set(values.get("extra_zeros", values.get("zeros")) == "1")
        return missing

    def read(self) -> PictureNaming:
        return PictureNaming(
            self.prefixes[self.prefix.get()],
            self.movies[self.movie.get()],
            self.extras[self.extra.get()],
            self.prefix_separator.get(),
            self.extra_separator.get(),
            self.zeros.get(),
            self.extra_zeros.get(),
        )


class TransferRoute:
    """Show the current source and destination together without opening files."""

    def __init__(self, parent: tk.Misc, source: str, target: str) -> None:
        self.frame = ttk.Frame(parent, padding=(4, 3))
        self.frame.columnconfigure(0, weight=1, uniform="path")
        self.frame.columnconfigure(2, weight=1, uniform="path")
        self.source = ttk.Label(
            self.frame, text=source, anchor="e", wraplength=216, justify="right"
        )
        self.source.grid(row=0, column=0, sticky="ew")
        ttk.Label(self.frame, text="->").grid(row=0, column=1, padx=6)
        self.target = ttk.Label(self.frame, text=target, wraplength=216, justify="left")
        self.target.grid(row=0, column=2, sticky="ew")


def movie_scopes(window: CatalogWindow) -> dict[str, str]:
    """Return the movie choices with their counts."""
    counts = {
        "All": len(window.service.catalog),
        "Selected": len(window.selected_movies()),
        "Checked": sum(movie.checked for movie in window.service.catalog),
        "Visible": len(window.table.get_children()),
    }
    return {f"{local(window, name)} ({count})": name.lower() for name, count in counts.items()}


def scope_numbers(window: CatalogWindow, scope: str) -> list[int]:
    movies = window._movies_by_scope(scope)
    chosen = window.service.catalog if movies is None else movies
    if numbers := [movie.number for movie in chosen]:
        return numbers
    raise ValueError("No movies match that scope.")


def result_text(result: PictureResult, *, done: bool) -> str:
    lines = [result.summary(done=done), *result.problems[:5]]
    if len(result.problems) > 5:
        lines.append(f"… {len(result.problems) - 5} more")
    return "\n".join(lines)


def export_pictures(self: CatalogWindow) -> None:
    """Copy the pictures of many movies into a folder under chosen names."""
    PictureExporter(self)


class PictureExporter:
    """The window that copies pictures into a folder."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.running = self.stopped = False
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Export Pictures"))
        dialog.transient(window.winfo_toplevel())
        self.scopes = movie_scopes(window)
        self.includes = {local(window, label): key for key, label in INCLUDE.items()}
        self.scope = self._choice(0, "Movies", self.scopes)
        if len(window.selected_movies()) > 1:
            self.scope.current(1)
        self.include = self._choice(1, "Pictures", self.includes)
        frame = ttk.LabelFrame(dialog, text=local(window, "File names"))
        frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.names = NamingFields(frame, window, folder=True)
        self.status = ttk.Label(dialog, wraplength=460, justify="left")
        self.status.grid(row=3, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        ttk.Label(
            dialog, text=local(window, "Files already in the folder are never replaced.")
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=8)
        self.saved = SettingsBar(
            window, dialog, dialog, "pictures", read=self.values, apply=self.apply
        )
        self.saved.frame.grid(row=5, column=0, columnspan=2, sticky="w", padx=8, pady=(12, 0))
        buttons = ttk.Frame(dialog)
        buttons.grid(row=6, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        self.export_button = ttk.Button(buttons, text=local(window, "Export..."), command=self.run)
        self.export_button.pack(side="left", padx=(0, 4))
        self.close_button = ttk.Button(buttons, text=local(window, "Cancel"), command=self.close)
        self.close_button.pack(side="left")
        dialog.bind("<Escape>", lambda _event: self.close())
        dialog.protocol("WM_DELETE_WINDOW", self.close)
        make_modal(dialog, focus=self.scope)

    def _choice(self, row: int, label: str, values: dict[str, str]) -> ttk.Combobox:
        ttk.Label(self.dialog, text=local(self.window, label)).grid(
            row=row, column=0, sticky="w", padx=8, pady=4
        )
        box = ttk.Combobox(self.dialog, values=tuple(values), state="readonly", width=40)
        box.current(0)
        box.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        return box

    def values(self) -> dict[str, str]:
        return {"include": self.includes[self.include.get()], **self.names.values()}

    def apply(self, values: Mapping[str, str]) -> list[str]:
        self.include.current(list(self.includes.values()).index(values.get("include", "all")))
        return self.names.apply(values)

    def progress(self, done: int, total: int) -> bool:
        if done % 5 == 0:
            self.status.configure(text=f"{done} / {total}")
            self.dialog.update()
        return not self.stopped

    def run(self) -> None:
        folder = pick(
            self.window,
            "export",
            filedialog.askdirectory,
            parent=self.dialog,
            title=local(self.window, "Choose a folder for the pictures"),
        )
        if not folder:
            return
        self.running, self.stopped = True, False
        self.export_button.state(["disabled"])
        try:
            result = self.window.service.export_pictures(
                folder,
                scope_numbers(self.window, self.scopes[self.scope.get()]),
                naming=self.names.read(),
                include=self.includes[self.include.get()],
                progress=self.progress,
            )
        except PictureWorkCancelled:
            self.status.configure(text=local(self.window, "Stopped. No pictures were exported."))
            return
        except _SERVICE_ERRORS as error:
            self.status.configure(text="")
            messagebox.showerror(
                local(self.window, "Export Pictures"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        finally:
            self.running = False
            self.export_button.state(["!disabled"])
        self.saved.remember()
        text = result_text(result, done=True).replace("Changed:", "Exported:", 1)
        self.status.configure(text=local_error(self.window, text))
        self.close_button.configure(text=local(self.window, "Close"))

    def close(self) -> None:
        if self.running:
            self.stopped = True
        else:
            self.dialog.destroy()


def storage_box(
    parent: tk.Misc, window: CatalogWindow, *, start: str, changed: Callable[[], None] | None = None
) -> tuple[ttk.Combobox, Callable[[], str]]:
    """Return a list of storage choices, and a function that reads its key."""
    labels = {local(window, label): key for key, label in STORAGE.items()}
    box = ttk.Combobox(parent, values=tuple(labels), state="readonly", width=26)
    box.current(tuple(STORAGE).index(start if start in STORAGE else "store"))
    if changed is not None:
        box.bind("<<ComboboxSelected>>", lambda _event: changed())
    return box, lambda: labels[box.get()]
