"""Extras list and editor."""

from __future__ import annotations

import base64
import functools
import io
import subprocess
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from PIL import Image, ImageGrab

from .gui_common import (
    _IMAGE_FILETYPES,
    _SERVICE_ERRORS,
    copy_png,
    make_modal,
    movie_web_url,
    open_with_default,
)
from .gui_extra_sort import sort_extras_dialog
from .gui_extra_view import (
    ExtraTiles,
    add_view_menus,
    fill_extra_list,
    item_index,
    remember_group,
    select_extra_group,
    update_view_menus,
)
from .gui_folders import pick
from .gui_picture_files import ask_storage
from .gui_suggestions import list_box, note_used_values
from .library_tools import picture_image
from .model import Movie
from .new_records import apply_extra_defaults
from .picture_tools import PictureCopies, picture_suffix, relative_link
from .suggestions import SUGGESTED_EXTRA_FIELDS
from .supplementary import (
    EXTRA_DETAILS,
    EXTRA_SORT_FIELDS,
    SupplementaryRow,
    copy_extras,
    extra_picture,
    extras_from_files,
    file_link,
    new_supplementary_row,
    paste_extras,
    remove_extras,
    reorder_extras,
    sorted_extras,
    store_extra_picture,
    supplementary_rows,
    update_extras,
)
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_EDITOR_FIELDS = {
    "title": "Title",
    "description": "Description",
    "picture": "Picture path",
    **{key: label for key, (_, label) in EXTRA_DETAILS.items()},
}
_LONG_FIELDS = {"description": 6, "comments": 3}


def _build_extras_tab(self: CatalogWindow) -> ttk.Frame:
    extra_tab = ttk.Frame(self.details_frame if self.classic else self.details_tabs)
    extra_tab.columnconfigure(0, weight=1)
    first = int(self.classic)
    extra_tab.rowconfigure(first, weight=1)
    extra_tab.rowconfigure(first + 1, weight=1)
    holder = ttk.Frame(extra_tab)
    holder.grid(row=first, column=0, sticky="nsew")
    columns = {"checked": ("☑", 32), "title": ("Title", 200), "category": ("Category", 100)}
    self.extra_list = ttk.Treeview(
        holder,
        columns=tuple(columns),
        show="headings",
        selectmode="extended",
        height=3,
        style="Catalog.Treeview",
    )
    for key, (label, width) in columns.items():
        self.extra_list.heading(key, text=local(self, label))
        self.extra_list.column(key, width=width, minwidth=24, stretch=key == "title")
    if self.classic:
        self.extra_list.column("title", width=82)
        self.extra_list.column("category", width=86)
    scroll = ttk.Scrollbar(holder, orient="vertical", command=self.extra_list.yview)
    self.extra_list.configure(yscrollcommand=scroll.set)
    self._extra_group_names = []
    self._extra_groups_open = {}
    self.extra_tiles = ExtraTiles(self, extra_tab, holder)
    self.extra_list.column("#0", width=24, minwidth=24, stretch=False)
    self.extra_list.bind("<<TreeviewOpen>>", functools.partial(remember_group, self, True))
    self.extra_list.bind("<<TreeviewClose>>", functools.partial(remember_group, self, False))
    scroll.pack(side="right", fill="y")
    self.extra_list.pack(side="left", fill="both", expand=True)
    self.extra_details = tk.Text(extra_tab, height=3, wrap="word", state="disabled")
    self.extra_details.grid(row=first + 1, column=0, sticky="nsew")
    self.extras_toolbar = ttk.Frame(extra_tab)
    self.extras_toolbar.grid(row=0 if self.classic else 2, column=0, sticky="ew")
    self._extra_movie_number = None
    self._extra_clipboard = []
    self._extra_clipboard_dir = self.path.resolve().parent

    self.extra_menu = _build_extra_menu(self)
    more = ttk.Menubutton(self.extras_toolbar, text=local(self, "More"), menu=self.extra_menu)
    self.add_extra_button = self._toolbar_button(
        self.extras_toolbar, "Add extra…", self.add_extra, "Add"
    )
    self.edit_extra_button = self._toolbar_button(
        self.extras_toolbar, "Edit extra…", self.edit_extra, "Edit"
    )
    self.remove_extra_button = self._toolbar_button(
        self.extras_toolbar, "Remove…", self.remove_extra, "Remove"
    )
    self.move_extra_up = self._toolbar_button(
        self.extras_toolbar, "Move up", lambda: self.move_extra(-1)
    )
    self.move_extra_down = self._toolbar_button(
        self.extras_toolbar, "Move down", lambda: self.move_extra(1)
    )
    from .gui_layout import _wrap_toolbar

    self._extra_tool_needs = []
    if self.classic:
        _classic_extras_toolbar(self, more)
    else:
        _wrap_toolbar(
            self.extras_toolbar,
            [
                self.add_extra_button,
                self.edit_extra_button,
                self.remove_extra_button,
                self.move_extra_up,
                self.move_extra_down,
                more,
            ],
        )
    self.extra_list.bind("<<TreeviewSelect>>", lambda _event: self._extra_selection_changed())
    self.extra_list.bind("<Double-1>", functools.partial(_open_clicked_extra, self))
    self.extra_list.bind("<Button-1>", functools.partial(_check_clicked_extra, self))
    menu_buttons = ("<Button-2>", "<Button-3>") if sys.platform == "darwin" else ("<Button-3>",)
    for widget in (self.extra_list, self.extra_tiles.canvas):
        widget.bind("<Return>", lambda _event: self.edit_extra())
        widget.bind("<Delete>", lambda _event: self.remove_extra())
        widget.bind("<space>", lambda _event: self.toggle_extras())
        widget.bind("<Control-a>", lambda _event: _select_extras(self, lambda _row: True))
        widget.bind("<Control-c>", lambda _event: self.copy_extra())
        widget.bind("<Control-v>", lambda _event: self.paste_extra())
        for button in menu_buttons:
            widget.bind(button, functools.partial(_show_extra_menu, self))
    self.extra_tiles.apply_view()
    return extra_tab


def _classic_extras_toolbar(self: CatalogWindow, more: ttk.Menubutton) -> None:
    """Keep the original order in the narrow dock. More always has all actions."""
    bar = self.extras_toolbar
    more.configure(width=-3)
    url = ttk.Menubutton(bar, text=local(self, "URL"), width=-3)
    menu = tk.Menu(url, tearoff=False, postcommand=functools.partial(_update_extra_menu, self))
    url.configure(menu=menu)
    for label, command, need in (
        ("Open Link", self.open_extra_link, "link"),
        ("Open Folder", self.open_extra_folder, "file"),
        ("Copy Link", self.copy_extra_link, "link"),
        ("Choose Linked File…", self.choose_extra_file, "write one"),
    ):
        menu.add_command(label=local(self, label), command=command)
        self._extra_menu_needs.append((menu, menu.index("end") or 0, need))

    def tool(label: str, action: Callable[[], object], icon: str, need: str) -> ttk.Button:
        button = self._toolbar_button(bar, local(self, label), action, icon)
        self._extra_tool_needs.append((button, need))
        return button

    self._extra_tool_needs.append((url, "one"))
    import_button = tool("Import Files…", self.import_extra_files, "Import", "write")
    controls: list[ttk.Button | ttk.Menubutton] = [
        import_button,
        self.add_extra_button,
        self.edit_extra_button,
        self.remove_extra_button,
        tool("View Picture...", self.view_extra_picture, "Show Picture", "picture"),
        url,
        tool("Copy Extras", self.copy_extra, "Copy Movies", "some"),
        tool("Paste Extras", self.paste_extra, "Paste Movies", "write clipboard"),
        tool("Renumber", functools.partial(sort_extras_dialog, self), "Renumber", "movie"),
        self.move_extra_up,
        self.move_extra_down,
    ]
    for control in controls:
        control.configure(width=-2)
        for key in ("<Enter>", "<FocusIn>"):
            control.bind(
                key, lambda event: self.status.configure(text=event.widget.cget("text")), add="+"
            )
        for key in ("<Leave>", "<FocusOut>"):
            control.bind(key, lambda event: self._update_counts(), add="+")

    for pane in (self.extra_list, self.extra_tiles.canvas):
        pane.bind("<Control-Shift-F7>", lambda event: import_button.invoke())

    separators = {index: ttk.Separator(bar, orient="vertical") for index in (4, 6, 8)}

    def arrange(event: tk.Event) -> None:
        room = event.width - more.winfo_reqwidth() - 2
        x = 0
        height = more.winfo_reqheight()
        for index, control in enumerate(controls):
            width = control.winfo_reqwidth()
            separator = separators.get(index)
            if separator:
                separator.place_forget()
                x += 8
            if x + width <= room:
                if separator:
                    separator.place(x=x - 5, y=2, height=height - 4)
                control.place(x=x, y=0)
                height = max(height, control.winfo_reqheight())
                x += width + 2
            else:
                control.place_forget()
                x = room + 1
        more.place(relx=1, anchor="ne")
        bar.configure(height=height)

    bar.bind("<Configure>", arrange)


def _build_extra_menu(self: CatalogWindow) -> tk.Menu:
    """List every Extras command. The entries' states are set when the menu opens."""
    menu = tk.Menu(self, tearoff=False)

    def add(label: str, command: Callable[[], object], needs: str, parent: tk.Menu = menu) -> None:
        parent.add_command(label=local(self, label), command=command)
        self._extra_menu_needs.append((parent, parent.index("end") or 0, needs))

    self._extra_menu_needs = []
    if self.classic:
        add("Import Files…", self.import_extra_files, "write")
        add("Add extra…", self.add_extra, "write")
        add("Edit extra…", self.edit_extra, "write some")
        add("Remove…", self.remove_extra, "write some")
        menu.add_separator()
        add("Move up", lambda: self.move_extra_up.invoke(), "up")
        add("Move down", lambda: self.move_extra_down.invoke(), "down")
        add("Renumber", functools.partial(sort_extras_dialog, self), "movie")
        menu.add_separator()
    add_view_menus(self, menu)
    menu.add_separator()
    if not self.classic:
        add("Edit extra…", self.edit_extra, "write some")
    add("Check", lambda: self.toggle_extras(True), "write some")
    add("Uncheck", lambda: self.toggle_extras(False), "write some")
    menu.add_separator()
    add("Select All", lambda: _select_extras(self, lambda _row: True), "any")
    add("Select Checked", lambda: _select_extras(self, lambda row: row.checked), "any")
    add("Select Unchecked", lambda: _select_extras(self, lambda row: not row.checked), "any")
    add("Select Whole Group", lambda: select_extra_group(self), "group")
    menu.add_separator()
    add("Copy Extras", self.copy_extra, "some")
    add("Paste Extras", self.paste_extra, "write clipboard")
    if not self.classic:
        add("Import Files…", self.import_extra_files, "write")
    for label, reverse in (("Sort Extras", False), ("Sort Extras Descending", True)):
        sort_menu = tk.Menu(menu, tearoff=False)
        for field, caption in EXTRA_SORT_FIELDS.items():
            add(
                caption,
                functools.partial(self.sort_extras, field, reverse=reverse),
                "write any",
                sort_menu,
            )
        menu.add_cascade(label=local(self, label), menu=sort_menu)
    add("Sort by Several Fields…", functools.partial(sort_extras_dialog, self), "movie")
    menu.add_separator()
    add("Open Link", self.open_extra_link, "link")
    add("Open Folder", self.open_extra_folder, "file")
    add("Copy Link", self.copy_extra_link, "link")
    add("Choose Linked File…", self.choose_extra_file, "write one")
    menu.add_separator()
    add("View Picture...", self.view_extra_picture, "picture")
    add("Copy Picture", self.copy_extra_picture, "picture")
    add("Paste Picture", self.paste_extra_picture, "write one image")
    add(
        "Paste System Image", functools.partial(paste_extra_picture, self, system=True), "write one"
    )
    add("Save Picture As…", self.save_extra_picture, "picture")
    menu.configure(postcommand=functools.partial(_update_extra_menu, self))
    return menu


def _update_extra_menu(self: CatalogWindow) -> None:
    update_view_menus(self)
    movie, chosen = self.selected(), self.selected_extras()
    rows = supplementary_rows(movie) if movie is not None else []
    only = rows[chosen[0]] if len(chosen) == 1 else None
    ready = {
        "up": not self.move_extra_up.instate(["disabled"]),
        "down": not self.move_extra_down.instate(["disabled"]),
        "movie": movie is not None,
        "write": movie is not None and self.service.is_writable,
        "any": bool(rows),
        "some": bool(chosen),
        "one": only is not None,
        "clipboard": bool(self._extra_clipboard),
        "image": bool(self._picture_clipboard),
        "link": only is not None and bool(only.url.strip()),
        "file": only is not None and bool(only.url.strip()) and "://" not in only.url,
        "group": bool(self._preferences.extras_view.group and self.extra_list.selection()),
        "picture": only is not None
        and movie is not None
        and (bool(only.picture) or "native_picture_base64" in extra_picture(movie, only).extras),
    }
    for button, needs in self._extra_tool_needs:
        button.configure(
            state="normal" if all(ready[need] for need in needs.split()) else "disabled"
        )
    for menu, index, needs in self._extra_menu_needs:
        state = "normal" if all(ready[need] for need in needs.split()) else "disabled"
        menu.entryconfigure(index, state=state)


def _show_extra_menu(self: CatalogWindow, event: tk.Event) -> None:
    if event.widget is self.extra_tiles.canvas:
        cell = self.extra_tiles.item_at(event)
        row = cell.item if cell is not None else ""
    else:
        row = self.extra_list.identify_row(event.y)
    if row and row not in self.extra_list.selection():
        self.extra_list.selection_set(row)
    try:
        self.extra_menu.tk_popup(event.x_root, event.y_root)
    finally:
        self.extra_menu.grab_release()


def _open_clicked_extra(self: CatalogWindow, event: tk.Event) -> None:
    row = self.extra_list.identify_row(event.y)
    if row and item_index(row) is not None and not _on_check_box(self, event):
        self.edit_extra()


def _on_check_box(self: CatalogWindow, event: tk.Event) -> bool:
    column = self.extra_list.identify_column(event.x)
    return (
        self.extra_list.identify_region(event.x, event.y) == "cell"
        and str(self.extra_list.column(column, "id")) == "checked"
    )


def _check_clicked_extra(self: CatalogWindow, event: tk.Event) -> str | None:
    """Check or uncheck an Extra when its box is clicked. The selection stays."""
    row = self.extra_list.identify_row(event.y)
    index = item_index(row) if row else None
    if index is None or not _on_check_box(self, event):
        return None
    self.extra_list.focus_set()
    self.check_extra(index)
    return "break"


def check_extra(self: CatalogWindow, index: int) -> None:
    """Turn one check box over."""
    movie = _editable_movie(self)
    if movie is not None:
        checked = not supplementary_rows(movie)[index].checked
        chosen = self.selected_extras()
        self._save_extras(update_extras(movie, [index], {"checked": checked}), chosen)


def _select_extras(self: CatalogWindow, wanted: Callable[[SupplementaryRow], bool]) -> str:
    movie = self.selected()
    rows = supplementary_rows(movie) if movie is not None else []
    self.extra_list.selection_set([str(index) for index, row in enumerate(rows) if wanted(row)])
    return "break"


def selected_extras(self: CatalogWindow) -> list[int]:
    """Return the positions of the selected Extras, in list order."""
    found = {item_index(item) for item in self.extra_list.selection()}
    return sorted(index for index in found if index is not None)


def _show_extras(self: CatalogWindow, movie: Movie | None) -> None:
    rows = supplementary_rows(movie) if movie is not None else []
    number = movie.number if movie is not None else None
    chosen = self.selected_extras() if number == self._extra_movie_number else []
    self._extra_movie_number = number
    fill_extra_list(self, rows)
    self.extra_tiles.show(movie, rows)
    _choose_extras(self, [index for index in chosen if index < len(rows)] or [0])


def _choose_extras(self: CatalogWindow, indexes: Sequence[int]) -> None:
    items = [str(index) for index in indexes if self.extra_list.exists(str(index))]
    self.extra_list.selection_set(items)
    if items:
        self.extra_list.focus(items[0])
        # An Extra in a closed group stays there. Showing it would open the group.
        parent = self.extra_list.parent(items[0])
        if not parent or self.extra_list.item(parent, "open"):
            self.extra_list.see(items[0])
        self.extra_tiles.reveal(items[0])
    self._extra_selection_changed()


def _extra_selection_changed(self: CatalogWindow) -> None:
    movie = self.selected()
    rows = supplementary_rows(movie) if movie is not None else []
    summaries = []
    untitled = local(self, "Extra {number}")
    for index in self.selected_extras():
        if index >= len(rows):
            continue
        row = rows[index]
        lines = [f"{'☑ ' if row.checked else ''}{row.title or untitled.format(number=index + 1)}"]
        lines += [row.description, row.picture]
        lines += [
            f"{local(self, label)}: {getattr(row, key)}"
            for key, (_, label) in EXTRA_DETAILS.items()
            if getattr(row, key)
        ]
        summaries.append("\n".join(line for line in lines if line))
    text = "\n\n".join(summaries) or (
        "" if rows else local(self, "No supplementary records to display.")
    )
    self.extra_details.configure(state="normal")
    self.extra_details.delete("1.0", tk.END)
    self.extra_details.insert("1.0", text)
    self.extra_details.configure(state="disabled")
    self.extra_tiles.redraw()
    self._update_extra_actions()


def _update_extra_actions(self: CatalogWindow) -> None:
    movie = self.selected()
    writable = movie is not None and self.service.is_writable
    rows = supplementary_rows(movie) if movie is not None else []
    chosen = self.selected_extras()
    # Moving changes the order of the catalog, which another order on the screen hides.
    movable = writable and not self._preferences.extras_view.shown_order
    for button, enabled in (
        (self.add_extra_button, writable),
        (self.edit_extra_button, writable and bool(chosen)),
        (self.remove_extra_button, writable and bool(chosen)),
        (self.move_extra_up, movable and _moved_order(rows, chosen, -1) is not None),
        (self.move_extra_down, movable and _moved_order(rows, chosen, 1) is not None),
    ):
        button.configure(state="normal" if enabled else "disabled")
    if self.classic:
        _update_extra_menu(self)


def _moved_order(
    rows: Sequence[SupplementaryRow], chosen: Sequence[int], delta: int
) -> list[int] | None:
    """Return the order after moving the chosen Extras one step, or None at the edge."""
    if not chosen or len({row.fragment is None for row in rows}) > 1:
        return None
    if min(chosen) + delta < 0 or max(chosen) + delta >= len(rows):
        return None
    order = list(range(len(rows)))
    for index in chosen if delta < 0 else reversed(chosen):
        order[index], order[index + delta] = order[index + delta], order[index]
    return order


def _save_extras(
    self: CatalogWindow,
    replacement: Movie,
    indexes: Sequence[int],
    *,
    parent: tk.Misc | None = None,
) -> bool:
    """Save the movie, then select the Extras at *indexes*."""
    parent = parent or self
    try:
        self.service.replace(replacement.number, replacement)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(parent, "Could not save supplementary record"),
            local_error(parent, error),
            parent=parent,
        )
        return False
    self.refresh(reveal=replacement.number)
    self.show_selected()
    _choose_extras(self, indexes)
    return True


def _editable_movie(self: CatalogWindow) -> Movie | None:
    return self.selected() if self.service.is_writable else None


def _uses_xml_extras(self: CatalogWindow) -> bool:
    metadata = self.service.catalog.metadata
    return "amc_xml" in metadata and "native" not in metadata


def add_extra(self: CatalogWindow) -> None:
    movie = _editable_movie(self)
    if movie is not None:
        ExtraEditor(self, movie, [len(supplementary_rows(movie))], adding=True)


def edit_extra(self: CatalogWindow) -> None:
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is not None and chosen:
        ExtraEditor(self, movie, chosen)


def remove_extra(self: CatalogWindow) -> None:
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is None or not chosen:
        return
    title = supplementary_rows(movie)[chosen[0]].title or "this supplementary record"
    if not self._preferences.options.confirm_remove_extra or messagebox.askyesno(
        local(self, "Remove supplementary record"),
        local(self, "Remove {title}?").format(title=title)
        if len(chosen) == 1
        else local(self, "Remove {count} Extras?").format(count=len(chosen)),
        parent=self,
    ):
        replacement = remove_extras(movie, chosen)
        last = len(supplementary_rows(replacement)) - 1
        self._save_extras(replacement, [max(0, min(chosen[0], last))])


def move_extra(self: CatalogWindow, delta: int) -> None:
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is None:
        return
    order = _moved_order(supplementary_rows(movie), chosen, delta)
    if order is not None:
        self._save_extras(reorder_extras(movie, order), [index + delta for index in chosen])


def toggle_extras(self: CatalogWindow, checked: bool | None = None) -> str:
    """Check or uncheck the selected Extras. Without a value, follow the first one."""
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is not None and chosen:
        if checked is None:
            checked = not supplementary_rows(movie)[chosen[0]].checked
        self._save_extras(update_extras(movie, chosen, {"checked": checked}), chosen)
    return "break"


def sort_extras(self: CatalogWindow, field: str, *, reverse: bool = False) -> None:
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is None:
        return
    order = sorted_extras(supplementary_rows(movie), field, reverse=reverse)
    try:
        replacement = reorder_extras(movie, order)
    except ValueError as error:
        messagebox.showerror(local(self, "Sort Extras"), local_error(self, error), parent=self)
        return
    self._save_extras(replacement, [order.index(index) for index in chosen])


def copy_extra(self: CatalogWindow) -> str:
    movie, chosen = self.selected(), self.selected_extras()
    if movie is not None and chosen:
        self._extra_clipboard = copy_extras(movie, chosen)
        if self.classic:
            _update_extra_menu(self)
        self._extra_clipboard_dir = self.path.resolve().parent
        self.status.configure(
            text=local(self, "{count} Extras copied to AMC clipboard").format(count=len(chosen))
        )
    return "break"


def paste_extra(self: CatalogWindow) -> str:
    movie = _editable_movie(self)
    if movie is None or not self._extra_clipboard:
        return "break"
    records = [dict(record) for record in self._extra_clipboard]
    if self._extra_clipboard_dir != self.path.resolve().parent:
        for record in records:
            picture = str(record.get("picture_path") or "").replace("\\", "/")
            if picture and not record.get("picture_base64") and not Path(picture).is_absolute():
                record["picture_path"] = str(self._extra_clipboard_dir / picture)
    _append_extras(self, movie, records)
    return "break"


def import_extra_files(self: CatalogWindow) -> None:
    movie = _editable_movie(self)
    if movie is None:
        return
    picked = pick(
        self,
        "import",
        filedialog.askopenfilenames,
        parent=self,
        title=local(self, "Import files as Extras"),
    )
    if picked:
        _append_extras(self, movie, extras_from_files(map(Path, picked), self.path))


def _append_extras(self: CatalogWindow, movie: Movie, records: list[dict[str, object]]) -> None:
    before = supplementary_rows(movie)
    replacement = paste_extras(movie, records, xml=_uses_xml_extras(self))
    # Stored records are listed before XML ones, so look for the rows that are new.
    known = {(row.fragment, row.index) for row in before}
    added = [
        index
        for index, row in enumerate(supplementary_rows(replacement))
        if (row.fragment, row.index) not in known
    ]
    self._save_extras(replacement, added)


def _one_extra(self: CatalogWindow) -> tuple[Movie, int, SupplementaryRow]:
    movie, chosen = self.selected(), self.selected_extras()
    if movie is None or len(chosen) != 1:
        raise ValueError("Select one Extra first.")
    return movie, chosen[0], supplementary_rows(movie)[chosen[0]]


def _linked_file(self: CatalogWindow, link: str) -> Path:
    """Return the existing file or folder that a link names."""
    link = link.strip()
    path = Path(link)
    if not path.is_absolute():
        path = self.path.resolve().parent / link.replace("\\", "/")
    if not link or "://" in link or not path.exists():
        raise ValueError("The link is neither a web address nor an existing file.")
    return path


def open_extra_link(self: CatalogWindow) -> None:
    """Open a web link in the browser, or a file link after confirmation."""
    try:
        _movie, _index, row = _one_extra(self)
        link = row.url.strip()
        if link.casefold().startswith(("http://", "https://")):
            if not webbrowser.open(movie_web_url(Movie(url=link))):
                raise OSError("no web browser accepted the link")
            return
        path = _linked_file(self, link)
        if messagebox.askyesno(
            local(self, "Open Link"),
            local(self, "Open {path} with its default program?").format(path=path),
            parent=self,
        ):
            open_with_default(path)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Open Link"), local_error(self, error), parent=self)


def _open_link_folder(self: CatalogWindow, link: str, parent: tk.Misc) -> None:
    """Open the folder that holds a linked file. The file itself does not open."""
    try:
        path = _linked_file(self, link)
        if sys.platform == "darwin":
            # Opening a folder could start a program there, such as Example.app.
            subprocess.Popen(["open", "-R", str(path)])
        else:
            open_with_default(path.resolve().parent)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Open Folder"), local_error(parent, error), parent=parent)


def open_extra_folder(self: CatalogWindow) -> None:
    try:
        link = _one_extra(self)[2].url
    except ValueError as error:
        messagebox.showerror(local(self, "Open Folder"), local_error(self, error), parent=self)
        return
    _open_link_folder(self, link, self)


def _ask_linked_file(self: CatalogWindow, link: str, parent: tk.Misc) -> str:
    """Let the person pick a file. Returns its link, or an empty text."""
    try:
        folder = _linked_file(self, link).parent
    except ValueError:
        folder = self.path.resolve().parent
    picked = filedialog.askopenfilename(
        parent=parent, title=local(self, "Choose the linked file"), initialdir=str(folder)
    )
    return file_link(Path(picked), self.path) if picked else ""


def choose_extra_file(self: CatalogWindow) -> None:
    """Link the selected Extra to a file."""
    movie, chosen = _editable_movie(self), self.selected_extras()
    if movie is None or len(chosen) != 1:
        return
    link = _ask_linked_file(self, supplementary_rows(movie)[chosen[0]].url, self)
    if link:
        self._save_extras(update_extras(movie, chosen, {"url": link}), chosen)


def copy_extra_link(self: CatalogWindow) -> None:
    try:
        _movie, _index, row = _one_extra(self)
        self.clipboard_clear()
        self.clipboard_append(row.url)
        self.status.configure(text=local(self, "URL copied"))
    except (ValueError, tk.TclError) as error:
        messagebox.showerror(local(self, "Clipboard"), local_error(self, error), parent=self)


def _extra_image(self: CatalogWindow) -> tuple[Movie, Image.Image]:
    movie, _index, row = _one_extra(self)
    picture = extra_picture(movie, row)
    return picture, picture_image(picture, self.path)


def view_extra_picture(self: CatalogWindow) -> None:
    try:
        picture, image = _extra_image(self)
    except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
        messagebox.showerror(local(self, "View Picture"), local_error(self, error), parent=self)
        return
    self.show_picture(picture.title, image)


def copy_extra_picture(self: CatalogWindow) -> None:
    try:
        data = io.BytesIO()
        _extra_image(self)[1].save(data, format="PNG")
        self._picture_clipboard = data.getvalue()
        self.update_action_states()
        shared = copy_png(self, self._picture_clipboard)
        text = "Picture copied" if shared else "Picture copied to AMC clipboard"
        self.status.configure(text=local(self, text))
    except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
        messagebox.showerror(local(self, "Copy Picture"), local_error(self, error), parent=self)


def _clipboard_picture(self: CatalogWindow, system: bool) -> bytes:
    data = self._picture_clipboard
    if system:
        image = ImageGrab.grabclipboard()
        if not isinstance(image, Image.Image):
            raise ValueError("Copy one image to the system clipboard first.")
        if image.width * image.height > 40_000_000:
            raise ValueError("Picture exceeds 40 megapixels")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        data = buffer.getvalue()
    if not data:
        raise ValueError("Copy a picture in AMC first.")
    return data


def paste_extra_picture(self: CatalogWindow, *, system: bool = False) -> None:
    """Store the copied picture inside the catalog for the selected Extra."""
    try:
        movie, index, row = _one_extra(self)
        data = _clipboard_picture(self, system)
        mode = self._preferences.extra_storage
        folder = mode if mode in {"catalog_folder", "pictures_folder"} else None
        self.service.upload_extra_pictures(
            movie.number,
            [(index, row.title or "Extra", data)],
            embed=row.fragment is None,
            storage=folder,
        )
        self.refresh(reveal=movie.number)
        self.show_selected()
        _choose_extras(self, [index])
    except (*_SERVICE_ERRORS, RuntimeError, subprocess.SubprocessError) as error:
        messagebox.showerror(local(self, "Paste Picture"), local_error(self, error), parent=self)


def save_extra_picture(self: CatalogWindow) -> None:
    try:
        _picture, image = _extra_image(self)
        picked = pick(
            self,
            "export",
            filedialog.asksaveasfilename,
            parent=self,
            title=local(self, "Save Picture As…"),
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")],
        )
        if picked:
            jpeg = Path(picked).suffix.casefold() in {".jpg", ".jpeg"}
            (image.convert("RGB") if jpeg else image).save(picked, "JPEG" if jpeg else "PNG")
    except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
        messagebox.showerror(local(self, "Save Picture As…"), local_error(self, error), parent=self)


class ExtraEditor:
    """The form that adds one Extra, or edits the selected ones."""

    def __init__(
        self, window: CatalogWindow, movie: Movie, indexes: Sequence[int], *, adding: bool = False
    ) -> None:
        self.window = window
        self.movie = movie
        self.indexes = list(indexes)
        self.adding = adding
        self.several = len(self.indexes) > 1
        if adding:
            self.row = apply_extra_defaults(
                new_supplementary_row(movie, xml=_uses_xml_extras(window)),
                window.service.catalog.metadata,
                window.path,
            )
        else:
            self.row = supplementary_rows(movie)[self.indexes[0]]
        self.dialog = tk.Toplevel(window)
        self.dialog.title(
            "Add supplementary record"
            if adding
            else local(window, "Edit {count} Extras").format(count=len(self.indexes))
            if self.several
            else "Edit supplementary record"
        )
        self.dialog.columnconfigure(1, weight=1)
        self.fields: dict[str, ttk.Entry | tk.Text] = {}
        self.changes: dict[str, tk.BooleanVar] = {}
        for line, (key, label) in enumerate(_EDITOR_FIELDS.items()):
            self._build_field(line, key, local(window, label))
        self.pasted: bytes | None = None
        self._build_checked(len(_EDITOR_FIELDS))
        self.position = tk.StringVar(self.dialog, value=str(self.indexes[0] + 1))
        if not self.several:
            maximum = len(supplementary_rows(movie)) + int(self.adding)
            position = ttk.Frame(self.dialog)
            position.grid(row=len(_EDITOR_FIELDS), column=1, sticky="e", padx=8)
            ttk.Label(position, text=local(window, "Number")).pack(side="left")
            ttk.Spinbox(position, from_=1, to=maximum, width=6, textvariable=self.position).pack(
                side="left"
            )
        self._build_buttons(len(_EDITOR_FIELDS) + 1)
        self.initial = self.values()
        self.initial_position = self.position.get()
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        self.dialog.bind("<Escape>", lambda _event: self.cancel())
        make_modal(self.dialog, focus=self.fields["title"])

    def _build_field(self, line: int, key: str, label: str) -> None:
        self._build_label(line, key, label)
        value = "" if self.several else getattr(self.row, key)
        field: ttk.Entry | tk.Text
        if key in _LONG_FIELDS:
            field = tk.Text(self.dialog, width=48, height=_LONG_FIELDS[key], wrap="word")
            field.insert("1.0", value)
            self.dialog.rowconfigure(line, weight=1)
        else:
            field = (
                list_box(self.window, self.dialog, f"extra:{key}", width=46)
                if key in SUGGESTED_EXTRA_FIELDS
                else ttk.Entry(self.dialog, width=48)
            )
            field.insert(0, value)
        field.grid(row=line, column=1, sticky="nsew", padx=8, pady=4)
        self.fields[key] = field
        if self.several:
            field.bind("<KeyRelease>", functools.partial(self._typed, key))
            field.bind("<<ComboboxSelected>>", functools.partial(self._typed, key))
        commands: dict[str, tuple[tuple[str, Callable[[], None]], ...]] = {
            "picture": (("Browse…", self.browse), ("Clear", self.clear_picture)),
            "url": (("Choose File…", self.browse_file), ("Open Folder", self.open_folder)),
        }
        if key in commands:
            buttons = ttk.Frame(self.dialog)
            buttons.grid(row=line, column=2, sticky="w", padx=(0, 8))
            for index, (text, command) in enumerate(commands[key]):
                ttk.Button(buttons, text=local(self.window, text), command=command, width=-5).grid(
                    row=0, column=index, sticky="ew"
                )

            if key == "picture":
                menu = tk.Menu(self.dialog, tearoff=False)
                for index, (text, system) in enumerate(
                    (("Paste Picture", False), ("Paste System Image", True))
                ):
                    action = functools.partial(self.paste, system)
                    menu.add_command(label=local(self.window, text), command=action)
                    ttk.Button(
                        buttons, text=local(self.window, text), width=-5, command=action
                    ).grid(row=1, column=index, sticky="ew", pady=2)
                field.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

    def _build_label(self, line: int, key: str, label: str) -> None:
        """Label a field. For several Extras, the label is a box that applies the field."""
        widget: ttk.Checkbutton | ttk.Label
        if self.several:
            self.changes[key] = tk.BooleanVar(self.dialog, value=False)
            widget = ttk.Checkbutton(self.dialog, text=label, variable=self.changes[key])
        else:
            widget = ttk.Label(self.dialog, text=label)
        widget.grid(row=line, column=0, sticky="nw", padx=8, pady=4)

    def _build_checked(self, line: int) -> None:
        self.checked = tk.BooleanVar(self.dialog, value=not self.several and self.row.checked)
        text = local(self.window, "Checked")
        if self.several:
            self._build_label(line, "checked", text)
        ttk.Checkbutton(
            self.dialog,
            text=text,
            variable=self.checked,
            command=functools.partial(self._typed, "checked"),
        ).grid(row=line, column=1, sticky="w", padx=8)

    def _build_buttons(self, line: int) -> None:
        buttons = ttk.Frame(self.dialog)
        buttons.grid(row=line, column=0, columnspan=3, sticky="e", padx=8, pady=8)
        if self.several:
            hint = local(self.window, "Only ticked fields change.")
            ttk.Label(buttons, text=hint).pack(side="left", padx=(0, 12))
        if not self.adding and not self.several:
            count = len(supplementary_rows(self.movie))
            for text, delta in (("Previous", -1), ("Next", 1)):
                target = self.indexes[0] + delta
                button = ttk.Button(
                    buttons,
                    text=local(self.window, text),
                    command=functools.partial(self.move, target),
                )
                if not 0 <= target < count:
                    button.state(["disabled"])
                button.pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text=local(self.window, "Cancel"), command=self.cancel).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(buttons, text=local(self.window, "Save"), command=self.accept).pack(side="left")

    def _typed(self, key: str, _event: tk.Event | None = None) -> None:
        if key in self.changes and (key == "checked" or self.read(key)):
            self.changes[key].set(True)

    def read(self, key: str) -> str:
        field = self.fields[key]
        return field.get("1.0", "end-1c") if isinstance(field, tk.Text) else field.get()

    def values(self) -> dict[str, object]:
        """Return the fields to save. For several Extras, only the ticked ones."""
        values: dict[str, object] = {key: self.read(key) for key in self.fields}
        values["checked"] = self.checked.get()
        if self.several:
            return {key: value for key, value in values.items() if self.changes[key].get()}
        return values

    def fill(self, key: str, text: str) -> None:
        field = self.fields[key]
        assert isinstance(field, ttk.Entry)
        field.delete(0, tk.END)
        field.insert(0, text)
        if self.several:
            self.changes[key].set(True)

    def paste(self, system: bool) -> None:
        try:
            data = _clipboard_picture(self.window, system)
        except (*_SERVICE_ERRORS, RuntimeError, subprocess.SubprocessError) as error:
            messagebox.showerror(
                local(self.window, "Paste Picture"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.set_picture(local(self.window, "Clipboard image"))
        self.pasted = data
        field = self.fields["picture"]
        assert isinstance(field, ttk.Entry)
        field.configure(state="readonly")

    def set_picture(self, path: str) -> None:
        self.pasted = None
        self.chosen = None
        self.cleared = False
        field = self.fields["picture"]
        field.configure(state="normal")
        self.fill("picture", path)

    def browse_file(self) -> None:
        link = _ask_linked_file(self.window, self.read("url"), self.dialog)
        if link:
            self.fill("url", link)

    def open_folder(self) -> None:
        _open_link_folder(self.window, self.read("url"), self.dialog)

    def browse(self) -> None:
        selected = pick(
            self.window,
            "pictures",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=local(self.dialog, "Choose supplementary picture"),
            filetypes=_IMAGE_FILETYPES,
        )
        if not selected:
            return
        storage = ask_storage(
            self.window,
            local(self.window, "Use {name} for the Extra?").format(name=Path(selected).name),
            parent=self.dialog,
            extra=True,
        )
        if storage is None:
            return
        try:
            if storage == "relative":
                selected = relative_link(Path(selected), self.window.service.path)
        except ValueError as error:
            messagebox.showerror(
                local(self.window, "Set Picture"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.set_picture(selected)
        self.chosen = (selected, storage) if storage not in {"link", "relative"} else None

    def clear_picture(self) -> None:
        self.set_picture("")
        self.cleared = True

    cleared = False
    # A picture to store or copy on Save, unless its path is edited first.
    chosen: tuple[str, str] | None = None

    def save(self) -> bool:
        values = self.values()
        # An unchanged path must not replace a picture that is stored in the catalog.
        if (
            not self.several
            and not self.cleared
            and self.pasted is None
            and values["picture"] == self.row.picture
        ):
            del values["picture"]
        if self.adding:
            movie = self.row.update(self.movie, "", "", None)
            position = next(
                index
                for index, row in enumerate(supplementary_rows(movie))
                if (row.fragment, row.index) == (self.row.fragment, self.row.index)
            )
            self.indexes = [position]
        else:
            movie = self.movie
        copies = None
        try:
            chosen = (
                self.chosen if self.chosen and values.get("picture") == self.chosen[0] else None
            )
            if self.pasted is not None and "picture" in values:
                source = self.pasted
                storage = self.window._preferences.extra_storage
                if storage not in {"catalog_folder", "pictures_folder", "store"} or (
                    storage == "store" and self.row.fragment is not None
                ):
                    storage = "pictures_folder"
                stem = "Extra"
            elif chosen is not None:
                file, storage = Path(chosen[0]), chosen[1]
                source = file.read_bytes()
                stem = file.stem
            else:
                source = None
            if source is None:
                updated = update_extras(movie, self.indexes, values)
            else:
                data = self.window.service.fitted_picture(source, extra=True)
                if storage != "store":
                    copies = PictureCopies(self.window.service.path, storage)
                    values["picture"] = copies.add(stem, data)
                    updated = update_extras(movie, self.indexes, values)
                else:
                    suffix = picture_suffix(data)
                    del values["picture"]
                    updated = update_extras(movie, self.indexes, values)
                    encoded = base64.b64encode(data).decode("ascii")
                    for index in self.indexes:
                        row = supplementary_rows(updated)[index]
                        updated = store_extra_picture(updated, row, encoded, suffix=suffix)
        except _SERVICE_ERRORS as error:
            if copies is not None:
                copies.discard()
            messagebox.showerror(
                local(self.window, "Set Picture"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return False
        targets = self.indexes
        if not self.several and self.position.get() != self.initial_position:
            try:
                order = list(range(len(supplementary_rows(updated))))
                if not self.position.get().isdecimal() or not 1 <= int(self.position.get()) <= len(
                    order
                ):
                    raise ValueError("Choose a valid Extra number.")
                target = int(self.position.get()) - 1
                order.insert(target, order.pop(self.indexes[0]))
                updated = reorder_extras(updated, order)
                targets = [target]
            except _SERVICE_ERRORS as error:
                if copies is not None:
                    copies.discard()
                messagebox.showerror(
                    self.dialog.title(), local_error(self.dialog, error), parent=self.dialog
                )
                return False
        saved = self.window._save_extras(updated, targets, parent=self.dialog)
        if not saved and copies is not None:
            copies.discard()
        if saved:
            note_used_values(
                self.window,
                {f"extra:{key}": [values.get(key)] for key in SUGGESTED_EXTRA_FIELDS},
            )
        return saved

    def accept(self) -> None:
        if self.save():
            self.dialog.destroy()

    def changed(self) -> bool:
        return (
            self.cleared
            or self.position.get() != self.initial_position
            or self.values() != self.initial
        )

    def cancel(self) -> None:
        if not self.changed() or messagebox.askyesno(
            local(self.dialog, "Discard changes?"),
            local(self.dialog, "Close this editor and discard your unsaved changes?"),
            default="no",
            parent=self.dialog,
        ):
            self.dialog.destroy()

    def move(self, target: int) -> None:
        if self.changed():
            decision = messagebox.askyesnocancel(
                local(self.dialog, "Save changes?"),
                local(self.dialog, "Save your edits before opening another Extra?"),
                default="cancel",
                parent=self.dialog,
            )
            if decision is None or (decision and not self.save()):
                return
        self.dialog.destroy()
        _choose_extras(self.window, [target])
        self.window.edit_extra()
