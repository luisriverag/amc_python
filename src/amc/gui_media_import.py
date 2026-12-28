"""Choose media files and how they become movies."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .dialog_keys import ask_before_close
from .export_settings import find_setting
from .filename_rules import (
    STANDARD_RULES,
    FilenameRule,
    check_rules,
    clean_filename,
    format_rules,
    read_rules,
)
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .gui_preference_page import Page
from .gui_saved_choices import SettingsBar
from .media import movie_from_media
from .media_import import (
    DISK_TAGS,
    DUPLICATES,
    EXTRACTION,
    MEDIA_FIELDS,
    MEDIA_PICTURES,
    NUMBERING,
    SIZE_UNITS,
    MediaChoices,
    choices_from_text,
    choices_text,
    filled,
    find_files,
    finished_movies,
)
from .preferences import GuiPreferences
from .storage import _atomic_text, check_export_target
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


@dataclass(frozen=True)
class MediaRequest:
    """The files to import, and how."""

    paths: list[Path]
    choices: MediaChoices


def ask_media_import(window: CatalogWindow) -> MediaRequest | None:
    """Ask for files or a folder. Returns None when cancelled."""
    dialog = MediaImportDialog(window)
    window.wait_window(dialog.dialog)
    return dialog.request


class MediaImportDialog:
    """The window with every choice. It starts with the choices of the last import."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.request: MediaRequest | None = None
        self.files: list[Path] = []
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(self.say("Import media"))
        dialog.transient(window.winfo_toplevel())
        self.boxes: dict[str, tuple[ttk.Combobox, dict[str, str]]] = {}
        self.flags = {
            name: tk.BooleanVar(dialog)
            for name in ("recursive", "clean_names", "merge_parts", "pictures_as_extras")
        }
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        self._build_source(body)
        self._build_titles(body)
        self._build_details(body)
        self._build_fields(body)
        self.show(MediaChoices())
        self.saved = SettingsBar(
            window, dialog, body, "media_import", read=self.read, apply=self.apply, check=self.check
        )
        self.saved.frame.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text=self.say("Reload") + "  F5", command=self.preview).pack(
            side="left", padx=6
        )
        dialog.bind("<F5>", lambda _: self.preview())
        ttk.Button(buttons, text=self.say("Cancel"), command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text=self.say("Import"), command=self.accept).pack(
            side="left", padx=(4, 0)
        )
        for variable in self.flags.values():
            variable.trace_add("write", lambda *_args: self.update_states())
        self.update_states()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.accept())
        make_modal(dialog, focus=self.browse_folder)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _box(
        self, parent: tk.Misc, row: int, name: str, label: str, choices: Mapping[str, str]
    ) -> None:
        texts = {self.say(text): key for key, text in choices.items()}
        ttk.Label(parent, text=self.say(label)).grid(row=row, column=0, sticky="w", pady=2)
        box = ttk.Combobox(parent, values=tuple(texts), state="readonly", width=42)
        box.grid(row=row, column=1, sticky="ew", padx=(8, 0), pady=2)
        self.boxes[name] = (box, texts)

    def _build_source(self, body: ttk.Frame) -> None:
        group = ttk.LabelFrame(body, text=self.say("Files"), padding=6)
        group.grid(row=1, column=0, sticky="nsew")
        group.columnconfigure(1, weight=1, minsize=40)
        self.folder = tk.StringVar(self.dialog)
        self.chosen = ttk.Entry(group, textvariable=self.folder)
        self.chosen.grid(row=0, column=0, columnspan=3, sticky="ew")
        # Typing a folder replaces files that were chosen before.
        self.chosen.bind("<Key>", self._typed)
        row = ttk.Frame(group)
        row.grid(row=1, column=0, columnspan=3, sticky="w", pady=4)
        self.browse_folder = ttk.Button(
            row, text=self.say("Choose Folder..."), command=self.choose_folder
        )
        self.browse_folder.pack(side="left")
        ttk.Button(row, text=self.say("Choose Files..."), command=self.choose_files).pack(
            side="left", padx=4
        )
        self.recursive = ttk.Checkbutton(
            group, text=self.say("Include subfolders"), variable=self.flags["recursive"]
        )
        self.recursive.grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Label(group, text=self.say("Subfolder levels")).grid(row=3, column=0, sticky="w")
        self.depth = ttk.Entry(group, width=6)
        self.depth.grid(row=3, column=1, sticky="w", padx=8, pady=2)
        ttk.Label(group, text=self.say("Blank has no limit.")).grid(row=3, column=2, sticky="w")
        ttk.Label(group, text=self.say("File extensions")).grid(row=4, column=0, sticky="w")
        self.extensions = ttk.Entry(group)
        self.extensions.grid(row=4, column=1, sticky="ew", padx=8, pady=2)
        self.common = ttk.Button(
            group, text=self.say("Common Video Types"), command=self.use_common
        )
        self.common.grid(row=4, column=2, sticky="w")

    def _build_titles(self, body: ttk.Frame) -> None:
        group = ttk.LabelFrame(body, text=self.say("Titles"), padding=6)
        group.grid(row=2, column=0, sticky="nsew", pady=6)
        group.columnconfigure(1, weight=1)
        ttk.Checkbutton(
            group, text=self.say("Clean up file names"), variable=self.flags["clean_names"]
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(group, text=self.say("Edit Replacements..."), command=self.edit_rules).grid(
            row=0, column=1, sticky="w", padx=8
        )
        ttk.Checkbutton(
            group,
            text=self.say("Join the parts of one movie (CD1, CD2)"),
            variable=self.flags["merge_parts"],
        ).grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Label(group, text=self.say("Disk mark in the name")).grid(row=2, column=0, sticky="w")
        self.disk_tag = ttk.Combobox(group, values=DISK_TAGS)
        self.disk_tag.grid(row=2, column=1, sticky="ew", padx=8, pady=2)

    def _build_details(self, body: ttk.Frame) -> None:
        group = ttk.LabelFrame(body, text=self.say("Movies"), padding=6)
        group.grid(row=3, column=0, sticky="nsew")
        group.columnconfigure(1, weight=1)
        self._box(group, 0, "extraction", "Media details", EXTRACTION)
        self._box(group, 1, "pictures", "Pictures", MEDIA_PICTURES)
        self.boxes["pictures"][0].bind("<<ComboboxSelected>>", lambda _event: self.update_states())
        self.extra_destination = ttk.Checkbutton(
            group,
            text=self.say("Use matching pictures as Extras instead of covers"),
            variable=self.flags["pictures_as_extras"],
        )
        self.extra_destination.grid(row=4, column=0, columnspan=2, sticky="w")
        self._box(group, 5, "extra_mode", "Extra pictures", {**MEDIA_PICTURES, "": "Automatic"})
        self._box(group, 2, "numbering", "Numbers", NUMBERING)
        self._box(group, 3, "duplicates", "Duplicates", DUPLICATES)
        ttk.Label(
            group,
            text=self.say("A picture has the name of its movie file, or the name “folder”."),
            wraplength=460,
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))

    def _build_fields(self, body: ttk.Frame) -> None:
        group = ttk.LabelFrame(body, text=self.say("Fields to fill"), padding=6)
        group.grid(row=1, column=1, rowspan=3, sticky="nsew", padx=(10, 0))
        self.fields = {name: tk.BooleanVar(self.dialog) for name in MEDIA_FIELDS}
        for name, label in MEDIA_FIELDS.items():
            ttk.Checkbutton(group, text=self.say(label), variable=self.fields[name]).pack(
                anchor="w"
            )
        row = ttk.Frame(group)
        row.pack(anchor="w", pady=(6, 0))
        self._box(row, 0, "size_unit", "Size unit", SIZE_UNITS)
        self.boxes["size_unit"][0].configure(width=12)

    def _typed(self, event: tk.Event) -> None:
        if self.files and event.char:
            self.files = []
            self.folder.set("")
            self.update_states()

    def update_states(self) -> None:
        """Turn off the folder choices for single files, and choices that need another one."""
        folder = not self.files
        for widget in (self.recursive, self.extensions, self.common):
            widget.state(["!disabled" if folder else "disabled"])
        box, texts = self.boxes["pictures"]
        self.extra_destination.state(["!disabled" if texts.get(box.get()) else "disabled"])
        self.boxes["extra_mode"][0].state(
            [
                "!disabled"
                if texts.get(box.get()) and self.flags["pictures_as_extras"].get()
                else "disabled"
            ]
        )
        deep = folder and self.flags["recursive"].get()
        self.depth.state(["!disabled" if deep else "disabled"])
        self.disk_tag.state(["!disabled" if self.flags["merge_parts"].get() else "disabled"])

    def choose_folder(self) -> None:
        start = self.folder.get()
        options = {"parent": self.dialog, "title": self.say("Choose a media folder")}
        if start and not self.files and _is_folder(start):
            options["initialdir"] = start
        selected = pick(self.window, "media", filedialog.askdirectory, **options)
        if selected:
            self.files = []
            self.folder.set(str(selected))
            self.update_states()

    def choose_files(self) -> None:
        selected = pick(
            self.window,
            "media",
            filedialog.askopenfilenames,
            parent=self.dialog,
            title=self.say("Choose media files"),
        )
        if selected:
            self.files = [Path(item) for item in selected]
            self.folder.set(self.say("{count} file(s) chosen").format(count=len(self.files)))
            self.update_states()

    def use_common(self) -> None:
        self.extensions.delete(0, "end")
        self.extensions.insert(0, "default")

    def edit_rules(self) -> None:
        RuleEditor(self.window, self.dialog, [path.stem for path in self.files[:1]])
        self.dialog.grab_set()

    def read(self) -> dict[str, str]:
        """Return the choices in their text form."""
        return {
            **{name: str(int(value.get())) for name, value in self.flags.items()},
            **{name: texts[box.get()] for name, (box, texts) in self.boxes.items()},
            "depth": self.depth.get().strip(),
            "extensions": self.extensions.get().strip(),
            "disk_tag": self.disk_tag.get(),
            "fields": ",".join(name for name, value in self.fields.items() if value.get()),
            "folder": "" if self.files else self.folder.get().strip(),
        }

    def show(self, choices: MediaChoices, extra_mode: str = "") -> None:
        text = choices_text(choices)
        text["extra_mode"] = extra_mode
        for name, value in self.flags.items():
            value.set(text[name] == "1")
        for name, (box, texts) in self.boxes.items():
            box.set(next(label for label, key in texts.items() if key == text[name]))
        # A disabled entry ignores changes.
        for entry, name in ((self.depth, "depth"), (self.extensions, "extensions")):
            entry.state(["!disabled"])
            entry.delete(0, "end")
            entry.insert(0, text[name])
        self.disk_tag.set(text["disk_tag"])
        for name, value in self.fields.items():
            value.set(name in choices.fields)

    def apply(self, values: Mapping[str, str]) -> list[str]:
        self.show(choices_from_text(values), values.get("extra_mode", ""))
        folder = values.get("folder", "")
        gone = bool(folder) and not _is_folder(folder)
        if not self.files:
            self.folder.set("" if gone else folder)
        self.update_states()
        return [folder] if gone else []

    def check(self) -> MediaChoices:
        values = self.read()
        choices = choices_from_text(values)
        if choices.pictures and choices.pictures_as_extras and values["extra_mode"]:
            return replace(choices, pictures=values["extra_mode"])
        return choices

    def scan(self) -> MediaRequest | None:
        try:
            choices = self.check()
            folder = self.folder.get().strip()
            if not self.files and not folder:
                raise ValueError(self.say("Choose a folder or files first."))
            paths = self.files or find_files(Path(folder), choices)
        except ValueError as error:
            messagebox.showerror(
                self.say("Could not import media"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return None
        if not paths:
            messagebox.showinfo(
                self.say("Import media"),
                self.say("No media files were found."),
                parent=self.dialog,
            )
            return None
        return MediaRequest(paths, choices)

    def accept(self) -> None:
        if request := self.scan():
            self.saved.remember()
            self.request = request
            self.dialog.destroy()

    def preview(self) -> None:
        request = self.scan()
        if not request:
            return
        review = tk.Toplevel(self.dialog)
        review.title(self.say("Import media") + " — " + self.say("Preview"))
        review.transient(self.dialog)
        controls = ttk.Frame(review, padding=6)
        controls.pack(side="bottom", fill="x")
        count = ttk.Label(controls)
        count.pack(side="left")
        scroll = ttk.Scrollbar(review)
        scroll.pack(side="right", fill="y")
        horizontal = ttk.Scrollbar(review, orient="horizontal")
        horizontal.pack(side="bottom", fill="x")
        listing = tk.Listbox(
            review,
            width=70,
            height=14,
            selectmode="extended",
            exportselection=False,
            yscrollcommand=scroll.set,
            xscrollcommand=horizontal.set,
        )
        listing.pack(fill="both", expand=True)
        scroll.configure(command=listing.yview)
        horizontal.configure(command=listing.xview)

        def close() -> None:
            review.destroy()
            self.dialog.grab_set()

        def accept() -> None:
            if current and listing.curselection():
                paths = [current.paths[i] for i in listing.curselection()]
                self.saved.remember()
                self.request = MediaRequest(paths, current.choices)
                self.dialog.destroy()

        button = ttk.Button(controls, text=self.say("Import"), command=accept)
        button.pack(side="right")
        ttk.Button(controls, text=self.say("Cancel"), command=close).pack(side="right", padx=6)
        current: MediaRequest | None = request

        def status() -> None:
            n = len(listing.curselection())
            count.configure(text=f"{n} / {listing.size()}")
            button.state(["!disabled" if n else "disabled"])

        def display() -> None:
            listing.delete(0, "end")
            if current:
                listing.insert("end", *(str(path) for path in current.paths))
                listing.selection_set(0, "end")
            status()

        def reload() -> None:
            nonlocal current
            current = self.scan()
            display()

        ttk.Button(controls, text=self.say("Reload"), command=reload).pack(side="right")
        review.bind("<F5>", lambda _: reload())
        listing.bind("<<ListboxSelect>>", lambda _: status())
        review.bind("<Escape>", lambda _: close())
        review.protocol("WM_DELETE_WINDOW", close)
        display()
        make_modal(review, focus=listing)


def _is_folder(text: str) -> bool:
    try:
        return Path(text).is_dir()
    except (OSError, ValueError):
        return False


class MediaPage(Page):
    """Choices for media files that are not part of one import."""

    title = "Media files"

    def build(self) -> None:
        self.heading("New movies")
        self.after_add = self.check(
            "Choose a media file after adding a movie", self.options.file_after_add
        )
        self.note(
            "The file fills empty fields with the choices of the last media import."
            " It does not add a picture."
        )
        self.heading("Titles from file names")
        ttk.Button(self.frame, text=self.say("Edit Replacements..."), command=self.edit_rules).pack(
            anchor="w"
        )
        self.note("Import Media can turn file names into titles with these replacements.")
        self.heading("Other choices")
        self.note(
            "Import Media keeps the choices of the last import, such as fields, pictures and"
            " file types. You can save them under a name there."
        )

    def edit_rules(self) -> None:
        dialog = self.frame.winfo_toplevel()
        RuleEditor(self.window, dialog)
        dialog.grab_set()

    def save(self, preferences: GuiPreferences) -> GuiPreferences:
        return replace(
            preferences,
            options=replace(preferences.options, file_after_add=self.after_add.get()),
        )


def last_choices(window: CatalogWindow) -> MediaChoices:
    """Return the choices of the last media import, or the standard ones."""
    saved = find_setting(window._preferences.export_settings, "media_import", "")
    try:
        return choices_from_text(dict(saved.values)) if saved else MediaChoices()
    except ValueError:
        return MediaChoices()


def fill_from_file(window: CatalogWindow, number: int) -> None:
    """Fill the empty fields of a movie from a media file that the person chooses."""
    parent = window.winfo_toplevel()
    title = local(window, "Choose a media file for this movie")
    chosen = pick(window, "media", filedialog.askopenfilename, parent=parent, title=title)
    if not chosen:
        return
    path = Path(chosen)
    choices = replace(last_choices(window), pictures="", merge_parts=False)
    try:
        movie = window.service.catalog.get(number)
        found = movie_from_media(path, extraction=choices.extraction)
        metadata = window.service.catalog.metadata
        [found] = finished_movies(
            [path], [found], choices, window._preferences.filename_rules, metadata
        )
        window.service.replace(number, filled(movie, found, metadata))
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(window, "Could not import media"), local_error(window, error), parent=window
        )
        return
    window.refresh(reveal=number)


class RuleEditor:
    """Edit the replacements for file names, and try them on a name."""

    def __init__(
        self, window: CatalogWindow, parent: tk.Tk | tk.Toplevel, examples: Iterable[str] = ()
    ) -> None:
        self.window = window
        self.rules = list(window._preferences.filename_rules)
        self.dialog = dialog = tk.Toplevel(parent)
        dialog.title(self.say("File Name Replacements"))
        dialog.transient(parent)
        dialog.geometry("760x560")
        dialog.minsize(620, 460)
        self.find = tk.StringVar(dialog)
        self.replacement = tk.StringVar(dialog)
        self.pattern = tk.BooleanVar(dialog)
        self.example = tk.StringVar(
            dialog, value=next(iter(examples), "The.Matrix.1999.1080p.BluRay.x264")
        )
        self._loading = False
        self._build_actions()
        self._build_form()
        self._build_table()
        for variable in (self.find, self.replacement, self.pattern):
            variable.trace_add("write", lambda *_args: self.change())
        self.example.trace_add("write", lambda *_args: self.test())
        self.fill(0)
        ask_before_close(window, dialog, lambda: list(self.rules))
        make_modal(dialog, focus=self.table)
        parent.wait_window(dialog)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.dialog, padding=(12, 6, 12, 12))
        actions.pack(side="bottom", fill="x")
        for text, command in (
            ("Use the standard list", self.reset),
            ("Open List...", self.open_list),
            ("Save List As...", self.save_list),
        ):
            ttk.Button(actions, text=self.say(text), command=command).pack(side="left", padx=(0, 4))
        ttk.Button(actions, text=self.say("Save"), command=self.save).pack(side="right")
        ttk.Button(actions, text=self.say("Cancel"), command=self.dialog.destroy).pack(
            side="right", padx=4
        )

    def _build_form(self) -> None:
        form = ttk.Frame(self.dialog, padding=(12, 6))
        form.pack(side="bottom", fill="x")
        form.columnconfigure(1, weight=1)
        self.entries: list[ttk.Entry | ttk.Checkbutton] = []
        for row, (label, variable) in enumerate(
            (("Find", self.find), ("Replace with", self.replacement))
        ):
            ttk.Label(form, text=self.say(label)).grid(row=row, column=0, sticky="w", padx=(0, 8))
            entry = ttk.Entry(form, textvariable=variable)
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            self.entries.append(entry)
        box = ttk.Checkbutton(form, text=self.say("Regular expression"), variable=self.pattern)
        box.grid(row=2, column=1, sticky="w")
        self.entries.append(box)
        ttk.Label(form, text=self.say("Test name")).grid(row=3, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(form, textvariable=self.example).grid(row=3, column=1, sticky="ew", pady=(8, 0))
        ttk.Label(form, text=self.say("Result")).grid(row=4, column=0, sticky="nw")
        self.result = ttk.Label(form, wraplength=620, justify="left")
        self.result.grid(row=4, column=1, sticky="w", pady=2)

    def _build_table(self) -> None:
        frame = ttk.Frame(self.dialog, padding=(12, 12, 12, 0))
        frame.pack(fill="both", expand=True)
        buttons = ttk.Frame(frame)
        buttons.pack(side="right", fill="y", padx=(8, 0))
        for text, command in (
            ("Add", self.add),
            ("Remove", self.remove),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
            ("Remove all", self.clear),
        ):
            ttk.Button(buttons, text=self.say(text), command=command).pack(fill="x", pady=(0, 4))
        self.table = ttk.Treeview(
            frame,
            columns=("find", "replace", "pattern"),
            show="headings",
            selectmode="browse",
            height=6,
        )
        for column, text, width in (
            ("find", "Find", 310),
            ("replace", "Replace with", 100),
            ("pattern", "Regular expression", 160),
        ):
            self.table.heading(column, text=self.say(text))
            self.table.column(column, width=width, stretch=column == "find")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.show())
        self.table.bind("<Delete>", lambda _event: self.remove())

    def _values(self, rule: FilenameRule) -> tuple[str, str, str]:
        # A space at either end matters, so show it.
        return (
            f"“{rule.find}”",
            f"“{rule.replace}”",
            self.say("Yes") if rule.pattern else "",
        )

    def index(self) -> int | None:
        chosen = self.table.selection()
        return int(chosen[0]) if chosen else None

    def fill(self, select: int) -> None:
        self.table.delete(*self.table.get_children())
        for index, rule in enumerate(self.rules):
            self.table.insert("", "end", iid=str(index), values=self._values(rule))
        if self.rules:
            row = str(max(0, min(select, len(self.rules) - 1)))
            self.table.selection_set(row)
            self.table.focus(row)
            self.table.see(row)
        self.show()

    def show(self) -> None:
        """Show the chosen replacement in the form."""
        index = self.index()
        rule = self.rules[index] if index is not None else FilenameRule("")
        self._loading = True
        self.find.set(rule.find)
        self.replacement.set(rule.replace)
        self.pattern.set(rule.pattern)
        self._loading = False
        for widget in self.entries:
            widget.state(["disabled" if index is None else "!disabled"])
        self.test()

    def change(self) -> None:
        index = self.index()
        if self._loading or index is None:
            return
        rule = FilenameRule(self.find.get(), self.replacement.get(), self.pattern.get())
        self.rules[index] = rule
        self.table.item(str(index), values=self._values(rule))
        self.test()

    def test(self) -> None:
        try:
            text = clean_filename(self.example.get(), self.rules)
        except ValueError as error:
            text = local_error(self.window, error)
        self.result.configure(text=text if len(text) <= 300 else text[:299] + "…")

    def add(self) -> None:
        index = self.index()
        place = len(self.rules) if index is None else index + 1
        self.rules.insert(place, FilenameRule(""))
        self.fill(place)
        self.entries[0].focus_set()

    def remove(self) -> None:
        index = self.index()
        if index is not None:
            del self.rules[index]
            self.fill(index)

    def clear(self) -> None:
        self.rules = []
        self.fill(0)

    def move(self, step: int) -> None:
        index = self.index()
        if index is not None and 0 <= index + step < len(self.rules):
            self.rules.insert(index + step, self.rules.pop(index))
            self.fill(index + step)

    def reset(self) -> None:
        self.rules = list(STANDARD_RULES)
        self.fill(0)

    def _error(self, error: Exception) -> None:
        messagebox.showerror(
            self.say("File Name Replacements"), local_error(self.dialog, error), parent=self.dialog
        )

    def open_list(self) -> None:
        selected = pick(
            self.window,
            "import",
            filedialog.askopenfilename,
            parent=self.dialog,
            filetypes=(("Text", "*.txt"), ("All files", "*")),
        )
        if not selected:
            return
        try:
            self.rules = list(read_rules(Path(selected)))
        except (OSError, ValueError) as error:
            self._error(error)
            return
        self.fill(0)

    def save_list(self) -> None:
        selected = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            defaultextension=".txt",
            filetypes=(("Text", "*.txt"),),
        )
        if not selected:
            return
        try:
            text = format_rules(check_rules(self.rules))
            check_export_target(selected, self.window.path)
            with _atomic_text(Path(selected)) as stream:
                stream.write(text)
        except (OSError, ValueError) as error:
            self._error(error)

    def save(self) -> None:
        try:
            rules = check_rules(self.rules)
        except ValueError as error:
            self._error(error)
            return
        self.window._preferences = replace(self.window._preferences, filename_rules=rules)
        self.window._save_preferences()
        self.dialog.destroy()
