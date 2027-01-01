"""The movie list as thumbnails: pages, group headings, check boxes and size."""

from __future__ import annotations

import functools
import sys
import tkinter as tk
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from tkinter import ttk
from typing import TYPE_CHECKING

from PIL import Image, ImageTk

from .desktop_options import MAX_THUMBNAIL, MIN_THUMBNAIL
from .gui_common import _tk_photo
from .gui_layout import _wrap_toolbar
from .gui_movie_table import Section
from .model import Movie
from .presentation import COLOR_TAGS
from .rescan import ThumbnailCache
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

THUMBNAIL_WIDTHS = {"Small": 80, "Medium": 120, "Large": 160}
PAGE_MOVIES = 24
PAGE_HEADINGS = 40
_EMPTY = "#dce6ef"
_CHOSEN = "#1b5fa8"
_PHOTO_LIMIT = 120
_Photo = ImageTk.PhotoImage | tk.PhotoImage


def thumbnail_pages(
    sections: Iterable[Section], movies: int = PAGE_MOVIES, headings: int = PAGE_HEADINGS
) -> list[list[str]]:
    """Split the list into pages of rows and headings.

    A group that goes on repeats its heading on the next page. The rows of closed groups are
    left out, so many closed groups also fill a page.
    """
    pages: list[list[str]] = [[]]
    shown = titles = 0
    for section in sections:
        if section.heading:
            if shown >= movies or titles >= headings:
                pages.append([])
                shown = titles = 0
            pages[-1].append(section.heading)
            titles += 1
        if not section.opened:
            continue
        for row in section.rows:
            if shown >= movies:
                pages.append([section.heading] if section.heading else [])
                shown, titles = 0, int(bool(section.heading))
            pages[-1].append(row)
            shown += 1
    return pages


@dataclass
class ThumbnailState:
    """What the current page shows."""

    entries: list[str] = field(default_factory=list)
    frames: dict[str, tk.Widget] = field(default_factory=dict)
    # Every widget that can have the focus, by row or heading.
    targets: dict[str, tk.Button] = field(default_factory=dict)
    places: dict[str, tuple[int, int]] = field(default_factory=dict)
    # The photos by row and size, with the picture and tile that they were made from.
    photos: dict[tuple[str, int], tuple[tuple[str, object], Image.Image | None, _Photo | None]] = (
        field(default_factory=dict)
    )
    checks: dict[str, tk.BooleanVar] = field(default_factory=dict)
    waiting: list[str] = field(default_factory=list)
    blanks: dict[int, _Photo] = field(default_factory=dict)
    pages: int = 1
    anchor: str = ""
    jobs: dict[str, str] = field(default_factory=dict)


def _build_thumbnails(self: CatalogWindow, table_frame: ttk.Frame) -> None:
    self.thumbnail_view = ttk.Frame(table_frame)
    self.thumbnail_view.columnconfigure(0, weight=1)
    self.thumbnail_view.rowconfigure(0, weight=1)
    self.thumbnail_canvas = canvas = tk.Canvas(
        self.thumbnail_view, highlightthickness=0, takefocus=True
    )
    canvas.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(self.thumbnail_view, orient="vertical", command=canvas.yview)
    scroll.grid(row=0, column=1, sticky="ns")

    def scrolled(first: float, last: float) -> None:
        scroll.set(first, last)
        _load_soon(self)

    canvas.configure(yscrollcommand=scrolled)
    self.thumbnail_tiles = ttk.Frame(canvas)
    self._thumbnail_window = canvas.create_window(0, 0, window=self.thumbnail_tiles, anchor="nw")
    self.thumbnail_tiles.bind(
        "<Configure>",
        lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.bind("<Configure>", lambda _event: _reflow(self))
    canvas.bind("<Destroy>", lambda _event: _stop(self))
    _bind_scrolling(self, canvas)
    _bind_moves(self, canvas, "")
    self._thumbnail_page = 0
    self._thumbnail_buttons = {}
    self._thumbnail_cache = ThumbnailCache()
    self._thumbnail_state = ThumbnailState()
    self._build_thumbnail_bar()


def _build_thumbnail_bar(self: CatalogWindow) -> None:
    """Add the page buttons, the size and what each thumbnail shows."""
    options = self._preferences.options
    bar = ttk.Frame(self.thumbnail_view)
    bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=4)
    self.thumbnail_previous = ttk.Button(
        bar, text=local(self, "Previous page"), command=lambda: self._thumbnail_step(-1)
    )
    self.thumbnail_count = ttk.Label(bar)
    self.thumbnail_next = ttk.Button(
        bar, text=local(self, "Next page"), command=lambda: self._thumbnail_step(1)
    )
    size = ttk.Frame(bar)
    ttk.Label(size, text=local(self, "Size")).pack(side="left", padx=(0, 4))
    self.thumbnail_size = tk.IntVar(self, value=thumbnail_width(self))
    self.thumbnail_scale = ttk.Scale(
        size,
        from_=MIN_THUMBNAIL,
        to=MAX_THUMBNAIL,
        variable=self.thumbnail_size,
        length=110,
        # Save once the slider rests.
        command=lambda _value: _after(self, "size", 200, lambda: _save_size(self)),
    )
    self.thumbnail_scale.pack(side="left")
    controls: list[tk.Widget] = [
        self.thumbnail_previous,
        self.thumbnail_count,
        self.thumbnail_next,
        size,
    ]
    self.thumbnail_boxes = {}
    for name, label in (("thumbnail_titles", "Titles"), ("thumbnail_checks", "Check boxes")):
        value = tk.BooleanVar(self, value=getattr(options, name))
        self.thumbnail_boxes[name] = value
        controls.append(
            ttk.Checkbutton(
                bar,
                text=local(self, label),
                variable=value,
                command=functools.partial(_show_option, self, name),
            )
        )
    self._reflow_thumbnail_bar = _wrap_toolbar(bar, controls)


def thumbnail_width(window: CatalogWindow) -> int:
    chosen = window._preferences.options.thumbnail_width
    if chosen:
        return max(MIN_THUMBNAIL, chosen)
    return THUMBNAIL_WIDTHS[window._preferences.thumbnail_size]


def _save_size(self: CatalogWindow) -> None:
    width = max(MIN_THUMBNAIL, min(MAX_THUMBNAIL, self.thumbnail_size.get()))
    if width != thumbnail_width(self):
        self._set_options(thumbnail_width=width)
        self._render_thumbnails(follow_selection=False)


def _show_option(self: CatalogWindow, name: str) -> None:
    self._set_options(**{name: self.thumbnail_boxes[name].get()})
    self._render_thumbnails(follow_selection=False)


# Pages


def _thumbnail_step(self: CatalogWindow, delta: int) -> None:
    self._thumbnail_page += delta
    self._render_thumbnails(follow_selection=False)


def _page_of(self: CatalogWindow, pages: Sequence[Sequence[str]], row: str) -> int | None:
    """Return the page of a row, or that of its closed heading."""
    for wanted in (row, self.table.heading_of(row)):
        for index, page in enumerate(pages):
            if wanted and wanted in page:
                return index
    return None


def _render_thumbnails(
    self: CatalogWindow, *, follow_selection: bool = True, show: str = ""
) -> None:
    """Build the page. *show* is a row or heading that must be on it."""
    state = self._thumbnail_state
    pages = thumbnail_pages(self.table.sections())
    selection = self.table.selection()
    if follow_selection and not show and selection:
        focus = self.table.focus()
        show = self.table.row_of(focus if focus in selection else selection[0])
    if show and (page := _page_of(self, pages, show)) is not None:
        self._thumbnail_page = page
    self._thumbnail_page = max(0, min(self._thumbnail_page, len(pages) - 1))
    state.pages = len(pages)
    entries = pages[self._thumbnail_page]
    self.thumbnail_count.configure(
        text=local(self, "Page {page} of {pages}").format(
            page=self._thumbnail_page + 1, pages=len(pages)
        )
        if entries
        else local(self, "No movies to display")
    )
    last = self._thumbnail_page + 1 >= len(pages)
    self.thumbnail_previous.configure(state="normal" if self._thumbnail_page else "disabled")
    self.thumbnail_next.configure(state="disabled" if last else "normal")
    self.thumbnail_size.set(thumbnail_width(self))
    self._reflow_thumbnail_bar()

    same_page = bool(entries) and entries[0] == next(iter(state.entries), "")
    scroll = self.thumbnail_canvas.yview()[0] if same_page else 0
    focused = _focused_entry(self)
    for frame in state.frames.values():
        frame.destroy()
    self._thumbnail_buttons.clear()
    state.entries, state.frames, state.targets = entries, {}, {}
    state.checks, state.waiting = {}, []
    for entry in entries:
        if heading := self.table.heading_text(entry):
            _add_heading(self, entry, heading)
        else:
            _add_tile(self, entry, selection)
    if len(state.photos) > _PHOTO_LIMIT:
        width = thumbnail_width(self)
        kept = {(entry, width) for entry in entries}
        state.photos = {key: item for key, item in state.photos.items() if key in kept}
    _reflow(self)
    self.thumbnail_canvas.yview_moveto(scroll)
    if focused is not None:
        target = state.targets.get(focused) or state.targets.get(show)
        (target or self.thumbnail_canvas).focus_set()
    _load_soon(self)


def _focused_entry(self: CatalogWindow) -> str | None:
    """Return the entry that has the focus, or None when it is elsewhere."""
    try:
        widget = self.focus_get()
    except KeyError:  # Tk does not know the list of an open combobox.
        return None
    return next(
        (key for key, item in self._thumbnail_state.targets.items() if item is widget), None
    )


def _add_heading(self: CatalogWindow, entry: str, text: str) -> None:
    state = self._thumbnail_state
    button = tk.Button(
        self.thumbnail_tiles,
        text=text,
        anchor="w",
        relief="flat",
        borderwidth=1,
        background="#e7edf2",
        foreground="#17212b",
        activebackground="#d5e0ea",
        activeforeground="#17212b",
        command=functools.partial(_toggle_group, self, entry),
    )
    # The movie list keys would act on the selected movies, so a heading gets none of them.
    button.bind("<Return>", functools.partial(_heading_key, self, entry))
    _bind_scrolling(self, button)
    _bind_moves(self, button, entry)
    state.frames[entry] = state.targets[entry] = button


def _add_tile(self: CatalogWindow, entry: str, selection: Sequence[str]) -> None:
    state, options = self._thumbnail_state, self._preferences.options
    number = entry.partition(":")[0]
    movie = self.service.catalog.get(int(number))
    width = thumbnail_width(self)
    frame = tk.Frame(self.thumbnail_tiles, highlightthickness=2)
    label = shown_title(movie)
    has_picture = _has_picture(movie)
    button = tk.Button(
        frame,
        text=label if has_picture else f"{label}\n{local(self, 'No poster')}",
        wraplength=width,
        command=functools.partial(_choose, self, entry),
    )
    color = movie.color_tag or 0
    if self._preferences.show_color_tags and 0 < color < len(COLOR_TAGS):
        name, tag_color = COLOR_TAGS[color]
        tint = self._color_tag_tint(tag_color)
        button.configure(
            text=f"{button.cget('text')}\n{local(self, name)}",
            background=tint,
            foreground="#17212b",
        )
        frame.configure(background=tint)
    _mark(button, frame, number in selection)
    _show_photo(self, entry, button, has_picture)
    button.pack()
    self._bind_results(button)
    for event in ("<Control-Button-1>", "<Control-space>"):
        button.bind(event, functools.partial(_toggle, self, entry))
    button.bind("<Shift-Button-1>", functools.partial(_extend, self, entry))
    button.bind("<Double-Button-1>", functools.partial(_edit, self, entry))
    _bind_scrolling(self, button)
    _bind_moves(self, button, entry)
    if options.thumbnail_checks:
        # The variable goes away with the state, not with this function.
        checked = state.checks[entry] = tk.BooleanVar(self, value=movie.checked)
        box = tk.Checkbutton(
            frame,
            text=local(self, "Checked"),
            variable=checked,
            # The Space key checks the movie that has the focus.
            takefocus=False,
            background=frame.cget("background"),
            state="normal" if self.service.is_writable else "disabled",
            command=functools.partial(_set_checked, self, number),
        )
        if frame.cget("background") != self.thumbnail_canvas.cget("background"):
            box.configure(foreground="#17212b", selectcolor="white")
        if self._preferences.tag_checkboxes:
            if 0 < color < len(COLOR_TAGS):
                box.configure(selectcolor=self._color_tag_tint(COLOR_TAGS[color][1]))
            box.bind("<Button-3>", lambda _: self.cycle_checkbox_color(int(number)))
        box.pack(anchor="w")
        _bind_scrolling(self, box)
    self._thumbnail_buttons[entry] = state.targets[entry] = button
    state.frames[entry] = frame


def _mark(button: tk.Button, frame: tk.Widget, chosen: bool) -> None:
    """Show whether a movie is selected."""
    relief = "sunken" if chosen else "raised"
    if str(button.cget("relief")) != relief:
        button["relief"] = relief
    frame["highlightbackground"] = _CHOSEN if chosen else frame.cget("background")


def _set_checked(self: CatalogWindow, number: str) -> None:
    movie = self.service.catalog.get(int(number))
    self._set_checked_movies([movie], not movie.checked)


def _thumbnail_button(self: CatalogWindow, number: str) -> tk.Button | None:
    """Return the tile of a movie. In several groups, the one that was used last comes first."""
    if not number:
        return None
    row = self.table.row_of(number)
    if row in self._thumbnail_buttons:
        return self._thumbnail_buttons[row]
    return next(
        (item for key, item in self._thumbnail_buttons.items() if key.partition(":")[0] == number),
        None,
    )


def show_movie(self: CatalogWindow, number: str) -> None:
    """Give the tile of a movie the focus, and scroll to it."""
    button = self._thumbnail_button(number)
    if button is not None:
        button.focus_set()
        reveal(self, next(key for key, item in self._thumbnail_buttons.items() if item is button))


def _sync_thumbnail_selection(self: CatalogWindow) -> None:
    selected = self.table.selection()
    focus = self.table.focus()
    active = focus if focus in selected else selected[0] if selected else ""
    if active and self._thumbnail_button(active) is None:
        row = self.table.row_of(active)
        if self.table.heading_of(row) not in self._thumbnail_state.entries or self.table.is_shown(
            row
        ):
            self._render_thumbnails()
            return
    chosen = set(selected)
    for entry, button in self._thumbnail_buttons.items():
        _mark(button, self._thumbnail_state.frames[entry], entry.partition(":")[0] in chosen)


# Layout


def _reflow(self: CatalogWindow) -> None:
    """Give every heading a line of its own, and fill the lines between with tiles."""
    state, width = self._thumbnail_state, self.thumbnail_canvas.winfo_width()
    columns = max(1, width // (thumbnail_width(self) + 30))
    self.thumbnail_canvas.itemconfigure(self._thumbnail_window, width=width)
    row = column = 0
    for entry in state.entries:
        frame = state.frames[entry]
        if entry not in self._thumbnail_buttons:
            row, column = row + bool(column), 0
            frame.grid(row=row, column=0, columnspan=columns, sticky="ew", padx=4, pady=(6, 2))
            state.places[entry] = (row, 0)
            row += 1
            continue
        frame.grid(row=row, column=column, columnspan=1, padx=4, pady=4, sticky="n")
        state.places[entry] = (row, column)
        row, column = (row + 1, 0) if column + 1 == columns else (row, column + 1)
    for index in range(max(columns, self.thumbnail_tiles.grid_size()[0])):
        self.thumbnail_tiles.columnconfigure(index, weight=0)
    if self._preferences.options.stretch_thumbnails:
        for index in range(columns):
            self.thumbnail_tiles.columnconfigure(index, weight=1)
    else:
        self.thumbnail_tiles.columnconfigure(columns, weight=1)
    for entry in state.entries:
        if entry not in self._thumbnail_buttons:
            state.frames[entry].grid_configure(columnspan=columns + 1)
    _load_soon(self)


def _bind_scrolling(self: CatalogWindow, widget: tk.Widget) -> None:
    def scroll(step: int) -> str:
        self.thumbnail_canvas.yview_scroll(step, "units")
        return "break"

    widget.bind("<MouseWheel>", lambda event: scroll(-1 if event.delta > 0 else 1))
    if sys.platform.startswith("linux"):
        widget.bind("<Button-4>", lambda _event: scroll(-1))
        widget.bind("<Button-5>", lambda _event: scroll(1))


def reveal(self: CatalogWindow, entry: str) -> None:
    """Scroll until a tile or heading is in view."""
    canvas, frame = self.thumbnail_canvas, self._thumbnail_state.frames.get(entry)
    if frame is None or not canvas.winfo_ismapped():
        return
    self.thumbnail_tiles.update_idletasks()
    top, height = canvas.canvasy(0), canvas.winfo_height()
    total = max(1, self.thumbnail_tiles.winfo_reqheight())
    y, bottom = frame.winfo_y(), frame.winfo_y() + frame.winfo_height()
    if y < top or frame.winfo_height() > height:
        canvas.yview_moveto(max(0, y - 4) / total)
    elif bottom > top + height:
        canvas.yview_moveto((bottom + 4 - height) / total)


# Mouse and keyboard


def _bind_moves(self: CatalogWindow, widget: tk.Widget, entry: str) -> None:
    for key in ("Left", "Right", "Up", "Down"):
        widget.bind(f"<{key}>", functools.partial(_move, self, entry, key, False))
        widget.bind(f"<Shift-{key}>", functools.partial(_move, self, entry, key, True))
    for key, step in (("Prior", -1), ("Next", 1)):
        widget.bind(f"<{key}>", functools.partial(_turn, self, step))
    if entry:
        widget.bind("<<TraverseIn>>", lambda _event: reveal(self, entry))


def _turn(self: CatalogWindow, step: int, _event: tk.Event) -> str:
    if 0 <= self._thumbnail_page + step < self._thumbnail_state.pages:
        self._thumbnail_step(step)
        _go_to(self, self._thumbnail_state.entries[0])
    return "break"


def _move(self: CatalogWindow, entry: str, key: str, extend: bool, _event: tk.Event) -> str:
    """Move the focus one tile or line. At an edge, go to the next page."""
    state = self._thumbnail_state
    entries, places = state.entries, state.places
    if not entries:
        return "break"
    step = 1 if key in {"Right", "Down"} else -1
    if entry not in entries:
        _go_to(self, entries[0], extend=extend)
        return "break"
    here = entries.index(entry)
    target: str | None = None
    if key in {"Left", "Right"}:
        if self.table.heading_text(entry):
            if self.table.is_open(entry) != (key == "Right"):
                _toggle_group(self, entry)
                return "break"
        if 0 <= here + step < len(entries):
            target = entries[here + step]
    else:
        row, column = places[entry]
        lines = {places[item][0] for item in entries if (places[item][0] - row) * step > 0}
        if lines:
            line = min(lines, key=lambda item: abs(item - row))
            target = min(
                (item for item in entries if places[item][0] == line),
                key=lambda item: abs(places[item][1] - column),
            )
    if target is None and 0 <= self._thumbnail_page + step < state.pages:
        self._thumbnail_step(step)
        target = state.entries[0 if step > 0 else -1]
    if target is not None:
        _go_to(self, target, extend=extend)
    return "break"


def _go_to(self: CatalogWindow, entry: str, *, extend: bool = False) -> None:
    if entry in self._thumbnail_buttons:
        if extend:
            _extend(self, entry)
        else:
            _choose(self, entry)
    elif (heading := self._thumbnail_state.targets.get(entry)) is not None:
        heading.focus_set()
    reveal(self, entry)


def _after_choice(self: CatalogWindow, entry: str) -> str:
    self.table.focus(entry)
    self._thumbnail_buttons[entry].focus_set()
    self.selection_changed()
    return "break"


def _choose(self: CatalogWindow, entry: str) -> None:
    self._thumbnail_state.anchor = entry
    self.table.selection_set(entry)
    _after_choice(self, entry)


def _toggle(self: CatalogWindow, entry: str, _event: tk.Event) -> str:
    self._thumbnail_state.anchor = entry
    self.table.selection_toggle(entry)
    return _after_choice(self, entry)


def _extend(self: CatalogWindow, entry: str, _event: tk.Event | None = None) -> str:
    """Select everything between the last chosen tile and this one."""
    rows = [row for section in self.table.sections() if section.opened for row in section.rows]
    anchor = self._thumbnail_state.anchor
    start = rows.index(anchor) if anchor in rows else rows.index(entry)
    end = rows.index(entry)
    self.table.selection_set(rows[min(start, end) : max(start, end) + 1])
    return _after_choice(self, entry)


def _edit(self: CatalogWindow, entry: str, _event: tk.Event) -> str:
    _choose(self, entry)
    if self.service.is_writable or self._preferences.options.double_click != "edit":
        self._double_click()
    return "break"


def _toggle_group(self: CatalogWindow, entry: str) -> None:
    """Open or close a group. Its heading keeps the focus."""
    self.table.toggle_heading(entry)
    self._render_thumbnails(show=entry)
    if (heading := self._thumbnail_state.targets.get(entry)) is not None:
        heading.focus_set()
        reveal(self, entry)
    self.selection_changed()


def _heading_key(self: CatalogWindow, entry: str, _event: tk.Event) -> str:
    _toggle_group(self, entry)
    return "break"


# Pictures


def _has_picture(movie: Movie) -> bool:
    return bool(movie.picture or movie.extras.get("native_picture_base64"))


def _blank(self: CatalogWindow, width: int) -> _Photo:
    state = self._thumbnail_state
    if width not in state.blanks:
        image = Image.new("RGB", (width, width * 3 // 2), _EMPTY)
        state.blanks = {width: _tk_photo(image, master=self)}
    return state.blanks[width]


def _show_photo(self: CatalogWindow, entry: str, button: tk.Button, has_picture: bool) -> None:
    """Show a picture that is loaded, or an empty one until it is."""
    state, width = self._thumbnail_state, thumbnail_width(self)
    movie = self.service.catalog.get(int(entry.partition(":")[0]))
    source = (movie.picture, movie.extras.get("native_picture_base64"))
    known = state.photos.get((entry, width))
    photo = known[2] if known and known[0] == source else None
    found = has_picture and not (known and known[0] == source and known[2] is None)
    # A movie without a picture always shows its title, because nothing else tells it apart.
    compound = "top"
    if not self._preferences.options.thumbnail_titles:
        compound = "none" if found else "center"
    button["image"] = photo or _blank(self, width)
    button["compound"] = compound
    if has_picture:
        state.waiting.append(entry)


def _load_soon(self: CatalogWindow) -> None:
    if self._thumbnail_state.waiting:
        _after(self, "load", 1, functools.partial(_load_next, self))


def _load_next(self: CatalogWindow) -> None:
    """Load one picture near the visible part, then let the window handle other events."""
    state, canvas = self._thumbnail_state, self.thumbnail_canvas
    if not state.waiting or not canvas.winfo_ismapped():
        return
    top, height = canvas.canvasy(0), canvas.winfo_height()
    for entry in state.waiting:
        frame = state.frames[entry]
        if frame.winfo_y() < top + height and frame.winfo_y() + frame.winfo_height() > top:
            break
    else:
        return
    state.waiting.remove(entry)
    width = thumbnail_width(self)
    movie = self.service.catalog.get(int(entry.partition(":")[0]))
    source = (movie.picture, movie.extras.get("native_picture_base64"))
    tile = self._thumbnail_cache.get(movie, self.service.path, width, width * 3 // 2)
    known = state.photos.get((entry, width))
    if known is None or known[0] != source or known[1] is not tile:
        photo = None if tile is None else _tk_photo(tile, master=self)
        state.photos[entry, width] = (source, tile, photo)
        button = self._thumbnail_buttons[entry]
        button["image"] = photo or _blank(self, width)
        if photo is None:
            title = shown_title(movie)
            text = str(button.cget("text"))
            missing = f"{title}\n{local(self, 'No poster')}"
            if not text.startswith(missing):
                button.configure(text=missing + text.removeprefix(title))
            if not self._preferences.options.thumbnail_titles:
                button.configure(compound="center")
    _load_soon(self)


def _after(self: CatalogWindow, name: str, delay: int, call: object) -> None:
    """Run *call* later. A newer request with the same name replaces it."""
    jobs, canvas = self._thumbnail_state.jobs, self.thumbnail_canvas
    if name in jobs:
        canvas.after_cancel(jobs[name])

    def run() -> None:
        del jobs[name]
        call()  # type: ignore[operator]

    jobs[name] = canvas.after(delay, run)


def _stop(self: CatalogWindow) -> None:
    jobs = self._thumbnail_state.jobs
    for job in jobs.values():
        self.thumbnail_canvas.after_cancel(job)
    jobs.clear()
