"""Toolbars, columns, thumbnails and display settings of the main window."""

from __future__ import annotations

import functools
import math
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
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
from .presentation import COLOR_TAGS as _COLOR_TAGS
from .title_display import shown_title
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
            control.place(x=x, y=y)
            x += width + gap
            row_height = max(row_height, height)
        frame.configure(height=y + row_height)

    frame.bind("<Configure>", layout)
    return layout


_TOOLBAR_STROKES = {
    "Open": ((2, 5, 6, 5, 8, 7, 14, 7, 12, 13, 2, 13, 2, 5), (2, 10, 4, 7, 8, 7)),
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

_THUMBNAIL_WIDTHS = {"Small": 80, "Medium": 120, "Large": 160}

_THUMBNAIL_PAGE_SIZE = 24


def _configure_style(self: CatalogWindow) -> None:
    """Use a readable Treeview row height derived from the active Tk font."""
    font = tkfont.nametofont("TkDefaultFont").copy()
    if self._preferences.grid_font_size:
        font.configure(size=max(7, self._preferences.grid_font_size))
    if self._preferences.grid_font:
        font.configure(family=self._preferences.grid_font)
    self._grid_font = font
    padding = {"Compact": 3, "Standard": 8, "Spacious": 16}[self._preferences.grid_density]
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


def _set_toolbar_icon(self: CatalogWindow, button: ttk.Button, name: str) -> None:
    theme = self.icon_theme.get()
    if theme == "Text only":
        button.configure(image="")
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
        size = max(12, round(self.winfo_fpixels("12p")))
        self._toolbar_icons[name] = _tk_photo(
            glyph.resize((size, size), Image.Resampling.LANCZOS), master=self
        )
    button.configure(image=self._toolbar_icons[name], compound="left")


def _configure_toolbar(
    self: CatalogWindow, area: str, parent: ttk.Frame, buttons: list[ttk.Button]
) -> None:
    self._toolbar_controls[area] = {str(button.cget("text")): button for button in buttons}
    controls: list[tk.Widget] = []
    self._toolbar_layouts[area] = (controls, _wrap_toolbar(parent, controls))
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


def _scroll_thumbnails(self: CatalogWindow, event: tk.Event) -> str:
    self.thumbnail_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
    return "break"


def _reflow_thumbnails(self: CatalogWindow, _event: tk.Event | None = None) -> None:
    width = self.thumbnail_canvas.winfo_width()
    tile_width = _THUMBNAIL_WIDTHS[self._preferences.thumbnail_size] + 30
    columns = max(1, width // tile_width)
    self.thumbnail_canvas.itemconfigure(self._thumbnail_window, width=width)
    for index, tile in enumerate(self._thumbnail_buttons.values()):
        tile.grid(row=index // columns, column=index % columns, padx=4, pady=4, sticky="n")


def _thumbnail_step(self: CatalogWindow, delta: int) -> None:
    self._thumbnail_page += delta
    self._render_thumbnails(follow_selection=False)


def _select_thumbnail(self: CatalogWindow, item: str, *, toggle: bool = False) -> str:
    if toggle:
        self.table.selection_toggle(item)
    else:
        self.table.selection_set(item)
    self.table.focus(item)
    self._thumbnail_buttons[item].focus_set()
    self.selection_changed()
    return "break"


def _toggle_thumbnail(self: CatalogWindow, item: str, _event: tk.Event) -> str:
    return self._select_thumbnail(item, toggle=True)


def _edit_thumbnail(self: CatalogWindow, item: str, _event: tk.Event) -> str:
    self._select_thumbnail(item)
    if self.service.is_writable or self._preferences.options.double_click != "edit":
        self._double_click()
    return "break"


def _render_thumbnails(self: CatalogWindow, *, follow_selection: bool = True) -> None:
    rows = self.table.get_children()
    selection = self.table.selection()
    focus = self.table.focus()
    active = focus if focus in selection else selection[0] if selection else ""
    if follow_selection and active in rows:
        self._thumbnail_page = rows.index(active) // _THUMBNAIL_PAGE_SIZE
    pages = max(1, math.ceil(len(rows) / _THUMBNAIL_PAGE_SIZE))
    self._thumbnail_page = max(0, min(self._thumbnail_page, pages - 1))
    self.thumbnail_count.configure(
        text=local(self, "Page {page} of {pages}").format(
            page=self._thumbnail_page + 1, pages=pages
        )
        if rows
        else local(self, "No movies to display")
    )
    self.thumbnail_previous.configure(state="normal" if self._thumbnail_page else "disabled")
    self.thumbnail_next.configure(
        state="normal" if self._thumbnail_page + 1 < pages else "disabled"
    )
    first = self._thumbnail_page * _THUMBNAIL_PAGE_SIZE
    page_rows = rows[first : first + _THUMBNAIL_PAGE_SIZE]
    same_page = tuple(self._thumbnail_buttons) == page_rows
    scroll = self.thumbnail_canvas.yview()[0] if same_page else 0
    for button in self._thumbnail_buttons.values():
        button.destroy()
    self._thumbnail_buttons.clear()
    self._thumbnail_images.clear()
    width = _THUMBNAIL_WIDTHS[self._preferences.thumbnail_size]
    height = width * 3 // 2
    for item in page_rows:
        movie = self.service.catalog.get(int(item))
        tile = self._thumbnail_cache.get(movie, self.service.path, width, height)
        has_picture = tile is not None
        if tile is None:
            tile = Image.new("RGB", (width, height), "#dce6ef")
        photo = _tk_photo(tile, master=self)
        self._thumbnail_images.append(photo)
        label = shown_title(movie)
        color = movie.color_tag or 0
        button = tk.Button(
            self.thumbnail_tiles,
            image=photo,
            text=label if has_picture else f"{label}\n{local(self, 'No poster')}",
            compound="top",
            wraplength=width,
            relief="sunken" if item in selection else "raised",
            command=functools.partial(self._select_thumbnail, item),
        )
        if self._preferences.show_color_tags and 0 < color < len(_COLOR_TAGS):
            tag_name, tag_color = _COLOR_TAGS[color]
            button.configure(
                text=f"{button.cget('text')}\n{tag_name}",
                background=self._color_tag_tint(tag_color),
                foreground="#17212b",
            )
        self._bind_results(button)
        button.bind("<Control-Button-1>", functools.partial(self._toggle_thumbnail, item))
        button.bind("<Control-space>", functools.partial(self._toggle_thumbnail, item))
        button.bind("<Double-Button-1>", functools.partial(self._edit_thumbnail, item))
        button.bind("<MouseWheel>", self._scroll_thumbnails)
        self._thumbnail_buttons[item] = button
    self._reflow_thumbnails()
    self.thumbnail_canvas.yview_moveto(scroll)


def _sync_thumbnail_selection(self: CatalogWindow) -> None:
    selected = self.table.selection()
    focus = self.table.focus()
    active = focus if focus in selected else selected[0] if selected else ""
    if active and active not in self._thumbnail_buttons:
        self._render_thumbnails()
    else:
        for item, button in self._thumbnail_buttons.items():
            button.configure(relief="sunken" if item in selected else "raised")


def apply_layout(self: CatalogWindow) -> None:
    """Switch among compact table, textual details, poster, and HTML views."""
    mode = self.layout.get()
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
    self.poster.pack_forget()
    self.html_view.pack_forget()
    details_visible = str(self.details_frame) in self.catalog_panes.panes()
    if mode in {"Table", "Thumbnails"}:
        if details_visible:
            self.catalog_panes.forget(self.details_frame)
    else:
        if not details_visible:
            self.catalog_panes.add(self.details_frame, weight=0)
        if mode == "HTML":
            self.html_view.pack(fill="both", expand=True)
        elif mode == "Poster":
            self.poster.pack(fill="both", expand=True)
        else:
            self.poster.pack(side="left", fill="y", padx=(0, 8))
            self.details_tabs.pack(side="left", fill="both", expand=True)
    self._keep_results_visible()
    self.show_selected()
    resize_state = "disabled" if mode in {"Table", "Thumbnails"} else "normal"
    for index in self._resize_menu_indices:
        assert index is not None
        self.view_menu.entryconfigure(index, state=resize_state)


def _view_filter_changed(self: CatalogWindow) -> None:
    self.refresh()
    self._save_preferences()


def _keep_results_visible(self: CatalogWindow, _event=None) -> None:
    """Reserve room for headings, a movie row and scrolling at large text sizes."""
    panes = self.catalog_panes
    if not panes.winfo_ismapped() or len(panes.panes()) < 2:
        return
    minimum = min(
        panes.winfo_height() * 2 // 3,
        self._grid_font.metrics("linespace") * 3 + self._table_widgets[2].winfo_reqheight(),
    )
    if panes.sashpos(0) < minimum:
        panes.sashpos(0, minimum)


def _resize_catalog_list(self: CatalogWindow, direction: int) -> None:
    if len(self.catalog_panes.panes()) < 2:
        return
    step = round(self.winfo_fpixels("0.5i"))
    position = self.catalog_panes.sashpos(0) + direction * step
    self.catalog_panes.sashpos(
        0, max(step, min(position, self.catalog_panes.winfo_height() - step))
    )
    self._keep_results_visible()


def _layout_changed(self: CatalogWindow) -> None:
    self.apply_layout()
    self._save_preferences()


def _apply_movie_columns(self: CatalogWindow) -> None:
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
    if visible:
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
        if visible.get():
            toolbar.pack(fill="x", pady=(0, 8), before=self.catalog_panes)
    if self.show_extras_toolbar.get():
        self.extras_toolbar.grid()
    else:
        self.extras_toolbar.grid_remove()
    if self.show_status_bar.get():
        self.status.pack(fill="x", pady=(6, 0))
    else:
        self.status.pack_forget()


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


def _sort_movies_dialog(self: CatalogWindow) -> None:
    dialog = tk.Toplevel(self)
    dialog.title("Sort Movies")
    dialog.transient(self.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    fields = {label: name for name, label, _ in MOVIE_TABLE_COLUMNS}
    for d in custom_field_definitions(self.service.catalog.metadata):
        fields[f"{d.label} [{d.tag}]"] = "custom_" + d.tag
    labels = {name: label for label, name in fields.items()}
    configured = [
        (self.sort_field or "title", self.sort_reverse),
        *self._preferences.movie_secondary_sort,
    ]
    controls: list[tuple[ttk.Combobox, tk.BooleanVar]] = []
    for index, caption in enumerate(("Sort by", "Then by", "Then by")):
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=caption, width=8).pack(side="left")
        choices = tuple(fields) if index == 0 else ("None", *fields)
        field = ttk.Combobox(row, state="readonly", values=choices, width=16)
        field.pack(side="left", padx=4)
        name, reverse = configured[index] if index < len(configured) else ("", False)
        field.set(labels.get(name, "None" if index else labels["title"]))
        descending = tk.BooleanVar(dialog, value=reverse)
        ttk.Checkbutton(row, text="Descending", variable=descending).pack(side="left")
        controls.append((translate_choices(self, field), descending))

    def apply() -> None:
        keys = [
            (fields[field.get()], reverse.get())
            for field, reverse in controls
            if field.get() != "None"
        ]
        if len({name for name, _ in keys}) != len(keys):
            messagebox.showerror(
                local(dialog, "Sort Movies"),
                local(dialog, "Choose each sort field once."),
                parent=dialog,
            )
            return
        (self.sort_field, self.sort_reverse), *secondary = keys
        self._preferences = replace(
            self._preferences,
            movie_sort_field=self.sort_field,
            movie_sort_reverse=self.sort_reverse,
            movie_secondary_sort=tuple(secondary),
        )
        dialog.destroy()
        self._update_movie_sort_headings()
        self.refresh()
        self._save_preferences()

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(8, 0))
    ttk.Button(actions, text="Apply", command=apply, default="active").pack(side="right")
    ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=controls[0][0])
