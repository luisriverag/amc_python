"""Keyboard navigation and focus descriptions for the desktop catalog."""

from __future__ import annotations

import tkinter as tk
from functools import partial
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from . import dialog_keys
from .translations import local, menu_label, owner_language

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
    dialog_keys.install(window)
    window.table.configure(style="Catalog.Treeview")
    names: dict[tk.Widget, str] = {
        **window.search_controls,
        window.search_entry: "Search catalog",
        window.table: "Movies. Enter edits, Space toggles checked, Control+A selects all results.",
        window.thumbnail_canvas: "Poster results",
        window.action_buttons["Add"]: "Add Movie",
        window.action_buttons["Edit"]: "Edit Movie",
    }
    window._focus_names = names
    for widget, name in names.items():
        widget.bind("<FocusIn>", partial(focus_title, window, name), add="+")
        widget.bind("<FocusOut>", partial(focus_title, window, ""), add="+")


def show_focus(window: CatalogWindow) -> None:
    """Describe the control that has the focus."""
    root = window.winfo_toplevel()
    messagebox.showinfo(
        local(window, "Keyboard focus"),
        local(window, describe(root, window._focus_names)),
        parent=root,
    )


def switch_focus(window: CatalogWindow) -> None:
    """Move between the search box and the movies."""
    shown = (window.table, window.thumbnail_canvas, *window._thumbnail_buttons.values())
    if window.winfo_toplevel().focus_get() in shown:
        window.focus_search()
    else:
        window._focus_catalog_results()


def full_screen(window: CatalogWindow) -> None:
    root = window.winfo_toplevel()
    shown = root.tk.getboolean(root.attributes("-fullscreen"))
    root.attributes("-fullscreen", not shown)


def focus_title(window: CatalogWindow, name: str, event: tk.Event) -> None:
    suffix = " — " + local(window, name.split(".", 1)[0]) if name else ""
    window.winfo_toplevel().title(f"AMC Python — {window.path.name}{suffix}")


# Original captions from Movie Catalog/help/toolbar_en.html. Only direct
# equivalents are executable. Keep approximate matches in the reference.
LEGACY = (
    ("Get information → From script", "Movie", "Get Information from Script"),
    ("Get information → From files", "File", "Import Media"),
    ("Scripting", "Movie", "AMC Script Manager"),
    ("Manage fields", "File", "Custom Field Definitions"),
    ("Manage fields", "File", "Add Custom Field"),
    ("Grid fields", "View", "Arrange Movie Columns"),
    ("Select HTML", "Tools", "Choose HTML Preview Template"),
    ("Sort movies", "View", "Sort Movies"),
    ("Loans", "Movie", "Loans"),
    ("Display picture", "Movie → Picture", "Show Picture"),
    ("Stretch list", "View", "Stretch List"),
    ("File information", "File", "Catalog Properties"),
    ("Options", "File", "Preferences"),
)


def legacy_reference(window: CatalogWindow) -> None:
    from .gui_common import make_modal

    dialog = tk.Toplevel(window)
    dialog.title(local(window, "Where is this feature?"))
    dialog.transient(window.winfo_toplevel())
    button = ttk.Button(dialog, text=local(window, "Close"), command=dialog.destroy)
    button.pack(side="bottom", anchor="e", padx=12, pady=8)
    canvas = tk.Canvas(dialog, highlightthickness=0, takefocus=True)
    scroll = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
    scroll.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(fill="both", expand=True)
    body = ttk.Frame(canvas, padding=12)
    canvas.create_window(0, 0, anchor="nw", window=body)
    width = min(960, dialog.winfo_screenwidth() - 96)
    for i, caption in enumerate(("Original AMC", "AMC Python")):
        ttk.Label(body, text=local(window, caption), font="TkHeadingFont").grid(
            row=0, column=i, sticky="w"
        )
    language = owner_language(window)
    rows = [
        (old, " → ".join(menu_label(language, part) for part in (*menu.split(" → "), label)))
        for old, menu, label in (
            *LEGACY,
            ("Display as thumbnails", "Layout", "Thumbnails"),
            ("Display as a grid", "Layout", "Table"),
            ("Display HTML", "Layout", "HTML"),
            ("Group movies", "More filters", "Group by"),
        )
    ]
    for index, (old, new) in enumerate(rows, 1):
        ttk.Label(body, text=local(window, old), wraplength=width // 3).grid(
            row=index, column=0, padx=(0, 18), sticky="nw", pady=2
        )
        ttk.Label(body, text=new, wraplength=width * 2 // 3 - 48).grid(
            row=index, column=1, sticky="nw"
        )
    body.update_idletasks()
    height = min(body.winfo_reqheight(), dialog.winfo_screenheight() - 160)
    canvas.configure(width=body.winfo_reqwidth(), height=height, scrollregion=canvas.bbox("all"))
    body.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    dialog.bind("<Prior>", lambda _: canvas.yview_scroll(-1, "pages"))
    dialog.bind("<Next>", lambda _: canvas.yview_scroll(1, "pages"))
    dialog.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    dialog.bind("<Button-4>", lambda _: canvas.yview_scroll(-1, "units"))
    dialog.bind("<Button-5>", lambda _: canvas.yview_scroll(1, "units"))
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    make_modal(dialog, focus=button)


def palette(window: CatalogWindow) -> None:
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

    def layout(mode):
        window.layout.set(mode)
        window._layout_changed()

    for old, mode in (
        ("Display as thumbnails", "Thumbnails"),
        ("Display as a grid", "Table"),
        ("Display HTML", "HTML"),
    ):
        commands.append((f"{local(window, old)} → {local(window, mode)}", partial(layout, mode)))
    choose(window, "Find a command", commands)


def choose(window, title, commands) -> None:
    """Search commands or editor fields while preserving the parent modal grab."""
    from .gui import CatalogWindow
    from .gui_common import make_modal

    previous = window.grab_current()
    focus = window.focus_get()
    dialog = tk.Toplevel(window)
    dialog.title(local(window, title))
    dialog.transient(window.winfo_toplevel())
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(2, weight=1)
    ttk.Label(dialog, text=local(window, "Type to search · ↑ ↓ to choose · Enter to open")).grid(
        sticky="w", padx=8, pady=6
    )
    query = tk.StringVar(dialog)
    entry = ttk.Entry(dialog, textvariable=query)
    entry.grid(sticky="ew", padx=8)
    results = tk.Listbox(dialog, width=48, height=12, exportselection=False, activestyle="dotbox")
    results.grid(sticky="nsew", padx=8, pady=8)
    feedback = ttk.Label(dialog)
    feedback.grid(sticky="w", padx=8, pady=(0, 6))
    shown: list = []

    def close() -> None:
        dialog.destroy()
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
        if focus is not None and focus.winfo_exists():
            focus.focus_set()

    def select(index):
        if shown:
            index = index % len(shown)
            results.selection_clear(0, "end")
            results.selection_set(index)
            results.activate(index)
            results.see(index)
        return "break"

    aliases: dict[str, str] = {}
    if isinstance(window, CatalogWindow):
        for old, _, current in LEGACY:
            key = local(window, current).rstrip(".…")
            aliases[key] = aliases.get(key, "") + " " + old + " " + current
    indexed = [
        (
            (label + aliases.get(label.rsplit(" → ", 1)[-1].rstrip(".…"), "")).casefold(),
            label,
            action,
        )
        for label, action in commands
    ]

    def search(*args):
        shown.clear()
        results.delete(0, "end")
        words = query.get().casefold().split()
        for terms, label, action in indexed:
            if all(word in terms for word in words):
                results.insert("end", label)
                shown.append(action)
        feedback.configure(text="" if shown else local(window, "No matches"))
        select(0)

    def run(event):
        if results.curselection():
            action = shown[results.curselection()[0]]
            close()
            action()
        return "break"

    query.trace_add("write", search)
    search()
    entry.bind("<Down>", lambda _: select(results.index("active") + 1))
    entry.bind("<Up>", lambda _: select(results.index("active") - 1))
    dialog.bind("<Return>", run)
    results.bind("<Double-1>", run)
    dialog.bind("<Escape>", lambda _: close())
    dialog.protocol("WM_DELETE_WINDOW", close)
    make_modal(dialog, focus=entry)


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
            for child in dialog_keys.children(container):
                if isinstance(
                    child,
                    (
                        ttk.Label,
                        ttk.LabelFrame,
                        ttk.Checkbutton,
                        ttk.Button,
                        ttk.Radiobutton,
                        ttk.Menubutton,
                        # Tk builds its small question windows with these.
                        tk.Label,
                        tk.Button,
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
