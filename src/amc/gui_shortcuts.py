"""Keyboard shortcuts of the main window: what they do, where they work and how to change them."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import make_modal
from .shortcuts import (
    KEY_LIMIT,
    MAC,
    WINDOW_COMMANDS,
    Keys,
    change_keys,
    current_keys,
    event_matches,
    in_list_only,
    key_from_event,
    key_text,
    owner,
    restore_command,
    tk_sequences,
)
from .texts import local_error
from .translations import local, menu_label

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _list_tag(window: CatalogWindow) -> str:
    return f"AmcMovieKeys{window}"


def use_list_keys(window: CatalogWindow, widget: tk.Widget) -> None:
    """Give a widget that shows movies the keys of the movie list, before its own keys."""
    tag = _list_tag(window)
    if tag not in widget.bindtags():
        widget.bindtags((tag, *widget.bindtags()))


def collect_commands(window: CatalogWindow) -> None:
    """Name every fixed menu command. Call this before the menus are translated."""
    entries: dict[str, list[tuple[tk.Menu, int]]] = {}
    changing = {window.recent_catalog_menu, window._search_menu, window.quick_menu}

    classic = window.classic_menus

    def visit(menu: tk.Menu, path: str, popup: bool = False) -> None:
        end = menu.index("end")
        for index in range(0 if end is None else end + 1):
            kind = menu.type(index)
            if kind not in ("command", "cascade", "checkbutton", "radiobutton"):
                continue
            name = f"{path}{menu.entrycget(index, 'label')}".rstrip(".…")
            if kind != "cascade":
                if classic:
                    primary = classic.ids.get((menu, index), "Display/" + name if popup else name)
                    if not popup:
                        classic.paths[primary] = name
                    name = primary
                entries.setdefault(name, []).append((menu, index))
                continue
            child = menu.nametowidget(menu.entrycget(index, "menu"))
            # Menus that fill themselves when they open have no fixed commands.
            if child not in changing and (
                not child.cget("postcommand") or (classic and child in classic.fixed_commands)
            ):
                visit(child, f"{name}/", popup)

    visit(window.menubar, "")
    if classic:
        visit(window.context_menu, "", True)
        window._key_entries = entries
        return
    # The context menu repeats commands of these two menus, and shows the same keys.
    end = window.context_menu.index("end")
    for index in range(int(end or 0) + 1):
        if window.context_menu.type(index) == "command":
            label = str(window.context_menu.entrycget(index, "label")).rstrip(".…")
            for area in ("Edit", "Movie"):
                if f"{area}/{label}" in entries:
                    entries[f"{area}/{label}"].append((window.context_menu, index))
                    break
    window._key_entries = entries


def _window_actions(window: CatalogWindow) -> dict[str, Callable[[], object]]:
    from .accessibility import full_screen, show_focus, switch_focus

    def layout(mode: str) -> None:
        window.layout.set(mode)
        window._layout_changed()

    actions: dict[str, Callable[[], object]] = {
        "Window/Describe the focused control": lambda: show_focus(window),
        "Window/Move between search and movies": lambda: switch_focus(window),
        "Window/Full screen": lambda: full_screen(window),
        "Window/Advanced Search": window.open_advanced_search,
        "Window/Clear Filters": window.clear_filters,
    }
    for name, label in WINDOW_COMMANDS.items():
        if name.startswith("Window/Layout"):
            actions[name] = functools.partial(layout, label)
    return actions


def _quick_keys(window: CatalogWindow) -> dict[str, str]:
    """Return the function keys that Customize Workspace gives to quick commands."""
    from .workspace import KEYS, commands

    known = commands(window)
    return {
        key: name
        for key, name in zip(KEYS, window._preferences.shortcuts, strict=False)
        if name in known
    }


def window_keys(window: CatalogWindow) -> dict[str, Keys]:
    """Return the keys that work now."""
    return current_keys(
        dict(window._preferences.keys), blocked=_quick_keys(window), classic=window.classic
    )


def bind_shortcuts(window: CatalogWindow) -> None:
    """Bind the current keys and show them in the menus. Old keys stop working."""
    root = window.winfo_toplevel()
    tag = _list_tag(window)
    for place, sequence in window._bound_keys:
        if place:
            root.unbind_class(place, sequence)
        else:
            root.unbind(sequence)
    window._bound_keys = []
    keys = window_keys(window)
    actions = _window_actions(window)
    for name, entries in window._key_entries.items():
        menu, index = entries[0]
        actions[name] = functools.partial(menu.invoke, index)
        # A Mac menu can show one key only.
        shown = ", ".join(key_text(key) for key in keys.get(name, ())[: 1 if MAC else None])
        for menu, index in entries:
            menu.entryconfigure(index, accelerator=shown)

    def bind(key: str, event_key: str, action: Callable[[], object]) -> None:
        def run(event: tk.Event) -> str | None:
            if not event_matches(event_key, int(event.state)):
                return None
            action()
            return "break"

        for sequence in tk_sequences(event_key):
            root.bind_class(tag, sequence, run)
            window._bound_keys.append((tag, sequence))
            if not in_list_only(key):
                root.bind(sequence, run)
                window._bound_keys.append(("", sequence))

    used = {key for entries in keys.values() for key in entries}
    for name, owned in keys.items():
        for key in owned if name in actions else ():
            bind(key, key, actions[name])
            # Control works like Command on a Mac, unless it has its own command.
            plain = key.replace("Mod+", "Ctrl+")
            if MAC and plain != key and "Ctrl+Ctrl" not in plain and plain not in used:
                bind(key, plain, actions[name])
    from .workspace import commands

    quick = commands(window)
    for quick_key, label in _quick_keys(window).items():
        if quick_key not in used:
            bind(quick_key, quick_key, quick[label])


def command_name(window: CatalogWindow, command: str) -> str:
    """Return a command as the menus show it, for example “Edit → Undo”."""
    language = window._preferences.language
    if window.classic_menus and command in window.classic_menus.paths:
        command = window.classic_menus.paths[command]
    if command in WINDOW_COMMANDS:
        area, label = "Window", WINDOW_COMMANDS[command]
        parts = [area, *(["Layout"] if ": " in command else []), label]
    else:
        parts = command.split("/")
    return " → ".join(menu_label(language, part) for part in parts)


class ShortcutEditor:
    """The list of commands and keys on the Shortcuts page of Preferences."""

    def __init__(self, window: CatalogWindow, frame: ttk.Frame) -> None:
        self.window = window
        self.frame = frame
        self.changed = dict(window._preferences.keys)
        self.quick = _quick_keys(window)
        # Quick commands that lose their key when the page is saved.
        self.freed: set[str] = set()
        self.names = {
            name: command_name(window, name) for name in (*window._key_entries, *WINDOW_COMMANDS)
        }
        self.wanted = tk.StringVar(frame)
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text=self.say("Search")).pack(side="left")
        self.search = ttk.Entry(bar, textvariable=self.wanted)
        self.search.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.wanted.trace_add("write", lambda *_: self.fill())
        self.note = ttk.Label(frame, wraplength=520, justify="left")
        self.note.pack(side="bottom", fill="x")
        self._build_buttons()
        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table, columns=("key", "place"), selectmode="browse", height=10)
        for column, label, width in (
            ("#0", "Command", 290),
            ("key", "Key", 120),
            ("place", "Works in", 130),
        ):
            self.table.heading(column, text=self.say(label), anchor="w")
            self.table.column(column, width=width)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.enable())
        self.table.bind("<Return>", self._change_from_key)
        self.table.bind("<Double-1>", self._change_from_key)
        self.table.bind("<Delete>", lambda _event: self.clear())
        self.fill()

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_buttons(self) -> None:
        bar = ttk.Frame(self.frame)
        bar.pack(side="bottom", fill="x", pady=6)
        self.buttons = {}
        for label, command in (
            ("Change...", lambda: self.ask(add=False)),
            ("Add a Key...", lambda: self.ask(add=True)),
            ("Clear", self.clear),
            ("Standard Key", self.restore),
        ):
            button = ttk.Button(bar, text=self.say(label), command=command)
            button.pack(side="left", padx=(0, 4))
            self.buttons[label] = button
        ttk.Button(bar, text=self.say("Reset All"), command=self.reset).pack(side="right")

    def keys(self) -> dict[str, Keys]:
        blocked = [key for key in self.quick if key not in self.freed]
        return current_keys(self.changed, blocked=blocked, classic=self.window.classic)

    def fill(self) -> None:
        """Show the commands that contain every word of the search."""
        selected = self.command()
        self.table.delete(*self.table.get_children())
        words = self.wanted.get().casefold().split()
        now = self.keys()
        for name, label in self.names.items():
            entries = now.get(name, ())
            shown = ", ".join(key_text(key) for key in entries)
            if not all(word in f"{label} {shown}".casefold() for word in words):
                continue
            in_list = entries and all(in_list_only(key) for key in entries)
            place = self.say("Movie list" if in_list else "Main window") if entries else ""
            self.table.insert("", "end", name, text=label, values=(shown, place))
        rows = self.table.get_children()
        if rows:
            self.select(selected if selected in rows else rows[0])
        self.enable()

    def select(self, name: str) -> None:
        self.table.selection_set(name)
        self.table.focus(name)
        self.table.see(name)

    def command(self) -> str:
        selection = self.table.selection()
        return selection[0] if selection else ""

    def enable(self) -> None:
        name = self.command()
        entries = self.keys().get(name, ())
        for label, usable in (
            ("Change...", bool(name)),
            ("Add a Key...", bool(entries) and len(entries) < KEY_LIMIT),
            ("Clear", bool(entries)),
            ("Standard Key", name in self.changed),
        ):
            self.buttons[label].state(["!disabled" if usable else "disabled"])

    def _change_from_key(self, _event: tk.Event) -> str:
        if self.command():
            self.ask(add=False)
        return "break"

    def ask(self, *, add: bool) -> None:
        name = self.command()
        KeyQuestion(self, name, self.keys().get(name, ()) if add else ())

    def use(self, name: str, keys: Keys) -> None:
        """Store new keys. ValueError explains why a key cannot be used."""
        self.changed = change_keys(self.changed, name, keys, classic=self.window.classic)
        self.freed |= {key for key in keys if key in self.quick}
        self.note.configure(text="")
        self.fill()

    def _try(self, action: Callable[[], None]) -> None:
        try:
            action()
        except ValueError as error:
            self.note.configure(text=local_error(self.window, error))
            return
        self.note.configure(text="")
        self.fill()

    def clear(self) -> None:
        name = self.command()
        if name and self.keys().get(name):
            self._try(lambda: self.use(name, ()))

    def restore(self) -> None:
        def standard() -> None:
            self.changed = restore_command(self.changed, name, classic=self.window.classic)

        name = self.command()
        self._try(standard)

    def reset(self) -> None:
        self.changed = {}
        self.fill()
        self.note.configure(text=self.say("All commands have their standard keys again."))

    def holder(self, name: str, key: str) -> str:
        """Return the name of the other command that uses a key, or ""."""
        if key in self.quick and key not in self.freed:
            return f"{self.say('Quick Commands')} → {self.say(self.quick[key])}"
        other = owner(key, self.keys())
        return self.names.get(other, other) if other and other != name else ""


class KeyQuestion:
    """Wait for a new key, and tell who uses it now."""

    def __init__(self, editor: ShortcutEditor, name: str, keep: Keys) -> None:
        self.editor = editor
        self.name = name
        self.keep = keep
        self.key = ""
        previous = editor.frame.winfo_toplevel()
        self.dialog = dialog = tk.Toplevel(previous)
        dialog.title(editor.say("Press the new key"))
        dialog.transient(previous)
        ttk.Label(
            dialog, text=editor.names[name], font="TkHeadingFont", wraplength=400, padding=(12, 8)
        ).pack(anchor="w")
        self.shown = tk.StringVar(dialog)
        self.field = ttk.Entry(dialog, textvariable=self.shown, width=30, state="readonly")
        self.field.pack(padx=12, pady=4, fill="x")
        self.message = ttk.Label(
            dialog, text=editor.say("Press a key such as Ctrl+K or F9. Tab moves to the buttons.")
        )
        self.message.configure(wraplength=400, justify="left", padding=(12, 4))
        self.message.pack(anchor="w")
        buttons = ttk.Frame(dialog, padding=12)
        buttons.pack(anchor="e")
        self.accept_button = ttk.Button(
            buttons, text=editor.say("Use This Key"), command=self.accept, state="disabled"
        )
        self.accept_button.pack(side="left", padx=(0, 4))
        cancel = ttk.Button(buttons, text=editor.say("Cancel"), command=self.close)
        cancel.pack(side="left")
        self.field.bind("<KeyPress>", self.pressed)
        dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.accept_button.bind("<Return>", lambda _event: self.accept_button.invoke())
        cancel.bind("<Return>", lambda _event: self.close())
        for button in (self.accept_button, cancel):
            button.bind("<Escape>", lambda _event: self.close())
        make_modal(dialog, focus=self.field)

    def pressed(self, event: tk.Event) -> str:
        plain = not int(event.state) & (1 | 4)
        if event.keysym in {"Tab", "ISO_Left_Tab"}:
            return ""
        if plain and event.keysym == "Escape":
            self.close()
            return "break"
        if plain and event.keysym == "Return" and self.key:
            self.accept()
            return "break"
        try:
            key = key_from_event(event.keysym, int(event.state))
        except ValueError as error:
            self.key = ""
            self.shown.set("")
            self.message.configure(text=local_error(self.editor.window, error))
            self.accept_button.state(["disabled"])
            return "break"
        if key:
            self.show(key)
        return "break"

    def show(self, key: str) -> None:
        say = self.editor.say
        self.key = key
        self.shown.set(key_text(key))
        notes = []
        if holder := self.editor.holder(self.name, key):
            notes.append(say("Now used by {command}, which loses it.").format(command=holder))
        if in_list_only(key):
            notes.append(say("Works in the movie list only, because text fields need it."))
        self.message.configure(text=" ".join(notes) or say("This key is free."))
        self.accept_button.state(["!disabled"])

    def accept(self) -> None:
        try:
            self.editor.use(self.name, (*self.keep, self.key))
        except ValueError as error:
            self.message.configure(text=local_error(self.editor.window, error))
            return
        self.close()

    def close(self) -> None:
        parent = self.editor.frame.winfo_toplevel()
        self.dialog.destroy()
        parent.grab_set()
        self.editor.table.focus_set()


def refuse_used_key(window: CatalogWindow, key: str, parent: tk.Misc) -> bool:
    """Tell that a quick command cannot have a key of another command."""
    name = owner(key, current_keys(dict(window._preferences.keys), classic=window.classic))
    if not name:
        return False
    messagebox.showerror(
        local(window, "Quick Commands"),
        local(window, "{key} belongs to {command}. Change it in Preferences → Shortcuts.").format(
            key=key_text(key), command=command_name(window, name)
        ),
        parent=parent,
    )
    return True
