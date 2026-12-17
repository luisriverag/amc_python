"""Keyboard navigation and focus descriptions for the desktop catalog."""

from __future__ import annotations

import tkinter as tk
from functools import partial
from tkinter import font, messagebox, ttk
from typing import TYPE_CHECKING

from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def describe(window: tk.Misc, names: dict) -> str:
    widget = window.focus_get()
    while widget is not None:
        if widget in names:
            return names[widget]
        if "text" in widget.keys() and widget.cget("text"):
            return str(widget.cget("text"))
        widget = widget.master
    return "Use Tab or Shift+Tab to move between controls."


def install(window: CatalogWindow) -> None:
    localize_dialogs(window)
    root = window.winfo_toplevel()
    style = ttk.Style(root)
    line = font.nametofont("TkDefaultFont", root=root).metrics("linespace")
    style.configure("Catalog.Treeview", rowheight=max(line + 6, 20))
    window.table.configure(style="Catalog.Treeview")
    style.map("Catalog.Treeview", bordercolor=[("focus", "#1671c5")])
    names = {
        window.search_entry: "Search catalog",
        window.table: "Movies. Enter edits, Space toggles checked, Control+A selects all results.",
        window.thumbnail_canvas: "Poster results",
    }
    root.bind(
        "<F1>",
        lambda _: messagebox.showinfo(
            local(root, "Keyboard focus"), describe(root, names), parent=root
        ),
    )
    root.bind(
        "<F6>",
        lambda _: (
            window.focus_search()
            if root.focus_get() is window.table
            else window._focus_catalog_results()
        ),
    )
    root.bind(
        "<F11>",
        lambda _: root.attributes(
            "-fullscreen", not root.tk.getboolean(root.attributes("-fullscreen"))
        ),
    )
    root.bind("<Control-Shift-P>", lambda _: palette(window))
    if root.tk.call("tk", "windowingsystem") == "aqua":
        root.bind("<Command-Shift-P>", lambda _: palette(window))
    for widget, name in names.items():
        widget.bind("<FocusIn>", partial(focus_title, window, name), add="+")
        widget.bind("<FocusOut>", partial(focus_title, window, ""), add="+")


def focus_title(window: CatalogWindow, name: str, event: tk.Event) -> None:
    suffix = " — " + name.split(".")[0] if name else ""
    window.winfo_toplevel().title(f"AMC Python — {window.path.name}{suffix}")


def palette(window: CatalogWindow) -> None:
    dialog = tk.Toplevel(window)
    dialog.title("Find a command")
    dialog.transient(window.winfo_toplevel())
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(2, weight=1)
    ttk.Label(dialog, text="Search commands • ↑ ↓ to choose • Enter to run").grid(
        sticky="w", padx=8, pady=6
    )
    query = tk.StringVar(dialog)
    entry = ttk.Entry(dialog, textvariable=query)
    entry.grid(sticky="ew", padx=8)
    results = tk.Listbox(dialog, width=48, height=12, exportselection=False, activestyle="dotbox")
    results.grid(sticky="nsew", padx=8, pady=8)
    commands = []

    def collect(menu, prefix):
        for index in range((menu.index("end") or 0) + 1):
            kind = menu.type(index)
            if (
                kind not in ("command", "cascade", "radiobutton", "checkbutton")
                or menu.entrycget(index, "state") == "disabled"
            ):
                continue
            label = prefix + menu.entrycget(index, "label")
            if kind == "cascade":
                collect(menu.nametowidget(menu.entrycget(index, "menu")), label + " → ")
            else:
                commands.append((label, partial(menu.invoke, index)))

    collect(window.menubar, "")
    shown: list = []

    def select(index):
        if shown:
            index = index % len(shown)
            results.selection_clear(0, "end")
            results.selection_set(index)
            results.activate(index)
            results.see(index)
        return "break"

    def search(*args):
        shown.clear()
        results.delete(0, "end")
        for label, action in commands:
            if all(word in label.casefold() for word in query.get().casefold().split()):
                results.insert("end", label)
                shown.append(action)
        select(0)

    def run(event):
        if results.curselection():
            action = shown[results.curselection()[0]]
            dialog.destroy()
            action()
        return "break"

    query.trace_add("write", search)
    search()
    entry.bind("<Down>", lambda _: select(results.index("active") + 1))
    entry.bind("<Up>", lambda _: select(results.index("active") - 1))
    dialog.bind("<Return>", run)
    results.bind("<Double-1>", run)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()
    entry.focus_set()


def localize_dialogs(window: CatalogWindow) -> None:
    from .translations import command_label

    language = window._preferences.language
    if language == "en":
        return

    from weakref import WeakSet

    translated: WeakSet[tk.Toplevel] = WeakSet()

    def translate(event: tk.Event) -> None:
        widget = event.widget
        if not isinstance(widget, tk.Toplevel) or widget in translated:
            return
        translated.add(widget)
        widget.title(command_label(language, widget.title()))

        def visit(container):
            for child in container.winfo_children():
                if isinstance(
                    child,
                    (
                        ttk.Label,
                        ttk.LabelFrame,
                        ttk.Checkbutton,
                        ttk.Button,
                        ttk.Radiobutton,
                        ttk.Menubutton,
                    ),
                ):
                    if "textvariable" in child.keys() and child.cget("textvariable"):
                        continue
                    label = str(child.cget("text"))
                    if label:
                        child.configure(text=command_label(language, label))
                if isinstance(
                    child, (ttk.Frame, ttk.LabelFrame, tk.Frame, ttk.Notebook, tk.Canvas)
                ):
                    visit(child)

        visit(widget)

    window.winfo_toplevel().bind_class("Toplevel", "<Map>", translate, add="+")
