"""Movie form for one movie and field changes for a selection."""

from __future__ import annotations

import base64
import functools
import math
import sys
import tkinter as tk
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError

from .custom_fields import editable_custom_fields, with_custom_values
from .gui_common import _IMAGE_FILETYPES, _SERVICE_ERRORS, make_modal
from .gui_pictures import crop_image_bytes, open_crop_dialog
from .model import Movie
from .supplementary import supplementary_rows
from .translations import local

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
_EDIT_LABEL_WIDTH = max(
    len(name.replace("_", " ").title())
    for name in _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS
)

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
    ("Media", (("media_label", "media_type"), ("source",))),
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

# Entry width (characters), used only for a field placed in a landscape-mode
# paired row; a field alone on its row, or any field in portrait/narrow
# mode, always uses _EDIT_FIELD_FULL_WIDTH instead.
_EDIT_FIELD_COMPACT_WIDTH: dict[str, int] = {
    "media_label": 18,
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


class MovieFormError(ValueError):
    """Validation failure that belongs to a specific movie form field."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message.format(field=field.replace("_", " ")))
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
            raise MovieFormError(name, "{field} must be an integer") from error
    for name in _EDIT_FLOAT_FIELDS:
        raw = values[name].strip()
        try:
            number = float(raw) if raw else None
        except ValueError as error:
            raise MovieFormError(name, "{field} must be a number") from error
        if number is not None:
            if not math.isfinite(number):
                raise MovieFormError(name, "{field} must be a finite number")
            if name in {"rating", "user_rating"} and not 0 <= number <= 10:
                raise MovieFormError(name, "{field} must be between 0 and 10")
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
    value = ttk.Entry(dialog, textvariable=text, width=32)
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
                local(dialog, "Could not update selection"), str(error), parent=dialog
            )
            hint.configure(
                text=local(self, "Edit not applied. Your draft is here. Retry or cancel.")
            )
            (submit if clear.get() else value).focus_set()
            return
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
    dialog = tk.Toplevel(self)
    dialog.title(local(self, "Add movie" if is_new else "Edit movie"))
    dialog.transient(self.winfo_toplevel())
    field_names = _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS
    values = {
        name: tk.StringVar(value="" if getattr(movie, name) is None else str(getattr(movie, name)))
        for name in field_names
    }
    checked = tk.BooleanVar(value=movie.checked)
    multiline_widgets: dict[str, tk.Text] = {}
    raw_embedded = movie.extras.get("native_picture_base64")
    try:
        picture_bytes = (
            base64.b64decode(raw_embedded, validate=True)
            if isinstance(raw_embedded, str) and raw_embedded
            else None
        )
    except ValueError:
        picture_bytes = None
    embed_picture = tk.BooleanVar(value=picture_bytes is not None)
    canvas = tk.Canvas(dialog, highlightthickness=0, width=760, height=600)
    scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
    fields_frame = ttk.Frame(canvas)
    fields_frame.bind(
        "<Configure>",
        lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas_window = canvas.create_window((0, 0), window=fields_frame, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.grid(row=1, column=0, sticky="nsew")
    scrollbar.grid(row=1, column=1, sticky="nsw")
    dialog.rowconfigure(1, weight=1)
    dialog.columnconfigure(0, weight=1)

    title_entry: ttk.Entry | None = None
    field_labels: dict[str, ttk.Label] = {}
    field_widgets: dict[str, tk.Widget] = {}
    field_reflow: dict[str, Callable[[bool], None]] = {}
    section_targets: dict[str, tuple[ttk.LabelFrame, tk.Widget]] = {}
    checked_group: ttk.LabelFrame | None = None
    # One independent grid per row (not one shared grid per group): grid
    # column widths are uniform across every row sharing one grid master,
    # so the Picture row's much wider composite Entry-plus-buttons widget
    # would otherwise force every other row in the same group to match
    # its column width. Scoping each row to its own Frame keeps that
    # widening local to the row that actually needs it.
    rows: list[tuple[ttk.Frame, tuple[str, ...]]] = []

    for group_title, group_rows in _EDIT_FIELD_GROUPS:
        group = ttk.LabelFrame(fields_frame, text=local(dialog, group_title))
        group.pack(fill="x", padx=8, pady=(4, 8))
        if group_title == _EDIT_CHECKED_GROUP_TITLE:
            checked_group = group
        for row_fields in group_rows:
            row_frame = ttk.Frame(group)
            row_frame.pack(fill="x")
            if any(name in _EDIT_STRETCH_FIELDS for name in row_fields):
                row_frame.columnconfigure(1, weight=1)
            for name in row_fields:
                value = values[name]
                field_labels[name] = ttk.Label(
                    row_frame,
                    text=local(dialog, name.replace("_", " ").title()),
                    width=_EDIT_LABEL_WIDTH,
                )
                if name in _EDIT_MULTILINE_FIELDS:
                    text = tk.Text(row_frame, width=_EDIT_FIELD_FULL_WIDTH, height=5, wrap="word")
                    text.insert("1.0", value.get())
                    multiline_widgets[name] = text
                    field_widgets[name] = text
                    continue
                if name == "picture":
                    picture_value = value

                    def choose_picture() -> None:
                        nonlocal picture_bytes
                        selected = filedialog.askopenfilename(
                            parent=dialog,
                            title=local(dialog, "Choose poster"),
                            filetypes=_IMAGE_FILETYPES,
                        )
                        if not selected:
                            return
                        try:
                            with Image.open(selected) as image:
                                image.verify()
                            picture_bytes = Path(selected).read_bytes()
                        except (OSError, UnidentifiedImageError) as error:
                            messagebox.showerror(
                                local(dialog, "Invalid poster"), str(error), parent=dialog
                            )
                            return
                        selected_path = Path(selected)
                        try:
                            display_path = selected_path.resolve().relative_to(
                                self.service.path.parent.resolve()
                            )
                        except ValueError:
                            display_path = selected_path
                        picture_value.set(str(display_path))  # noqa: B023

                    def clear_picture() -> None:
                        nonlocal picture_bytes
                        picture_bytes = None
                        embed_picture.set(False)
                        picture_value.set("")  # noqa: B023

                    def crop_picture() -> None:
                        if picture_bytes is None:
                            messagebox.showerror(
                                local(dialog, "Crop picture"),
                                local(self, "Choose a poster before cropping."),
                                parent=dialog,
                            )
                            return

                        def apply_crop(box: tuple[int, int, int, int]) -> None:
                            nonlocal picture_bytes
                            if picture_bytes is not None:
                                picture_bytes = crop_image_bytes(picture_bytes, box)

                        try:
                            open_crop_dialog(dialog, picture_bytes, on_apply=apply_crop)
                        except (OSError, UnidentifiedImageError) as error:
                            messagebox.showerror(
                                local(dialog, "Crop picture"), str(error), parent=dialog
                            )

                    # A single composite widget (Entry + its buttons),
                    # not a bare Entry beside a separately gridded
                    # controls frame: pack, not grid, sizes it from its
                    # own content only, so it cannot distort any other
                    # row's column widths. Its own internal packing also
                    # reflows (see field_reflow below): trailing the
                    # entry in wide mode, wrapped onto their own line
                    # in narrow mode, since the buttons alone need more
                    # width than a portrait window may have.
                    wrapper = ttk.Frame(row_frame)
                    entry = ttk.Entry(wrapper, textvariable=value, width=_EDIT_FIELD_FULL_WIDTH)
                    poster_entry = entry
                    button_row = ttk.Frame(wrapper)
                    browse_button = ttk.Button(
                        button_row, text=local(dialog, "Browse"), command=choose_picture
                    )
                    crop_button = ttk.Button(
                        button_row, text=local(dialog, "Crop"), command=crop_picture
                    )
                    clear_button = ttk.Button(
                        button_row, text=local(dialog, "Clear"), command=clear_picture
                    )
                    embed_check = ttk.Checkbutton(
                        button_row, text=local(dialog, "Embed"), variable=embed_picture
                    )

                    def layout_picture(
                        wide: bool,
                        entry: ttk.Entry = entry,
                        button_row: ttk.Frame = button_row,
                        browse_button: ttk.Button = browse_button,
                        crop_button: ttk.Button = crop_button,
                        clear_button: ttk.Button = clear_button,
                        embed_check: ttk.Checkbutton = embed_check,
                    ) -> None:
                        entry.pack_forget()
                        button_row.pack_forget()
                        for button in (browse_button, crop_button, clear_button, embed_check):
                            button.grid_forget()
                        if wide:
                            # All four side by side: this row has plenty
                            # of width once wide.
                            browse_button.grid(row=0, column=0)
                            crop_button.grid(row=0, column=1, padx=4)
                            clear_button.grid(row=0, column=2)
                            embed_check.grid(row=0, column=3, padx=(4, 0))
                            # button_row (fixed size) must be packed
                            # before entry (fill="x", expand=True): pack
                            # allocates cavity space in call order, so
                            # packing the expanding widget first can
                            # claim space a later fixed-size sibling
                            # needs, silently unmapping it instead of
                            # just shrinking the expanding one.
                            button_row.pack(side="right", padx=(4, 0))
                            entry.pack(side="left", fill="x", expand=True)
                        else:
                            # A 2x2 grid, not one row of four: a narrow
                            # window's own width is not known in
                            # advance, and one row risks the same
                            # pack-order overflow this replaces.
                            browse_button.grid(row=0, column=0)
                            crop_button.grid(row=0, column=1, padx=4)
                            clear_button.grid(row=1, column=0, pady=(4, 0))
                            embed_check.grid(row=1, column=1, padx=4, pady=(4, 0))
                            entry.pack(side="top", fill="x")
                            button_row.pack(side="top", anchor="w", pady=(4, 0))

                    field_widgets[name] = wrapper
                    section_targets[group_title] = (group, entry)
                    field_reflow[name] = layout_picture
                    continue
                entry = ttk.Entry(row_frame, textvariable=value, width=_EDIT_FIELD_FULL_WIDTH)
                field_widgets[name] = entry
                if name == "title":
                    title_entry = entry
            rows.append((row_frame, row_fields))
        section_targets.setdefault(group_title, (group, field_widgets[group_rows[0][0]]))

    assert checked_group is not None
    checked_check = ttk.Checkbutton(checked_group, text=local(dialog, "Checked"), variable=checked)
    checked_check.pack(anchor="w", padx=8, pady=4)

    metadata = self.service.catalog.metadata
    custom_fields = editable_custom_fields(movie, metadata)
    custom_readers: dict[str, Callable[[], str]] = {}
    custom_widgets: dict[str, tk.Widget] = {}
    if custom_fields:
        custom_group = ttk.LabelFrame(fields_frame, text=local(dialog, "Custom Fields"))
        custom_group.pack(fill="x", padx=8, pady=(4, 8))
        for field in custom_fields:
            custom_row = ttk.Frame(custom_group)
            custom_row.pack(fill="x")
            custom_row.columnconfigure(1, weight=1)
            label = f"{field.label} (YYYY-MM-DD)" if field.kind == "ftDate" else field.label
            ttk.Label(custom_row, text=label).grid(row=0, column=0, sticky="nw", padx=8, pady=4)
            options = ("False", "True") if field.kind == "ftBoolean" else field.choices
            if field.kind == "ftText":
                editor = tk.Text(custom_row, height=3, width=40, wrap="word")
                editor.insert("1.0", field.value)

                def read_text(editor: tk.Text = editor) -> str:
                    return editor.get("1.0", "end-1c")

                custom_readers[field.tag] = read_text
                custom_widget: tk.Widget = editor
            else:
                variable = tk.StringVar(value=field.value)
                custom_readers[field.tag] = variable.get
                if options:
                    choices = tuple(dict.fromkeys(("", *options, field.value)))
                    custom_widget = ttk.Combobox(
                        custom_row, textvariable=variable, values=choices, state="readonly"
                    )
                else:
                    custom_widget = ttk.Entry(custom_row, textvariable=variable)
            custom_widgets[field.tag] = custom_widget
            custom_widget.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
            section_targets.setdefault("Custom Fields", (custom_group, custom_widget))

    extras = supplementary_rows(movie)
    if extras or movie.borrower:
        related_group = ttk.LabelFrame(fields_frame, text="Extras and Loan")
        related_group.pack(fill="x", padx=8, pady=(4, 8))
        summary = tk.Text(related_group, height=4, width=30, wrap="word")
        summary.pack(fill="x", padx=8, pady=4)
        lines = [f"Loaned to {movie.borrower}" if movie.borrower else "Available"]
        lines.extend(row.title or f"Extra {index}" for index, row in enumerate(extras, 1))
        summary.insert("1.0", "\n".join(lines))
        summary.configure(state="disabled")
        section_targets["Extras and Loan"] = (related_group, summary)

    def layout_row(row_frame: ttk.Frame, row_fields: tuple[str, ...], wide: bool) -> None:
        """Grid *row_fields* into *row_frame*, side by side only in wide
        (landscape) mode; narrow (portrait) mode always gives each field
        its own row. Each row_frame is its own independent grid, so this
        never affects any other row's column widths."""
        for name in row_fields:
            field_labels[name].grid_forget()
            field_widgets[name].grid_forget()
        paired = wide and len(row_fields) > 1
        for slot, name in enumerate(row_fields):
            column = slot * 2 if paired else 0
            current_row = 0 if paired else slot
            if name == "picture" and not wide:
                # Picture's own buttons need more width than a narrow
                # (portrait) window may leave beside a label column —
                # stack its label above instead of beside it, letting
                # the composite widget use the row's full width. Safe
                # to special-case unconditionally: picture is always
                # alone in its own row_fields tuple.
                field_labels[name].grid(row=current_row, column=0, sticky="w", padx=8, pady=(4, 0))
                field_widgets[name].grid(
                    row=current_row + 1,
                    column=0,
                    columnspan=2,
                    padx=8,
                    pady=(0, 4),
                    sticky="ew",
                )
                if name in field_reflow:
                    field_reflow[name](wide)
                continue
            field_labels[name].grid(row=current_row, column=column, sticky="w", padx=8, pady=4)
            if name not in _EDIT_STRETCH_FIELDS:
                width = (
                    _EDIT_FIELD_COMPACT_WIDTH.get(name, _EDIT_FIELD_FULL_WIDTH)
                    if paired
                    else _EDIT_FIELD_FULL_WIDTH
                )
                field_widgets[name]["width"] = width
            field_widgets[name].grid(
                row=current_row,
                column=column + 1,
                padx=8,
                pady=4,
                sticky="ew" if name in _EDIT_STRETCH_FIELDS else "",
            )
            if name in field_reflow:
                field_reflow[name](wide)

    layout_mode: dict[str, bool | None] = {"wide": None}

    def relayout(width: int) -> None:
        wide = width >= _EDIT_WIDE_LAYOUT_MIN_WIDTH
        if wide == layout_mode["wide"]:
            return
        layout_mode["wide"] = wide
        for row_frame, row_fields in rows:
            layout_row(row_frame, row_fields, wide)
        fields_frame.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"))

    def on_canvas_configure(event: tk.Event) -> None:
        canvas.itemconfigure(canvas_window, width=event.width)
        relayout(event.width)

    canvas.bind("<Configure>", on_canvas_configure)
    relayout(760)

    error_label: ttk.Label | None = None

    def reveal_focus(widget: tk.Widget, *, bottom_widget: tk.Widget | None = None) -> None:
        if not str(widget).startswith(f"{fields_frame}."):
            return
        height = fields_frame.winfo_height()
        top = widget.winfo_rooty() - fields_frame.winfo_rooty()
        bottom_target = bottom_widget or widget
        bottom = (
            bottom_target.winfo_rooty() - fields_frame.winfo_rooty() + bottom_target.winfo_height()
        )
        visible_top = canvas.canvasy(0)
        available = canvas.winfo_height()
        if top < visible_top:
            canvas.yview_moveto(top / max(1, height))
        elif bottom > visible_top + available:
            target = min(top, max(0, bottom - available + 4))
            canvas.yview_moveto(target / max(1, height))

    def show_field_error(widget: tk.Widget, message: str) -> None:
        nonlocal error_label
        error_label = ttk.Label(
            widget.master, text=message, wraplength=max(180, canvas.winfo_width() - 24)
        )
        error_label.grid(row=2, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 4))
        dialog.update_idletasks()
        widget.focus_set()
        reveal_focus(widget, bottom_widget=error_label)

    def on_field_focus(event: tk.Event) -> None:
        if isinstance(event.widget, tk.Widget):
            reveal_focus(event.widget)

    from .accessibility import describe

    names = {widget: str(field_labels[key].cget("text")) for key, widget in field_widgets.items()}
    names[checked_check] = local(dialog, "Checked")
    names.update({custom_widgets[field.tag]: field.label for field in custom_fields})
    dialog.bind(
        "<F1>",
        lambda _: messagebox.showinfo(
            local(dialog, "Current field"),
            local(dialog, describe(dialog, names)),
            parent=dialog,
        ),
    )
    dialog.bind("<FocusIn>", on_field_focus)

    def jump_to_section(section: ttk.LabelFrame, widget: tk.Widget) -> None:
        top = section.winfo_rooty() - fields_frame.winfo_rooty()
        canvas.yview_moveto(top / max(1, fields_frame.winfo_height()))
        widget.focus_set()

    shortcuts = ttk.Frame(dialog)
    shortcuts.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
    navigation = ttk.Menubutton(shortcuts, text=local(dialog, "Go to section"))
    section_menu = tk.Menu(navigation, tearoff=False)
    for label, (section, widget) in section_targets.items():
        section_menu.add_command(
            label=local(dialog, label),
            command=functools.partial(jump_to_section, section, widget),
        )
    navigation.configure(menu=section_menu)
    navigation.pack(side="left")

    def find_field(_event=None) -> str:
        from .accessibility import choose

        targets = [
            (
                label,
                poster_entry.focus_set if widget is field_widgets["picture"] else widget.focus_set,
            )
            for widget, label in names.items()
        ]
        choose(dialog, "Find a field", targets)
        return "break"

    ttk.Button(shortcuts, text=local(dialog, "Find a field"), command=find_field).pack(
        side="left", padx=6
    )
    dialog.bind("<Control-f>", find_field)
    if sys.platform == "darwin":
        dialog.bind("<Command-f>", find_field)

    def persist() -> bool:
        nonlocal error_label
        if error_label is not None:
            error_label.destroy()
            error_label = None
        for name, widget in multiline_widgets.items():
            values[name].set(widget.get("1.0", "end-1c"))
        if not any(
            values[name].get().strip() for name in ("title", "translated_title", "original_title")
        ):
            show_field_error(field_widgets["title"], local(dialog, "A title is required."))
            return False
        try:
            replacement = movie_from_form(
                movie,
                {name: value.get() for name, value in values.items()},
                checked=checked.get(),
            )
            if embed_picture.get() and picture_bytes is None:
                raise ValueError(local(dialog, "Choose a poster before enabling Embed."))
            replacement = movie_with_picture(
                replacement,
                values["picture"].get(),
                embedded=picture_bytes if embed_picture.get() else None,
            )
        except MovieFormError as error:
            template = local(dialog, error.message)
            show_field_error(
                field_widgets[error.field],
                str(error)
                if template == error.message
                else template.format(field=field_labels[error.field].cget("text")),
            )
            return False
        except (TypeError, ValueError) as error:
            messagebox.showerror(local(dialog, "Invalid movie"), str(error), parent=dialog)
            return False
        changes = {}
        for field in custom_fields:
            value = custom_readers[field.tag]()
            if value != field.value:
                try:
                    changes[field.tag] = field.validate(value)
                except ValueError as error:
                    show_field_error(custom_widgets[field.tag], str(error))
                    return False
        try:
            replacement = with_custom_values(replacement, metadata, changes)
        except (TypeError, ValueError) as error:
            messagebox.showerror(local(dialog, "Invalid movie"), str(error), parent=dialog)
            return False
        try:
            if is_new:
                self.service.add(replacement)
            else:
                self.service.replace(movie.number, replacement)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not save movie"),
                local(dialog, "Your edits are still in the editor.") + "\n\n" + str(error),
                parent=dialog,
            )
            return False
        self.refresh(reveal=None if is_new else movie.number)
        self._report_catalog_action("Movie saved. Undo reverses this change.")
        return True

    def accept() -> None:
        if persist():
            dialog.destroy()

    def draft_state() -> tuple[
        dict[str, str], dict[str, str], dict[str, str], bool, bool, bytes | None
    ]:
        return (
            {name: value.get() for name, value in values.items() if name not in multiline_widgets},
            {name: widget.get("1.0", "end-1c") for name, widget in multiline_widgets.items()},
            {tag: read() for tag, read in custom_readers.items()},
            checked.get(),
            embed_picture.get(),
            picture_bytes,
        )

    initial = draft_state()

    def cancel(_event=None) -> str:
        if draft_state() == initial or messagebox.askyesno(
            local(dialog, "Discard changes?"),
            local(dialog, "Close this editor and discard your unsaved changes?"),
            default="no",
            parent=dialog,
        ):
            dialog.destroy()
        return "break"

    def save_shortcut(_event: tk.Event) -> str:
        accept()
        return "break"

    def move(target: str) -> None:
        if draft_state() != initial:
            decision = messagebox.askyesnocancel(
                local(dialog, "Save movie changes?"),
                local(dialog, "Save your edits before opening another movie?"),
                default="cancel",
                parent=dialog,
            )
            if decision is None or (decision and not persist()):
                return
        dialog.destroy()
        if self.table.exists(target):
            self._reveal_movie_row(target)
            self._dialog(self.service.catalog.get(int(target)), is_new=False)

    buttons = ttk.Frame(dialog)
    buttons.grid(row=2, column=0, columnspan=2, sticky="e", padx=8, pady=10)
    visible_rows = self.table.get_children()
    current = str(movie.number)
    if not is_new and current in visible_rows:
        index = visible_rows.index(current)
        for offset, label in ((-1, "Previous"), (1, "Next")):
            target_index = index + offset
            button = ttk.Button(buttons, text=local(dialog, label))
            if 0 <= target_index < len(visible_rows):
                button.configure(command=functools.partial(move, visible_rows[target_index]))
            else:
                button.state(["disabled"])
            button.pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text=local(dialog, "Cancel"), command=cancel).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text=local(dialog, "Save"), command=accept).pack(side="left")
    dialog.protocol("WM_DELETE_WINDOW", cancel)
    dialog.bind("<Escape>", cancel)
    dialog.bind("<Control-s>", save_shortcut)
    if sys.platform == "darwin":
        dialog.bind("<Command-s>", save_shortcut)
    dialog.bind("<Return>", lambda _event: accept())
    make_modal(dialog, focus=title_entry)
