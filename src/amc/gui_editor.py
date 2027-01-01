"""Movie form for one movie and field changes for a selection."""

from __future__ import annotations

import base64
import functools
import io
import math
import sys
import tkinter as tk
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError

from .accessibility import choose, describe
from .custom_fields import shown_custom_fields, with_custom_values
from .extra_values import extra_values
from .gui_backups import saved_elsewhere
from .gui_color_tag import ColorTagButton
from .gui_common import _IMAGE_FILETYPES, _SERVICE_ERRORS, limit_grid_text, make_modal
from .gui_extras import _ask_linked_file, _open_link_folder
from .gui_field_layout import FieldGrid
from .gui_folders import pick
from .gui_picture_files import storage_box
from .gui_pictures import crop_image_bytes, open_crop_dialog
from .gui_suggestions import list_box, note_used_values
from .model import Movie
from .picture_tools import STORAGE, PictureCopies, relative_link
from .presentation import linked_picture_path
from .suggestions import SUGGESTED_FIELDS
from .supplementary import supplementary_rows
from .texts import local_error
from .title_display import shown_title
from .translations import local
from .write_guard import CatalogChanged

if TYPE_CHECKING:
    from .gui import CatalogWindow

_EDIT_TEXT_FIELDS = (
    "title",
    "original_title",
    "translated_title",
    "director",
    "producer",
    "writer",
    "composer",
    "country",
    "category",
    "certification",
    "date",
    "date_watched",
    "media_label",
    "borrower",
    "media_type",
    "source",
    "file_path",
    "languages",
    "subtitles",
    "video_format",
    "audio_format",
    "resolution",
    "url",
    "actors",
    "description",
    "comments",
    "picture",
)

_EDIT_MULTILINE_FIELDS = {"description", "comments"}

# Fields whose dialog widget should stretch to fill its grid cell and is
# never a plain, width-configurable ttk.Entry: multi-line fields (a
# tk.Text) and "picture" (a composite Entry-plus-buttons Frame).
_EDIT_STRETCH_FIELDS = _EDIT_MULTILINE_FIELDS | {"picture"}

_EDIT_INTEGER_FIELDS = (
    "color_tag",
    "year",
    "length",
    "media_count",
    "video_bitrate",
    "audio_bitrate",
    "file_size",
)

_EDIT_FLOAT_FIELDS = ("rating", "user_rating", "framerate")

# A fixed character width for every field Label, long enough for the
# longest one ("Translated Title"). Each dialog row is its own independent
# grid (see _dialog), so nothing otherwise keeps every row's label column
# the same width; a fixed Label width keeps entries vertically aligned
# across rows without depending on shared grid state.
_EDIT_LABELS = [
    name.replace("_", " ").title()
    for name in _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS
]
_EDIT_LABEL_WIDTH = max(map(len, _EDIT_LABELS))

# The Add/Edit dialog groups common movie fields first, followed by media,
# credits and technical fields. Each group is a tuple of rows. A row naming
# more than one field is
# packed side by side only in landscape/wide mode (see
# _EDIT_WIDE_LAYOUT_MIN_WIDTH) — in portrait/narrow mode every field always
# gets its own row, one per line. The flattened field set must stay a
# partition of _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS —
# enforced by test_edit_field_groups_cover_every_edit_field_exactly_once.
# The "Checked" checkbox has no dedicated field and is appended to this one
# group's frame after the fields below are built; referenced by this
# constant rather than a repeated literal so the two spots can't desync.
_EDIT_CHECKED_GROUP_TITLE = "Movie"

_EDIT_FIELD_GROUPS: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...] = (
    (
        _EDIT_CHECKED_GROUP_TITLE,
        (
            ("title",),
            ("original_title",),
            ("translated_title",),
            ("year", "rating", "user_rating"),
            ("date_watched",),
        ),
    ),
    (
        "Classification",
        (
            ("category", "certification"),
            ("country", "length"),
            ("date", "color_tag"),
        ),
    ),
    ("Pictures", (("picture",),)),
    ("Media", (("media_label", "media_type"), ("source", "borrower"))),
    (
        "Cast & Crew",
        (
            ("director",),
            ("actors",),
            ("producer", "writer"),
            ("composer",),
        ),
    ),
    ("Description", (("description",), ("comments",), ("url",))),
    (
        "Technical Details",
        (
            ("file_path",),
            ("video_format", "video_bitrate", "resolution"),
            ("audio_format", "audio_bitrate", "framerate"),
            ("languages", "subtitles"),
            ("media_count", "file_size"),
        ),
    ),
)

# FrameMovie keeps the media block above Main. Retain the Python display
# title as a separate editable value, after AMC's title/rating pairs.
_GROUP_ROWS = dict(_EDIT_FIELD_GROUPS)
_CLASSIC_FIELD_GROUPS = (
    ("Media", _GROUP_ROWS["Media"]),
    (
        _EDIT_CHECKED_GROUP_TITLE,
        (
            ("original_title", "user_rating"),
            ("translated_title", "rating"),
            ("director",),
            ("title",),
            ("actors",),
            ("producer", "writer"),
            ("composer",),
            ("country", "year", "length"),
            ("category", "certification"),
            ("date", "color_tag"),
            ("date_watched",),
        ),
    ),
    ("Description", _GROUP_ROWS["Description"]),
    ("Technical Details", _GROUP_ROWS["Technical Details"]),
    ("Pictures", _GROUP_ROWS["Pictures"]),
)

# Entry width (characters), used only for a field placed in a landscape-mode
# paired row; a field alone on its row, or any field in portrait/narrow
# mode, always uses _EDIT_FIELD_FULL_WIDTH instead.
_EDIT_FIELD_COMPACT_WIDTH: dict[str, int] = {
    "media_label": 18,
    "borrower": 18,
    "media_type": 12,
    "original_title": 26,
    "rating": 5,
    "translated_title": 26,
    "user_rating": 5,
    "category": 16,
    "certification": 10,
    "country": 12,
    "year": 6,
    "length": 6,
    "date": 12,
    "color_tag": 8,
    "producer": 20,
    "writer": 20,
    "video_format": 12,
    "video_bitrate": 8,
    "resolution": 12,
    "audio_format": 12,
    "audio_bitrate": 8,
    "framerate": 8,
    "languages": 18,
    "subtitles": 18,
    "media_count": 8,
    "file_size": 10,
}

_EDIT_FIELD_FULL_WIDTH = 40

# Canvas width (pixels) at or above which a multi-field row packs side by
# side (landscape); narrower reflows every field to its own row (portrait).
_EDIT_WIDE_LAYOUT_MIN_WIDTH = 640
_EDIT_ROW_MARGIN = 24  # The border and the space around a group of rows.


class MovieFormError(ValueError):
    """Validation failure that belongs to a specific movie form field."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message.format(label=field.replace("_", " ")))
        self.field = field
        self.message = message


def movie_from_form(movie: Movie, values: dict[str, str], *, checked: bool) -> Movie:
    """Build a validated replacement from GUI text values."""
    data = movie.to_dict()
    for name in _EDIT_TEXT_FIELDS:
        data[name] = values[name].strip()
    watched = values["date_watched"].strip()
    if watched and watched != movie.date_watched:
        try:
            watched_date = date.fromisoformat(watched)
        except ValueError as error:
            raise MovieFormError("date_watched", "Date watched must use YYYY-MM-DD") from error
        if watched_date.isoformat() != watched:
            raise MovieFormError("date_watched", "Date watched must use YYYY-MM-DD")
        if watched == "1899-12-30":
            raise MovieFormError(
                "date_watched", "Leave Date Watched blank to clear it. AMC reserves 1899-12-30."
            )
    for name in _EDIT_INTEGER_FIELDS:
        raw = values[name].strip()
        try:
            data[name] = int(raw) if raw else None
        except ValueError as error:
            raise MovieFormError(name, "{label} must be an integer") from error
    for name in _EDIT_FLOAT_FIELDS:
        raw = values[name].strip()
        try:
            number = float(raw) if raw else None
        except ValueError as error:
            raise MovieFormError(name, "{label} must be a number") from error
        if number is not None:
            if not math.isfinite(number):
                raise MovieFormError(name, "{label} must be a finite number")
            if name in {"rating", "user_rating"} and not 0 <= number <= 10:
                raise MovieFormError(name, "{label} must be between 0 and 10")
        data[name] = number
    data["checked"] = checked
    return Movie.from_dict(data)


def movie_with_picture(movie: Movie, picture: str, *, embedded: bytes | None) -> Movie:
    """Return a movie with linked and embedded picture state kept consistent."""
    data = movie.to_dict()
    data["picture"] = picture.strip()
    extras = data["extras"]
    extras.pop("native_picture_base64", None)
    if embedded is not None:
        if not embedded:
            raise ValueError("embedded poster data cannot be empty")
        extras["native_picture_base64"] = base64.b64encode(embedded).decode("ascii")
    return Movie.from_dict(data)


def edit_selection(self: CatalogWindow) -> None:
    movies = self.selected_movies()
    if not movies or not self.service.is_writable:
        return
    dialog = tk.Toplevel(self)
    dialog.title(local(self, "Edit Selected Movies"))
    dialog.transient(self.winfo_toplevel())
    dialog.columnconfigure(1, weight=1)
    fields = (
        "category",
        "country",
        "director",
        "producer",
        "languages",
        "media_type",
        "source",
        "certification",
        "comments",
    )
    labels = [local(self, key.replace("_", " ").capitalize()) for key in fields]
    summary = ttk.Label(dialog)
    summary.grid(row=0, columnspan=2, sticky="w", padx=12, pady=10)
    ttk.Label(dialog, text=local(self, "Field")).grid(row=1, column=0, padx=10, sticky="w")
    field = ttk.Combobox(dialog, state="readonly", values=labels)
    field.current(0)
    field.grid(row=1, column=1, sticky="ew", padx=10)
    ttk.Label(dialog, text=local(self, "Value")).grid(row=2, column=0, padx=10, sticky="w")
    text = tk.StringVar(dialog)
    value = list_box(
        self,
        dialog,
        lambda: fields[field.current()],
        textvariable=text,
        width=32,
    )
    value.grid(row=2, column=1, sticky="ew", padx=10, pady=6)
    clear = tk.BooleanVar(dialog)
    counts = Counter(m.category for m in movies)

    hint = ttk.Label(dialog, text=local(self, "Undo reverses the entire batch."), wraplength=480)
    hint.grid(row=4, columnspan=2, sticky="w", padx=12, pady=6)

    def preview(*_args) -> None:
        hint.configure(text=local(self, "Undo reverses the entire batch."))
        value.configure(state="disabled" if clear.get() else "normal")
        target = "" if clear.get() else text.get()
        changed = len(movies) - counts[target] if clear.get() or target.strip() else 0
        summary.configure(
            text=local(self, "Selected {total} · Will change {count}").format(
                total=len(movies), count=changed
            )
        )
        submit.configure(
            text=local(self, "Clear" if clear.get() else "Apply"),
            state="normal" if changed else "disabled",
        )

    def change_field(_event) -> None:
        nonlocal counts
        key = fields[field.current()]
        counts = Counter(getattr(movie, key) for movie in movies)
        clear.set(False)
        preview()

    def cancel(_event=None) -> None:
        dialog.destroy()
        self._focus_catalog_results()

    def apply() -> None:
        if submit.instate(["disabled"]):
            return
        key = fields[field.current()]
        target = "" if clear.get() else text.get()
        try:
            changed = self.service.replace_many(
                Movie.from_dict({**movie.to_dict(), key: target})
                for movie in movies
                if getattr(movie, key) != target
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not update selection"),
                local_error(dialog, error),
                parent=dialog,
            )
            hint.configure(
                text=local(self, "Edit not applied. Your draft is here. Retry or cancel.")
            )
            (submit if clear.get() else value).focus_set()
            return
        if changed:
            note_used_values(self, {key: [target]})
        dialog.destroy()
        self.refresh()
        self._report_batch(len(changed), len(movies))
        self._focus_catalog_results()

    ttk.Checkbutton(
        dialog, text=local(self, "Clear this field"), variable=clear, command=preview
    ).grid(row=3, column=1, sticky="w", padx=10)
    ttk.Button(dialog, text=local(self, "Cancel"), command=cancel).grid(
        row=5, column=0, padx=10, pady=8
    )
    submit = ttk.Button(dialog, command=apply)
    submit.grid(row=5, column=1, sticky="e", padx=10, pady=8)
    text.trace_add("write", preview)
    field.bind("<<ComboboxSelected>>", change_field)
    value.bind("<Return>", lambda _event: submit.invoke())
    dialog.bind("<Escape>", cancel)
    dialog.protocol("WM_DELETE_WINDOW", cancel)
    preview()
    make_modal(dialog, focus=value)


def _dialog(self: CatalogWindow, movie: Movie, *, is_new: bool) -> None:
    if (
        not is_new
        and (self.classic or self._preferences.options.inline_edit)
        and self.details_frame.winfo_ismapped()
        and self.details_frame.winfo_width() >= 410
        and self.details_frame.winfo_height() >= 150
        and self.service.is_writable
        and not self.grab_current()
    ):
        DetailsEditor(self, movie)
    else:
        MovieEditor(self, movie, is_new=is_new)


class _InlineRow(ttk.Frame):
    """Keep short fields together when their translated labels and values fit."""

    def __init__(self, form: ttk.Frame, classic: bool):
        self.classic = classic
        super().__init__(form)
        self.grid(row=form.grid_size()[1], column=0, columnspan=2, sticky="ew")
        self.cells: list[tuple[ttk.Label, ttk.Entry, int]] = []
        self.wide: bool | None = None
        self.bind("<Configure>", self.arrange)

    def add(self, caption: str, field: ttk.Entry, key: str) -> None:
        label = ttk.Label(self, text=caption, wraplength=152)
        if self.classic and not self.cells:
            # All first labels, including those nested inside a paired row, share a right edge.
            column = self.master.grid_columnconfigure(0)
            self.master.columnconfigure(
                0, minsize=max(int(column["minsize"]), label.winfo_reqwidth() + 6)
            )
        if self.classic and key in {"rating", "user_rating"}:
            field.configure(width=6)
            label.configure(width=12, anchor="e")
        label.grid(row=len(self.cells), column=0, sticky="e" if self.classic else "w", padx=3)
        field.grid(row=len(self.cells), column=1, sticky="ew", padx=3, pady=1)
        weight = _EDIT_FIELD_COMPACT_WIDTH.get(key, 14)
        if self.classic and key in {"rating", "user_rating", "year", "length"}:
            weight = 0
        self.cells.append((label, field, weight))

    def arrange(self, event: tk.Event) -> None:
        box = self.master.grid_bbox(0, 0)
        label_width = box[2] if box else 0
        needed = max(label_width, self.cells[0][0].winfo_reqwidth() + 6)
        needed += sum(label.winfo_reqwidth() + 6 for label, _, _ in self.cells[1:])
        needed += sum(field.winfo_reqwidth() + 6 for _, field, _ in self.cells)
        wide = event.width >= needed
        if self.wide == wide:
            return
        self.wide = wide
        self.columnconfigure(0, minsize=label_width)
        for i, (label, field, weight) in enumerate(self.cells):
            row, col = (0, i * 2) if wide else (i, 0)
            label.grid_configure(row=row, column=col)
            field.grid_configure(row=row, column=col + 1)
            self.columnconfigure(i * 2 + 1, weight=weight if wide or not i else 0)


class DetailsEditor(ttk.Frame):
    """Edit a selected movie in place. Keep the table visible and the draft isolated."""

    def __init__(self, window: CatalogWindow, movie: Movie):
        super().__init__(window.details_frame, padding=4)
        self.window = window
        self.movie = movie
        self.catalog = window.service.catalog
        target = (
            window.details_tabs
            if window.classic and window.details_tabs.winfo_ismapped()
            else window.details_frame
        )
        self.place(in_=target, relwidth=1, relheight=1)
        self.tkraise()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        for title, command in (
            ("Save", self.save),
            ("Cancel", self.cancel),
            ("Full editor", self.expand),
        ):
            ttk.Button(bar, text=local(self, title), width=-1, command=command).pack(
                side="right", padx=2
            )
        heading = ttk.Label(
            bar, text=f"#{movie.number} · {shown_title(movie)}", font="TkHeadingFont", width=1
        )
        canvas = tk.Canvas(self, highlightthickness=0, height=1, width=1)
        scroll = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        canvas.grid(row=1, column=0, sticky="nsew")
        canvas.configure(yscrollcommand=scroll.set)
        form = ttk.Frame(canvas)
        form.columnconfigure(1, weight=1)
        item = canvas.create_window(0, 0, anchor="nw", window=form)
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(item, width=event.width))
        form.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        self.fields: dict[str, ttk.Entry] = {}

        def reveal(event: tk.Event) -> None:
            y = event.widget.winfo_rooty() - form.winfo_rooty()
            if y < canvas.canvasy(0) or y + event.widget.winfo_height() > canvas.canvasy(
                canvas.winfo_height()
            ):
                canvas.yview_moveto(y / max(1, form.winfo_height()))

        # Artwork is staged until Save, including when moving to the full editor.
        self.pending_cover: tuple[Path, bytes] | None = None
        self.clear_cover = False
        self.notes: dict[str, tk.Text] = {}
        self.custom_fields = shown_custom_fields(movie, self.catalog.metadata)
        self.custom: dict[str, ttk.Entry | tk.Text] = {}
        self.checked = tk.BooleanVar(self, movie.checked)
        self.whole_originals: dict[str, str] = {}
        menu = ttk.Menubutton(bar, text=local(self, "Go to section"), width=-1)
        menu.pack(side="left")
        heading.pack(side="left", fill="x", expand=True)
        sections = tk.Menu(menu, tearoff=False)
        menu.configure(menu=sections)
        self.neighbors: dict[str, str] = {}
        visible = window.table.get_children()
        if str(movie.number) in visible:
            index = visible.index(str(movie.number))
            heading.configure(
                text=f"{index + 1}/{len(visible)}  #{movie.number} · {shown_title(movie)}"
            )
            for delta, label, key in ((-1, "Previous", "Prior"), (1, "Next", "Next")):
                dest = index + delta
                available = 0 <= dest < len(visible)
                if available:
                    self.neighbors[key] = visible[dest]
                sections.add_command(
                    label=local(self, label),
                    accelerator="Ctrl+PgUp" if delta < 0 else "Ctrl+PgDn",
                    state="normal" if available else "disabled",
                    command=functools.partial(self.move, key),
                )
            sections.add_separator()

        def section(title: str, target: tk.Widget) -> None:
            sections.add_command(label=local(self, title), command=target.focus_set)

        def add_row(
            label: str, value: str, multiline: bool, choices: tuple[str, ...] = ()
        ) -> ttk.Entry | tk.Text:
            row = form.grid_size()[1]
            ttk.Label(form, text=label, wraplength=152).grid(
                row=row, column=0, sticky="ne" if window.classic else "nw", padx=3
            )
            widget: ttk.Entry | tk.Text
            if multiline:
                widget = tk.Text(form, wrap="word", height=4, width=1, undo=True)
                widget.insert("1.0", value)
                widget.edit_reset()
            else:
                widget = ttk.Combobox(form, values=choices) if choices else ttk.Entry(form)
                widget.insert(0, value)
                widget.bind("<Return>", self.save)
            widget.grid(row=row, column=1, sticky="ew", pady=1, padx=3)
            widget.bind("<FocusIn>", reveal)
            return widget

        groups = _CLASSIC_FIELD_GROUPS if window.classic else _EDIT_FIELD_GROUPS
        for title, rows in groups:
            if title == "Pictures":
                self.poster_label = ttk.Label(
                    form, text=movie.picture or local(self, "Pictures"), wraplength=280
                )
                self.poster_label.grid(
                    row=form.grid_size()[1], column=0, columnspan=2, sticky="w", padx=3, pady=(5, 2)
                )
                buttons = ttk.Frame(form)
                buttons.grid(row=form.grid_size()[1], column=0, columnspan=2, sticky="ew", padx=3)
                browse = ttk.Button(
                    buttons, text=local(self, "Browse"), command=self.choose_picture, width=-1
                )
                browse.pack(side="left")
                ttk.Button(
                    buttons, text=local(self, "Clear"), command=self.clear_picture, width=-1
                ).pack(side="left", padx=4)
                self.storage, self.read_storage = storage_box(buttons, window, start="link")
                self.storage.configure(state="disabled", width=15)
                self.storage.pack(side="left", fill="x", expand=True)
                section(title, browse)
                for child in buttons.winfo_children():
                    child.bind(
                        "<FocusIn>",
                        lambda e: canvas.yview_moveto(
                            self.poster_label.winfo_y() / max(1, form.winfo_height())
                        ),
                    )
                continue
            ttk.Label(form, text=local(self, title), font="TkHeadingFont").grid(
                row=form.grid_size()[1], columnspan=2, sticky="w", padx=3, pady=(5, 2)
            )
            for keys in rows:
                pair = _InlineRow(form, window.classic) if len(keys) > 1 else None
                for key in keys:
                    raw = getattr(movie, key)
                    value = str(raw) if raw is not None else ""
                    if (
                        key in {"rating", "user_rating"}
                        and raw is not None
                        and window._preferences.options.whole_ratings
                    ):
                        self.whole_originals[key] = value
                        value = str(int(raw))
                    field: ttk.Entry | tk.Text
                    caption = local(self, key.replace("_", " ").title())
                    if pair is not None:
                        short = ttk.Entry(
                            pair, width=min(10, _EDIT_FIELD_COMPACT_WIDTH.get(key, 10))
                        )
                        short.insert(0, value)
                        short.bind("<Return>", self.save)
                        short.bind("<FocusIn>", reveal)
                        pair.add(caption, short, key)
                        field = short
                    else:
                        field = add_row(caption, value, key in _EDIT_MULTILINE_FIELDS)
                    if isinstance(field, tk.Text):
                        self.notes[key] = field
                        if window.classic:
                            # Compact notes grow in place for editing, including keyboard focus.
                            field.configure(height=1)
                            field.bind("<FocusIn>", lambda e: e.widget.configure(height=5), add="+")
                            field.bind(
                                "<FocusOut>", lambda e: e.widget.configure(height=1), add="+"
                            )
                    else:
                        self.fields[key] = field
                    if key == rows[0][0]:
                        section(title, field)
            if title == _EDIT_CHECKED_GROUP_TITLE:
                check = ttk.Checkbutton(form, text=local(self, "Checked"), variable=self.checked)
                check.grid(row=form.grid_size()[1], column=1, sticky="w")
                check.bind("<FocusIn>", reveal)
        for custom in self.custom_fields:
            if not self.custom:
                ttk.Label(form, text=local(self, "Custom Fields"), font="TkHeadingFont").grid(
                    row=form.grid_size()[1], columnspan=2, sticky="w", padx=3, pady=(5, 2)
                )
            choices = custom.choices
            if custom.kind == "ftBoolean":
                choices = tuple(dict.fromkeys(("", "False", "True", custom.value)))
            field = add_row(custom.label, custom.value, custom.kind == "ftText", choices)
            if custom.kind == "ftBoolean" and isinstance(field, ttk.Combobox):
                field.state(["readonly"])
            if not self.custom:
                section("Custom Fields", field)
            self.custom[custom.tag] = field
            if custom.kind == "ftVirtual" and isinstance(field, ttk.Entry):
                field.state(["readonly"])

        def size_notes(event: tk.Event) -> None:
            rows = min(12, max(4, event.height // 80))
            for note in self.notes.values():
                if note.cget("height") != rows:
                    note.configure(height=rows)

        if not window.classic:
            canvas.bind("<Configure>", size_notes, add="+")
        self.initial = self.values()
        self.root = window.winfo_toplevel()
        self.previous = self.root.protocol("WM_DELETE_WINDOW")
        self.root.protocol("WM_DELETE_WINDOW", self.cancel)

        def scroll_under_pointer(event: tk.Event) -> str:
            step = -1 if event.num == 4 or event.delta > 0 else 1
            under = self.winfo_containing(event.x_root, event.y_root)
            if under is window.table:
                window.table.yview_scroll(step, "units")
            elif under is not None and (
                under is window.thumbnail_canvas
                or str(under).startswith(f"{window.thumbnail_canvas}.")
            ):
                window.thumbnail_canvas.yview_scroll(step, "units")
            else:
                canvas.yview_scroll(step, "units")
            return "break"

        def bind(widget: tk.Misc) -> None:
            widget.bind("<Escape>", self.cancel)
            widget.bind("<Control-s>", self.save)
            for key in self.neighbors:
                widget.bind(f"<Control-{key}>", functools.partial(self.move, key))
            for sequence in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
                widget.bind(sequence, scroll_under_pointer)
            for child in widget.winfo_children():
                bind(child)

        bind(self)
        # Tk redirects clicks outside this frame here during the draft grab.
        # Only forward movie navigation, never edits or other catalog commands.
        self.bind("<ButtonRelease-1>", self.pick_movie)
        self.grab_set()
        self.fields["title"].focus_set()

    def pick_movie(self, event: tk.Event) -> str:
        window = self.window
        table = window.table
        under = self.winfo_containing(event.x_root, event.y_root)
        if under is table:
            x, y = event.x_root - table.winfo_rootx(), event.y_root - table.winfo_rooty()
            if table.identify_region(x, y) in {"cell", "tree"}:
                return self.open_row(table.identify_row(y))
        elif window.layout.get() == "Thumbnails":
            for entry, button in window._thumbnail_buttons.items():
                if under is button:
                    return self.open_row(entry.partition(":")[0])
        return "break"

    def move(self, key: str, event: tk.Event | None = None) -> str:
        return self.open_row(self.neighbors.get(key, ""))

    def open_row(self, target: str) -> str:
        window = self.window
        if not target or target == str(self.movie.number) or not window.table.exists(target):
            return "break"
        if self.values() != self.initial:
            decision = messagebox.askyesnocancel(
                local(self, "Save movie changes?"),
                local(self, "Save your edits before opening another movie?"),
                default="cancel",
                parent=self,
            )
            if decision is None:
                return "break"
            if decision:
                self.save()
                if self.winfo_exists():
                    return "break"
            else:
                self.close()
        else:
            self.close()
        if window.table.exists(target):
            window._reveal_movie_row(target)
            window._dialog(window.service.catalog.get(int(target)), is_new=False)
        return "break"

    def choose_picture(self) -> None:
        from .application import _MAX_PICTURE_BYTES

        selected = pick(
            self.window,
            "pictures",
            filedialog.askopenfilename,
            parent=self,
            title=local(self, "Choose poster"),
            filetypes=_IMAGE_FILETYPES,
        )
        if not selected:
            return
        path = Path(selected)
        try:
            with path.open("rb") as stream:
                data, _ = self.window.service._checked_upload(stream.read(_MAX_PICTURE_BYTES + 1))
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Invalid poster"), local_error(self, error), parent=self
            )
            return
        self.pending_cover = path, data
        self.clear_cover = False
        self.poster_label.configure(text=path.name)
        self.storage.configure(state="readonly")

    def clear_picture(self) -> None:
        self.pending_cover = None
        self.clear_cover = True
        self.storage.configure(state="disabled")
        self.poster_label.configure(text=local(self, "Pictures"))

    def cover_link(self) -> str:
        if self.pending_cover is None:
            return ""
        file = self.pending_cover[0]
        if self.read_storage() == "relative":
            return relative_link(file, self.window.service.path)
        return str(file)

    def values(self) -> dict[str, str]:
        return {
            **{key: field.get() for key, field in self.fields.items()},
            **{key: widget.get("1.0", "end-1c") for key, widget in self.notes.items()},
            **{
                "custom:" + tag: field.get("1.0", "end-1c")
                if isinstance(field, tk.Text)
                else field.get()
                for tag, field in self.custom.items()
            },
            "checked": str(self.checked.get()),
            "artwork": "new" if self.pending_cover else "clear" if self.clear_cover else "",
        }

    def close(self) -> None:
        command = self.root.protocol("WM_DELETE_WINDOW")
        self.root.tk.call("wm", "protocol", str(self.root), "WM_DELETE_WINDOW", self.previous)
        self.root.deletecommand(command)
        self.destroy()
        self.window.table.focus_set()

    def cancel(self, event: tk.Event | None = None) -> str:
        if self.values() == self.initial or messagebox.askyesno(
            local(self, "Discard changes?"),
            local(self, "Close this editor and discard your unsaved changes?"),
            default="no",
            parent=self,
        ):
            self.close()
        return "break"

    def expand(self) -> None:
        values = self.values()
        storage = self.read_storage()
        self.close()
        full = MovieEditor(self.window, self.movie, is_new=False)
        for key, value in values.items():
            if value == self.initial[key]:
                continue
            if key == "artwork":
                if self.pending_cover:
                    full.picture_file, full.picture_bytes = self.pending_cover
                    full.values["picture"].set(str(full.picture_file))
                    full.storage.current(tuple(STORAGE).index(storage))
                else:
                    full.clear_picture()
            elif key == "checked":
                full.checked.set(value == "True")
            elif key.startswith("custom:"):
                full.custom_writers[key[7:]](value)
            elif key in full.multiline_widgets:
                widget = full.multiline_widgets[key]
                widget.delete("1.0", "end")
                widget.insert("1.0", value)
            else:
                full.values[key].set(value)

    def save(self, event: tk.Event | None = None) -> str:
        values = self.values()
        if self.window.service.catalog is not self.catalog:
            messagebox.showerror(
                local(self, "Edit movie"),
                local(self, "The movie changed. Reopen the editor."),
                parent=self,
            )
            return "break"
        if not any(values[key].strip() for key in ("title", "translated_title", "original_title")):
            messagebox.showerror(
                local(self, "Edit movie"), local(self, "A title is required."), parent=self
            )
            return "break"
        copies = None
        try:
            if values != self.initial:
                for key, original in self.whole_originals.items():
                    if values[key] == self.initial[key]:
                        values[key] = original
                values["picture"] = self.movie.picture
                replacement = movie_from_form(self.movie, values, checked=self.checked.get())
                # Do not normalize whitespace in untouched fields or picture links.
                untouched = {
                    k: getattr(self.movie, k)
                    for k in _EDIT_TEXT_FIELDS
                    if k == "picture" or values[k] == self.initial[k]
                }
                replacement = replace(replacement, **untouched)
                changes = {
                    field.tag: field.stored(values["custom:" + field.tag])
                    for field in self.custom_fields
                    if field.kind != "ftVirtual"
                    and values["custom:" + field.tag] != self.initial["custom:" + field.tag]
                }
                if changes:
                    replacement = with_custom_values(replacement, self.catalog.metadata, changes)
                if self.pending_cover:
                    path, data = self.pending_cover
                    storage = self.read_storage()
                    link = self.cover_link()
                    if storage in {"catalog_folder", "pictures_folder"}:
                        copies = PictureCopies(self.window.service.path, storage)
                        link = copies.add(path.stem, data)
                    replacement = movie_with_picture(
                        replacement, link, embedded=data if storage == "store" else None
                    )
                elif self.clear_cover:
                    replacement = movie_with_picture(replacement, "", embedded=None)
                self.window.service.replace(
                    self.movie.number, replacement, learn=True, track_loan=True
                )
        except _SERVICE_ERRORS as error:
            if copies:
                copies.discard()
            if isinstance(error, MovieFormError):
                self.fields[error.field].focus_set()
            messagebox.showerror(
                local(self, "Could not save movie"), local_error(self, error), parent=self
            )
            return "break"
        self.close()
        self.window.refresh(reveal=self.movie.number)
        return "break"


class MovieEditor:
    """The form that adds or edits one movie."""

    def __init__(
        self,
        window: CatalogWindow,
        movie: Movie,
        *,
        is_new: bool,
        run_script_after_add: bool = False,
        shift: bool = False,
        displace_to: int | None = None,
    ) -> None:
        self.shift = shift
        self.displace_to = displace_to
        self.run_script_after_add = run_script_after_add
        self.window = window
        self.movie = movie
        self.is_new = is_new
        self.added = 0
        self.dialog = tk.Toplevel(self.window)
        self.dialog.title(local(self.window, "Add movie" if self.is_new else "Edit movie"))
        self.dialog.transient(self.window.winfo_toplevel())
        field_names = _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS
        self.values = {
            name: tk.StringVar(
                value="" if getattr(self.movie, name) is None else str(getattr(self.movie, name))
            )
            for name in field_names
        }
        self.whole_originals: dict[str, float] = {}
        if window._preferences.options.whole_ratings:
            for field in ("rating", "user_rating"):
                original = getattr(movie, field)
                if original is not None and math.isfinite(original):
                    self.whole_originals[field] = original
                    self.values[field].set(str(int(original)))
        self.checked = tk.BooleanVar(value=self.movie.checked)
        self.multiline_widgets: dict[str, tk.Text] = {}
        raw_embedded = self.movie.extras.get("native_picture_base64")
        try:
            self.picture_bytes = (
                base64.b64decode(raw_embedded, validate=True)
                if isinstance(raw_embedded, str) and raw_embedded
                else None
            )
        except ValueError:
            self.picture_bytes = None
        # The file chosen in this editor, which a copy is named after.
        self.picture_file: Path | None = None
        if is_new and movie.picture:
            self._read_default_picture()
        self.storage_start = "store" if self.picture_bytes and not self.picture_file else "link"
        self._build_canvas()
        self._build_fields()
        self._build_custom_fields()
        self._build_related()
        self._start_layout()
        self._describe_fields()
        self._build_shortcuts()
        self._build_buttons()
        self._bind_keys()
        if not is_new and window._preferences.options.live_movie_row:
            self._watch_row()

    def _watch_row(self) -> None:
        """Show draft values in the list without changing the catalog or sort order."""
        table = self.window.table
        row = str(self.movie.number)
        if not table.exists(row):
            return
        initial = table.item(row, "values")
        catalog = self.window.service.catalog
        limit = self.window._preferences.options.cell_text_limit
        titles = ("title", "original_title", "translated_title")

        def preview(*args: object) -> None:
            if not table.exists(row):
                return
            movie = replace(
                self.movie,
                title=self.values["title"].get(),
                original_title=self.values["original_title"].get(),
                translated_title=self.values["translated_title"].get(),
            )
            values: list[object] = [
                initial[0],
                shown_title(movie),
                self.values["year"].get(),
                self.values["director"].get(),
                ("[x]" if self.checked.get() else "[ ]")
                if self.window.classic
                else ("☑" if self.checked.get() else "☐"),
                self.values["borrower"].get(),
                *initial[6:],
            ]
            limit_grid_text(values, limit)
            table.item(row, values=values)

        watched: list[tk.Variable] = [
            self.checked,
            *(self.values[k] for k in (*titles, "year", "director", "borrower")),
        ]
        traces = [(v, v.trace_add("write", preview)) for v in watched]

        def restore(event: tk.Event) -> None:
            if event.widget is self.dialog:
                for variable, token in traces:
                    variable.trace_remove("write", token)
                if (
                    self.window.service.catalog is catalog
                    and table.winfo_exists()
                    and table.exists(row)
                ):
                    table.item(row, values=initial)

        self.dialog.bind("<Destroy>", restore, add="+")

    def _read_default_picture(self) -> None:
        """Load the default picture, so that it can be stored or copied like a chosen one."""
        path = linked_picture_path(self.movie.picture, self.window.service.path)
        try:
            data = path.read_bytes() if path is not None else b""
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            return
        self.picture_bytes = self.window.service.fitted_picture(data)
        self.picture_file = path

    def _build_canvas(self) -> None:
        # Larger text needs more room, up to the width of the screen.
        width = max(760, round(570 * float(self.dialog.tk.call("tk", "scaling"))))
        width = min(width, max(760, self.dialog.winfo_screenwidth() - 40))
        self.canvas = tk.Canvas(self.dialog, highlightthickness=0, width=width, height=600)
        scrollbar = ttk.Scrollbar(self.dialog, orient="vertical", command=self.canvas.yview)
        self.fields_frame = ttk.Frame(self.canvas)
        self.fields_frame.bind(
            "<Configure>",
            lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.fields_frame, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        scrollbar.grid(row=1, column=1, sticky="nsw")
        self.dialog.rowconfigure(1, weight=1)
        self.dialog.columnconfigure(0, weight=1)

    def _build_fields(self) -> None:
        self.field_labels: dict[str, ttk.Label] = {}
        self.field_widgets: dict[str, tk.Widget] = {}
        self.section_targets: dict[str, tuple[ttk.LabelFrame, tk.Widget]] = {}
        # One independent grid per row (not one shared grid per group): grid
        # column widths are uniform across every row sharing one grid master,
        # so the Picture row's much wider composite Entry-plus-buttons widget
        # would otherwise force every other row in the same group to match
        # its column width. Scoping each row to its own Frame keeps that
        # widening local to the row that actually needs it.
        self.rows: list[tuple[ttk.Frame, tuple[str, ...]]] = []
        self.label_width = max(len(local(self.dialog, label)) for label in _EDIT_LABELS)

        for group_title, group_rows in _EDIT_FIELD_GROUPS:
            group = ttk.LabelFrame(self.fields_frame, text=local(self.dialog, group_title))
            group.pack(fill="x", padx=8, pady=(4, 8))
            for row_fields in group_rows:
                self.build_row(group, row_fields)
            has_picture = any("picture" in row_fields for row_fields in group_rows)
            first = self.poster_entry if has_picture else self.field_widgets[group_rows[0][0]]
            self.section_targets[group_title] = (group, first)
            if group_title == _EDIT_CHECKED_GROUP_TITLE:
                self.checked_check = ttk.Checkbutton(
                    group, text=local(self.dialog, "Checked"), variable=self.checked
                )
                self.checked_check.pack(anchor="w", padx=8, pady=4)

    def _build_custom_fields(self) -> None:
        self.metadata = self.window.service.catalog.metadata
        shown = shown_custom_fields(self.movie, self.metadata)
        self.custom_fields = [field for field in shown if field.kind != "ftVirtual"]
        self.custom_writers: dict[str, Callable[[str], None]] = {}
        self.custom_readers: dict[str, Callable[[], str]] = {}
        self.custom_widgets: dict[str, tk.Widget] = {}
        if shown:
            custom_group = ttk.LabelFrame(
                self.fields_frame, text=local(self.dialog, "Custom Fields")
            )
            custom_group.pack(fill="x", padx=8, pady=(4, 8))
            self.field_grid = FieldGrid(self, custom_group, shown)

    def _build_related(self) -> None:
        extras = supplementary_rows(self.movie)
        if extras or self.movie.borrower:
            related_group = ttk.LabelFrame(self.fields_frame, text="Extras and Loan")
            related_group.pack(fill="x", padx=8, pady=(4, 8))
            summary = tk.Text(related_group, height=4, width=30, wrap="word")
            summary.pack(fill="x", padx=8, pady=4)
            lines = [
                local(self.dialog, "Loaned to {name}").format(name=self.movie.borrower)
                if self.movie.borrower
                else local(self.dialog, "Available")
            ]
            extra = local(self.dialog, "Extra {number}")
            lines.extend(
                row.title or extra.format(number=index) for index, row in enumerate(extras, 1)
            )
            summary.insert("1.0", "\n".join(lines))
            summary.configure(state="disabled")
            self.section_targets["Extras and Loan"] = (related_group, summary)
        if values := extra_values(self.movie, self.metadata):
            group = ttk.LabelFrame(self.fields_frame, text=local(self.dialog, "Extra Values"))
            group.pack(fill="x", padx=8, pady=(4, 8))
            ttk.Label(
                group,
                text=local(self.dialog, "To edit one, make a custom field of it: {menu}").format(
                    menu=f"{local(self.dialog, 'Movie')} → {local(self.dialog, 'Extra Values...')}"
                ),
                wraplength=560,
            ).pack(anchor="w", padx=8, pady=(4, 0))
            text = tk.Text(group, height=min(6, len(values) + 1), width=30, wrap="word")
            text.pack(fill="x", padx=8, pady=4)
            text.insert("1.0", "\n".join(f"{item.name}: {item.value}" for item in values))
            text.configure(state="disabled")
            self.section_targets["Extra Values"] = (group, text)

    def _start_layout(self) -> None:
        # The width that each row needs side by side, and whether it is laid out so.
        self.shown_width = 0
        self.row_widths: list[int] = []
        self.wide_rows: list[bool] = []
        self.canvas.bind("<Configure>", self.on_canvas_configure)
        self.relayout(760)
        self.error_label: ttk.Label | None = None

    def _describe_fields(self) -> None:
        self.names = {
            widget: str(self.field_labels[key].cget("text"))
            for key, widget in self.field_widgets.items()
        }
        self.names[self.checked_check] = local(self.dialog, "Checked")
        self.names.update(
            {self.custom_widgets[field.tag]: field.label for field in self.custom_fields}
        )
        self.dialog.bind(
            "<F1>",
            lambda _: messagebox.showinfo(
                local(self.dialog, "Current field"),
                local(self.dialog, describe(self.dialog, self.names)),
                parent=self.dialog,
            ),
        )
        self.dialog.bind("<FocusIn>", self.on_field_focus)

    def _build_shortcuts(self) -> None:
        shortcuts = ttk.Frame(self.dialog)
        shortcuts.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
        navigation = ttk.Menubutton(shortcuts, text=local(self.dialog, "Go to section"))
        section_menu = tk.Menu(navigation, tearoff=False)

        def jump(label: str, event: tk.Event | None = None) -> None:
            self.jump_to_section(*self.section_targets[label])

        for number, label in enumerate(self.section_targets, 1):
            shortcut = f"Ctrl+{number}" if number <= 9 else ""
            if shortcut:
                self.dialog.bind(f"<Control-Key-{number}>", functools.partial(jump, label))
            section_menu.add_command(
                accelerator=shortcut,
                label=local(self.dialog, label),
                command=functools.partial(jump, label),
            )
        navigation.configure(menu=section_menu)
        navigation.pack(side="left")

        ttk.Button(
            shortcuts, text=local(self.dialog, "Find a field"), command=self.find_field
        ).pack(side="left", padx=6)
        if "Custom Fields" in self.section_targets:
            ttk.Button(
                shortcuts,
                text=local(self.dialog, "Custom Fields"),
                command=functools.partial(jump, "Custom Fields"),
            ).pack(side="left")
        if not self.is_new:
            ttk.Label(
                shortcuts, text=shown_title(self.movie), anchor="e", width=1, font="TkHeadingFont"
            ).pack(side="right", expand=True, fill="x", padx=8)
        self.dialog.bind("<Control-f>", self.find_field)
        if sys.platform == "darwin":
            self.dialog.bind("<Command-f>", self.find_field)

    def _build_buttons(self) -> None:
        self.initial = self.draft_state()
        buttons = ttk.Frame(self.dialog)
        buttons.grid(row=2, column=0, columnspan=2, sticky="e", padx=8, pady=10)
        visible_rows = self.window.table.get_children()
        current = str(self.movie.number)
        if not self.is_new and current in visible_rows:
            index = visible_rows.index(current)
            ttk.Label(
                buttons, text=f"#{current}   ·   {index + 1} / {len(visible_rows)}", anchor="w"
            ).pack(side="left", padx=(4, 16))
            for offset, label in ((-1, "Previous"), (1, "Next")):
                target_index = index + offset
                button = ttk.Button(buttons, text=local(self.dialog, label))
                if 0 <= target_index < len(visible_rows):
                    button.configure(
                        command=functools.partial(self.move, visible_rows[target_index])
                    )
                    sequence = "<Control-Prior>" if offset < 0 else "<Control-Next>"
                    self.dialog.bind(
                        sequence, functools.partial(self.move_shortcut, visible_rows[target_index])
                    )
                else:
                    button.state(["disabled"])
                button.pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text=local(self.dialog, "Cancel"), command=self.cancel).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(buttons, text=local(self.dialog, "Save"), command=self.accept).pack(side="left")

    def _bind_keys(self) -> None:
        self.dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        self.dialog.bind("<Escape>", self.cancel)
        self.dialog.bind("<Control-s>", self.save_shortcut)
        if sys.platform == "darwin":
            self.dialog.bind("<Command-s>", self.save_shortcut)
        self.dialog.bind("<Return>", self.enter)
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.dialog.bind(event, self.scroll)
        make_modal(self.dialog, focus=self.field_widgets["title"])

    def enter(self, event: tk.Event) -> None:
        # Keep multiline fields and command buttons from submitting the entire editor.
        if isinstance(event.widget, ttk.Button):
            event.widget.invoke()
        elif isinstance(event.widget, ttk.Entry) and not isinstance(event.widget, ttk.Combobox):
            self.accept()

    def scroll(self, event: tk.Event) -> None:
        if isinstance(event.widget, (ttk.Combobox, tk.Text, ttk.Scrollbar)):
            return
        direction = -1 if event.num == 4 or event.delta > 0 else 1
        self.canvas.yview_scroll(direction, "units")

    def build_row(self, group: ttk.LabelFrame, row_fields: tuple[str, ...]) -> None:
        row_frame = ttk.Frame(group)
        row_frame.pack(fill="x")
        for name in row_fields:
            value = self.values[name]
            self.field_labels[name] = ttk.Label(
                row_frame,
                text=local(self.dialog, name.replace("_", " ").title()),
                width=self.label_width,
            )
            if name in _EDIT_MULTILINE_FIELDS:
                text = tk.Text(row_frame, width=_EDIT_FIELD_FULL_WIDTH, height=5, wrap="word")
                text.insert("1.0", value.get())
                self.multiline_widgets[name] = text
                self.field_widgets[name] = text
                continue
            if name == "picture":
                self.field_widgets[name] = self.build_picture(row_frame)
                continue
            if name == "color_tag":
                self.field_widgets[name] = ColorTagButton(self.window, row_frame, value)
                continue
            if name == "borrower":
                self.field_widgets[name] = ttk.Combobox(
                    row_frame,
                    textvariable=value,
                    width=_EDIT_FIELD_FULL_WIDTH,
                    values=self.window.service.borrowers(),
                    height=16,
                )
                continue
            if name in SUGGESTED_FIELDS:
                self.field_widgets[name] = list_box(
                    self.window, row_frame, name, textvariable=value, width=_EDIT_FIELD_FULL_WIDTH
                )
                continue
            entry = ttk.Entry(row_frame, textvariable=value, width=_EDIT_FIELD_FULL_WIDTH)
            self.field_widgets[name] = entry
            if name == "url":
                self.link_tools = ttk.Frame(row_frame)
                ttk.Button(
                    self.link_tools,
                    text=local(self.dialog, "Choose Linked File…"),
                    command=self.choose_link,
                ).pack(side="left")
                ttk.Button(
                    self.link_tools,
                    text=local(self.dialog, "Open Folder"),
                    command=lambda: _open_link_folder(
                        self.window, self.values["url"].get(), self.dialog
                    ),
                ).pack(side="left", padx=(4, 0))
            if name == "file_path":
                self.file_button = ttk.Button(
                    row_frame, text=local(self.dialog, "Choose File…"), command=self.choose_file
                )
        self.rows.append((row_frame, row_fields))

    def choose_link(self) -> None:
        link = _ask_linked_file(self.window, self.values["url"].get(), self.dialog)
        if link:
            self.values["url"].set(link)

    def choose_file(self) -> None:
        """Fill in the path of the movie's media file."""
        selected = pick(
            self.window,
            "media",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=local(self.dialog, "Choose a media file for this movie"),
        )
        if selected:
            self.values["file_path"].set(selected)

    def choose_picture(self) -> None:
        selected = pick(
            self.window,
            "pictures",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=local(self.dialog, "Choose poster"),
            filetypes=_IMAGE_FILETYPES,
        )
        if not selected:
            return
        try:
            with Image.open(selected) as image:
                image.verify()
            data = Path(selected).read_bytes()
            self.picture_bytes = self.window.service.fitted_picture(data)
            self.picture_file = Path(selected)
        except (OSError, UnidentifiedImageError) as error:
            messagebox.showerror(
                local(self.dialog, "Invalid poster"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        selected_path = Path(selected)
        try:
            display_path = selected_path.resolve().relative_to(
                self.window.service.path.parent.resolve()
            )
        except ValueError:
            display_path = selected_path
        self.values["picture"].set(str(display_path))

    def clear_picture(self) -> None:
        self.picture_bytes = None
        self.picture_file = None
        self.storage.current(tuple(STORAGE).index("link"))
        self.values["picture"].set("")

    def crop_picture(self) -> None:
        if self.picture_bytes is None:
            messagebox.showerror(
                local(self.dialog, "Crop picture"),
                local(self.window, "Choose a poster before cropping."),
                parent=self.dialog,
            )
            return

        def apply_crop(box: tuple[int, int, int, int]) -> None:
            if self.picture_bytes is not None:
                self.picture_bytes = crop_image_bytes(self.picture_bytes, box)

        try:
            open_crop_dialog(self.dialog, self.picture_bytes, on_apply=apply_crop)
        except (OSError, UnidentifiedImageError) as error:
            messagebox.showerror(
                local(self.dialog, "Crop picture"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )

    def build_picture(self, row_frame: ttk.Frame) -> ttk.Frame:
        # A single composite widget (Entry + its buttons),
        # not a bare Entry beside a separately gridded
        # controls frame: pack, not grid, sizes it from its
        # own content only, so it cannot distort any other
        # row's column widths. Its own internal packing also
        # reflows (see layout_picture): the buttons sit under the
        # entry, on one line in wide mode and two in narrow mode.
        wrapper = ttk.Frame(row_frame)
        self.poster_entry = ttk.Entry(
            wrapper, textvariable=self.values["picture"], width=_EDIT_FIELD_FULL_WIDTH
        )
        self.picture_buttons = ttk.Frame(wrapper)
        browse_button = ttk.Button(
            self.picture_buttons, text=local(self.dialog, "Browse"), command=self.choose_picture
        )
        crop_button = ttk.Button(
            self.picture_buttons, text=local(self.dialog, "Crop"), command=self.crop_picture
        )
        clear_button = ttk.Button(
            self.picture_buttons, text=local(self.dialog, "Clear"), command=self.clear_picture
        )
        self.storage, self.read_storage = storage_box(
            self.picture_buttons, self.window, start=self.storage_start
        )
        self.picture_controls = (browse_button, crop_button, clear_button, self.storage)
        return wrapper

    def layout_picture(self, wide: bool) -> None:
        browse_button, crop_button, clear_button, keep_box = self.picture_controls
        self.poster_entry.pack_forget()
        self.picture_buttons.pack_forget()
        for button in self.picture_controls:
            button.grid_forget()
        if wide:
            # All four side by side: this row has plenty
            # of width once wide.
            browse_button.grid(row=0, column=0)
            crop_button.grid(row=0, column=1, padx=4)
            clear_button.grid(row=0, column=2)
            keep_box.grid(row=0, column=3, padx=(4, 0))
            # The buttons need most of the row, so the path gets a line of its own.
            self.poster_entry.pack(side="top", fill="x")
            self.picture_buttons.pack(side="top", anchor="w", pady=(4, 0))
        else:
            # A 2x2 grid, not one row of four: a narrow
            # window's own width is not known in
            # advance, and one row risks the same
            # pack-order overflow this replaces.
            browse_button.grid(row=0, column=0)
            crop_button.grid(row=0, column=1, padx=4, sticky="w")
            clear_button.grid(row=1, column=0, pady=(4, 0))
            keep_box.grid(row=1, column=1, padx=4, pady=(4, 0))
            self.poster_entry.pack(side="top", fill="x")
            self.picture_buttons.pack(side="top", anchor="w", pady=(4, 0))

    def layout_row(self, row_frame: ttk.Frame, row_fields: tuple[str, ...], wide: bool) -> None:
        """Grid *row_fields* into *row_frame*, side by side only in wide
        (landscape) mode; narrow (portrait) mode always gives each field
        its own row. Each row_frame is its own independent grid, so this
        never affects any other row's column widths."""
        for name in row_fields:
            self.field_labels[name].grid_forget()
            self.field_widgets[name].grid_forget()
        paired = wide and len(row_fields) > 1
        # In a narrow window the fields take the width that the labels leave.
        stretch = not wide or any(name in _EDIT_STRETCH_FIELDS for name in row_fields)
        row_frame.columnconfigure(1, weight=int(stretch))
        for slot, name in enumerate(row_fields):
            column = slot * 2 if paired else 0
            label = self.field_labels[name]
            # Long labels leave less space, so the labels after the first one get no extra width.
            roomy = not column or self.label_width <= _EDIT_LABEL_WIDTH
            label["width"] = self.label_width if roomy else 0
            current_row = 0 if paired else slot
            if name == "picture" and not wide:
                # Picture's own buttons need more width than a narrow
                # (portrait) window may leave beside a label column —
                # stack its label above instead of beside it, letting
                # the composite widget use the row's full width. Safe
                # to special-case unconditionally: picture is always
                # alone in its own row_fields tuple.
                self.field_labels[name].grid(
                    row=current_row, column=0, sticky="w", padx=8, pady=(4, 0)
                )
                self.field_widgets[name].grid(
                    row=current_row + 1,
                    column=0,
                    columnspan=2,
                    padx=8,
                    pady=(0, 4),
                    sticky="ew",
                )
                self.layout_picture(wide)
                continue
            self.field_labels[name].grid(row=current_row, column=column, sticky="w", padx=8, pady=4)
            if name not in _EDIT_STRETCH_FIELDS:
                width = (
                    _EDIT_FIELD_COMPACT_WIDTH.get(name, _EDIT_FIELD_FULL_WIDTH)
                    if paired
                    else _EDIT_FIELD_FULL_WIDTH
                )
                self.field_widgets[name]["width"] = width
            self.field_widgets[name].grid(
                row=current_row,
                column=column + 1,
                padx=8,
                pady=4,
                sticky="ew" if not wide or name in _EDIT_STRETCH_FIELDS else "",
            )
            if name == "picture":
                self.layout_picture(wide)
            elif name in {"url", "file_path"}:
                # Beside the path, or below it when the window is narrow.
                tools = self.file_button if name == "file_path" else self.link_tools
                tools.grid(
                    row=current_row + (not wide),
                    column=2 if wide else 1,
                    padx=8 if not wide else (0, 8),
                    pady=(0, 4) if not wide else 4,
                    sticky="w",
                )

    def relayout(self, width: int) -> None:
        self.shown_width = width
        if not self.row_widths:
            if self.wide_rows:
                return  # The size changed during the measurement below.
            self.wide_rows = [True] * len(self.rows)
            for row_frame, row_fields in self.rows:
                self.layout_row(row_frame, row_fields, True)
            self.fields_frame.update_idletasks()
            width = self.shown_width
            self.row_widths = [row_frame.winfo_reqwidth() for row_frame, _ in self.rows]
        # Long labels or large text can need more than a window that is wide otherwise.
        wide = width >= _EDIT_WIDE_LAYOUT_MIN_WIDTH
        wide_rows = [wide and need <= width - _EDIT_ROW_MARGIN for need in self.row_widths]
        if wide_rows == self.wide_rows:
            return
        for (row_frame, row_fields), now, before in zip(self.rows, wide_rows, self.wide_rows):
            if now != before:
                self.layout_row(row_frame, row_fields, now)
        self.wide_rows = wide_rows
        self.fields_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.canvas_window, width=event.width)
        self.relayout(event.width)

    def reveal_focus(self, widget: tk.Widget, *, bottom_widget: tk.Widget | None = None) -> None:
        if not str(widget).startswith(f"{self.fields_frame}."):
            return
        height = self.fields_frame.winfo_height()
        top = widget.winfo_rooty() - self.fields_frame.winfo_rooty()
        bottom_target = bottom_widget or widget
        bottom = (
            bottom_target.winfo_rooty()
            - self.fields_frame.winfo_rooty()
            + bottom_target.winfo_height()
        )
        visible_top = self.canvas.canvasy(0)
        available = self.canvas.winfo_height()
        if top < visible_top:
            self.canvas.yview_moveto(top / max(1, height))
        elif bottom > visible_top + available:
            target = min(top, max(0, bottom - available + 4))
            self.canvas.yview_moveto(target / max(1, height))

    def show_field_error(self, widget: tk.Widget, message: str) -> None:
        self.error_label = ttk.Label(
            widget.master, text=message, wraplength=max(180, self.canvas.winfo_width() - 24)
        )
        self.error_label.grid(row=2, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 4))
        self.dialog.update_idletasks()
        widget.focus_set()
        self.reveal_focus(widget, bottom_widget=self.error_label)

    def on_field_focus(self, event: tk.Event) -> None:
        if isinstance(event.widget, tk.Widget):
            self.reveal_focus(event.widget)

    def jump_to_section(self, section: ttk.LabelFrame, widget: tk.Widget) -> None:
        top = section.winfo_rooty() - self.fields_frame.winfo_rooty()
        self.canvas.yview_moveto(top / max(1, self.fields_frame.winfo_height()))
        widget.focus_set()

    def find_field(self, _event=None) -> str:
        targets = [
            (
                label,
                self.poster_entry.focus_set
                if widget is self.field_widgets["picture"]
                else widget.focus_set,
            )
            for widget, label in self.names.items()
        ]
        choose(self.dialog, "Find a field", targets)
        return "break"

    def read_form(self) -> Movie | None:
        """Return the edited movie, or None after showing what is wrong."""
        try:
            values = {name: value.get() for name, value in self.values.items()}
            for name, original in self.whole_originals.items():
                if values[name] == str(int(original)):
                    values[name] = str(original)
            replacement = movie_from_form(
                self.movie,
                values,
                checked=self.checked.get(),
            )
            storage = self.read_storage()
            if storage in {"store", "catalog_folder", "pictures_folder"} and not self.picture_bytes:
                raise ValueError(local(self.dialog, "Browse for a picture before storing it."))
            link = self.values["picture"].get()
            if storage == "relative" and self.picture_file is not None:
                link = relative_link(self.picture_file, self.window.service.path)
            replacement = movie_with_picture(
                replacement, link, embedded=self.picture_bytes if storage == "store" else None
            )
        except MovieFormError as error:
            template = local(self.dialog, error.message)
            self.show_field_error(
                self.field_widgets[error.field],
                local_error(self.dialog, error)
                if template == error.message
                else template.format(label=self.field_labels[error.field].cget("text")),
            )
            return None
        except (TypeError, ValueError) as error:
            messagebox.showerror(
                local(self.dialog, "Invalid movie"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return None
        changes = {}
        for field in self.custom_fields:
            value = self.custom_readers[field.tag]()
            if value != field.value:
                try:
                    changes[field.tag] = field.stored(value)
                except ValueError as error:
                    self.show_field_error(
                        self.custom_widgets[field.tag], local_error(self.dialog, error)
                    )
                    return None
        try:
            replacement = with_custom_values(replacement, self.metadata, changes)
        except (TypeError, ValueError) as error:
            messagebox.showerror(
                local(self.dialog, "Invalid movie"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return None
        return replacement

    def persist(self) -> bool:
        if self.error_label is not None:
            self.error_label.destroy()
            self.error_label = None
        for name, widget in self.multiline_widgets.items():
            self.values[name].set(widget.get("1.0", "end-1c"))
        if not any(
            self.values[name].get().strip()
            for name in ("title", "translated_title", "original_title")
        ):
            self.show_field_error(
                self.field_widgets["title"], local(self.dialog, "A title is required.")
            )
            return False
        replacement = self.read_form()
        if replacement is None:
            return False
        copies = None
        try:
            if self.read_storage() in {"catalog_folder", "pictures_folder"}:
                copies = PictureCopies(self.window.service.path, self.read_storage())
                name = shown_title(replacement)
                if self.picture_file is not None:
                    name = self.picture_file.stem
                link = copies.add(name, self.picture_bytes or b"")
                replacement = movie_with_picture(replacement, link, embedded=None)
            if self.is_new:
                added = self.window.service.add(
                    replacement,
                    number=self.movie.number or None,
                    learn=True,
                    track_loan=True,
                    shift=self.shift,
                    displace_to=self.displace_to,
                )
                self.added = added.number
            else:
                self.window.service.replace(
                    self.movie.number, replacement, learn=True, track_loan=True
                )
        except _SERVICE_ERRORS as error:
            if copies is not None:
                copies.discard()
            if isinstance(error, CatalogChanged) and _compare_draft(self):
                return False
            title = local(self.dialog, "Could not save movie")
            # With another place for the catalog, the same edits can be saved again.
            return saved_elsewhere(self.window, self.dialog, title, error) and self.persist()
        note_used_values(
            self.window, {name: [getattr(replacement, name)] for name in SUGGESTED_FIELDS}
        )
        self.window.refresh(reveal=None if self.is_new else self.movie.number)
        self.window._report_catalog_action("Movie saved. Undo reverses this change.")
        return True

    def accept(self) -> None:
        if self.persist():
            self.dialog.destroy()
            if self.is_new:
                if self.run_script_after_add:
                    self.window._movie_added(self.added, run_script=True)
                else:
                    self.window._movie_added(self.added)

    def draft_state(
        self,
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str], bool, str, bytes | None]:
        return (
            {
                name: value.get()
                for name, value in self.values.items()
                if name not in self.multiline_widgets
            },
            {name: widget.get("1.0", "end-1c") for name, widget in self.multiline_widgets.items()},
            {tag: read() for tag, read in self.custom_readers.items()},
            self.checked.get(),
            self.read_storage(),
            self.picture_bytes,
        )

    def cancel(self, _event=None) -> str:
        if self.draft_state() == self.initial or messagebox.askyesno(
            local(self.dialog, "Discard changes?"),
            local(self.dialog, "Close this editor and discard your unsaved changes?"),
            default="no",
            parent=self.dialog,
        ):
            self.dialog.destroy()
        return "break"

    def save_shortcut(self, _event: tk.Event) -> str:
        self.accept()
        return "break"

    def move_shortcut(self, target: str, _event: tk.Event) -> str:
        self.move(target)
        return "break"

    def move(self, target: str) -> None:
        if self.draft_state() != self.initial:
            decision = messagebox.askyesnocancel(
                local(self.dialog, "Save movie changes?"),
                local(self.dialog, "Save your edits before opening another movie?"),
                default="cancel",
                parent=self.dialog,
            )
            if decision is None or (decision and not self.persist()):
                return
        self.dialog.destroy()
        if self.window.table.exists(target):
            self.window._reveal_movie_row(target)
            self.window._dialog(self.window.service.catalog.get(int(target)), is_new=False)


def _compare_draft(editor: MovieEditor) -> bool:
    """Compare changed fields only when record identity and the custom schema still agree."""
    from .application import CatalogService
    from .identity import KEY, identity_maps

    state = editor.draft_state()
    service = editor.window.service
    if (
        editor.is_new
        or service.dirty
        or state[4:] != editor.initial[4:]
        or state[0]["picture"] != editor.initial[0]["picture"]
    ):
        return False
    number = editor.movie.number
    try:
        fresh = CatalogService(service.path)
        latest = fresh.catalog.get(number)
        metadata = fresh.catalog.metadata
        if KEY in metadata or KEY in editor.metadata:
            if (
                identity_maps(metadata)[0][str(number)]
                != identity_maps(editor.metadata)[0][str(number)]
            ):
                return False
        fields = {f.tag: f for f in shown_custom_fields(latest, metadata) if f.kind != "ftVirtual"}
        if {f.tag: f.kind for f in editor.custom_fields} != {
            tag: f.kind for tag, f in fields.items()
        }:
            return False
    except _SERVICE_ERRORS:
        return False
    differences: dict[str, tuple[str, str, str]] = {}
    for name, value in (state[0] | state[1]).items():
        old = (editor.initial[0] if name in state[0] else editor.initial[1])[name]
        if old != value:
            current = getattr(latest, name)
            differences[name] = (
                str(editor.field_labels[name]["text"]),
                "" if current is None else str(current),
                value,
            )
    if state[3] != editor.initial[3]:
        differences["checked"] = (
            local(editor.dialog, "Checked"),
            str(latest.checked),
            str(state[3]),
        )
    for tag, value in state[2].items():
        if editor.initial[2][tag] != value:
            field = fields[tag]
            differences["custom:" + tag] = (field.label, field.value, value)
    if not differences:
        return False

    dialog = tk.Toplevel(editor.dialog)
    dialog.transient(editor.dialog)
    dialog.title(local(editor.dialog, "Compare fields"))
    ttk.Label(dialog, text=f"#{number}  {shown_title(latest)}", wraplength=620).pack(
        anchor="w", padx=10, pady=8
    )
    ttk.Label(
        dialog,
        text=local(
            dialog,
            "Select the edits to keep, then review before saving. Reloading clears Undo. Check the movie number and title first.",
        ),
        wraplength=620,
    ).pack(anchor="w", padx=10, pady=(0, 8))
    body = ttk.Frame(dialog)
    body.pack(fill="both", expand=True, padx=10)
    table = ttk.Treeview(
        body, columns=("name", "current", "draft"), show="headings", height=7, selectmode="extended"
    )
    for key, label, width in (
        ("name", "Field", 150),
        ("current", "Current", 235),
        ("draft", "Submitted draft", 235),
    ):
        table.heading(key, text=local(dialog, label), anchor="w")
        table.column(key, width=width, anchor="w")
    scroll = ttk.Scrollbar(body, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    for name, values in differences.items():
        table.insert("", "end", iid=name, values=[" ".join(text.splitlines()) for text in values])
    table.focus(next(iter(differences)))
    # Long descriptions and multiline custom fields must be readable in full.
    detail = ttk.Frame(dialog)
    detail.pack(fill="both", expand=True, padx=10, pady=(8, 0))
    detail.rowconfigure(1, weight=1)
    panels = []
    for column, caption in enumerate(("Current", "Submitted draft")):
        detail.columnconfigure(column, weight=1, uniform="values")
        ttk.Label(detail, text=local(dialog, caption)).grid(row=0, column=column, sticky="w")
        pane = ttk.Frame(detail)
        pane.grid(row=1, column=column, sticky="nsew", padx=(0, 4))
        text = tk.Text(pane, height=5, width=30, wrap="word", state="disabled")
        bar = ttk.Scrollbar(pane, command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        panels.append(text)

    def inspect(_event: tk.Event | None = None) -> None:
        key = table.focus()
        if key:
            for panel, value in zip(panels, differences[key][1:]):
                panel.configure(state="normal")
                panel.delete("1.0", tk.END)
                panel.insert("1.0", value)
                panel.configure(state="disabled")
        restore.state(["!disabled"] if table.selection() else ["disabled"])

    controls = ttk.Frame(dialog, padding=10)
    controls.pack(fill="x")

    def close() -> None:
        dialog.destroy()
        editor.dialog.grab_set()

    def review() -> None:
        selected = table.selection()
        if not selected:
            dialog.bell()
            return
        try:
            service.reload(expected=fresh.file_revision)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(dialog.title(), local_error(dialog, error), parent=dialog)
            close()
            return
        editor.window._discard_untracked_selection()
        editor.window.refresh(reveal=number)
        replacement = MovieEditor(editor.window, service.catalog.get(number), is_new=False)
        for key in selected:
            value = differences[key][2]
            if key == "checked":
                replacement.checked.set(state[3])
            elif key.startswith("custom:"):
                replacement.custom_writers[key[7:]](value)
            elif key in replacement.multiline_widgets:
                box = replacement.multiline_widgets[key]
                box.delete("1.0", tk.END)
                box.insert("1.0", value)
            else:
                replacement.values[key].set(value)
        editor.dialog.destroy()

    def save_as() -> None:
        close()
        previous = service.path
        editor.window.save_as()
        if service.path != previous:
            editor.accept()

    ttk.Button(controls, text=local(dialog, "Save As"), command=save_as).pack(side="left")
    restore = ttk.Button(controls, text=local(dialog, "Review selected edits"), command=review)
    restore.pack(side="right")
    table.bind("<<TreeviewSelect>>", inspect)
    table.bind("<Control-a>", lambda _: table.selection_set(table.get_children()))
    inspect()
    ttk.Button(controls, text=local(dialog, "Cancel"), command=close).pack(side="right", padx=6)
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", lambda _: close())
    make_modal(dialog, focus=table)
    return True
