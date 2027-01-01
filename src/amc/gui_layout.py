"""Toolbars, columns, thumbnails and display settings of the main window."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw

from .custom_fields import custom_field_definitions
from .gui_common import _tk_photo, make_modal, translate_choices
from .preferences import (
    AVAILABLE_TOOLBAR_COMMANDS,
    DEFAULT_TOOLBAR_COMMANDS,
    GRID_DENSITIES,
    MOVIE_TABLE_COLUMNS,
    THUMBNAIL_SIZES,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _wrap_toolbar(frame: ttk.Frame, controls: list[tk.Widget]) -> Callable[[], None]:
    """Keep toolbar controls at their requested size as the window narrows."""
    gap = 6

    def layout(_event: tk.Event | None = None) -> None:
        available = frame.winfo_width()
        if available <= 1:
            return
        x = y = row_height = 0
        for control in controls:
            width = control.winfo_reqwidth()
            height = control.winfo_reqheight()
            if x and x + width > available:
                x = 0
                y += row_height + gap
                row_height = 0
            if isinstance(control, ttk.Separator):
                height = max(height, round(frame.winfo_fpixels("15p")))
            control.place(x=x, y=y, height=height)
            x += width + gap
            row_height = max(row_height, height)
        frame.configure(height=y + row_height)

    frame.bind("<Configure>", layout)
    return layout


_TOOLBAR_STROKES = {
    "New Catalog": ((3, 2, 10, 2, 14, 6, 14, 14, 3, 14, 3, 2), (10, 2, 10, 6, 14, 6)),
    "Find": ((2, 5, 5, 2, 9, 2, 11, 5, 11, 8, 8, 11, 5, 11, 2, 8, 2, 5), (10, 10, 14, 14)),
    "Random Movie": (
        (2, 3, 5, 3, 11, 13, 14, 13),
        (2, 13, 5, 13, 11, 3, 14, 3),
        (11, 1, 14, 3, 11, 5),
        (11, 11, 14, 13, 11, 15),
    ),
    "Display extras": (
        (2, 4, 6, 4, 8, 6, 14, 6, 14, 14, 2, 14, 2, 4),
        (8, 7, 8, 13),
        (5, 10, 11, 10),
    ),
    "Sort by": (
        (2, 3, 8, 3),
        (2, 7, 7, 7),
        (2, 11, 5, 11),
        (12, 2, 12, 14),
        (9, 11, 12, 14, 15, 11),
    ),
    "Group by": (
        (2, 2, 2, 13, 6, 13),
        (2, 7, 6, 7),
        (6, 5, 14, 5, 14, 9, 6, 9, 6, 5),
        (6, 11, 14, 11, 14, 15, 6, 15, 6, 11),
    ),
    "Grid": ((2, 2, 14, 2, 14, 14, 2, 14, 2, 2), (2, 6, 14, 6), (2, 10, 14, 10), (6, 2, 6, 14)),
    "Thumbnails": tuple(
        (x, y, x + 5, y, x + 5, y + 5, x, y + 5, x, y) for x in (2, 9) for y in (2, 9)
    ),
    "Loans": (
        (2, 3, 7, 3, 8, 5, 9, 3, 14, 3, 14, 13, 9, 13, 8, 14, 7, 13, 2, 13, 2, 3),
        (8, 5, 8, 14),
    ),
    "User Guide": ((4, 5, 5, 3, 8, 2, 11, 3, 12, 5, 11, 7, 8, 9, 8, 11), (8, 13, 8, 15)),
    "Export Artwork": (
        (2, 2, 11, 2, 14, 5, 14, 14, 2, 14, 2, 2),
        (3, 12, 6, 8, 9, 11, 11, 9, 14, 12),
    ),
    "Copy Picture": (
        (4, 10, 2, 10, 2, 2, 10, 2, 10, 4),
        (6, 6, 14, 6, 14, 14, 6, 14, 6, 6),
        (6, 13, 10, 9, 14, 13),
    ),
    "Paste Picture": (
        (4, 3, 2, 3, 2, 14, 14, 14, 14, 3, 11, 3),
        (5, 2, 11, 2, 11, 5, 5, 5, 5, 2),
        (2, 13, 7, 8, 10, 11, 12, 9, 14, 11),
    ),
    "Print Preview": (
        (4, 6, 4, 2, 12, 2, 12, 6),
        (4, 12, 1, 12, 1, 6, 15, 6, 15, 12, 12, 12),
        (4, 10, 12, 10, 12, 15, 4, 15, 4, 10),
    ),
    "HTML": ((6, 3, 1, 8, 6, 13), (10, 3, 15, 8, 10, 13)),
    "HTML Template Editor": (
        (2, 2, 12, 2, 12, 5),
        (2, 2, 2, 14, 7, 14),
        (6, 11, 13, 4, 15, 6, 8, 13, 6, 13, 6, 11),
    ),
    "Custom Field Definitions": (
        (2, 2, 14, 2, 14, 14, 2, 14, 2, 2),
        (2, 6, 14, 6),
        (6, 6, 6, 14),
        (2, 10, 14, 10),
    ),
    "AMC Script Manager": (
        (2, 2, 14, 2, 14, 14, 2, 14, 2, 2),
        (4, 5, 7, 8, 4, 11),
        (8, 11, 12, 11),
    ),
    "Get Information": (
        (2, 2, 9, 2, 12, 5, 12, 14, 2, 14, 2, 2),
        (7, 4, 7, 11),
        (4, 8, 7, 11, 10, 8),
    ),
    "Open Folder": ((2, 5, 2, 2, 6, 2, 8, 5, 14, 5, 14, 13, 2, 13, 2, 5), (2, 7, 14, 7)),
    "Choose Linked File": (
        (7, 4, 12, 4, 12, 9),
        (12, 4, 4, 12),
        (3, 5, 2, 5, 2, 14, 11, 14, 11, 12),
    ),
    "Open": ((2, 5, 6, 5, 8, 7, 14, 7, 12, 13, 2, 13, 2, 5), (2, 10, 4, 7, 8, 7)),
    "Save": (
        (2, 2, 11, 2, 14, 5, 14, 14, 2, 14, 2, 2),
        (5, 2, 5, 6, 10, 6, 10, 2),
        (5, 14, 5, 9, 11, 9, 11, 14),
    ),
    "Stretch List": ((1, 8, 15, 8), (5, 4, 1, 8, 5, 12), (11, 4, 15, 8, 11, 12)),
    "Show Picture": ((2, 3, 14, 3, 14, 13, 2, 13, 2, 3), (2, 12, 6, 7, 9, 10, 12, 8, 14, 11)),
    "Undock Picture": ((8, 3, 2, 3, 2, 14, 13, 14, 13, 9), (7, 9, 14, 2, 14, 6), (10, 2, 14, 2)),
    "Copy Movies": ((4, 10, 2, 10, 2, 2, 10, 2, 10, 4), (6, 6, 14, 6, 14, 14, 6, 14, 6, 6)),
    "Paste Selected Fields": (
        (4, 3, 2, 3, 2, 14, 14, 14, 14, 3, 11, 3),
        (5, 2, 11, 2, 11, 5, 5, 5, 5, 2),
        (5, 9, 7, 11, 11, 7),
    ),
    "Paste Movies": (
        (5, 3, 2, 3, 2, 14, 13, 14, 13, 3, 10, 3),
        (5, 2, 10, 2, 10, 5, 5, 5, 5, 2),
        (5, 8, 10, 8),
        (5, 11, 9, 11),
    ),
    "Save As": (
        (3, 2, 11, 2, 14, 5, 14, 14, 3, 14, 3, 2),
        (5, 2, 5, 6, 10, 6, 10, 2),
        (5, 14, 5, 9, 12, 9, 12, 14),
    ),
    "Import": ((3, 10, 3, 14, 13, 14, 13, 10), (8, 2, 8, 10), (5, 7, 8, 10, 11, 7)),
    "Import Media": ((3, 3, 13, 3, 13, 13, 3, 13, 3, 3), (6, 5, 6, 11, 11, 8, 6, 5)),
    "Export": ((3, 10, 3, 14, 13, 14, 13, 10), (8, 10, 8, 2), (5, 5, 8, 2, 11, 5)),
    "Backup": ((2, 6, 14, 6, 14, 13, 2, 13, 2, 6), (2, 6, 4, 3, 12, 3, 14, 6), (6, 9, 10, 9)),
    "Restore": ((3, 6, 3, 2), (3, 6, 7, 6), (3, 6, 6, 3, 11, 3, 14, 6, 14, 10, 11, 13, 6, 13)),
    "Preferences": (
        (2, 4, 14, 4),
        (2, 8, 14, 8),
        (2, 12, 14, 12),
        (6, 2, 6, 6),
        (10, 6, 10, 10),
        (5, 10, 5, 14),
    ),
    "Add": ((8, 3, 8, 13), (3, 8, 13, 8)),
    "Edit": ((3, 13, 4, 9, 11, 2, 14, 5, 7, 12, 3, 13), (9, 4, 12, 7)),
    "Remove": ((3, 4, 13, 4), (6, 4, 6, 2, 10, 2, 10, 4), (4, 4, 5, 14, 11, 14, 12, 4)),
    "Toggle Checked": ((3, 8, 6, 11, 13, 4),),
    "Undo": ((6, 3, 2, 7, 6, 11), (2, 7, 10, 7, 13, 9, 13, 13)),
    "Redo": ((10, 3, 14, 7, 10, 11), (14, 7, 6, 7, 3, 9, 3, 13)),
    "Set Pictures": ((2, 3, 14, 3, 14, 13, 2, 13, 2, 3), (2, 11, 6, 7, 10, 11, 12, 9, 14, 11)),
    "Assign Pictures": (
        (4, 2, 14, 2, 14, 11),
        (2, 5, 11, 5, 11, 14, 2, 14, 2, 5),
        (2, 12, 6, 8, 11, 12),
    ),
    "Clear Pictures": ((2, 3, 14, 3, 14, 13, 2, 13, 2, 3), (5, 5, 11, 11), (11, 5, 5, 11)),
    "Loan Out": ((7, 3, 3, 3, 3, 13, 7, 13), (6, 8, 14, 8), (11, 5, 14, 8, 11, 11)),
    "Loan In": ((7, 3, 3, 3, 3, 13, 7, 13), (14, 8, 6, 8), (9, 5, 6, 8, 9, 11)),
    "Open URL": ((7, 3, 3, 3, 3, 13, 13, 13, 13, 9), (8, 3, 13, 3, 13, 8), (13, 3, 7, 9)),
    "Update from IMDb": (
        (4, 6, 6, 3, 11, 3, 14, 6, 14, 10, 11, 13, 6, 13, 3, 10),
        (3, 3, 3, 7, 7, 7),
    ),
    "Stats": ((2, 2, 2, 14, 14, 14), (5, 14, 5, 9), (8, 14, 8, 6), (11, 14, 11, 3)),
    "Loan History": ((3, 3, 13, 3, 13, 13, 3, 13, 3, 3), (8, 5, 8, 8, 11, 10)),
    "Duplicates": ((6, 3, 13, 3, 13, 10), (3, 6, 10, 6, 10, 13, 3, 13, 3, 6)),
    "Renumber": ((2, 4, 14, 4), (2, 11, 14, 11), (6, 2, 4, 14), (12, 2, 10, 14)),
    "Move up": ((3, 8, 8, 3, 13, 8), (8, 3, 8, 13)),
    "Move down": ((3, 8, 8, 13, 13, 8), (8, 3, 8, 13)),
}


def _configure_style(self: CatalogWindow) -> None:
    """Use a readable Treeview row height derived from the active Tk font."""
    font = tkfont.nametofont("TkDefaultFont").copy()
    if self._preferences.grid_font_size:
        font.configure(size=max(7, self._preferences.grid_font_size))
    if self._preferences.grid_font:
        font.configure(family=self._preferences.grid_font)
    self._grid_font = font
    padding = {"Compact": 3, "Standard": 8, "Spacious": 16}[self._preferences.grid_density]
    if self.classic:
        unit = max(1, round(self.winfo_fpixels("1.5p")))
        ttk.Style(self).configure("AMC.TButton", padding=unit)
        if self._preferences.grid_density == "Standard":
            padding = 2 * unit
    ttk.Style(self).configure(
        "Treeview", font=font, rowheight=max(18, font.metrics("linespace") + padding)
    )


def _toolbar_button(
    self: CatalogWindow,
    parent: ttk.Frame,
    text: str,
    command: Callable[[], object],
    icon: str | None = None,
) -> ttk.Button:
    button = ttk.Button(parent, text=text, command=command)
    name = icon or text
    if name in _TOOLBAR_STROKES:
        self._icon_buttons[button] = name
        self._set_toolbar_icon(button, name)
    return button


# Ordinals in TIconIndex (ConstValues.pas). The first pixel is the mask
# colour for the entire strip, including icons with a different corner.
_AMC_ICONS = {
    "New Catalog": 0,
    "Find": 11,
    "Random Movie": 94,
    "Display extras": 108,
    "Sort by": 103,
    "Group by": 33,
    "Grid": 27,
    "Thumbnails": 104,
    "Loans": 30,
    "User Guide": 35,
    "Export Artwork": 17,
    "Copy Picture": 18,
    "Paste Picture": 13,
    "Open": 1,
    "Save": 2,
    "Save As": 3,
    "Import": 4,
    "Export": 5,
    "Print Preview": 6,
    "Add": 8,
    "Remove": 10,
    "Copy Movies": 12,
    "Paste Movies": 13,
    "Paste Selected Fields": 13,
    "Undo": 14,
    "Show Picture": 15,
    "Set Pictures": 16,
    "Clear Pictures": 19,
    "Undock Picture": 20,
    "Import Media": 22,
    "Get Information": 23,
    "AMC Script Manager": 26,
    "Renumber": 28,
    "Stats": 29,
    "Loan History": 30,
    "Preferences": 31,
    "Loan In": 41,
    "Loan Out": 42,
    "Open Folder": 85,
    "Choose Linked File": 85,
    "Move up": 88,
    "Move down": 89,
    "HTML": 95,
    "Custom Field Definitions": 100,
    "Open URL": 101,
    "Stretch List": 102,
}


@functools.lru_cache(maxsize=2)
def _strip(path: Path, mtime: int) -> Image.Image | None:
    with Image.open(path, formats=("BMP",)) as image:
        if (
            not 8 <= image.height <= 128
            or image.width % image.height
            or image.width > 256 * image.height
        ):
            return None
        return image.convert("RGB")


def bitmap_icon(path: Path, name: str) -> Image.Image | None:
    if name not in _AMC_ICONS or not path.is_absolute():
        return None
    try:
        if not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
            return None
        strip = _strip(path, path.stat().st_mtime_ns)
        if strip is None:
            return None
        size = strip.height
        x = size * _AMC_ICONS[name]
        if x + size > strip.width:
            return None
        icon = strip.crop((x, 0, x + size, size))
        key = strip.getpixel((0, 0))
        icon.putalpha(
            Image.frombytes(
                "L",
                icon.size,
                bytes(
                    0 if pixel == key else 255
                    for pixel in (icon.getpixel((u, v)) for v in range(size) for u in range(size))
                ),
            )
        )
        return icon
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _set_toolbar_icon(self: CatalogWindow, button: ttk.Button, name: str) -> None:
    theme = self.icon_theme.get()
    if theme == "Text only":
        button.configure(image="", compound="left")
        return
    if name not in self._toolbar_icons:
        glyph = Image.new("RGBA", (48, 48))
        draw = ImageDraw.Draw(glyph)
        foreground = ttk.Style(self).lookup("TButton", "foreground") or "black"
        ink = tuple(value // 257 for value in self.winfo_rgb(foreground))
        if theme == "Color":
            accent = {
                "Add": (29, 103, 63),
                "Remove": (157, 51, 53),
                "Clear Pictures": (157, 51, 53),
                "Toggle Checked": (29, 103, 63),
            }.get(name, (29, 75, 135))
            draw.rounded_rectangle((0, 0, 47, 47), radius=9, fill=(226, 238, 251))
            ink = accent
        for stroke in _TOOLBAR_STROKES[name]:
            draw.line(tuple(value * 3 for value in stroke), fill=ink, width=4, joint="curve")
        bitmap = self._preferences.options.toolbar_bitmap
        if bitmap:
            glyph = bitmap_icon(Path(bitmap), name) or glyph
        folder = self._preferences.options.icon_folder
        if folder and Path(folder).is_absolute():
            icon = Path(folder) / (name.lower().replace(" ", "-") + ".png")
            try:
                if icon.is_file() and icon.stat().st_size <= 1024 * 1024:
                    with Image.open(icon, formats=("PNG",)) as custom:
                        if max(custom.size) <= 512:
                            glyph = custom.convert("RGBA")
            except (OSError, ValueError, Image.DecompressionBombError):
                pass
        size = max(12, round(self.winfo_fpixels("12p")))
        self._toolbar_icons[name] = _tk_photo(
            glyph.resize((size, size), Image.Resampling.LANCZOS), master=self
        )
        if self.classic:
            # Preserve the alpha mask for custom PNGs and AMC bitmap strips.
            icon_size = (size, size)
            muted = glyph.convert("LA").convert("RGBA").resize(icon_size, Image.Resampling.LANCZOS)
            muted.putalpha(muted.getchannel("A").point(lambda value: value // 2))
            self._toolbar_icons["disabled:" + name] = _tk_photo(muted, master=self)
    image = self._toolbar_icons[name]
    if self.classic:
        button.configure(
            image=f"{image} disabled {self._toolbar_icons['disabled:' + name]}", compound="image"
        )
    else:
        button.configure(image=image, compound="left")


def _configure_toolbar(
    self: CatalogWindow, area: str, parent: ttk.Frame, buttons: list[ttk.Button]
) -> None:
    self._toolbar_controls[area] = {str(button.cget("text")): button for button in buttons}
    controls: list[tk.Widget] = []

    def reflow() -> None:
        if self.classic_bar:
            self.classic_bar.arrange()

    self._toolbar_layouts[area] = (
        controls,
        reflow if self.classic else _wrap_toolbar(parent, controls),
    )
    self._refresh_toolbar_commands(area)


def _refresh_toolbar_commands(self: CatalogWindow, area: str) -> None:
    selected = dict(self._preferences.toolbar_commands).get(area, DEFAULT_TOOLBAR_COMMANDS[area])
    buttons = self._toolbar_controls[area]
    controls, reflow = self._toolbar_layouts[area]
    for button in buttons.values():
        button.place_forget()
    controls[:] = [buttons[label] for label in selected if label in buttons]
    reflow()


def _change_icon_theme(self: CatalogWindow) -> None:
    self._toolbar_icons.clear()
    for button, name in self._icon_buttons.items():
        self._set_toolbar_icon(button, name)
    self.update_idletasks()
    for _, reflow in self._toolbar_layouts.values():
        reflow()
    self._preferences = replace(self._preferences, icon_theme=self.icon_theme.get())
    self._save_preferences()


def _customize_toolbars(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Customize Toolbars")
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Toolbar").pack(anchor="w")
    area = ttk.Combobox(body, state="readonly", values=tuple(DEFAULT_TOOLBAR_COMMANDS))
    area.pack(fill="x")
    area.current(0)
    translate_choices(self, area)
    order = tk.Listbox(body, exportselection=False, height=8)
    order.pack(fill="both", expand=True, pady=6)
    available = ttk.Combobox(body, state="readonly")
    available.pack(fill="x")
    free: list[str] = []
    entries = {
        name: list(labels)
        for name, labels in {
            **DEFAULT_TOOLBAR_COMMANDS,
            **dict(self._preferences.toolbar_commands),
        }.items()
    }

    def display(index: int | None = None) -> None:
        name = area.get()
        commands = entries[name]
        order.delete(0, "end")
        order.insert("end", *(local(self, command) for command in commands))
        if index is not None and 0 <= index < len(commands):
            order.selection_set(index)
        choices = tuple(
            label for label in AVAILABLE_TOOLBAR_COMMANDS[name] if label not in commands
        )
        free[:] = choices
        available.configure(values=[local(self, command) for command in choices])
        available.set("")
        if choices:
            available.current(0)

    def add() -> None:
        if available.current() >= 0:
            entries[area.get()].append(free[available.current()])
            display(len(entries[area.get()]) - 1)

    def remove() -> None:
        selected = order.curselection()
        if selected:
            entries[area.get()].pop(selected[0])
            display(min(selected[0], len(entries[area.get()]) - 1))

    def move(delta: int) -> None:
        selected = order.curselection()
        if selected:
            commands = entries[area.get()]
            target = selected[0] + delta
            if 0 <= target < len(commands):
                commands.insert(target, commands.pop(selected[0]))
                display(target)

    def reset() -> None:
        entries[area.get()] = list(DEFAULT_TOOLBAR_COMMANDS[area.get()])
        display(0)

    def apply() -> None:
        self._preferences = replace(
            self._preferences,
            toolbar_commands=tuple((name, tuple(labels)) for name, labels in entries.items()),
        )
        for name in entries:
            self._refresh_toolbar_commands(name)
        self._save_preferences()
        dialog.destroy()

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=6)
    for text, command in (
        ("Add", add),
        ("Remove", remove),
        ("Move up", lambda: move(-1)),
        ("Move down", lambda: move(1)),
        ("Restore defaults", reset),
    ):
        ttk.Button(actions, text=text, command=command).pack(side="left", padx=(0, 4))
    ttk.Button(body, text="Apply", command=apply, default="active").pack(side="right")
    ttk.Button(body, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
    area.bind("<<ComboboxSelected>>", lambda _event: display(0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    display(0)
    make_modal(dialog, focus=area)


def _grid_settings_dialog(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Grid Settings")
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    density = tk.StringVar(dialog, value=self._preferences.grid_density)
    size = tk.StringVar(dialog, value=self._preferences.thumbnail_size)
    colors = tk.BooleanVar(dialog, value=self._preferences.show_color_tags)
    for row, (label, variable, choices) in enumerate(
        (
            ("Table row spacing", density, GRID_DENSITIES),
            ("Thumbnail size", size, THUMBNAIL_SIZES),
        )
    ):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=4)
        box = ttk.Combobox(body, textvariable=variable, values=choices, state="readonly")
        translate_choices(self, box, variable).grid(
            row=row,
            column=1,
            padx=(8, 0),
            pady=4,
        )
    ttk.Checkbutton(body, text="Highlight color-tagged movies", variable=colors).grid(
        row=2,
        column=0,
        columnspan=2,
        sticky="w",
        pady=6,
    )

    stripes = tk.BooleanVar(dialog, value=self._preferences.stripes)
    family = tk.StringVar(dialog, value=self._preferences.grid_font)
    points = tk.IntVar(dialog, value=self._preferences.grid_font_size)
    ttk.Checkbutton(body, text="Alternate row colors", variable=stripes).grid(
        row=3, columnspan=2, sticky="w"
    )
    ttk.Label(body, text="Font (blank for default)").grid(row=4, column=0, sticky="w")
    ttk.Entry(body, textvariable=family).grid(row=4, column=1)
    ttk.Label(body, text="Size (0 for default)").grid(row=5, column=0, sticky="w")
    ttk.Spinbox(body, from_=0, to=32, textvariable=points).grid(row=5, column=1)

    def apply() -> None:
        try:
            if points.get() != 0 and not 7 <= points.get() <= 32:
                raise ValueError
        except (tk.TclError, ValueError):
            messagebox.showerror(
                local(dialog, "Grid Settings"),
                local(dialog, "Enter 0 or a size between 7 and 32."),
                parent=dialog,
            )
            return
        if size.get() != self._preferences.thumbnail_size:
            self._set_options(thumbnail_width=0)
        self._preferences = replace(
            self._preferences,
            grid_font_size=points.get(),
            grid_font=family.get().strip(),
            stripes=stripes.get(),
            grid_density=density.get(),
            thumbnail_size=size.get(),
            show_color_tags=colors.get(),
        )
        self._configure_style()
        self.refresh()
        self._save_preferences()
        dialog.destroy()

    actions = ttk.Frame(body)
    actions.grid(row=6, column=0, columnspan=2, sticky="e")
    ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="left", padx=4)
    ttk.Button(actions, text="Apply", command=apply, default="active").pack(side="left")
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog)


def apply_layout(self: CatalogWindow) -> None:
    """Switch among compact table, textual details, poster, and HTML views."""
    mode = self.layout.get()
    if self.last_pane_layout != mode:
        self.last_pane_layout = mode
        self.stretched.set(
            (mode == "Thumbnails" and self._preferences.options.expand_thumbnails)
            or (self.classic and mode == "Table" and self._preferences.options.classic_expand_grid)
        )
        if not self.undocked.get():
            self.picture_visible.set(mode in {"Details", "Poster"})
    if mode == "Thumbnails":
        for widget in self._table_widgets:
            widget.grid_remove()
        self.thumbnail_view.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self._render_thumbnails()
    else:
        self.thumbnail_view.grid_remove()
        for widget in self._table_widgets:
            widget.grid()
    self.details_tabs.pack_forget()
    self.poster.hide()
    self.html_view.pack_forget()
    details_visible = str(self.details_frame) in self.catalog_panes.panes()
    docked = self.picture_visible.get() and not self.undocked.get()
    show_details = mode in {"Details", "HTML", "Thumbnails"} or (self.classic and mode == "Table")
    hidden = self.stretched.get() or not (docked or show_details)
    if hidden:
        if details_visible:
            if self.classic and self.catalog_panes.winfo_width() > 1:
                self.saved_sash = self.catalog_panes.sashpos(0)
            self.catalog_panes.forget(self.details_frame)
    else:
        if not details_visible:
            self.catalog_panes.add(self.details_frame, weight=0)
        if docked and self.classic and show_details:
            self.poster.under_list()
        elif docked:
            self.poster.pack(
                in_=self.details_frame,
                side="left",
                fill="y" if show_details else "both",
                expand=not show_details,
                padx=(0, 8),
            )
        if mode == "HTML":
            self.html_view.pack(fill="both", expand=True)
        elif show_details:
            self.details_tabs.pack(side="left", fill="both", expand=True)
    if self.extras_dock:
        self.extras_dock.arrange()
    if self.classic:
        self._apply_movie_columns()
        if not hidden and not details_visible and self.saved_sash:
            # The restored pane's requested size is known only after packing its children.
            self.update_idletasks()
            self.catalog_panes.sashpos(0, self.saved_sash)
    self._keep_results_visible()
    self.show_selected()
    resize_state = "disabled" if hidden else "normal"
    for index in self._resize_menu_indices:
        assert index is not None
        self.view_menu.entryconfigure(index, state=resize_state)


def _view_filter_changed(self: CatalogWindow) -> None:
    self.refresh()
    self._save_preferences()


def pane_extent(self: CatalogWindow) -> int:
    """Use the active split axis even if a different startup layout was just saved."""
    panes = self.catalog_panes
    return panes.winfo_width() if str(panes["orient"]) == "horizontal" else panes.winfo_height()


def _keep_results_visible(self: CatalogWindow, _event=None) -> None:
    """Reserve room for headings, a movie row and scrolling at large text sizes."""
    panes = self.catalog_panes
    if not panes.winfo_ismapped() or len(panes.panes()) < 2:
        return
    minimum = min(
        panes.winfo_height() * 2 // 3,
        self._grid_font.metrics("linespace") * 3 + self._table_widgets[2].winfo_reqheight(),
    )
    if str(panes["orient"]) == "horizontal":
        minimum = min(panes.winfo_width() // 3, self._grid_font.measure("0" * 20))
        if panes.sashpos(0) > panes.winfo_width() - minimum:
            panes.sashpos(0, panes.winfo_width() - minimum)
    if panes.sashpos(0) < minimum:
        panes.sashpos(0, minimum)


def _resize_catalog_list(self: CatalogWindow, direction: int) -> None:
    if len(self.catalog_panes.panes()) < 2:
        return
    step = round(self.winfo_fpixels("0.5i"))
    position = self.catalog_panes.sashpos(0) + direction * step
    self.catalog_panes.sashpos(0, max(step, min(position, pane_extent(self) - step)))
    self._keep_results_visible()


def _layout_changed(self: CatalogWindow) -> None:
    self.stretched.set(False)
    if not self.undocked.get():
        self.picture_visible.set(self.layout.get() in {"Details", "Poster"})
    self.apply_layout()
    self._save_preferences()


def _apply_movie_columns(self: CatalogWindow) -> None:
    if self.classic:
        compact = not self.stretched.get() and self.layout.get() in {"Details", "HTML"}
        if compact != getattr(self, "_compact_list", False):
            self._compact_list = compact
            if compact:
                self._normal_widths = {
                    k: self.table.column(k, "width") for k in ("number", "checked", "title")
                }
                for key, width in (("number", 55), ("checked", 70), ("title", 125)):
                    self.table.column(key, width=width, stretch=key == "title")
            else:
                for key, width in self._normal_widths.items():
                    self.table.column(key, width=width)
            self._update_movie_sort_headings()
        if compact:
            self.table.configure(displaycolumns=("number", "title", "checked"))
            return
    for key in self.table["columns"]:
        self.table.column(
            key,
            stretch=key == "title"
            or key in self._custom_columns
            or self._preferences.options.stretch_columns,
        )
    self.table.configure(
        displaycolumns=tuple(
            name
            for name in self._preferences.movie_column_order
            if self.movie_column_visible[name].get()
        )
        + tuple(self._custom_columns)
    )


def _movie_columns_changed(self: CatalogWindow) -> None:
    self._apply_movie_columns()
    self._preferences = replace(
        self._preferences,
        hidden_movie_columns=tuple(
            name for name, visible in self.movie_column_visible.items() if not visible.get()
        ),
    )
    self._save_preferences()


def _fit_columns(self: CatalogWindow) -> None:
    for key in self.table["displaycolumns"]:
        width = self._grid_font.measure(self.table.heading(key, "text")) + 32
        for row in self.table.get_children():
            width = max(width, self._grid_font.measure(self.table.set(row, key)) + 22)
            if width >= 600:
                break
        self.table.column(key, width=min(width, 600))
    self._resizing_movie_column = True
    self._finish_movie_column_resize(None)


def _toggle_custom_columns(self: CatalogWindow) -> None:
    widths = {k: self.table.column(k, "width") for k, _, _ in MOVIE_TABLE_COLUMNS}
    definitions = custom_field_definitions(self.service.catalog.metadata)
    self._custom_columns = (
        {f"custom_{d.tag}": d.tag for d in definitions} if self._show_custom.get() else {}
    )
    self.table.configure(displaycolumns="#all")
    self.table.configure(columns=(*widths, *self._custom_columns))
    for key, _, _ in MOVIE_TABLE_COLUMNS:
        self.table.column(key, width=widths[key], stretch=key == "title")
        self.table.heading(key, command=functools.partial(self.sort, key))
    self._update_movie_sort_headings()
    for d in definitions:
        if self._show_custom.get():
            self.table.heading(
                "custom_" + d.tag, command=functools.partial(self.sort, "custom_" + d.tag)
            )
    self._apply_movie_columns()
    self.refresh()


def _column_at(self: CatalogWindow, x: int) -> str:
    column = self.table.identify_column(x)
    return str(self.table.column(column, "id")) if column and column != "#0" else ""


def _start_movie_column_resize(self: CatalogWindow, event: tk.Event) -> str | None:
    if group := self.table.heading_at(event.y):
        self.table.focus_set()
        self.table.toggle_heading(group)
        return "break"
    region = self.table.identify_region(event.x, event.y)
    key = self._column_at(event.x)
    self._drag_column = key if region == "heading" else ""
    if region == "cell" and key == "checked" and self.service.is_writable:
        row = self.table.identify_row(event.y)
        if row:
            movie = self.service.catalog.get(int(row))
            self._set_checked_movies([movie], not movie.checked)
            return "break"
    self._resizing_movie_column = self.table.identify_region(event.x, event.y) == "separator"

    return None


def _finish_movie_column_resize(self: CatalogWindow, _event: tk.Event | None) -> None:
    source, self._drag_column = self._drag_column, ""
    if getattr(self, "_compact_list", False):
        self._resizing_movie_column = False
        return
    if source and _event and self.table.identify_region(_event.x, _event.y) == "heading":
        target = self._column_at(_event.x)
        order = list(self._preferences.movie_column_order)
        if source != target and source in order and target in order:
            index = order.index(target)
            order.remove(source)
            order.insert(index, source)
            self._preferences = replace(self._preferences, movie_column_order=tuple(order))
            self._apply_movie_columns()
            self._save_preferences()
    if self._resizing_movie_column:
        self._resizing_movie_column = False
        self._preferences = replace(
            self._preferences,
            movie_column_widths=tuple(
                (name, int(self.table.column(name, "width"))) for name, _, _ in MOVIE_TABLE_COLUMNS
            ),
        )
        self._save_preferences()


def _arrange_movie_columns(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Arrange movie columns")
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    order = list(self._preferences.movie_column_order)
    labels = {name: local(self, label) for name, label, _ in MOVIE_TABLE_COLUMNS}
    columns = tk.Listbox(body, exportselection=False, height=len(order))
    columns.pack(fill="x")
    columns.insert("end", *(labels[name] for name in order))
    columns.selection_set(0)

    def move(delta: int) -> None:
        selection = columns.curselection()
        if not selection:
            return
        index = selection[0]
        destination = index + delta
        if 0 <= destination < len(order):
            order.insert(destination, order.pop(index))
            columns.delete(index)
            columns.insert(destination, labels[order[destination]])
            columns.selection_set(destination)

    def apply_order() -> None:
        self._preferences = replace(self._preferences, movie_column_order=tuple(order))
        self._apply_movie_columns()
        self._save_preferences()
        dialog.destroy()

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(8, 0))
    ttk.Button(actions, text="Move up", command=lambda: move(-1)).pack(side="left")
    ttk.Button(actions, text="Move down", command=lambda: move(1)).pack(side="left", padx=4)
    ttk.Button(actions, text="Apply", command=apply_order, default="active").pack(side="right")
    ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=columns)


def _toggle_file_toolbar(self: CatalogWindow) -> None:
    visible = self.show_file_toolbar.get()
    if self.classic_bar:
        self.classic_bar.arrange()
    elif visible:
        self.file_toolbar.pack(fill="x", pady=(0, 8), before=self.location_label)
    else:
        self.file_toolbar.pack_forget()
        self.search_entry.focus_set()
    self._preferences = replace(self._preferences, show_file_toolbar=visible)
    self._save_preferences()


def _apply_toolbar_visibility(self: CatalogWindow) -> None:
    for toolbar, visible in (
        (self.movie_toolbar, self.show_movie_toolbar),
        (self.picture_toolbar, self.show_picture_toolbar),
    ):
        toolbar.pack_forget()
        if visible.get() and not self.classic:
            toolbar.pack(fill="x", pady=(0, 8), before=self.catalog_panes)
    if self.show_extras_toolbar.get():
        self.extras_toolbar.grid()
    else:
        self.extras_toolbar.grid_remove()
    if self.classic_bar:
        self.classic_bar.arrange()
    status = self.status_row if self.classic else self.status
    if self.show_status_bar.get():
        if self.classic:
            status.pack(side="bottom", before=self.find_options, fill="x", pady=(6, 0))
        else:
            status.pack(fill="x", pady=(6, 0))
    else:
        status.pack_forget()


def _toolbar_visibility_changed(self: CatalogWindow) -> None:
    self._apply_toolbar_visibility()
    self._preferences = replace(
        self._preferences,
        show_movie_toolbar=self.show_movie_toolbar.get(),
        show_picture_toolbar=self.show_picture_toolbar.get(),
        show_extras_toolbar=self.show_extras_toolbar.get(),
        show_status_bar=self.show_status_bar.get(),
    )
    self._save_preferences()


def _update_movie_sort_headings(self: CatalogWindow) -> None:
    marker = " ▼" if self.sort_reverse else " ▲"
    for name, label, _ in MOVIE_TABLE_COLUMNS:
        if getattr(self, "_compact_list", False) and name == "number":
            label = "#"
        self.table.heading(
            name, text=local(self, label) + (marker if name == self.sort_field else "")
        )

    if getattr(self, "_custom_columns", None):
        for d in custom_field_definitions(self.service.catalog.metadata):
            key = "custom_" + d.tag
            if key in self._custom_columns:
                self.table.heading(
                    key, text=(d.label or d.tag) + (marker if key == self.sort_field else "")
                )
