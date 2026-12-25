"""Desktop appearance, workspace snapshots and assignable quick commands."""

from __future__ import annotations

import json
import tkinter as tk
from dataclasses import replace
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import translate_choices
from .gui_shortcuts import bind_shortcuts, refuse_used_key
from .preferences import GuiPreferences, load_preferences, save_preferences
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

DETAILS = (
    "Title",
    "Original title",
    "Director",
    "Category",
    "Color tag",
    "Actors",
    "Borrower",
    "URL",
    "Description",
    "Comments",
    "Year",
    "Country",
    "Rating",
    "Languages",
    "Source",
    "File path",
)
KEYS = ("F2", "F4", "F7", "F8", "F9", "F10", "F12")
SETTINGS = (
    "layout",
    "window_width",
    "window_height",
    "grid_font",
    "grid_font_size",
    "thumbnail_size",
    "grid_density",
    "hidden_movie_columns",
    "movie_column_order",
    "movie_column_widths",
    "movie_sort_field",
    "movie_sort_reverse",
    "movie_secondary_sort",
    "desktop_theme",
    "shortcuts",
    "detail_fields",
    "csv_delimiter",
    "csv_encoding",
    "stripes",
    "show_color_tags",
    "show_status_bar",
    "show_file_toolbar",
    "show_movie_toolbar",
    "show_picture_toolbar",
    "show_extras_toolbar",
)


def snapshot(source: GuiPreferences, base: GuiPreferences) -> GuiPreferences:
    return replace(base, **{name: getattr(source, name) for name in SETTINGS})


def theme(window: CatalogWindow) -> None:
    style = ttk.Style(window)
    choice = window._preferences.desktop_theme
    dark = choice == "Dark"
    if choice == "System":
        style.theme_use(window._system_theme)
    else:
        name = "amc" + choice
        if name not in style.theme_names():
            style.theme_create(name, parent="clam")
        style.theme_use(name)
        bg, fg, paper = (
            ("#182835", "#ecf1f8", "#121b25") if dark else ("#edf1f5", "#17212b", "#ffffff")
        )
        style.configure(
            ".", background=bg, foreground=fg, fieldbackground=paper, insertcolor=fg, troughcolor=bg
        )
        accent = "#326597" if dark else "#234f78"
        edge = "#536a7c" if dark else "#b1bfcb"
        for key in ("TButton", "TMenubutton"):
            style.configure(
                key,
                padding=(6, 4),
                background=paper,
                borderwidth=1,
                bordercolor=edge,
                lightcolor=paper,
                darkcolor=paper,
                relief="raised",
            )
        style.configure("Treeview.Heading", padding=(4, 5), background=bg, bordercolor=edge)
        style.configure("TNotebook.Tab", padding=(6, 4))
        for key in (
            "Treeview",
            "TMenubutton",
            "TNotebook.Tab",
            "TButton",
            "TCheckbutton",
            "TRadiobutton",
            "Treeview.Heading",
        ):
            style.map(
                key,
                background=[("selected", accent), ("active", accent)],
                foreground=[("disabled", "#888888"), ("selected", "white"), ("active", "white")],
            )
        style.map("TCombobox", fieldbackground=[("readonly", paper)], foreground=[("readonly", fg)])
    focus = "#98ceff" if dark else "#234f78"
    style.map("Catalog.Treeview", bordercolor=[("focus", focus)])
    if hasattr(window, "table"):
        window.table.tag_configure(
            "stripe",
            background="#20394e" if dark else "#e9f1fb",
            foreground="#ecf1f8" if dark else "#17212b",
        )
        window.table.tag_configure(
            "group",
            background="#2a4a63" if dark else "#dce6ef",
            foreground="#ecf1f8" if dark else "#17212b",
        )
    if hasattr(window, "details"):
        for control in (window.details, window.custom_details, window.extra_details):
            control.configure(
                background="#121b25" if dark else "white", foreground="#ecf1f8" if dark else "black"
            )
    window._configure_style()


def commands(window: CatalogWindow) -> dict:
    return {
        "Find": window.focus_search,
        "Show results": window._focus_catalog_results,
        "Advanced Search": window.open_advanced_search,
        "Add Movie": lambda: window.invoke_action("Add"),
        "Edit Movie": window.edit,
        "Clear filters": window.clear_filters,
        "Statistics": window.show_statistics,
        "Open Catalog": window.open_catalog,
        "Preferences": window.open_preferences,
        "Select All": window.select_current_results,
        "Script Manager": window.run_catalog_script,
        "Grid Settings": window._grid_settings_dialog,
    }


def bind_keys(window: CatalogWindow) -> None:
    """List the quick commands, then bind them with all other keys."""
    menu = window.quick_menu
    menu.delete(0, "end")
    actions = commands(window)
    for i, key in enumerate(KEYS):
        if i < len(window._preferences.shortcuts):
            name = window._preferences.shortcuts[i]
            if name in actions:
                menu.add_command(label=local(window, name), command=actions[name], accelerator=key)
    menu.add_command(label=local(window, "Customize..."), command=partial(customize, window))
    bind_shortcuts(window)


def customize(window: CatalogWindow) -> None:
    dialog = tk.Toplevel(window)
    dialog.title("Workspace")
    dialog.transient(window.winfo_toplevel())
    dialog.grab_set()
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Theme").grid(row=0, column=0)
    choice = ttk.Combobox(body, values=("System", "Light", "Dark"), state="readonly")
    choice.set(window._preferences.desktop_theme)
    translate_choices(window, choice).grid(row=0, column=1)
    ttk.Label(body, text="Quick commands").grid(row=1, columnspan=2, pady=8)
    bindings = []
    for i, key in enumerate(KEYS):
        ttk.Label(body, text=key).grid(row=i + 2, column=0)
        box = ttk.Combobox(body, values=("Unused", *commands(window)), state="readonly")
        box.set(
            window._preferences.shortcuts[i] if i < len(window._preferences.shortcuts) else "Unused"
        )
        translate_choices(window, box).grid(row=i + 2, column=1)
        bindings.append(box)
    ttk.Label(body, text="Overview • drag to reorder").grid(row=0, column=2, padx=10)
    fields = tk.Listbox(
        body, selectmode="multiple", exportselection=False, width=24, height=len(DETAILS)
    )
    fields.grid(row=1, column=2, rowspan=9, padx=12)
    visible = window._preferences.detail_fields or DETAILS[:10]
    names = {local(window, name): name for name in dict.fromkeys((*visible, *DETAILS))}
    fields.insert("end", *names)
    fields.selection_set(0, len(visible) - 1)
    start = [0]

    def press(event):
        start[0] = fields.nearest(event.y)
        return "break"

    def release(event):
        a, b = start[0], fields.nearest(event.y)
        if a == b:
            if fields.selection_includes(a):
                fields.selection_clear(a)
            else:
                fields.selection_set(a)
        else:
            label = fields.get(a)
            fields.delete(a)
            fields.insert(b, label)
            fields.selection_set(b)
        return "break"

    fields.bind("<Button-1>", press)
    fields.bind("<B1-Motion>", lambda _: "break")
    fields.bind("<ButtonRelease-1>", release)

    def apply():
        selected = set(fields.curselection())
        if not selected:
            messagebox.showwarning(
                local(dialog, "Workspace"),
                local(dialog, "Choose at least one overview field."),
                parent=dialog,
            )
            return
        old = dict(enumerate(window._preferences.shortcuts))
        for index, box in enumerate(bindings):
            new = box.get() not in ("Unused", old.get(index))
            if new and refuse_used_key(window, KEYS[index], dialog):
                box.focus_set()
                return
        window._preferences = replace(
            window._preferences,
            desktop_theme=choice.get(),
            shortcuts=tuple(b.get() for b in bindings),
            detail_fields=tuple(names[fields.get(i)] for i in sorted(selected)),
        )
        dialog.destroy()
        theme(window)
        bind_keys(window)
        window._save_preferences()
        window.refresh()

    ttk.Button(body, text="Apply", command=apply).grid(row=10, column=2, pady=8)
    ttk.Button(body, text="Cancel", command=dialog.destroy).grid(row=10, column=1)


def workspace(window: CatalogWindow, save: bool) -> None:
    pick = filedialog.asksaveasfilename if save else filedialog.askopenfilename
    path = pick(
        parent=window, filetypes=[("AMC workspace", "*.workspace")], defaultextension=".workspace"
    )
    if not path:
        return
    try:
        if (
            Path(path).suffix.lower() != ".workspace"
            or Path(path).resolve() == window.path.resolve()
        ):
            raise ValueError("Choose a separate .workspace file")
        if save:
            window._save_preferences()
            save_preferences(snapshot(window._preferences, GuiPreferences()), Path(path))
            return
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("format") != "amc-python-gui-preferences"
            or data.get("version") != 1
        ):
            raise ValueError("Choose an AMC workspace")
        prefs = snapshot(load_preferences(path), window._preferences)
        window._preferences = prefs
        root = window.winfo_toplevel()
        root.geometry(
            f"{min(root.winfo_screenwidth(), prefs.window_width)}x{min(root.winfo_screenheight(), prefs.window_height)}"
        )
        for key in SETTINGS:
            if key.startswith("show_") and hasattr(window, key):
                getattr(window, key).set(getattr(prefs, key))
        for key, visible in window.movie_column_visible.items():
            visible.set(key not in prefs.hidden_movie_columns)
        for key, width in prefs.movie_column_widths:
            window.table.column(key, width=width)
        window.sort_field, window.sort_reverse = prefs.movie_sort_field, prefs.movie_sort_reverse
        window.layout.set(prefs.layout)
        window._apply_movie_columns()
        window._apply_toolbar_visibility()
        theme(window)
        bind_keys(window)
        window.apply_layout()
        window.refresh()
        window._save_preferences()
    except (OSError, ValueError, tk.TclError) as error:
        messagebox.showerror(local(window, "Workspace"), local_error(window, error), parent=window)


def recent(window: CatalogWindow) -> None:
    from .review import review_table

    movies = window.service.recent_edits()
    dialog, tree = review_table(
        window,
        local(window, "Recently edited"),
        ("Number", "Title"),
        [(m.number, shown_title(m)) for m in movies],
    )

    def jump(event=None):
        if tree.selection():
            number = movies[int(tree.selection()[0])].number
            dialog.destroy()
            window.clear_filters()
            window._reveal_movie_row(str(number))

    tree.bind("<Double-1>", jump)
    tree.bind("<Return>", jump)
    ttk.Button(dialog, text="Show movie", command=jump).pack()
