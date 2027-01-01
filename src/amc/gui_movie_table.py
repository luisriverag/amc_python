"""The movie list, with headings for groups."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from tkinter import ttk
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .gui import CatalogWindow


def track_rows(table: ttk.Treeview, window: CatalogWindow) -> None:
    """Underline the row under the pointer without changing focus or selection."""
    underlined = None
    source = None
    current = ""

    def move(event: tk.Event) -> None:
        nonlocal current, underlined, source
        row = ""
        if event.type == tk.EventType.Motion and window._preferences.options.hot_track:
            # Work with the actual Tk rows, including separate copies in different groups.
            row = ttk.Treeview.identify_row(table, event.y)
        if current == row and (not row or table.tag_has("hot-track", row)):
            return
        if current and table.exists(current):
            tags = ttk.Treeview.item(table, current, "tags")
            ttk.Treeview.item(table, current, tags=tuple(t for t in tags if t != "hot-track"))
        current = row
        if row:
            if source is not window._grid_font:
                source = window._grid_font
                underlined = source.copy()
                underlined.configure(underline=True)
                table.tag_configure("hot-track", font=underlined)
            tags = ttk.Treeview.item(table, row, "tags")
            ttk.Treeview.item(table, row, tags=(*tags, "hot-track"))

    table.bind("<Motion>", move, add="+")
    table.bind("<Leave>", move, add="+")
    table.bind("<Unmap>", move, add="+")


@dataclass(frozen=True)
class Heading:
    """A group in the list, with the movie numbers below it."""

    key: str
    text: str
    rows: Sequence[str]


@dataclass(frozen=True)
class Section:
    """The rows below one heading. Without groups, the heading is empty."""

    heading: str
    opened: bool
    rows: Sequence[str]


class MovieTable(ttk.Treeview):
    """A list whose rows are movie numbers, whatever the grouping.

    A movie can be in several groups. Its first row has the movie number as its
    identifier, and later rows have ``number:position``. Everything below takes and
    returns movie numbers, and skips the headings, so other windows need no changes.
    """

    def __init__(self, master: tk.Misc, **options: Any) -> None:
        super().__init__(master, **options)
        # The rows after the first one, by movie number.
        self._flat: dict[str, tuple[tuple[object, ...], tuple[str, ...]]] = {}
        self._copies: dict[str, tuple[str, ...]] = {}
        self.tag_checkboxes = False
        self.check_colors: dict[int, str] = {}
        self.tagged_rows: dict[str, int] = {}
        self.markers: list[tk.Label] = []
        self.pending_colors = False
        self.bind("<Configure>", self.schedule_colors, add="+")
        self.bind("<B1-Motion>", self.schedule_colors, add="+")
        self._headings: dict[str, Heading] = {}
        self._near = ""  # The row that was used last, when a movie has several.
        self.bind("<<TreeviewOpen>>", lambda _event: self._mark_focused(True))
        self.bind("<<TreeviewClose>>", lambda _event: self._mark_focused(False))

    def watch_scroll(self, bar: ttk.Scrollbar) -> Callable[[float, float], None]:
        def scroll(first: float, last: float) -> None:
            bar.set(first, last)
            self.schedule_colors()

        return scroll

    def schedule_colors(self, _event: tk.Event | None = None) -> None:
        if not self.pending_colors and (self.tag_checkboxes or self.markers):
            self.pending_colors = True
            self.after_idle(self.paint_colors)

    def paint_colors(self) -> None:
        """Tk 8.6 has no cell tags. Tint only visible checked cells and forward mouse input."""
        self.pending_colors = False
        used = 0
        y = 0
        while self.tagged_rows and y < self.winfo_height():
            row = super().identify_row(y)
            box = super().bbox(row, "checked") if row else ()
            if not box:
                y += 6
                continue
            x, top, width, height = box
            y = max(y + 1, top + height + 1)
            color = self.check_colors.get(self.tagged_rows.get(self._number(row), 0))
            if not color or width < 12 or x < 0 or x >= self.winfo_width():
                continue
            if used == len(self.markers):
                mark = tk.Label(self, foreground="#17212b", anchor="w", padx=2, cursor="hand2")
                mark.bind("<Button-1>", self.forward_click)
                mark.bind("<Button-3>", self.forward_click)
                mark.bind("<MouseWheel>", self.forward_wheel)
                if self.tk.call("tk", "windowingsystem") == "x11":
                    mark.bind("<Button-4>", lambda _: self.yview_scroll(-1, "units"))
                    mark.bind("<Button-5>", lambda _: self.yview_scroll(1, "units"))
                self.markers.append(mark)
            mark = self.markers[used]
            mark.configure(text=self.set(row, "checked"), background=color)
            mark.place(x=x, y=top + 1, width=min(26, width - 1), height=height - 2)
            used += 1
        for mark in self.markers[used:]:
            mark.place_forget()

    def forward_click(self, event: tk.Event) -> None:
        self.event_generate(
            f"<ButtonPress-{event.num}>",
            x=event.x_root - self.winfo_rootx(),
            y=event.y_root - self.winfo_rooty(),
        )

    def forward_wheel(self, event: tk.Event) -> None:
        self.event_generate("<MouseWheel>", delta=event.delta)

    # Content

    def item(self, item: Any, option: Any = None, **kw: Any) -> Any:
        # A live editor preview may replace values between two refreshes.
        if "values" in kw or "tags" in kw:
            self._flat.pop(str(item), None)
        return super().item(item, option, **kw)

    def _show_flat(
        self,
        order: Iterable[str],
        row: Callable[[str], tuple[Sequence[object], tuple[str, ...]]],
        stripes: bool,
    ) -> None:
        """Keep existing Treeview items when sorting, filtering or editing a flat list."""
        numbers = tuple(order)
        previous = super().get_children()
        existing = set(previous)
        removed = existing.difference(numbers)
        if removed:
            self.delete(*removed)
            for number in removed:
                self._flat.pop(number, None)
        for index, number in enumerate(numbers):
            values, tags = row(number)
            if stripes and not tags and index % 2:
                tags = ("stripe",)
            current = (tuple(values), tags)
            if number not in existing:
                self.insert("", "end", iid=number, values=current[0], tags=tags)
            elif self._flat.get(number) != current:
                super().item(number, values=current[0], tags=tags)
            self._flat[number] = current
        if previous and numbers and numbers != previous:
            self.set_children("", *numbers)
        self._copies = dict.fromkeys(numbers, ())
        if self._near not in self._copies:
            self._near = ""

    def show_rows(
        self,
        order: Iterable[str],
        row: Callable[[str], tuple[Sequence[object], tuple[str, ...]]],
        headings: Sequence[Heading] | None = None,
        *,
        opened: bool = True,
        keep: bool = False,
        stripes: bool = False,
    ) -> None:
        """Replace the list. *row* returns the values and tags of a movie number.

        With *keep*, headings stay open or closed as they are.
        """
        self.schedule_colors()
        if headings is None and not self._headings:
            self._show_flat(order, row, stripes)
            return
        self._flat.clear()
        state = self.heading_states() if keep else {}
        chosen = self._headings.get(super().focus())
        near = super().focus() or self._near
        super().delete(*super().get_children())
        self._copies, self._headings = {}, {}
        count = 0

        def add(parent: str, number: str) -> None:
            nonlocal count
            values, tags = row(number)
            iid = number
            if (copies := self._copies.get(number)) is None:
                self._copies[number] = ()
            else:
                iid = f"{number}:{len(copies) + 2}"
                self._copies[number] = (*copies, iid)
            if stripes and not tags and count % 2:
                tags = ("stripe",)
            count += 1
            self.insert(parent, "end", iid=iid, values=list(values), tags=tags)

        if headings is None:
            for number in order:
                add("", number)
        else:
            column = self["columns"].index("title")
            for index, heading in enumerate(headings):
                iid = f"group:{index}"
                is_open = state.get(heading.key.casefold(), opened)
                blank = [""] * len(self["columns"])
                blank[column] = heading.text
                self.insert("", "end", iid=iid, values=blank, open=is_open, tags=("group",))
                self._headings[iid] = heading
                self._mark(iid, is_open)
                for number in heading.rows:
                    add(iid, number)
        self._near = near if super().exists(near) else ""
        if chosen is not None:
            for iid, heading in self._headings.items():
                if heading.key == chosen.key:
                    super().focus(iid)
                    super().selection_set(iid)

    def heading_states(self) -> dict[str, bool]:
        return {
            heading.key.casefold(): bool(super(MovieTable, self).item(iid, "open"))
            for iid, heading in self._headings.items()
        }

    def open_headings(self, opened: bool) -> None:
        for iid in self._headings:
            super().item(iid, open=opened)
            self._mark(iid, opened)

    def heading_at(self, y: int) -> str:
        row = super().identify_row(y)
        return row if row in self._headings else ""

    def toggle_heading(self, iid: str) -> None:
        opened = not super().item(iid, "open")
        super().item(iid, open=opened)
        self._mark(iid, opened)
        super().focus(iid)
        super().selection_set(iid)

    def sections(self) -> list[Section]:
        """Return the list as it is shown, with the rows of closed headings."""
        rows = super().get_children
        if not self._headings:
            return [Section("", True, rows())]
        return [Section(iid, self.is_open(iid), rows(iid)) for iid in self._headings]

    def is_open(self, iid: str) -> bool:
        return bool(super().item(iid, "open"))

    def heading_text(self, iid: str) -> str:
        """Return the text of a heading with its mark, or nothing for a movie."""
        return str(self.set(iid, "title")) if iid in self._headings else ""

    def heading_of(self, row: str) -> str:
        return self.parent(row) if super().exists(row) else ""

    def is_shown(self, row: str) -> bool:
        """Tell whether a row is not below a closed heading."""
        heading = self.heading_of(row)
        return not heading or self.is_open(heading)

    def group_rows(self) -> set[str]:
        """Return the movies in every group that has a selected row."""
        chosen = {iid if iid in self._headings else self.parent(iid) for iid in super().selection()}
        return {
            number
            for iid, heading in self._headings.items()
            if iid in chosen
            for number in heading.rows
        }

    def _mark(self, iid: str, opened: bool) -> None:
        if heading := self._headings.get(iid):
            self.set(iid, "title", f"{'▾' if opened else '▸'} {heading.text}")

    def _mark_focused(self, opened: bool) -> None:
        self._mark(super().focus(), opened)

    # Rows as movie numbers

    def _number(self, iid: str) -> str:
        return "" if iid in self._headings else iid.partition(":")[0]

    def row_of(self, number: object) -> str:
        """Return the row of a movie. The row in use wins over its first one."""
        text = str(number)
        return self._near if self._near in self._copies.get(text, ()) else text

    def get_children(self, item: str | int | None = None) -> tuple[str, ...]:
        """Return each movie once, also those below closed headings."""
        return super().get_children(item) if item else tuple(self._copies)

    def selection(self) -> tuple[str, ...]:
        numbers = (self._number(iid) for iid in super().selection())
        return tuple(dict.fromkeys(number for number in numbers if number))

    def _rows(self, items: tuple[Any, ...]) -> list[str]:
        if len(items) == 1 and isinstance(items[0], (tuple, list)):
            items = tuple(items[0])
        return [self.row_of(item) for item in items]

    def selection_set(self, *items: Any) -> None:
        super().selection_set(self._rows(items))

    def selection_add(self, *items: Any) -> None:
        super().selection_add(self._rows(items))

    def selection_remove(self, *items: Any) -> None:
        rows = []
        for row in self._rows(items):
            number = self._number(row)
            rows += [number, *self._copies[number]]
        super().selection_remove(rows)

    def selection_toggle(self, *items: Any) -> None:
        chosen = self.selection()
        for row in self._rows(items):
            number = self._number(row)
            self.selection_remove(number) if number in chosen else self.selection_add(number)

    def focus(self, item: Any = None) -> Any:
        if item is not None:
            return super().focus(self.row_of(item))
        row = super().focus()
        if row not in self._headings:
            self._near = row
        return self._number(row)

    def see(self, item: str | int) -> None:
        row = self.row_of(item)
        super().see(row)  # This also opens the heading.
        self._mark(self.parent(row), True)

    def bbox(self, item: str | int, column: Any = None) -> Any:  # type: ignore[override]
        return super().bbox(self.row_of(item), column)

    def identify_row(self, y: int) -> str:
        row = super().identify_row(y)
        if row in self._headings:
            return ""
        self._near = row or self._near
        return self._number(row)
