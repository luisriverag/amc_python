"""Windows and lists that the AMC Script Manager opens."""

from __future__ import annotations

import re
import sys
import tkinter as tk
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .dialog_keys import keep_tab
from .gui_common import _SERVICE_ERRORS, make_modal, suggestion_box
from .gui_layout import _wrap_toolbar
from .gui_script_debug import classic_debug_buttons, watch_name
from .gui_script_tools import ask_script_name, bind_original_help, original_help
from .script_choices import script_choices
from .script_properties import (
    FLAG_PROPERTIES,
    MULTILINE_PROPERTIES,
    TEXT_PROPERTIES,
    choices_text,
    edit_properties,
    make_option,
    make_parameter,
    read_script,
    rewrite_script_header,
    show_text,
)
from .script_runtime import ScriptDraft, _pinned_units, decode_script_source
from .scripts import (
    ScriptInfo,
    ScriptMergePreview,
    ScriptOption,
    ScriptParameter,
    script_metadata,
    sensitive_parameter,
)
from .shortcuts import key_text
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui_scripts import ScriptManager

_CELL = 160

_PASCAL_TOKEN = re.compile(
    r"(?P<comment>//[^\n]*|\{[^}]*\}|\(\*.*?\*\))|"
    r"(?P<literal>'(?:[^'\n]|'')*')|"
    r"(?P<keyword>\b(?:and|array|begin|case|const|div|do|downto|else|end|except|exit|"
    r"false|finally|for|function|if|in|mod|nil|not|of|or|procedure|program|record|repeat|"
    r"then|to|true|try|type|until|uses|var|while|with)\b)",
    re.I | re.S,
)


class ScriptChoiceList:
    """The changes of a script preview, with a check box for each movie and change."""

    def __init__(
        self,
        parent: tk.Misc,
        changed: Callable[[], None],
        shown: Callable[[int, str], None],
        owner: tk.Misc,
        cancel: Callable[[], None],
    ) -> None:
        self.owner = owner
        self.changed = changed
        self.shown = shown
        self.checked: dict[int, set[int]] = {}
        self.labels: dict[int, list[str]] = {}
        self.repeatable: dict[int, dict[int, str]] = {}
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(
            self.frame,
            columns=("use", "before", "after"),
            height=7,
            selectmode="extended",
            style="Catalog.Treeview",
        )
        for key, label, width in (
            ("#0", "Movie and change", 210),
            ("use", "☑", 34),
            ("before", "Before", 150),
            ("after", "After", 150),
        ):
            self.table.heading(key, text=local(owner, label), anchor="w")
            self.table.column(key, width=width, stretch=key != "use")
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.frame, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.bind("<space>", self.toggle_rows)
        self.table.bind("<ButtonRelease-1>", self.click_row)
        self.table.bind("<<TreeviewSelect>>", self.show_row)
        actions = ttk.Frame(self.frame)
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=4)
        ttk.Button(
            actions, text=local(owner, "Check all"), command=lambda: self.check_all(True)
        ).pack(side="left")
        ttk.Button(
            actions, text=local(owner, "Check none"), command=lambda: self.check_all(False)
        ).pack(side="left", padx=4)
        self.review_button = ttk.Menubutton(actions, text=local(owner, "Review movies"))
        self.review_menu = tk.Menu(self.review_button, tearoff=False)
        self.review_button.configure(menu=self.review_menu)
        self.single = tk.BooleanVar(self.frame)
        self.position = 0
        self.review_menu.add_checkbutton(
            label=local(owner, "One movie at a time"),
            variable=self.single,
            command=self.change_mode,
        )
        self.review_menu.add_separator()
        self.cancel = cancel
        self.review_actions: list[tuple[str, str]] = []
        for label, choice in (
            ("Previous", "previous"),
            ("Next", "next"),
            ("Keep and continue", "keep"),
            ("Skip and continue", "skip"),
            ("Keep remaining movies", "remaining"),
            ("Repeat checked fields", "repeat"),
        ):
            self.review_menu.add_command(
                label=local(owner, label), command=partial(self.review, choice)
            )
            if choice != "keep":
                self.review_actions.append((local(owner, label), choice))
        self.popup = tk.Menu(self.table, tearoff=False)
        for label, wanted in (("Check Selection", True), ("Uncheck Selection", False)):
            self.popup.add_command(
                label=local(owner, label), command=partial(self.mark_selection, wanted)
            )
        self.popup.add_separator()
        for label, wanted in (("Check all", True), ("Check none", False)):
            self.popup.add_command(
                label=local(owner, label), command=partial(self.check_all, wanted)
            )
        self.table.bind("<Button-3>", self.change_menu)
        self.table.bind("<Shift-F10>", self.change_menu)
        self.table.bind("<Control-Down>", lambda _: self.review("next"))
        self.table.bind("<Control-Up>", lambda _: self.review("previous"))
        self.counts = ttk.Label(actions)
        self.counts.pack(side="left", padx=6)

    def load(self, previews: Iterable[ScriptMergePreview], titles: dict[int, str]) -> None:
        """Show the changes of the previews. Every change starts checked."""
        self.checked.clear()
        self.labels.clear()
        self.repeatable.clear()
        self.table.delete(*self.table.get_children())
        for preview in previews:
            number = preview.movie.number
            choices = script_choices(preview)
            self.table.insert(
                "", "end", iid=str(number), text=f"#{number} {titles[number]}", open=True
            )
            for index, choice in enumerate(choices):
                cells = (" ".join(text.split())[:_CELL] for text in (choice.before, choice.after))
                self.table.insert(
                    str(number),
                    "end",
                    iid=f"{number}:{index}",
                    text=choice.label,
                    values=("☑", *cells),
                )
            self.labels[number] = [choice.label for choice in choices]
            self.checked[number] = set(range(len(choices)))
            # Labels can collide with custom fields. Never repeat a deletion,
            # picture, Extra or number change across unrelated movies.
            self.repeatable[number] = {
                i: choice.fields[0]
                for i, choice in enumerate(choices)
                if len(choice.fields) == 1
                and choice.fields[0] not in ("picture", "number")
                and not choice.fields[0].startswith("extras.")
                and choice.after.strip()
                and choice.extra is None
            }
        if len(self.labels) > 1:
            self.review_button.pack(side="right")
        else:
            self.review_button.pack_forget()
        self.update_marks()

    def mark_selection(self, wanted: bool) -> None:
        self.set_rows(self.table.selection(), wanted)

    def change_menu(self, event: tk.Event) -> str:
        table = self.table
        if event.num == 3:
            row = table.identify_row(event.y)
            if row and row not in table.selection():
                table.selection_set(row)
                table.focus(row)
            x, y = event.x_root, event.y_root
        else:
            x, y = table.winfo_rootx(), table.winfo_rooty()
            if table.focus() and (box := table.bbox(table.focus())):
                x, y = x + box[0], y + box[1] + box[3]
        for index in (0, 1):
            self.popup.entryconfigure(index, state="normal" if table.selection() else "disabled")
        try:
            self.popup.tk_popup(x, y)
        finally:
            self.popup.grab_release()
            table.winfo_toplevel().grab_set()
        return "break"

    def build_review_bar(self) -> None:
        self.review_bar = ttk.Frame(self.frame)
        self.counter = ttk.Label(self.review_bar)
        controls: list[tk.Widget] = [
            self.counter,
            ttk.Button(
                self.review_bar, text=local(self.owner, "Finish review"), command=self.finish_review
            ),
        ]
        for label, choice in self.review_actions:
            controls.append(
                ttk.Button(self.review_bar, text=label, command=partial(self.review, choice))
            )
        controls.append(
            ttk.Button(
                self.review_bar, text=local(self.owner, "Cancel Preview"), command=self.cancel
            )
        )
        self.arrange_review = _wrap_toolbar(self.review_bar, controls)

    def finish_review(self) -> None:
        self.single.set(False)
        self.change_mode()

    def change_mode(self) -> None:
        """Show one movie without losing individual field decisions from other rows."""
        if self.single.get():
            self.build_review_bar()
            self.review_bar.grid(row=2, column=0, columnspan=2, sticky="ew")
            self.review("current")
        else:
            self.review_bar.destroy()
            self.table.set_children("", *(str(n) for n in self.labels))
        self.changed()

    def review(self, action: str) -> str:
        """Review one movie at a time without committing the batch."""
        selection = self.table.selection()
        numbers = list(self.labels)
        index = self.position if self.single.get() else 0
        if selection:
            index = numbers.index(int(selection[0].partition(":")[0]))
        if action == "repeat":
            current = numbers[index]
            selected = {
                field for i, field in self.repeatable[current].items() if i in self.checked[current]
            }
            later = numbers[index + 1 :]
            for number in later:
                self.checked[number] = {
                    i for i, field in self.repeatable[number].items() if field in selected
                }
            self.update_marks(set(later))
            if self.single.get():
                self.finish_review()
        elif action == "remaining":
            self.set_rows((str(n) for n in numbers[index:]), True)
            index = len(numbers) - 1
        elif action == "previous":
            index = max(0, index - 1)
        elif action != "current":
            if action in ("keep", "skip"):
                self.set_rows([str(numbers[index])], action == "keep")
            if selection or self.single.get() or action != "next":
                index += 1
        if self.single.get() and (index == len(numbers) or action == "remaining"):
            self.finish_review()
        index = self.position = min(index, len(numbers) - 1)
        row = str(numbers[index])
        if self.single.get():
            self.table.set_children("", row)
            self.counter.configure(text=f"{index + 1} / {len(numbers)}")
            self.arrange_review()
        self.table.selection_set(row)
        self.table.focus(row)
        self.table.item(row, open=True)
        self.table.see(row)
        return "break"

    def update_marks(self, changed: set[int] | None = None) -> None:
        for number in self.labels if changed is None else changed:
            labels = self.labels[number]
            chosen = self.checked[number]
            whole = "☑" if len(chosen) == len(labels) else "–" if chosen else "☐"
            self.table.set(str(number), "use", whole)
            for index in range(len(labels)):
                self.table.set(f"{number}:{index}", "use", "☑" if index in chosen else "☐")
        total = sum(map(len, self.labels.values()))
        count = sum(map(len, self.checked.values()))
        movies = sum(1 for chosen in self.checked.values() if chosen)
        self.counts.configure(
            text=local(self.owner, "{count} of {total} changes · {movies} movies").format(
                count=count, total=total, movies=movies
            )
        )
        self.changed()

    def set_rows(self, rows: Iterable[str], wanted: bool) -> None:
        changed = set()
        for row in rows:
            number, _, index = row.partition(":")
            changed.add(int(number))
            every = range(len(self.labels[int(number)]))
            changes = {int(index)} if index else set(every)
            if wanted:
                self.checked[int(number)] |= changes
            else:
                self.checked[int(number)] -= changes
        self.update_marks(changed)

    def is_checked(self, row: str) -> bool:
        number, _, index = row.partition(":")
        chosen = self.checked[int(number)]
        return int(index) in chosen if index else len(chosen) == len(self.labels[int(number)])

    def check_all(self, wanted: bool) -> None:
        self.set_rows(self.table.get_children(), wanted)

    def toggle_rows(self, _event: tk.Event | None = None) -> str:
        rows = self.table.selection()
        if rows:
            self.set_rows(rows, not all(map(self.is_checked, rows)))
        return "break"

    def click_row(self, event: tk.Event) -> None:
        row = self.table.identify_row(event.y)
        if row and self.table.identify_column(event.x) == "#1":
            self.set_rows([row], not self.is_checked(row))

    def show_row(self, _event: tk.Event) -> None:
        if rows := self.table.selection():
            number, _, index = rows[0].partition(":")
            self.shown(int(number), self.labels[int(number)][int(index)] if index else "")


class ScriptEditor:
    """Edit the source of a script, with a search bar."""

    def __init__(self, manager: ScriptManager, path: Path, new: str | None = None) -> None:
        """Open a script. *new* is the first text of a script that has no file yet."""
        self.manager = manager
        self.window = manager.window
        self.path = path
        self.on_disk = read_script(path) if new is None else None
        source = decode_script_source(self.on_disk) if self.on_disk is not None else new
        assert source is not None
        # An edited revision keeps the private companions of the one it started from.
        self.units = _pinned_units(path, source)
        self.dialog: tk.Toplevel = tk.Toplevel(manager.dialog)
        self.dialog.title(f"{local(self.window, 'Edit Script')} — {path.name}")
        self.dialog.transient(manager.dialog)
        self.tabs: ttk.Notebook = ttk.Notebook(self.dialog)
        self.tabs.pack(fill="both", expand=True)
        self.scripts: ttk.Frame = ttk.Frame(self.tabs)
        self.page: ttk.Frame = ttk.Frame(self.tabs)
        self.tabs.add(self.scripts, text=manager.say("Scripts"))
        self.tabs.add(self.page, text=manager.say("Edit Script"))
        self.tabs.select(self.page)
        self.page.rowconfigure(1, weight=1)
        self.page.columnconfigure(0, weight=1)
        self.browser: ScriptBrowser | None = None
        self.review_page: ttk.Frame | None = None
        self.review_source = ""
        self.gutter = tk.Canvas(self.page, width=54, highlightthickness=0, background="#e8eef5")
        self.gutter.grid(row=1, column=0, sticky="nsw")
        self.code = tk.Text(
            self.page,
            width=78,
            height=22,
            wrap="none",
            undo=True,
            font="TkFixedFont",
            foreground="#182433",
            background="white",
            insertbackground="#182433",
        )
        for tag, color in (("keyword", "#184ca2"), ("literal", "#943600"), ("comment", "#327041")):
            self.code.tag_configure(tag, foreground=color)
        self.code.tag_raise("sel")
        self.code.configure(inactiveselectbackground=self.code.cget("selectbackground"))
        self.code.grid(row=1, column=0, sticky="nsew", padx=(54, 0))
        keep_tab(self.code)
        self.code.insert("1.0", source)
        self.code.edit_reset()
        self.code.mark_set("insert", "1.0")
        self.original = self.code.get("1.0", "end-1c")
        scroll = ttk.Scrollbar(self.page, command=self.code.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(self.page, orient="horizontal", command=self.code.xview)
        horizontal.grid(row=2, column=0, sticky="ew")
        self.paint_job: str | None = None

        def scroll_source(first: float, last: float) -> None:
            scroll.set(first, last)
            self.schedule_paint()

        self.code.configure(yscrollcommand=scroll_source, xscrollcommand=horizontal.set)
        self.code.edit_modified(False)
        self.code.bind("<<Modified>>", self.modified)
        self.code.bind("<Configure>", self.schedule_paint)
        self.code.bind("<Destroy>", self.stop_paint)
        self.gutter.bind("<Button-1>", self.gutter_click)
        for modifier in ("Control", "Command") if sys.platform == "darwin" else ("Control",):
            for widget in (self.dialog, self.code):
                widget.bind(f"<{modifier}-s>", self.save_shortcut)
                widget.bind(f"<{modifier}-Shift-S>", self.save_as_shortcut)
        self.stops = manager.breakpoints.setdefault(path, set())
        self.gutter.bind("<Double-Button-1>", self.gutter_stop)
        self._build_debug_menu()
        self._build_search()
        self._build_actions()
        self.build_watches()
        self.tabs.bind("<<NotebookTabChanged>>", self.tab_changed)
        for control in (self.dialog, self.code, self.search_box):
            control.bind("<Control-Tab>", self.browse)
        make_modal(self.dialog, focus=self.code)

    def _build_debug_menu(self) -> None:
        say = self.manager.say
        menu = self.menu = tk.Menu(self.dialog, tearoff=False)
        self.dialog.configure(menu=menu)
        menu.add_command(label=say("Scripts"), accelerator="Ctrl+Tab", command=self.browse)
        actions = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label=say("Debugger"), menu=actions)
        for label, key, callback in (
            ("Run", "F9", self.run),
            ("Step", "F8", partial(self.run, step=True)),
            ("Run to cursor", "F4", partial(self.run, cursor=True)),
            ("Breakpoint", "F5", self.toggle_stop),
        ):
            actions.add_command(label=say(label), accelerator=key, command=callback)
            self.dialog.bind(f"<{key}>", partial(self.debug_key, key, callback))
        actions.add_command(label=say("Clear breakpoints"), command=self.clear_stops)
        actions.add_command(label=say("Add watch"), accelerator="Ctrl+F5", command=self.watch)
        actions.add_command(label=say("Watches"), command=self.show_watches)
        self.dialog.bind("<Control-F5>", self.watch)
        actions.add_separator()
        actions.add_command(
            label=say("Save Script"),
            accelerator=key_text("Mod+S"),
            command=lambda: self.save(close=False),
        )

        def popup(event: tk.Event) -> str:
            self.code.mark_set("insert", f"@{event.x},{event.y}")
            try:
                actions.tk_popup(event.x_root, event.y_root)
            finally:
                actions.grab_release()
            return "break"

        self.code.bind("<Button-3>", popup)

        def help_text() -> None:
            if self.review_page is not None and self.tabs.select() == str(self.review_page):
                self.manager.review_help(self.dialog)
                return
            if self.on_list():
                messagebox.showinfo(
                    say("Scripts"),
                    say(
                        "Enter opens the selection. Ctrl+Tab returns to the editor without losing changes."
                    ),
                    parent=self.dialog,
                )
                return
            save_key = key_text("Mod+S")
            messagebox.showinfo(
                say("Help"),
                say(
                    "F9 previews the draft. Review the changes in Unsaved preview and choose Apply to update the catalog."
                )
                + "\n"
                + "\n".join(
                    f"{key}  {say(label)}"
                    for key, label in (
                        ("F9", "Run"),
                        ("F8", "Step"),
                        ("F4", "Run to cursor"),
                        ("F5", "Breakpoint"),
                        ("Ctrl+F5", "Add watch"),
                        (save_key, "Save Script"),
                    )
                ),
                parent=self.dialog,
            )

        self.file_menu = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label=say("File"), menu=self.file_menu)
        self.file_menu.add_command(
            label=say("Save"), accelerator=key_text("Mod+S"), command=lambda: self.save(close=False)
        )
        self.file_menu.add_command(
            label=say("Save As…"), accelerator=key_text("Mod+Shift+S"), command=self.save_as
        )
        self.file_menu.add_separator()
        self.file_menu.add_command(label=say("Close"), command=self.cancel)
        menu.add_command(label=say("Help"), accelerator="F1", command=help_text)
        menu.add_command(
            label=say("User Guide"),
            accelerator="Shift+F1",
            command=lambda: self.manager.guide("follow-an-execution"),
        )
        self.dialog.bind(
            "<Shift-F1>",
            lambda _: self.manager.guide("" if self.on_list() else "follow-an-execution"),
        )
        self.dialog.bind("<F1>", lambda _: help_text())
        bind_original_help(self.dialog, technical=lambda: not self.on_list())
        if sys.platform == "win32":
            menu.add_command(
                label=say("Original AMC Help…"),
                accelerator="Ctrl+F1",
                command=lambda: original_help(self.dialog, technical=not self.on_list()),
            )

    def build_watches(self) -> None:
        say = self.manager.say
        self.watch_bar = ttk.LabelFrame(self.page, text=say("Watches"))
        self.watch_list = tk.Listbox(
            self.watch_bar, height=3, exportselection=False, selectmode="extended"
        )
        self.watch_list.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(self.watch_bar, command=self.watch_list.yview)
        scroll.pack(side="left", fill="y")
        self.watch_list.configure(yscrollcommand=scroll.set)
        self.watch_list.bind("<Delete>", lambda _: self.remove_watches(False))
        self.watch_entry = ttk.Entry(self.watch_bar, width=16)
        self.watch_entry.pack(side="left", padx=4)
        self.watch_entry.bind("<Return>", self.watch)
        ttk.Button(
            self.watch_bar, text=say("Add watch"), command=lambda: self.watch(typed=True)
        ).pack(side="left")
        for label, clear in (("Remove", False), ("Clear list", True)):
            ttk.Button(
                self.watch_bar, text=say(label), command=partial(self.remove_watches, clear)
            ).pack(side="left", padx=2)
        ttk.Button(self.watch_bar, text="×", width=2, command=self.watch_bar.grid_remove).pack(
            side="left"
        )
        if self.manager.watches.get(self.path):
            self.show_watches()

    def show_watches(self) -> None:
        self.watch_list.delete(0, "end")
        for name in self.manager.watches.get(self.path, ()):
            self.watch_list.insert("end", name)
        self.watch_bar.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 6))

    def remove_watches(self, clear: bool) -> None:
        watches = self.manager.watches.setdefault(self.path, [])
        if clear:
            watches.clear()
        else:
            for index in reversed(self.watch_list.curselection()):
                del watches[index]
        self.show_watches()

    def watch(self, event: tk.Event | None = None, *, typed: bool = False) -> str:
        if self.on_list():
            return "break"
        if typed or (event and event.widget is self.watch_entry):
            name = self.watch_entry.get().strip().casefold()
            if not re.fullmatch("[a-z_][a-z0-9_]{0,63}", name) or sensitive_parameter(name):
                name = ""
        else:
            name = watch_name(self.code)
        watches = self.manager.watches.setdefault(self.path, [])
        if not name:
            self.found.set(self.manager.say("Use non-sensitive variable names only."))
        elif name not in watches and len(watches) >= 24:
            self.found.set(self.manager.say("Use up to 24 watches."))
        else:
            if name not in watches:
                watches.append(name)
            self.show_watches()
            self.watch_entry.delete(0, "end")
            index = watches.index(name)
            self.watch_list.selection_set(index)
            self.watch_list.see(index)
            self.found.set("")
        return "break"

    def on_list(self) -> bool:
        return self.tabs.select() == str(self.scripts)

    def browse(self, _event: tk.Event | None = None) -> str:
        self.tabs.select(self.page if self.on_list() else self.scripts)
        return "break"

    def tab_changed(self, _event: tk.Event) -> None:
        if self.manager.debug_editor is self:
            return
        listing = self.on_list()
        self.menu.entryconfigure(0, label=self.manager.say("Edit Script" if listing else "Scripts"))
        self.menu.entryconfigure(1, state="disabled" if listing else "normal")
        if self.review_page is not None and self.tabs.select() == str(self.review_page):
            self.review_choices.table.focus_set()
        elif listing:
            if self.browser is None:
                self.browser = ScriptBrowser(self.manager, editor=self)
            self.browser.entry.focus_set()
        else:
            self.code.focus_set()
            self.schedule_paint()

    def debug_key(self, key: str, action: Callable[[], None], _event: tk.Event) -> str:
        if self.on_list():
            if key == "F9" and self.browser:
                self.browser.open(run=True)
        else:
            action()
        return "break"

    def gutter_click(self, event: tk.Event) -> None:
        self.select_line(event)
        if event.x <= 14:
            self.toggle_stop()

    def gutter_stop(self, event: tk.Event) -> str:
        if event.x > 14:
            self.select_line(event)
            self.toggle_stop()
        return "break"

    def toggle_stop(self) -> None:
        line = int(self.code.index("insert").split(".")[0])
        if line in self.stops:
            self.stops.remove(line)
        else:
            self.stops.add(line)
        self.schedule_paint()

    def clear_stops(self) -> None:
        self.stops.clear()
        self.manager.unit_stops.pop(self.path, None)
        self.schedule_paint()

    def discard_review(self) -> None:
        if self.review_page is not None:
            if self.tabs.select() == str(self.review_page):
                self.tabs.select(self.page)
            self.review_page.destroy()
            self.review_page = None
            self.review_source = ""

    def review_run(
        self, source: str, previews: list[ScriptMergePreview], summary: str, *, saved: bool
    ) -> None:
        """Give the editor sole ownership of the review until the next edit or run."""
        manager = self.manager
        say = manager.say
        movies = manager.movies.copy()
        self.review_source = source
        panel = self.review_page = ttk.Frame(self.tabs, padding=8)
        title = say("Preview" if saved else "Unsaved preview")
        self.tabs.add(panel, text=title)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)
        ttk.Label(
            panel,
            text=self.path.name
            if saved
            else say("Apply changes to the catalog without saving the script."),
        ).grid(row=0, column=0, sticky="w", pady=4)
        bar = ttk.Frame(panel)
        bar.grid(row=3, column=0, sticky="ew", pady=4)
        ttk.Button(bar, text=say("Edit Script"), command=lambda: self.tabs.select(self.page)).pack(
            side="left"
        )
        ttk.Button(bar, text=say("Cancel"), command=self.discard_review).pack(side="right")

        def commit() -> None:
            if movies != manager.movies or source != self.code.get("1.0", "end-1c"):
                self.discard_review()
                self.found.set(say("Preview again after editing the script or changing movies."))
                return
            if manager.apply_review(previews, choices, self.dialog):
                self.discard_review()
                self.found.set(
                    say(
                        "Changes saved in {count} movies.",
                        count=sum(bool(c) for c in choices.checked.values()),
                    )
                )

        apply = ttk.Button(bar, text=say("Apply"), command=commit)
        apply.pack(side="right", padx=6)
        body = tk.Text(panel, width=50, height=6, wrap="word")
        body.grid(row=2, column=0, sticky="ew")
        body.insert("1.0", summary)
        body.configure(state="disabled")

        def show(number: int, label: str) -> None:
            if start := body.search(f"#{number} ", "1.0", stopindex="end"):
                if label:
                    start = body.search(f"\n{label}\n", start, stopindex="end") or start
                body.yview(start)

        def changed() -> None:
            apply.configure(
                state="normal"
                if not choices.single.get() and any(choices.checked.values())
                else "disabled"
            )

        choices: ScriptChoiceList = ScriptChoiceList(
            panel, changed, show, self.window, self.discard_review
        )
        self.review_choices = choices
        choices.load(previews, {movie.number: shown_title(movie) for movie in movies})
        choices.frame.grid(row=1, column=0, sticky="nsew")
        if manager.show_results.get():
            if manager.lookup and len(previews) > 1:
                choices.single.set(True)
                choices.change_mode()
            self.tabs.select(panel)
        else:
            self.found.set(title)

    def run(self, *, cursor: bool = False, step: bool = False) -> None:
        self.discard_review()
        source = self.code.get("1.0", "end-1c")
        line = int(self.code.index("insert").split(".")[0]) if cursor else 0
        manager = self.manager
        saved = (
            self.on_disk is not None
            and self.original == source
            and manager.selected_path() == self.path
        )
        if saved:
            try:
                if read_script(self.path) != self.on_disk:
                    raise ValueError(manager.say("Preview uses the saved script."))
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    self.dialog.title(), local_error(self.dialog, error), parent=self.dialog
                )
                return
        draft = None if saved else ScriptDraft(self.path, source.encode("utf-8"), self.units.copy())
        self.dialog.withdraw()
        manager.take_grab()
        manager.show("")
        manager.debug_editor = self
        return_to_manager = False
        try:
            manager.run_saved(cursor=line, step=step, draft=draft)
            summary = manager.results.get("1.0", "end-1c")
            previews = manager.current_previews.copy() if manager.choices else []
            details = manager.result_details
            return_to_manager = saved and (
                bool(manager.script_exports) or not manager.show_results.get()
            )
        finally:
            manager.debug_editor = None
            # Never leave draft changes under the saved script's name, even
            # when the preview was interrupted before the review was built.
            if not return_to_manager:
                manager.select_script()
            self.dialog.deiconify()
            self.dialog.grab_set()
            self.code.focus_set()
            self.schedule_paint()
            if manager.watches.get(self.path) or self.watch_bar.winfo_manager():
                self.show_watches()
        if return_to_manager:
            # File exports and summary-only runs use the manager's actions.
            self.close()
            return
        if previews:
            self.review_run(source, previews, details, saved=saved)
        elif summary:
            messagebox.showinfo(
                manager.say("Preview" if saved else "Unsaved preview"),
                summary if len(summary) <= 4096 else summary[:4096] + "…",
                parent=self.dialog,
            )

    def modified(self, _event: tk.Event) -> None:
        if self.code.edit_modified():
            self.code.edit_modified(False)
            if self.review_page is not None and self.review_source != self.code.get(
                "1.0", "end-1c"
            ):
                self.discard_review()
            self.schedule_paint()

    def schedule_paint(self, _event: tk.Event | None = None) -> None:
        if not self.paint_job:
            self.paint_job = self.code.after_idle(self.paint_lines)

    def stop_paint(self, _event: tk.Event) -> None:
        if self.paint_job:
            self.code.after_cancel(self.paint_job)
            self.paint_job = None

    def select_line(self, event: tk.Event) -> None:
        index = self.code.index(f"@0,{event.y} linestart")
        self.code.tag_remove("sel", "1.0", "end")
        self.code.tag_add("sel", index, index + " lineend")
        self.code.mark_set("insert", index)
        self.code.focus_set()

    def paint_lines(self) -> None:
        """Paint visible rows, limiting work even with a very long script."""
        self.paint_job = None
        self.gutter.delete("all")
        first = int(self.code.index("@0,0").split(".")[0])
        last = int(self.code.index(f"@0,{self.code.winfo_height()}").split(".")[0])
        for number in range(first, last + 1):
            line = self.code.dlineinfo(f"{number}.0")
            if line:
                if number in self.stops:
                    center = line[1] + line[3] / 2
                    self.gutter.create_oval(
                        2, center - 5, 12, center + 5, fill="#952629", outline=""
                    )
                self.gutter.create_text(
                    49,
                    line[1] + line[3] / 2,
                    anchor="e",
                    text=str(number),
                    fill="#374b62",
                    font="TkFixedFont",
                )
        start = f"{first}.0"
        end = f"{last}.end"
        for tag in ("keyword", "literal", "comment"):
            self.code.tag_remove(tag, start, end)
        # A small lookback carries multiline comments over the viewport edge.
        origin = self.code.index(start + "-4096c")
        snippet = self.code.get(origin, self.code.index(end + "+128c"))[:65536]
        for token in _PASCAL_TOKEN.finditer(snippet):
            if token.lastgroup:
                self.code.tag_add(
                    token.lastgroup, f"{origin}+{token.start()}c", f"{origin}+{token.end()}c"
                )

    def save_shortcut(self, _event: tk.Event) -> str:
        self.save(close=False)
        return "break"

    def save_as_shortcut(self, _event: tk.Event) -> str:
        self.save_as()
        return "break"

    def _build_search(self) -> None:
        header = ttk.Frame(self.page)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        if self.window.classic:
            self.toolbar = ttk.Frame(header)
            self.toolbar.pack(fill="x", padx=4, pady=2)
            commands = classic_debug_buttons(
                self.toolbar,
                self.manager.say,
                self.run,
                self.toggle_stop,
                self.clear_stops,
                partial(self.run, step=True),
                partial(self.run, cursor=True),
                self.watch,
            )
            for label, callback in (
                ("Open...", self.browse),
                ("Save Script", partial(self.save, close=False)),
                ("Save As…", self.save_as),
                ("Find", self.start_search),
                ("Find Next", partial(self.find, False)),
            ):
                commands.append(
                    ttk.Button(
                        self.toolbar, text=self.manager.say(label), command=callback, width=-3
                    )
                )
            _wrap_toolbar(self.toolbar, commands)
        bar = ttk.Frame(header, padding=(8, 6))
        bar.pack(fill="x")
        self.wanted = tk.StringVar(self.dialog)
        self.match_case = tk.BooleanVar(self.dialog, value=False)
        self.found = tk.StringVar(self.dialog)
        ttk.Label(bar, text=local(self.window, "Find")).pack(side="left")
        # Selecting text here must not clear the match in the source.
        self.search_box: ttk.Entry = ttk.Entry(
            bar, textvariable=self.wanted, width=28, exportselection=False
        )
        self.search_box.pack(side="left", padx=6)
        for label, backwards in (("Find Next", False), ("Find Previous", True)):
            ttk.Button(
                bar,
                text=local(self.window, label),
                command=lambda backwards=backwards: self.find(backwards),  # type: ignore[misc]
            ).pack(side="left", padx=(0, 4))
        ttk.Checkbutton(bar, text=local(self.window, "Match case"), variable=self.match_case).pack(
            side="left", padx=4
        )
        ttk.Label(bar, textvariable=self.found).pack(side="left", padx=4)
        # The text and the search box have their own meaning for some of these keys.
        for widget in (self.dialog, self.code, self.search_box):
            widget.bind("<Control-f>", self.start_search)
            if sys.platform == "darwin":
                widget.bind("<Command-f>", self.start_search)
            widget.bind("<F3>", lambda _event: self.find(False))
            widget.bind("<Shift-F3>", lambda _event: self.find(True))
        self.search_box.bind("<Return>", lambda _event: self.find(False))
        self.search_box.bind("<Shift-Return>", lambda _event: self.find(True))
        self.search_box.bind("<Escape>", self.leave_search)

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.page, padding=8)
        actions.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Button(actions, text=local(self.window, "Cancel"), command=self.cancel).pack(
            side="right"
        )
        label = "Save User Copy" if self.manager.is_bundled(self.path) else "Save Script"
        self.save_button = ttk.Button(actions, text=local(self.window, label), command=self.save)
        self.save_button.pack(side="right", padx=4)
        ttk.Button(actions, text=local(self.window, "Save As…"), command=self.save_as).pack(
            side="right"
        )
        ttk.Button(actions, text=local(self.window, "Copy script"), command=self.copy_script).pack(
            side="left"
        )
        ttk.Button(
            actions, text=local(self.window, "Paste script"), command=self.paste_script
        ).pack(side="left", padx=4)
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        self.dialog.bind(
            "<Escape>", lambda _event: self.browse() if self.on_list() else self.cancel()
        )

    def copy_script(self) -> None:
        self.code.clipboard_clear()
        self.code.clipboard_append(self.code.get("1.0", "end-1c"))

    def paste_script(self) -> None:
        try:
            text = self.code.clipboard_get()
        except tk.TclError:
            self.code.bell()
            return
        if text and messagebox.askyesno(
            self.dialog.title(),
            local(self.window, "Replace the entire script?"),
            parent=self.dialog,
        ):
            self.code.edit_separator()
            self.code.replace("1.0", "end-1c", text)
            self.code.edit_separator()
            self.code.focus_set()

    def start_search(self, _event: tk.Event | None = None) -> str:
        """Move to the search box. Selected text on one line becomes the search text."""
        if selection := self.code.tag_ranges("sel"):
            text = self.code.get(*selection)
            if text and "\n" not in text:
                self.wanted.set(text)
        self.search_box.focus_set()
        self.search_box.selection_range(0, "end")
        return "break"

    def leave_search(self, _event: tk.Event | None = None) -> str:
        self.code.focus_set()
        return "break"

    def find(self, backwards: bool) -> str:
        """Select the next match, and continue at the other end of the text."""
        wanted = self.wanted.get()
        if not wanted:
            return self.start_search()
        selection = self.code.tag_ranges("sel")
        if selection:
            start = str(selection[0]) if backwards else f"{selection[0]}+1c"
        else:
            start = "insert"
        length = tk.IntVar(self.dialog)
        place = self.code.search(
            wanted,
            start,
            backwards=backwards,
            exact=True,
            nocase=not self.match_case.get(),
            count=length,
        )
        if not place:
            self.found.set(local(self.window, "No matches"))
            return "break"
        wrapped = self.code.compare(place, ">=" if backwards else "<", start)
        self.found.set(local(self.window, "Continued from the other end.") if wrapped else "")
        self.code.tag_remove("sel", "1.0", "end")
        self.code.tag_add("sel", place, f"{place}+{length.get()}c")
        self.code.mark_set("insert", place)
        self.code.see(f"{place}+{length.get()}c")
        self.code.see(place)
        return "break"

    def cancel(self) -> None:
        """Close the editor. Ask first when there are unsaved changes."""
        if self.code.get("1.0", "end-1c") == self.original or messagebox.askyesno(
            self.dialog.title(),
            local(self.window, "Discard unsaved changes?"),
            parent=self.dialog,
        ):
            self.close()

    def close(self) -> None:
        self.dialog.destroy()
        self.manager.dialog.grab_set()

    def save(self, *, close: bool = True) -> None:
        if self.on_list():
            self.tabs.select(self.page)
        if not self.manager.is_bundled(self.path):
            try:
                now = read_script(self.path) if self.path.is_file() else None
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    self.dialog.title(), local_error(self.dialog, error), parent=self.dialog
                )
                return
            if (
                now is not None
                and now == self.on_disk
                and self.code.get("1.0", "end-1c") == self.original
            ):
                # A second Ctrl+S must not replace the only backup with identical bytes.
                self.found.set(local(self.window, "Saved"))
                if close:
                    self.close()
                return
            if now not in (None, self.on_disk) and not self.replace_file(self.path.name):
                return
        self.write(self.path, close=close)

    def save_as(self) -> None:
        """Save under another name, in the folder for your own scripts."""
        name = ask_script_name(self.window, self.dialog, "Save Script As", self.path.stem)
        if name is None:
            return
        path = self.manager.user_scripts / name
        if not path.exists() or self.replace_file(name):
            self.write(path, close=False)

    def replace_file(self, name: str) -> bool:
        return messagebox.askyesno(
            self.dialog.title(),
            local(self.window, "Replace the file {name} that is there now?").format(name=name),
            parent=self.dialog,
        )

    def source_bytes(self) -> bytes:
        """Keep Windows scripts readable by AMC and preserve an existing UTF-8 BOM."""
        text = self.code.get("1.0", "end-1c")
        raw = self.on_disk
        if not raw:
            return text.encode("utf-8")
        if text == self.original:
            return raw
        if b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""):
            text = text.replace("\r\n", "\n").replace("\n", "\r\n")
        if raw.startswith(b"\xef\xbb\xbf"):
            return text.encode("utf-8-sig")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                legacy = text.encode("cp1252")
            except UnicodeEncodeError:
                return text.encode("utf-8")
            # Some legacy byte sequences are also valid UTF-8 with a different meaning.
            try:
                legacy.decode("utf-8-sig")
            except UnicodeDecodeError:
                return legacy
        return text.encode("utf-8")

    def write(self, path: Path, *, close: bool = True) -> None:
        payload = self.source_bytes()
        if self.manager.save_copy(path, payload, self.units, self.dialog):
            self.discard_review()
            previous = self.path
            self.path = self.manager.copy_path(path)
            if close:
                self.close()
            else:
                if self.path != previous:
                    self.dialog.title(f"{self.manager.say('Edit Script')} — {self.path.name}")
                    self.save_button.configure(text=self.manager.say("Save Script"))
                    self.manager.unit_stops[self.path] = {
                        unit: stops.copy()
                        for unit, stops in self.manager.unit_stops.get(previous, {}).items()
                        if unit
                    }
                    self.stops = self.manager.breakpoints[self.path] = self.stops.copy()
                    self.manager.watches[self.path] = self.manager.watches.get(previous, []).copy()
                self.on_disk = payload
                self.original = self.code.get("1.0", "end-1c")
                self.found.set(local(self.window, "Saved"))
            self.manager.add_paths([self.path])
            if not close and self.browser:
                for widget in self.scripts.winfo_children():
                    widget.destroy()
                self.browser = None


@dataclass(slots=True)
class _Item:
    """One option or parameter of the form, and the one it started from."""

    value: ScriptOption | ScriptParameter
    source: ScriptOption | ScriptParameter | None


def option_rows(dialog: tk.Toplevel, choices: tk.Text, default: tk.StringVar) -> ttk.Combobox:
    """Keep text entry and paste available alongside AMC's value commands."""

    def rows() -> list[str]:
        return choices.get("1.0", "end-1c").splitlines()

    def ids(lines: list[str]) -> list[str]:
        return [v.partition("=")[0].strip() for v in lines if "=" in v]

    box = ttk.Combobox(
        dialog, textvariable=default, postcommand=lambda: box.configure(values=ids(rows()))
    )
    controls = ttk.Frame(dialog)
    controls.grid(row=4, column=1, sticky="w", pady=4)

    def change(action: str) -> None:
        lines = rows()
        pos = min(int(choices.index("insert").split(".")[0]) - 1, len(lines) - 1)
        if action == "Add":
            numbers = set(ids(lines))
            number = next(str(i) for i in range(len(numbers) + 1) if str(i) not in numbers)
            pos += 1
            lines.insert(pos, number + "=")
            if not numbers:
                default.set(number)
        elif pos < 0:
            return
        elif action == "Remove":
            old = lines.pop(pos)
            remaining = ids(lines)
            if default.get() == old.partition("=")[0].strip():
                default.set(remaining[0] if remaining else "0")
            pos = max(0, min(pos, len(lines) - 1))
        else:
            target = pos + (1 if action == "Move Down" else -1)
            if not 0 <= target < len(lines):
                return
            lines[pos], lines[target] = lines[target], lines[pos]
            pos = target
        choices.replace("1.0", "end-1c", "\n".join(lines))
        choices.mark_set("insert", f"{pos + 1}.end")
        choices.see("insert")
        choices.focus_set()

    for label in ("Add", "Remove", "Move Up", "Move Down"):
        ttk.Button(
            controls, text=local(dialog, label), width=-3, command=partial(change, label)
        ).pack(side="left", padx=(0, 4))
    return box


class _ItemList:
    """A list of options or parameters that can be added, changed, removed and moved."""

    def __init__(
        self,
        form: ScriptPropertiesForm,
        parent: ttk.Notebook,
        kind: str,
        items: Sequence[ScriptOption | ScriptParameter],
    ) -> None:
        self.form = form
        self.kind = kind
        self.items = [_Item(item, item) for item in items]
        self.last = "Values" if kind == "option" else "Description"
        frame = ttk.Frame(parent, padding=8)
        parent.add(frame, text=local(form.window, f"{kind.capitalize()}s"))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(
            frame,
            columns=("name", "default", "last"),
            show="headings",
            selectmode="browse",
            style="Catalog.Treeview",
        )
        for key, label, width in (
            ("name", "Name", 160),
            ("default", "Default value", 120),
            ("last", self.last, 320),
        ):
            self.table.heading(key, text=local(form.window, label), anchor="w")
            self.table.column(key, width=width, stretch=key == "last")
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        actions = ttk.Frame(frame)
        actions.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        for label, command in (
            ("Add…", lambda: self.edit(None)),
            ("Edit…", self.edit_selected),
            ("Remove", self.remove),
            ("Move Up", lambda: self.move(-1)),
            ("Move Down", lambda: self.move(1)),
        ):
            ttk.Button(actions, text=local(form.window, label), command=command).pack(
                side="left", padx=(0, 4)
            )
        self.table.bind("<Double-1>", self.open_row)
        self.table.bind("<Return>", lambda _event: self.edit_selected())
        self.table.bind("<Delete>", lambda _event: self.remove())
        self.fill()

    def fill(self, select: int | None = None) -> None:
        self.table.delete(*self.table.get_children())
        for index, item in enumerate(self.items):
            value = item.value
            if isinstance(value, ScriptOption):
                cells = (str(value.default), " · ".join(choices_text(value).splitlines()))
            else:
                hidden = sensitive_parameter(value.name) and value.default
                cells = ("••••" if hidden else value.default, value.description)
            self.table.insert("", "end", iid=str(index), values=(value.name, *cells))
        if select is not None and 0 <= select < len(self.items):
            self.table.selection_set(str(select))
            self.table.focus(str(select))
            self.table.see(str(select))

    def selected(self) -> int | None:
        rows = self.table.selection()
        return int(rows[0]) if rows else None

    def open_row(self, event: tk.Event) -> None:
        if self.table.identify_row(event.y):
            self.edit_selected()

    def edit_selected(self) -> None:
        if (index := self.selected()) is not None:
            self.edit(index)

    def remove(self) -> None:
        if (index := self.selected()) is not None:
            del self.items[index]
            self.fill(min(index, len(self.items) - 1))

    def move(self, step: int) -> None:
        index = self.selected()
        if index is not None and 0 <= index + step < len(self.items):
            self.items.insert(index + step, self.items.pop(index))
            self.fill(index + step)

    def edit(self, index: int | None) -> None:
        """Ask for one option or parameter. None adds a new one after the selection."""
        owner = self.form.window
        item = self.items[index] if index is not None else None
        dialog = tk.Toplevel(self.form.dialog)
        dialog.title(local(owner, f"Script {self.kind.capitalize()}"))
        dialog.transient(self.form.dialog)
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(2, weight=1)
        value = item.value if item is not None else None
        name = tk.StringVar(dialog, value=value.name if value else "")
        initial = str(value.default) if value else "0" if self.kind == "option" else ""
        default = tk.StringVar(dialog, value=initial)
        hidden = isinstance(value, ScriptParameter) and sensitive_parameter(value.name)
        name_box = ttk.Entry(dialog, textvariable=name, width=44)
        default_box: ttk.Entry
        description = tk.StringVar(dialog)
        choices = tk.Text(dialog, width=44, height=7, wrap="none")
        last: tk.Widget = choices
        if self.kind == "option":
            default_box = option_rows(dialog, choices, default)
            choices.insert("1.0", choices_text(value) if isinstance(value, ScriptOption) else "")
        else:
            default_box = ttk.Entry(dialog, textvariable=default, show="*" if hidden else "")
            description.set(value.description if isinstance(value, ScriptParameter) else "")
            last = ttk.Entry(dialog, textvariable=description, width=44)
        for row, (label, box) in enumerate(
            (("Name", name_box), ("Default value", default_box), (self.last, last))
        ):
            ttk.Label(dialog, text=local(owner, label)).grid(
                row=row, column=0, sticky="nw", padx=(12, 6), pady=4
            )
            box.grid(row=row, column=1, sticky="nsew", padx=(0, 12), pady=4)
        if self.kind == "option":
            ttk.Label(
                dialog,
                text=local(owner, "Write one number=description per line, such as 1=Small."),
            ).grid(row=3, column=1, sticky="w", padx=(0, 12))

        def accept() -> None:
            source = item.source if item is not None else None
            result: ScriptOption | ScriptParameter
            try:
                if self.kind == "option":
                    result = make_option(
                        name.get(),
                        default.get(),
                        choices.get("1.0", "end-1c"),
                        source if isinstance(source, ScriptOption) else None,
                    )
                else:
                    result = make_parameter(
                        name.get(),
                        default.get(),
                        description.get(),
                        source if isinstance(source, ScriptParameter) else None,
                    )
                others = [i.value.name.casefold() for i in self.items if i is not item]
                if result.name.casefold() in others:
                    raise ValueError(f"Another {self.kind} is already named {result.name}.")
            except ValueError as error:
                messagebox.showerror(
                    local(owner, "Script Properties"), local_error(dialog, error), parent=dialog
                )
                return
            if item is not None and index is not None:
                item.value = result
                place = index
            else:
                chosen = self.selected()
                place = len(self.items) if chosen is None else chosen + 1
                self.items.insert(place, _Item(result, None))
            close()
            self.fill(place)

        def close() -> None:
            dialog.destroy()
            self.form.dialog.grab_set()

        actions = ttk.Frame(dialog)
        actions.grid(row=5, column=0, columnspan=2, sticky="e", padx=12, pady=8)
        ttk.Button(actions, text=local(owner, "Cancel"), command=close).pack(side="left")
        ttk.Button(actions, text=local(owner, "OK"), command=accept).pack(side="left", padx=(6, 0))
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog.bind("<F1>", lambda _: self.form.help(parent=dialog))
        bind_original_help(dialog, technical=lambda: True)
        dialog.bind("<Shift-F1>", lambda _: self.form.manager.guide("edit-option-values"))
        make_modal(dialog, focus=name_box)


class ScriptPropertiesForm:
    """Edit the header of a script. The program after the header is never changed."""

    def __init__(self, manager: ScriptManager, path: Path, languages: Sequence[str]) -> None:
        self.manager = manager
        self.window = manager.window
        self.path = path
        self.raw = read_script(path)
        self.info = script_metadata(self.raw, path)
        self.texts: dict[str, tk.StringVar | tk.Text] = {}
        self.flags: dict[str, tk.BooleanVar] = {}
        self.dialog: tk.Toplevel = tk.Toplevel(manager.dialog)
        self.dialog.title(f"{local(self.window, 'Script Properties')} — {path.name}")
        self.dialog.transient(manager.dialog)
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(0, weight=1)
        self.tabs: ttk.Notebook = ttk.Notebook(self.dialog)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        first = self._build_texts(languages)
        self.options = _ItemList(self, self.tabs, "option", self.info.options)
        self.parameters = _ItemList(self, self.tabs, "parameter", self.info.parameters)
        actions = ttk.Frame(self.dialog)
        actions.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        ttk.Button(
            actions,
            text=local(self.window, "Help") + "  F1",
            command=self.help,
        ).pack(side="right")
        ttk.Button(actions, text=local(self.window, "Cancel"), command=self.cancel).pack(
            side="left"
        )
        ttk.Button(
            actions,
            text="Save User Copy" if manager.is_bundled(path) else "Save Script",
            command=self.save,
        ).pack(side="left", padx=(6, 0))
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        self.dialog.bind("<Escape>", lambda _event: self.cancel())
        ttk.Button(
            actions,
            text=manager.say("User Guide"),
            command=lambda: manager.guide("edit-option-values"),
        ).pack(side="right", padx=4)
        self.dialog.bind("<Shift-F1>", lambda _: manager.guide("edit-option-values"))
        self.dialog.bind("<F1>", self.help)
        bind_original_help(self.dialog, technical=lambda: True)
        make_modal(self.dialog, focus=first)

    def help(self, _event: tk.Event | None = None, *, parent: tk.Toplevel | None = None) -> str:
        guidance = (
            "Enable movie information to list the script during lookup. Save a user copy to keep a bundled script unchanged.",
            "Set one numbered value per line. Choose a default from the available numbers.",
            "Parameters are requested before running. Keep private credentials out of script files.",
        )
        say = self.manager.say
        examples = (
            "GetInfo=1",
            f"0={say('No')}\n1={say('Yes')}\n\nGetOption('Example')",
            "GetParam('Example')",
        )
        index = self.tabs.index("current")
        messagebox.showinfo(
            say("Script Properties") + " · " + str(self.tabs.tab("current", "text")),
            say(guidance[index]) + "\n\n" + examples[index] + "\n\n" + self.manager.help_keys(),
            parent=parent or self.dialog,
        )
        return "break"

    def _build_texts(self, languages: Sequence[str]) -> tk.Widget:
        frame = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(frame, text=local(self.window, "Script"))
        frame.columnconfigure(1, weight=1)
        first: tk.Widget | None = None
        for row, (name, (_key, label)) in enumerate(TEXT_PROPERTIES.items()):
            ttk.Label(frame, text=local(self.window, label)).grid(
                row=row, column=0, sticky="nw", padx=(0, 8), pady=2
            )
            box: tk.Widget
            if name in MULTILINE_PROPERTIES:
                box = text = tk.Text(frame, width=60, height=4, wrap="word")
                text.insert("1.0", show_text(self.info, name))
                self.texts[name] = text
                frame.rowconfigure(row, weight=1)
            else:
                value = tk.StringVar(self.dialog, value=show_text(self.info, name))
                self.texts[name] = value
                if name == "language":
                    box = suggestion_box(frame, lambda: languages, textvariable=value)
                else:
                    box = ttk.Entry(frame, textvariable=value, width=60)
            box.grid(row=row, column=1, sticky="nsew", pady=2)
            first = first or box
        for name, (_key, label) in FLAG_PROPERTIES.items():
            self.flags[name] = tk.BooleanVar(self.dialog, value=getattr(self.info, name))
            ttk.Checkbutton(frame, text=local(self.window, label), variable=self.flags[name]).grid(
                row=frame.grid_size()[1], column=1, sticky="w"
            )
        assert first is not None
        return first

    def wanted(self) -> ScriptInfo:
        """Return the properties in the form, checked."""
        return edit_properties(
            self.info,
            {
                name: box.get("1.0", "end-1c") if isinstance(box, tk.Text) else box.get()
                for name, box in self.texts.items()
            },
            {name: value.get() for name, value in self.flags.items()},
            [i.value for i in self.options.items if isinstance(i.value, ScriptOption)],
            [i.value for i in self.parameters.items if isinstance(i.value, ScriptParameter)],
        )

    def cancel(self) -> None:
        try:
            changed = self.wanted() != self.info
        except ValueError:
            changed = True
        if changed and not messagebox.askyesno(
            local(self.window, "Script Properties"),
            local(self.window, "Discard changes?"),
            parent=self.dialog,
        ):
            return
        self.close()

    def close(self) -> None:
        self.dialog.destroy()
        self.manager.dialog.grab_set()

    def save(self) -> None:
        try:
            wanted = self.wanted()
            if read_script(self.path) != self.raw:
                raise ValueError("The script changed on disk. Reopen it before saving.")
            payload = rewrite_script_header(self.raw, wanted)
            units = _pinned_units(self.path, decode_script_source(self.raw))
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not save script"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        if payload == self.raw:
            self.close()
        elif self.manager.save_copy(self.path, payload, units, self.dialog):
            self.close()
            self.manager.add_paths([self.manager.copy_path(self.path)])


class ScriptBrowser:
    """Search the current language selection without executing any script."""

    def __init__(self, manager: ScriptManager, editor: ScriptEditor | None = None) -> None:
        self.manager = manager
        self.editor = editor
        say = manager.say
        if editor:
            self.dialog = editor.dialog
            dialog: ttk.Frame | tk.Toplevel = editor.scripts
        else:
            self.dialog = tk.Toplevel(manager.dialog)
            self.dialog.title(say("Scripts"))
            self.dialog.transient(manager.dialog)
            dialog = self.dialog
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)
        bar = ttk.Frame(dialog, padding=8)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(bar, text=say("Search")).pack(side="left")
        if editor is None:
            self.dialog.bind("<F1>", lambda _: manager.help(parent=self.dialog))
            bind_original_help(self.dialog, technical=lambda: False)
            self.dialog.bind("<Shift-F1>", lambda _: manager.guide())
        self.search = tk.StringVar(dialog)
        entry = self.entry = ttk.Entry(bar, textvariable=self.search)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        self.detailed = manager.detailed
        self.sort_column: int | None = None
        self.descending = False
        ttk.Checkbutton(
            bar, text=say("Detailed list"), variable=self.detailed, command=self.columns
        ).pack(side="left")
        self.table = ttk.Treeview(
            dialog,
            columns=("name", "language", "version", "authors", "folder"),
            show="headings",
            selectmode="browse",
            height=14,
        )
        for key, label, width in (
            ("name", "Name", 240),
            ("language", "Language", 90),
            ("version", "Version", 90),
            ("authors", "Authors", 165),
            ("folder", "Folder", 130),
        ):
            self.table.heading(key, text=say(label), anchor="w", command=partial(self.sort, key))
            self.table.column(key, width=width, anchor="w")
        self.table.grid(row=1, column=0, sticky="nsew", padx=(8, 0))
        scroll = ttk.Scrollbar(dialog, command=self.table.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.description = tk.StringVar(dialog)
        ttk.Label(dialog, textvariable=self.description, width=1, anchor="w").grid(
            row=2, column=0, sticky="ew", padx=8, pady=4
        )
        actions = ttk.Frame(dialog, padding=8)
        actions.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Button(actions, text=say("Back" if editor else "Cancel"), command=self.close).pack(
            side="right"
        )
        ttk.Button(actions, text=say("Open"), command=self.open).pack(side="right", padx=6)
        ttk.Button(actions, text=say("Run") + "  F9", command=lambda: self.open(run=True)).pack(
            side="right", padx=6
        )
        ttk.Button(
            actions, text=say("Edit Script") + "…", command=lambda: self.open(edit=True)
        ).pack(side="left")
        if not editor:
            dialog.bind("<Control-Tab>", lambda _: self.open(edit=True))
            dialog.bind("<F9>", lambda _: self.open(run=True))
        self.columns()
        self.rows = []
        for path in manager.listed:
            try:
                info = manager.script_info(path)
                self.rows.append(
                    (
                        path.name,
                        info.language,
                        info.version,
                        info.authors,
                        path.parent.name,
                        info.description,
                    )
                )
            except _SERVICE_ERRORS as error:
                self.rows.append(
                    (path.name, "", "", "", path.parent.name, local_error(manager.window, error))
                )
        self.search.trace_add("write", lambda *_: self.fill())
        self.table.bind("<<TreeviewSelect>>", lambda _: self.describe())
        self.table.bind(
            "<Double-Button-1>", lambda e: self.open() if self.table.identify_row(e.y) else None
        )
        entry.bind("<Down>", lambda _: self.table.focus_set())
        for widget in (entry, self.table):
            widget.bind("<Return>", lambda _: self.open(edit=editor is not None))
        self.fill()
        if not editor:
            self.dialog.bind("<Escape>", lambda _: self.close())
            self.dialog.protocol("WM_DELETE_WINDOW", self.close)
            make_modal(self.dialog, focus=entry)

    def columns(self) -> None:
        self.table.configure(displaycolumns="#all" if self.detailed.get() else ("name",))

    def sort(self, key: str) -> None:
        index = tuple(self.table["columns"]).index(key)
        self.descending = not self.descending if self.sort_column == index else False
        self.sort_column = index
        for column in self.table["columns"]:
            title = self.table.heading(column, "text").rstrip(" ▲▼")
            suffix = (" ▼" if self.descending else " ▲") if column == key else ""
            self.table.heading(column, text=title + suffix)
        self.fill()

    def fill(self) -> None:
        selection = self.table.selection()
        self.table.delete(*self.table.get_children())
        term = self.search.get().casefold().strip()
        indices = list(range(len(self.rows)))
        if self.sort_column is not None:
            col = self.sort_column
            indices.sort(key=lambda i: self.rows[i][col].casefold(), reverse=self.descending)
        for index in indices:
            row = self.rows[index]
            if term in " ".join(row).casefold():
                self.table.insert("", "end", iid=str(index), values=row[:5])
        if shown := self.table.get_children():
            current = selection[0] if selection else str(self.manager.script_choice.current())
            chosen = current if current in shown else shown[0]
            self.table.selection_set(chosen)
            self.table.focus(chosen)
            self.table.see(chosen)
        self.describe()

    def describe(self) -> None:
        selection = self.table.selection()
        self.description.set(
            self.rows[int(selection[0])][-1] if selection else self.manager.say("No matches")
        )

    def open(self, *, edit: bool = False, run: bool = False) -> str:
        if selection := self.table.selection():
            index = int(selection[0])
            self.close()
            if self.editor:
                if self.manager.listed[index] == self.editor.path:
                    if run:
                        self.editor.run()
                    return "break"
                self.editor.cancel()
                if self.editor.dialog.winfo_exists():
                    return "break"
            if index != self.manager.script_choice.current():
                self.manager.script_choice.current(index)
                self.manager.select_script()
            if run:
                self.manager.run_saved()
            elif edit or self.editor:
                self.manager.edit_script()
        return "break"

    def close(self) -> None:
        if self.editor:
            self.editor.tabs.select(self.editor.page)
        else:
            self.dialog.destroy()
            self.manager.take_grab()
