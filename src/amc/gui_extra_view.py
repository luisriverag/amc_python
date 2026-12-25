"""List and thumbnail views of a movie's Extras, with groups and display settings."""

from __future__ import annotations

import functools
import sys
import tkinter as tk
from collections.abc import Sequence
from dataclasses import dataclass, replace
from tkinter import font, ttk
from typing import TYPE_CHECKING

from PIL import ImageTk

from .extras_view import (
    EXTRA_GROUP_FIELDS,
    EXTRA_ORDER_FIELDS,
    MAX_TILE,
    MIN_TILE,
    SEPARATORS,
    ExtrasView,
    shown_groups,
)
from .gui_common import _tk_photo, make_modal
from .model import Movie
from .rescan import ThumbnailCache
from .supplementary import SupplementaryRow, extra_picture
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_PAD = 6
_INFO_LINES = 4
_ARROW_WIDTH = 24
_PHOTO_LIMIT = 200
_STEP = 40


def item_index(item: str) -> int | None:
    """Return the Extra that a list row stands for, or None for a group heading."""
    return None if item.startswith("group-") else int(item.partition("@")[0])


def fill_extra_list(self: CatalogWindow, rows: Sequence[SupplementaryRow]) -> None:
    """Fill the list. An Extra that is in several groups has a row in each."""
    view, tree = self._preferences.extras_view, self.extra_list
    columns = ("title", "category")
    tree.configure(
        show="tree headings" if view.group else "headings",
        displaycolumns=("checked", *columns) if view.checkboxes else columns,
    )
    tree.delete(*tree.get_children())
    groups = shown_groups(rows, view)
    self._extra_group_names = [group.name for group in groups]
    for place, group in enumerate(groups):
        parent = ""
        if view.group:
            parent = f"group-{place}"
            name = group.name or local(self, "No value")
            if view.group == "checked":
                name = local(self, name)
            label = f"{name} ({len(group.indexes)})" if view.group_count else name
            opened = self._extra_groups_open.get((view.group, group.name), view.group_expand)
            tree.insert("", "end", iid=parent, open=opened, values=("", label, ""))
        for index in group.indexes:
            row = rows[index]
            tree.insert(
                parent,
                "end",
                iid=f"{index}@{place}" if tree.exists(str(index)) else str(index),
                values=(
                    "☑" if row.checked else "☐",
                    f"{index + 1}. {row.title or local(self, 'Untitled')}",
                    row.category,
                ),
            )


def remember_group(self: CatalogWindow, opened: bool, _event: tk.Event | None = None) -> None:
    item = self.extra_list.focus()
    if item.startswith("group-"):
        name = self._extra_group_names[int(item.removeprefix("group-"))]
        self._extra_groups_open[self._preferences.extras_view.group, name] = opened
        self.extra_tiles.arrange()


def select_extra_group(self: CatalogWindow) -> None:
    """Select every Extra in the groups of the selected rows."""
    tree = self.extra_list
    parents = {item if item_index(item) is None else tree.parent(item) for item in tree.selection()}
    select_groups(self, [item for item in tree.get_children() if item in parents])


def select_groups(self: CatalogWindow, groups: Sequence[str], *, add: bool = False) -> None:
    tree = self.extra_list
    items = [child for group in groups for child in tree.get_children(group)]
    for group in groups:
        tree.item(group, open=True)
    if not items:
        return
    if add:
        tree.selection_add(items)
    else:
        tree.selection_set(items)
    tree.focus(items[0])
    self.extra_tiles.arrange()


def change_extras_view(self: CatalogWindow, **changes: object) -> None:
    """Save display settings and show the Extras again."""
    before = self._preferences.extras_view
    after = replace(before, **changes)  # type: ignore[arg-type]
    if after == before:
        return
    if after.group_expand != before.group_expand:
        self._extra_groups_open.clear()
    self._preferences = replace(self._preferences, extras_view=after)
    self._save_preferences()
    self.extra_tiles.apply_view()
    self._show_extras(self.selected())


def add_view_menus(self: CatalogWindow, menu: tk.Menu) -> None:
    """Add the view and group choices to the Extras menu."""
    self._extra_view_choice = tk.StringVar(self)
    self._extra_group_choice = tk.StringVar(self)
    for label, thumbnails in (("List View", False), ("Thumbnail View", True)):
        menu.add_radiobutton(
            label=local(self, label),
            value=str(int(thumbnails)),
            variable=self._extra_view_choice,
            command=functools.partial(change_extras_view, self, thumbnails=thumbnails),
        )
    groups = tk.Menu(menu, tearoff=False)
    for field, label in {"": "None", **EXTRA_GROUP_FIELDS}.items():
        groups.add_radiobutton(
            label=local(self, label),
            value=field,
            variable=self._extra_group_choice,
            command=functools.partial(change_extras_view, self, group=field),
        )
    menu.add_cascade(label=local(self, "Group Extras"), menu=groups)
    self._extra_order_choice = tk.StringVar(self)
    self._extra_order_reverse = tk.BooleanVar(self)
    order = tk.Menu(menu, tearoff=False)
    for field, label in {"": "Catalog order", **EXTRA_ORDER_FIELDS}.items():
        order.add_radiobutton(
            label=local(self, label),
            value=field,
            variable=self._extra_order_choice,
            command=functools.partial(_choose_order, self),
        )
    order.add_separator()
    order.add_checkbutton(
        label=local(self, "Descending"),
        variable=self._extra_order_reverse,
        command=functools.partial(_choose_order, self),
    )
    menu.add_cascade(label=local(self, "Show Extras Sorted By"), menu=order)
    menu.add_command(
        label=local(self, "Extras Display…"), command=functools.partial(ExtrasDisplay, self)
    )


def _choose_order(self: CatalogWindow) -> None:
    """Change the order on the screen. The catalog keeps its own."""
    field = self._extra_order_choice.get()
    keys = ((field, self._extra_order_reverse.get()),) if field else ()
    change_extras_view(self, shown_order=keys)


def update_view_menus(self: CatalogWindow) -> None:
    view = self._preferences.extras_view
    field, reverse = view.shown_order[0] if view.shown_order else ("", False)
    # A choice of several fields has no entry of its own.
    self._extra_order_choice.set(field if len(view.shown_order) < 2 else "*")
    self._extra_order_reverse.set(reverse)
    self._extra_view_choice.set(str(int(view.thumbnails)))
    self._extra_group_choice.set(view.group)


@dataclass(frozen=True)
class _Cell:
    """The place of one tile or group heading in the canvas."""

    item: str
    x: int
    y: int
    width: int
    height: int

    def holds(self, x: float, y: float) -> bool:
        return 0 <= x - self.x < self.width and 0 <= y - self.y < self.height


class ExtraTiles:
    """The thumbnail view.

    The Extras list keeps the rows, groups, focus and selection, also while it is
    hidden. Only visible tiles are drawn, and their pictures load one at a time.
    """

    def __init__(self, window: CatalogWindow, parent: ttk.Frame, list_frame: ttk.Frame) -> None:
        self.window = window
        self.list_frame = list_frame
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.canvas = canvas = tk.Canvas(
            self.frame, height=120, highlightthickness=1, takefocus=True
        )
        canvas.grid(row=0, column=0, sticky="nsew")
        self.scroll = ttk.Scrollbar(self.frame, orient="vertical", command=canvas.yview)
        self.scroll.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=self._scrolled)
        bar = ttk.Frame(self.frame)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Label(bar, text=local(window, "Size")).pack(side="left", padx=(0, 4))
        self.size = tk.IntVar(window)
        self.size_scale = ttk.Scale(
            bar, from_=MIN_TILE, to=MAX_TILE, variable=self.size, length=110, command=self._resized
        )
        self.size_scale.pack(side="left")
        self.boxes: dict[str, tk.BooleanVar] = {}
        for key, label in (("title", "Title"), ("info", "Information")):
            self.boxes[key] = tk.BooleanVar(window)
            ttk.Checkbutton(
                bar,
                text=local(window, label),
                variable=self.boxes[key],
                command=functools.partial(self._ticked, key),
            ).pack(side="left", padx=(8, 0))
        self.movie: Movie | None = None
        self.rows: Sequence[SupplementaryRow] = ()
        self.cells: list[_Cell] = []
        self.anchor = ""
        self.photos: dict[int, ImageTk.PhotoImage | tk.PhotoImage | None] = {}
        self._cache = ThumbnailCache(_PHOTO_LIMIT)
        self._queue: list[int] = []
        self._scroll_place: tuple[float, float] | None = None
        self._jobs: dict[str, str] = {}
        self._font = font.nametofont("TkDefaultFont", root=window)
        self._bind()

    # Settings

    @property
    def view(self) -> ExtrasView:
        return self.window._preferences.extras_view

    def apply_view(self) -> None:
        """Show the chosen view in the Extras tab."""
        view, holder = self.view, self.list_frame
        self.size.set(view.size)
        for key, value in self.boxes.items():
            value.set(getattr(view, key))
        shown, hidden = (self.frame, holder) if view.thumbnails else (holder, self.frame)
        hidden.grid_remove()
        shown.grid(row=0, column=0, sticky="nsew")
        # Thumbnails need the room of the text pane, which can repeat their information.
        if hasattr(self.window, "extra_details"):
            if view.thumbnails:
                self.window.extra_details.grid_remove()
            else:
                self.window.extra_details.grid()
        self.frame.master.rowconfigure(1, weight=0 if view.thumbnails else 1)
        self.photos.clear()

    def _resized(self, value: str) -> None:
        # Save once the slider rests.
        self._after("size", 200, self._save_size)

    def _save_size(self) -> None:
        change_extras_view(self.window, size=max(MIN_TILE, min(MAX_TILE, self.size.get())))

    def _ticked(self, key: str) -> None:
        change_extras_view(self.window, **{key: self.boxes[key].get()})

    # Layout and drawing

    def show(self, movie: Movie | None, rows: Sequence[SupplementaryRow]) -> None:
        if movie != self.movie:
            if movie is None or self.movie is None or movie.number != self.movie.number:
                self.canvas.yview_moveto(0)
                self.anchor = ""
            self.photos.clear()
        self.movie, self.rows = movie, rows
        self.arrange()

    def _lines(self) -> tuple[int, int, int]:
        """Return the line height, the title height and the information height."""
        line = self._font.metrics("linespace") + 1
        view = self.view
        title = line + 2 if view.title or view.checkboxes else 0
        return line, title, line * _INFO_LINES if view.info else 0

    def arrange(self) -> None:
        """Work out where every tile goes."""
        if not self.view.thumbnails:
            return
        tree, size = self.window.extra_list, self.view.size
        line, title, info = self._lines()
        width, height = size + 2 * _PAD, size + 2 * _PAD + title + info
        available = max(self.canvas.winfo_width(), width)
        columns = max(1, available // (width + _PAD))
        self.cells = []
        y = 0

        def place(items: Sequence[str]) -> int:
            for number, item in enumerate(items):
                row, column = divmod(number, columns)
                self.cells.append(
                    _Cell(item, column * (width + _PAD), y + row * (height + _PAD), width, height)
                )
            return y + -(-len(items) // columns) * (height + _PAD)

        if self.view.group:
            for group in tree.get_children():
                self.cells.append(_Cell(group, 0, y, available, line + _PAD))
                y += line + 2 * _PAD
                if tree.item(group, "open"):
                    y = place(tree.get_children(group))
        else:
            y = place(tree.get_children())
        # Scrolling stops at whole steps. The extra step keeps the last row in reach.
        bottom = y + _STEP if y > self.canvas.winfo_height() else self.canvas.winfo_height()
        self.canvas.configure(scrollregion=(0, 0, available, bottom))
        self.redraw()

    def redraw(self) -> None:
        if self.view.thumbnails:
            self._after("draw", 0, self._draw)

    def _scrolled(self, first: float, last: float) -> None:
        self.scroll.set(first, last)
        # Tk also calls this when only a color changes.
        if (first, last) != self._scroll_place:
            self._scroll_place = (first, last)
            self.redraw()

    def _draw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        if not canvas.winfo_ismapped():
            return
        # The text pane follows the desktop theme.
        self.back, self.ink = (
            str(self.window.extra_details.cget(key)) for key in ("background", "foreground")
        )
        style = ttk.Style(canvas)
        self.accent = str(style.lookup("Treeview", "background", ("selected",)) or "#234f78")
        self.accent_ink = str(style.lookup("Treeview", "foreground", ("selected",)) or "white")
        canvas.configure(background=self.back)
        top = canvas.canvasy(0)
        bottom = top + canvas.winfo_height()
        visible = [cell for cell in self.cells if cell.y + cell.height > top and cell.y < bottom]
        chosen = set(self.window.selected_extras())
        focus = self.window.extra_list.focus() if canvas.focus_get() is canvas else ""
        wanted = []
        for cell in visible:
            index = item_index(cell.item)
            if index is None:
                self._draw_group(cell)
            elif index < len(self.rows):
                self._draw_tile(cell, index, index in chosen)
                if index not in self.photos:
                    wanted.append(index)
            if cell.item == focus:
                canvas.create_rectangle(
                    *(cell.x + 1, cell.y + 1, cell.x + cell.width - 2, cell.y + cell.height - 2),
                    outline=self.ink,
                    dash=(2, 2),
                )
        if len(self.photos) > _PHOTO_LIMIT:
            keep = {item_index(cell.item) for cell in visible}
            self.photos = {key: photo for key, photo in self.photos.items() if key in keep}
        self._queue = list(dict.fromkeys(wanted))
        if self._queue:
            self._after("load", 1, self._load_next)

    def _load_next(self) -> None:
        """Load one picture, then let the window handle other events."""
        if not self._queue or self.movie is None or not self.canvas.winfo_ismapped():
            return
        index = self._queue.pop(0)
        if index < len(self.rows) and index not in self.photos:
            size = self.view.size
            picture = extra_picture(self.movie, self.rows[index])
            tile = self._cache.get(picture, self.window.path, size, size)
            self.photos[index] = None if tile is None else _tk_photo(tile, master=self.canvas)
            for cell in self.cells:
                if item_index(cell.item) == index:
                    self.canvas.delete(f"picture-{cell.item}")
                    self._draw_picture(cell, index, index in self.window.selected_extras())
        if self._queue:
            self._after("load", 1, self._load_next)

    def _fit(self, text: str, width: int) -> str:
        """Shorten a line of text to a width in pixels."""
        text = " ".join(text[:300].split())
        if self._font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if self._font.measure(text[:middle] + "…") <= width:
                low = middle
            else:
                high = middle - 1
        return text[:low] + "…"

    def _draw_group(self, cell: _Cell) -> None:
        tree, canvas = self.window.extra_list, self.canvas
        middle = cell.y + cell.height // 2
        arrow = "▾" if tree.item(cell.item, "open") else "▸"
        canvas.create_text(_PAD, middle, text=arrow, anchor="w", fill=self.ink, font=self._font)
        label = self._fit(str(tree.set(cell.item, "title")), cell.width - _ARROW_WIDTH - 40)
        canvas.create_text(
            _ARROW_WIDTH, middle, text=label, anchor="w", fill=self.ink, font=self._font
        )
        start = _ARROW_WIDTH + self._font.measure(label) + 8
        if start < cell.width - 8:
            canvas.create_line(start, middle, cell.width - 8, middle, fill="#8b98a5")

    def _info(self, row: SupplementaryRow) -> list[str]:
        window = self.window
        facts = (("Category", row.category), ("Tag", row.tag), ("URL", row.url))
        lines = [f"{local(window, label)}: {value}" for label, value in facts if value.strip()]
        lines += [text for text in (row.description, row.comments) if text.strip()]
        return lines[:_INFO_LINES]

    def _draw_tile(self, cell: _Cell, index: int, chosen: bool) -> None:
        canvas, view, row = self.canvas, self.view, self.rows[index]
        ink = self.accent_ink if chosen else self.ink
        canvas.create_rectangle(
            *(cell.x, cell.y, cell.x + cell.width - 1, cell.y + cell.height - 1),
            fill=self.accent if chosen else self.back,
            outline="#8b98a5" if view.borders else self.accent if chosen else self.back,
        )
        self._draw_picture(cell, index, chosen)
        line, title, info = self._lines()
        y, x, right = cell.y + view.size + 2 * _PAD, cell.x + _PAD, cell.x + cell.width - _PAD
        if title:
            if view.checkboxes:
                box = "☑" if row.checked else "☐"
                canvas.create_text(x, y, text=box, anchor="nw", fill=ink, font=self._font)
                x += 20
            if view.title:
                text = row.title or local(self.window, "Untitled")
                if view.number_with_title:
                    text = f"{index + 1}. {text}"
                canvas.create_text(
                    x, y, text=self._fit(text, right - x), anchor="nw", fill=ink, font=self._font
                )
        if info:
            lines = self._info(row)
            text = "\n".join(self._fit(item, cell.width - 2 * _PAD) for item in lines)
            canvas.create_text(
                cell.x + _PAD, y + title, text=text, anchor="nw", fill=ink, font=self._font
            )

    def _draw_picture(self, cell: _Cell, index: int, chosen: bool) -> None:
        canvas, size, row = self.canvas, self.view.size, self.rows[index]
        tag, photo = f"picture-{cell.item}", self.photos.get(index)
        x, y = cell.x + _PAD, cell.y + _PAD
        if photo is not None:
            canvas.create_image(x, y, image=photo, anchor="nw", tags=tag)
            return
        ink = self.accent_ink if chosen else self.ink
        assert self.movie is not None
        extras = extra_picture(self.movie, row).extras
        has_picture = bool(row.picture or extras.get("native_picture_base64"))
        if self.view.info_without_picture and not has_picture:
            lines = "\n".join(self._fit(text, size) for text in self._info(row))
            canvas.create_text(x, y, text=lines, anchor="nw", fill=ink, font=self._font, tags=tag)
            return
        canvas.create_rectangle(x, y, x + size, y + size, outline="#8b98a5", dash=(3, 3), tags=tag)
        text = "No picture" if not has_picture else "Loading…"
        if has_picture and index in self.photos:
            text = "Picture not available"
        canvas.create_text(
            *(x + size // 2, y + size // 2),
            text=local(self.window, text),
            width=size - 8,
            justify="center",
            fill=ink,
            font=self._font,
            tags=tag,
        )

    # Mouse and keyboard

    def _bind(self) -> None:
        canvas = self.canvas
        canvas.bind("<Configure>", lambda _event: self.arrange())
        canvas.bind("<Map>", lambda _event: self.arrange())
        canvas.bind("<<ThemeChanged>>", lambda _event: self.redraw())
        for event in ("<FocusIn>", "<FocusOut>"):
            canvas.bind(event, lambda _event: self.redraw())
        canvas.bind("<Destroy>", lambda _event: self._stop())
        canvas.bind("<Button-1>", self._clicked)
        canvas.bind("<Double-Button-1>", self._double_clicked)
        canvas.bind("<MouseWheel>", self._wheel)
        if sys.platform.startswith("linux"):
            canvas.bind("<Button-4>", lambda _event: canvas.yview_scroll(-1, "units"))
            canvas.bind("<Button-5>", lambda _event: canvas.yview_scroll(1, "units"))
        canvas.configure(yscrollincrement=_STEP)
        for key in ("Left", "Right", "Up", "Down", "Home", "End"):
            canvas.bind(f"<{key}>", functools.partial(self._key, key, False))
            canvas.bind(f"<Shift-{key}>", functools.partial(self._key, key, True))
        canvas.bind("<Prior>", lambda _event: canvas.yview_scroll(-1, "pages"))
        canvas.bind("<Next>", lambda _event: canvas.yview_scroll(1, "pages"))

    def _wheel(self, event: tk.Event) -> str:
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def _after(self, name: str, delay: int, call: object) -> None:
        """Run *call* later. A newer request with the same name replaces it."""
        if name in self._jobs:
            self.canvas.after_cancel(self._jobs[name])

        def run() -> None:
            del self._jobs[name]
            call()  # type: ignore[operator]

        self._jobs[name] = self.canvas.after(delay, run)

    def _stop(self) -> None:
        for job in self._jobs.values():
            self.canvas.after_cancel(job)
        self._jobs.clear()

    def item_at(self, event: tk.Event) -> _Cell | None:
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        return next((cell for cell in self.cells if cell.holds(x, y)), None)

    def _on_box(self, cell: _Cell, event: tk.Event) -> bool:
        x, y = self.canvas.canvasx(event.x) - cell.x, self.canvas.canvasy(event.y) - cell.y
        top = self.view.size + 2 * _PAD
        return (
            self.view.checkboxes
            and item_index(cell.item) is not None
            and x < _PAD + 18
            and top <= y < top + self._lines()[1]
        )

    def _clicked(self, event: tk.Event) -> str:
        self.canvas.focus_set()
        tree, cell = self.window.extra_list, self.item_at(event)
        shift, control = int(event.state) & 1, int(event.state) & (0x4 | 0x8 * _MAC)
        if cell is None:
            if not (shift or control):
                tree.selection_set(())
            return "break"
        index = item_index(cell.item)
        if index is None:
            tree.focus(cell.item)
            if event.x < _ARROW_WIDTH:
                opened = not tree.item(cell.item, "open")
                tree.item(cell.item, open=opened)
                remember_group(self.window, opened)
            else:
                select_groups(self.window, [cell.item], add=bool(control))
        elif self._on_box(cell, event):
            self.window.check_extra(index)
        elif shift:
            self._select_range(cell.item)
        elif control:
            tree.selection_toggle(cell.item)
            tree.focus(cell.item)
            self.anchor = cell.item
        else:
            self._select(cell.item)
        return "break"

    def _double_clicked(self, event: tk.Event) -> str:
        cell = self.item_at(event)
        if cell is not None and item_index(cell.item) is not None:
            if not self._on_box(cell, event):
                self.window.edit_extra()
            else:
                self._clicked(event)
        return "break"

    def _select(self, item: str) -> None:
        self.anchor = item
        self.window.extra_list.selection_set(item)
        self.window.extra_list.focus(item)

    def _select_range(self, item: str) -> None:
        items = [cell.item for cell in self.cells if item_index(cell.item) is not None]
        start = items.index(self.anchor) if self.anchor in items else 0
        end = items.index(item)
        self.window.extra_list.selection_set(items[min(start, end) : max(start, end) + 1])
        self.window.extra_list.focus(item)

    def _key(self, key: str, extend: bool, _event: tk.Event) -> str:
        cells = [cell for cell in self.cells if item_index(cell.item) is not None]
        if not cells:
            return "break"
        focus = self.window.extra_list.focus()
        place = next((i for i, cell in enumerate(cells) if cell.item == focus), None)
        if place is None or key == "Home":
            target = 0
        elif key == "End":
            target = len(cells) - 1
        elif key in {"Left", "Right"}:
            target = max(0, min(len(cells) - 1, place + (1 if key == "Right" else -1)))
        else:
            here = cells[place]
            rows = {cell.y for cell in cells if (cell.y > here.y) == (key == "Down")} - {here.y}
            target = place
            if rows:
                y = min(rows) if key == "Down" else max(rows)
                line = [i for i, cell in enumerate(cells) if cell.y == y]
                target = min(line, key=lambda i: abs(cells[i].x - here.x))
        item = cells[target].item
        if extend:
            self._select_range(item)
        else:
            self._select(item)
        self.reveal(item)
        return "break"

    def reveal(self, item: str) -> None:
        """Scroll until a tile is visible."""
        cell = next((cell for cell in self.cells if cell.item == item), None)
        if cell is None or not self.canvas.winfo_ismapped():
            return
        height = self.canvas.winfo_height()
        total = max(float(str(self.canvas.cget("scrollregion")).split()[3]), 1.0)
        top = self.canvas.canvasy(0)
        if cell.y < top or cell.height > height:
            self.canvas.yview_moveto(cell.y / total)
        elif cell.y + cell.height > top + height:
            self.canvas.yview_moveto(max(0.0, cell.y + cell.height - height + _STEP - 1) / total)


_MAC = int(sys.platform == "darwin")

_BOXES = {
    "Thumbnails": {
        "title": "Show the title",
        "info": "Show information under the picture",
        "number_with_title": "Show the Extra number with the title",
        "info_without_picture": "Show information in place of a missing picture",
        "borders": "Show borders around thumbnails",
    },
    "List and thumbnails": {"checkboxes": "Show check boxes"},
    "Groups": {
        "group_count": "Show the number of Extras in each group",
        "group_expand": "Open groups at first",
        "groups_by_count": "Sort groups by size",
        "empty_last": "Put Extras without a value last",
        "group_multi": "Split categories into several groups",
        "strip_parentheses": "Leave out text between parentheses when splitting",
    },
}


class ExtrasDisplay:
    """The window for the display and group settings."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        view = window._preferences.extras_view
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Extras Display"))
        dialog.transient(window.winfo_toplevel())
        self.values: dict[str, tk.BooleanVar] = {}
        boxes = []
        for legend, labels in _BOXES.items():
            frame = ttk.LabelFrame(dialog, text=local(window, legend))
            frame.pack(fill="x", padx=12, pady=(8, 0))
            for key, label in labels.items():
                self.values[key] = tk.BooleanVar(dialog, value=getattr(view, key))
                box = ttk.Checkbutton(frame, text=local(window, label), variable=self.values[key])
                box.pack(anchor="w", padx=8, pady=1)
                boxes.append(box)
        line = ttk.Frame(frame)
        line.pack(anchor="w", padx=8, pady=4)
        ttk.Label(line, text=local(window, "Separator between categories")).pack(side="left")
        self.separator = ttk.Combobox(line, values=SEPARATORS, state="readonly", width=4)
        self.separator.set(view.separator)
        self.separator.pack(side="left", padx=6)
        buttons = ttk.Frame(dialog)
        buttons.pack(anchor="e", padx=12, pady=12)
        for text, command in (("Cancel", dialog.destroy), ("Apply", self.apply)):
            ttk.Button(buttons, text=local(window, text), command=command).pack(
                side="left", padx=(4, 0)
            )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: self.apply())
        make_modal(dialog, focus=boxes[0])

    def apply(self) -> None:
        changes: dict[str, object] = {key: value.get() for key, value in self.values.items()}
        change_extras_view(self.window, separator=self.separator.get(), **changes)
        self.dialog.destroy()
