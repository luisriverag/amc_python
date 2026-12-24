"""Small standard-library desktop interface for AMC Python."""

from __future__ import annotations

import argparse
import base64
import functools
import io
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageGrab, ImageTk, UnidentifiedImageError
from tkinterweb import HtmlFrame

from . import __version__, identity, updates
from .advanced_search import Predicate, compile_search
from .application import CatalogService
from .catalog import SEARCH_FIELDS, Catalog, CatalogProperties, sort_movies
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    custom_field_definitions,
    editable_custom_fields,
    populated_custom_fields,
    sort_custom_values,
    with_custom_values,
)
from .errors import CatalogError
from .html_template import _read_template, render_individual_template, render_movie_card
from .library_tools import (
    LABELS,
    REPORTS,
    media_file,
    missing_links,
    picture_image,
    render_report,
    repair_candidates,
)
from .loans import LoanEvent
from .media import (
    DEFAULT_MEDIA_EXTENSIONS,
    attach_media_pictures,
    discover_media,
    merge_media_parts,
    movie_from_media,
)
from .model import Movie
from .omdb import DEFAULT_TIMEOUT as DEFAULT_OMDB_TIMEOUT
from .omdb import (
    fetch_omdb_record,
    imdb_id_from_url,
    preview_omdb_update,
)
from .preferences import (
    AVAILABLE_TOOLBAR_COMMANDS,
    DEFAULT_TOOLBAR_COMMANDS,
    GRID_DENSITIES,
    ICON_THEMES,
    MAX_HISTORY_LIMIT,
    MIN_HISTORY_LIMIT,
    MOVIE_TABLE_COLUMNS,
    PRINT_MARGINS,
    PRINT_PAPERS,
    PRINT_PRESET_LIMIT,
    PRINT_PRESET_NAME_LIMIT,
    RECENT_CATALOG_LIMIT,
    THUMBNAIL_SIZES,
    VALID_LAYOUTS,
    VALID_VIEW_FILTERS,
    CatalogView,
    PrintPreset,
    default_preferences_path,
    load_preferences,
    save_preferences,
)
from .presentation import MOVIE_GROUP_FIELDS, filter_movies, group_movies, poster_source
from .script_files import ScriptFiles, load_script_inputs, write_script_export
from .script_web import SCRIPT_UPDATE_URL, PublisherUnits, download_script_update
from .scripts import (
    ScriptMergePreview,
    configure_script,
    inspect_script,
    load_script_configuration,
    save_script_configuration,
    sensitive_parameter,
)
from .storage import _atomic_text, default_catalog_path
from .supplementary import (
    EXTRA_DETAILS,
    SupplementaryRow,
    new_supplementary_row,
    supplementary_rows,
)
from .translations import local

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
_SEARCH_FIELD_BY_LABEL = dict(SEARCH_FIELDS)
_EXPORT_SORT_FIELDS = (
    "title",
    "original_title",
    "year",
    "director",
    "category",
    "rating",
    "length",
)
_IMAGE_FILETYPES = (
    ("Images", "*.jpg *.jpeg *.png *.gif *.bmp *.tif *.tiff *.webp"),
    ("All files", "*"),
)
# Every catalog-mutating CatalogService call the desktop makes is wrapped in
# this exact tuple. CatalogError/OSError/TypeError/ValueError are the
# documented service-layer failures; KeyError is Catalog.get()'s (and hence
# replace/remove/check-out/check-in/set-checked/picture) documented signal
# for a movie number that no longer exists, e.g. a stale selection racing
# another mutation. It belongs in every one of these boundaries, not just
# the ones a past edit happened to add it to — an uncaught KeyError here
# would surface as an unhandled Tk callback traceback instead of the same
# graceful error dialog every other expected failure gets.
_SERVICE_ERRORS = (CatalogError, OSError, TypeError, ValueError, KeyError)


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


def movie_row(movie: Movie) -> tuple[object, ...]:
    """Return the stable table values for one movie."""
    return (
        movie.number,
        movie.display_title(),
        movie.year or "",
        movie.director,
        "Yes" if movie.checked else "",
        movie.borrower,
    )


def loan_event_row(event: LoanEvent) -> tuple[object, ...]:
    """Return concise display values for a retained loan event."""
    action = "Checked out" if event.action == "out" else "Checked in"
    return (
        event.timestamp.replace("T", " ", 1),
        action,
        event.movie_number,
        event.title,
        event.borrower,
    )


def poster_size(
    width: int, height: int, *, maximum: tuple[int, int] = (320, 420)
) -> tuple[int, int]:
    """Fit an image within the poster pane without changing its aspect ratio."""
    if width < 1 or height < 1:
        raise ValueError("poster dimensions must be positive")
    scale = min(maximum[0] / width, maximum[1] / height, 1.0)
    return max(1, round(width * scale)), max(1, round(height * scale))


def parse_history_limit(value: int) -> int:
    """Validate a Preferences dialog undo/redo history-limit entry."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("history limit must be a whole number")
    if not MIN_HISTORY_LIMIT <= value <= MAX_HISTORY_LIMIT:
        raise ValueError(
            f"history limit must be between {MIN_HISTORY_LIMIT} and {MAX_HISTORY_LIMIT}"
        )
    return value


def parse_extensions(text: str) -> set[str] | None:
    """Parse a comma-separated extension list the same way the CLI's
    ``import-media --extensions`` does: blank input means no filter."""
    if text.strip().casefold() == "default":
        return set(DEFAULT_MEDIA_EXTENSIONS)
    extensions = {item.strip() for item in text.split(",") if item.strip()}
    return extensions or None


def make_modal(dialog: tk.Toplevel, *, focus: tk.Widget | None = None) -> None:
    """Wait for a child window to become viewable before taking the Tk grab."""
    dialog.update_idletasks()
    dialog.wait_visibility()
    if focus is not None:
        focus.focus_set()
    dialog.grab_set()


def crop_box_from_canvas(
    rectangle: tuple[float, float, float, float],
    display_size: tuple[int, int],
    image_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    """Map a dragged canvas rectangle to a clamped, ordered image-pixel crop box.

    *rectangle* is a possibly unordered, possibly out-of-bounds ``(x1, y1, x2,
    y2)`` in canvas coordinates, as produced while dragging a selection over a
    scaled preview of *display_size* showing an image of *image_size*.
    """
    display_width, display_height = display_size
    image_width, image_height = image_size
    if display_width < 1 or display_height < 1:
        raise ValueError("display dimensions must be positive")
    if image_width < 1 or image_height < 1:
        raise ValueError("image dimensions must be positive")
    x1, y1, x2, y2 = rectangle
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    left = min(max(left, 0.0), display_width)
    right = min(max(right, 0.0), display_width)
    top = min(max(top, 0.0), display_height)
    bottom = min(max(bottom, 0.0), display_height)
    scale_x = image_width / display_width
    scale_y = image_height / display_height
    box = (
        max(0, min(image_width, round(left * scale_x))),
        max(0, min(image_height, round(top * scale_y))),
        max(0, min(image_width, round(right * scale_x))),
        max(0, min(image_height, round(bottom * scale_y))),
    )
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("the crop selection is empty")
    return box


def crop_image_bytes(image_bytes: bytes, box: tuple[int, int, int, int]) -> bytes:
    """Crop encoded image bytes to *box*, re-encoding in the source format."""
    with Image.open(io.BytesIO(image_bytes)) as source:
        image_format = source.format or "PNG"
        cropped = source.crop(box)
        output = io.BytesIO()
        cropped.save(output, format=image_format)
        return output.getvalue()


def _tk_photo(image: Image.Image, *, master: tk.Misc) -> ImageTk.PhotoImage | tk.PhotoImage:
    """Use Tk's PNG decoder when Pillow's native Tk bridge cannot load."""
    try:
        return ImageTk.PhotoImage(image, master=master)
    except (ImportError, TypeError):
        data = io.BytesIO()
        image.convert("RGBA").save(data, format="PNG")
        return tk.PhotoImage(data=data.getvalue(), format="png", master=master)


@dataclass
class _CropSelection:
    """Mutable drag-to-select state for `open_crop_dialog`'s canvas
    callbacks, plus a reference to the displayed `PhotoImage` so it isn't
    garbage-collected while the dialog is still showing it."""

    photo: ImageTk.PhotoImage | tk.PhotoImage
    start: tuple[float, float] = (0.0, 0.0)
    rect: int | None = None


def open_crop_dialog(
    parent: tk.Misc,
    image_bytes: bytes,
    *,
    on_apply: Callable[[tuple[int, int, int, int]], None],
) -> None:
    """Show a draggable-rectangle crop editor over *image_bytes*.

    Calls *on_apply* with the selected crop box, in the source image's own
    pixel coordinates, only when the user drags a selection and accepts it.
    The caller decides what to do with the box — e.g. crop bytes immediately
    with `crop_image_bytes`, or keep it to pass into a later batch operation.
    """
    with Image.open(io.BytesIO(image_bytes)) as source:
        source.load()
        image_size = source.size
        display_size = poster_size(*image_size, maximum=(480, 480))
        preview = source.copy()
        preview.thumbnail(display_size, Image.Resampling.LANCZOS)
        photo = _tk_photo(preview, master=parent)

    dialog = tk.Toplevel(parent)
    dialog.title("Crop picture")
    dialog.transient(parent.winfo_toplevel())
    ttk.Label(
        dialog,
        text="Drag a rectangle over the picture, then Apply Crop.",
        padding=(8, 8, 8, 0),
    ).pack()
    canvas = tk.Canvas(
        dialog,
        width=display_size[0],
        height=display_size[1],
        highlightthickness=0,
        cursor="crosshair",
    )
    canvas.pack(padx=8, pady=8)
    canvas.create_image(0, 0, anchor="nw", image=photo)
    selection = _CropSelection(photo)

    def begin(event: tk.Event) -> None:
        selection.start = (event.x, event.y)
        if selection.rect is not None:
            canvas.delete(selection.rect)
        selection.rect = canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="red", width=2
        )

    def drag(event: tk.Event) -> None:
        if selection.rect is not None:
            start_x, start_y = selection.start
            canvas.coords(selection.rect, start_x, start_y, event.x, event.y)

    canvas.bind("<ButtonPress-1>", begin)
    canvas.bind("<B1-Motion>", drag)

    def accept() -> None:
        if selection.rect is None:
            messagebox.showerror(
                local(dialog, "Crop picture"),
                local(dialog, "Drag a rectangle to select a crop area."),
                parent=dialog,
            )
            return
        rect_x1, rect_y1, rect_x2, rect_y2 = canvas.coords(selection.rect)
        try:
            box = crop_box_from_canvas(
                (rect_x1, rect_y1, rect_x2, rect_y2), display_size, image_size
            )
        except ValueError as error:
            messagebox.showerror(local(dialog, "Crop picture"), str(error), parent=dialog)
            return
        dialog.destroy()
        on_apply(box)

    buttons = ttk.Frame(dialog)
    buttons.pack(fill="x", padx=8, pady=(0, 8))
    cancel_button = ttk.Button(buttons, text="Cancel", command=dialog.destroy)
    cancel_button.pack(side="right")
    ttk.Button(buttons, text="Apply Crop", command=accept).pack(side="right", padx=(0, 4))
    make_modal(dialog, focus=cancel_button)


def movie_web_url(movie: Movie) -> str:
    """Return a browser-safe HTTP(S) URL from a movie record."""
    url = movie.url.strip()
    if not url:
        raise ValueError("the selected movie has no URL")
    parsed = urlparse(url)
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("movie URL must be an absolute HTTP or HTTPS URL")
    return url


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
_COLOR_TAGS = (
    ("No tag", ""),
    ("Red", "#ed1c24"),
    ("Orange", "#ff7f27"),
    ("Yellow", "#fff200"),
    ("Lime", "#b5e61d"),
    ("Green", "#22b14c"),
    ("Cyan", "#1ceeee"),
    ("Sky blue", "#40b0ff"),
    ("Lavender", "#a080ff"),
    ("Pink", "#ff60e0"),
    ("Purple", "#d00ee0"),
    ("Brown", "#b98657"),
    ("Gray", "#999999"),
)
_THUMBNAIL_WIDTHS = {"Small": 80, "Medium": 120, "Large": 160}
_THUMBNAIL_PAGE_SIZE = 24


class CatalogWindow(ttk.Frame):
    """Browse and edit a catalog without third-party GUI dependencies."""

    def __init__(self, master: tk.Tk, path: Path, *, preferences_path: Path | None = None) -> None:
        super().__init__(master, padding=10)
        self.path = path
        self.preferences_path = (
            default_preferences_path() if preferences_path is None else preferences_path
        )
        self._preferences = load_preferences(self.preferences_path)
        self.service = CatalogService(path, history_limit=self._preferences.history_limit)
        self._row_ids: dict[str, str] = {}
        self._row_revision = ""
        self.service.backup_limit = self._preferences.backup_limit
        self._clipboard: list[Movie] = []
        self._clipboard_dir = path.resolve().parent
        self._typed = ""
        self._typed_at = 0.0
        self.search_text = tk.StringVar()
        self._advanced_search = ""
        self._collection_rule = ""
        self._advanced_predicate: Predicate | None = None
        self.view_filter = tk.StringVar(value=self._preferences.view_filter)
        self.layout = tk.StringVar(value=self._preferences.layout)
        self.html_preview_template = self._preferences.html_preview_template
        self._checking_updates = False
        self.sort_field = self._preferences.movie_sort_field
        self.sort_reverse = self._preferences.movie_sort_reverse
        master.geometry(f"{self._preferences.window_width}x{self._preferences.window_height}")
        pos = re.fullmatch(r"[+](\d{1,5})[+](\d{1,5})", self._preferences.position)
        if (
            pos
            and int(pos[1]) < master.winfo_screenwidth() - 80
            and int(pos[2]) < master.winfo_screenheight() - 80
        ):
            master.geometry(self._preferences.position)
        if self._preferences.maximized:
            if sys.platform.startswith("linux"):
                master.attributes("-zoomed", True)
            else:
                master.state("zoomed")
        self.pack(fill="both", expand=True)
        self._system_theme = ttk.Style(self).theme_use()
        self._configure_style()
        self._toolbar_icons: dict[str, ImageTk.PhotoImage | tk.PhotoImage] = {}
        self._icon_buttons: dict[ttk.Button, str] = {}
        self._toolbar_controls: dict[str, dict[str, ttk.Button]] = {}
        self._toolbar_layouts: dict[str, tuple[list[tk.Widget], Callable[[], None]]] = {}
        self.icon_theme = tk.StringVar(self, value=self._preferences.icon_theme)
        self.show_movie_toolbar = tk.BooleanVar(self, value=self._preferences.show_movie_toolbar)
        self.show_picture_toolbar = tk.BooleanVar(
            self, value=self._preferences.show_picture_toolbar
        )
        self.show_extras_toolbar = tk.BooleanVar(self, value=self._preferences.show_extras_toolbar)
        self.show_status_bar = tk.BooleanVar(self, value=self._preferences.show_status_bar)

        files = ttk.Frame(self)
        self.file_toolbar = files
        self.show_file_toolbar = tk.BooleanVar(self, value=self._preferences.show_file_toolbar)
        if self.show_file_toolbar.get():
            files.pack(fill="x", pady=(0, 8))
        open_button = self._toolbar_button(files, "Open", self.open_catalog)
        save_button = self._toolbar_button(files, "Save As", self.save_as)
        self.import_button = self._toolbar_button(files, "Import", self.import_catalog)
        self.import_media_button = self._toolbar_button(files, "Import Media", self.import_media)
        export_button = self._toolbar_button(files, "Export", self.export_catalog)
        backup_button = self._toolbar_button(files, "Backup", self.backup_catalog)
        self.restore_button = self._toolbar_button(files, "Restore", self.restore_catalog)
        file_buttons = [
            open_button,
            save_button,
            self.import_button,
            self.import_media_button,
            export_button,
            backup_button,
            self.restore_button,
            self._toolbar_button(files, "Preferences", self.open_preferences),
        ]
        self._configure_toolbar("File", files, file_buttons)
        self.location_label = ttk.Label(self, text=str(path))
        self.location_label.pack(fill="x", pady=(0, 8))

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Search:").pack(side="left")
        self.search_entry = ttk.Entry(bar, textvariable=self.search_text)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=6)
        self._setting_filters = False

        def search_changed(*_args) -> None:
            if not self._setting_filters:
                self.refresh()

        self.search_text.trace_add("write", search_changed)
        ttk.Label(bar, text="View:").pack(side="left")
        view = ttk.Combobox(
            bar,
            textvariable=self.view_filter,
            values=VALID_VIEW_FILTERS,
            state="readonly",
            width=10,
        )
        view.pack(side="left", padx=(0, 6))
        view.bind("<<ComboboxSelected>>", lambda _event: self._view_filter_changed())
        ttk.Label(bar, text="Layout:").pack(side="left")
        layout = ttk.Combobox(
            bar,
            textvariable=self.layout,
            values=VALID_LAYOUTS,
            state="readonly",
            width=8,
        )
        layout.pack(side="left", padx=(0, 6))
        layout.bind("<<ComboboxSelected>>", lambda _event: self._layout_changed())

        search_options = ttk.Frame(self)
        search_options.pack(fill="x", pady=(0, 8))
        extra_filters = ttk.Frame(self)
        field_group = ttk.Frame(extra_filters)
        ttk.Label(field_group, text="Search in field:").pack(side="left", padx=(0, 4))
        self.search_field = tk.StringVar(value=SEARCH_FIELDS[0][0])
        field_combo = ttk.Combobox(
            field_group,
            textvariable=self.search_field,
            values=[label for label, _ in SEARCH_FIELDS],
            state="readonly",
            width=16,
        )
        field_combo.pack(side="left")
        self.search_field.trace_add("write", search_changed)
        self.search_whole_field = tk.BooleanVar(value=False)
        whole_field_check = ttk.Checkbutton(
            extra_filters, text="Whole field only", variable=self.search_whole_field
        )
        self.search_whole_field.trace_add("write", search_changed)
        self.search_reverse = tk.BooleanVar(value=False)
        reverse_check = ttk.Checkbutton(
            extra_filters, text="Reverse results", variable=self.search_reverse
        )
        self.search_reverse.trace_add("write", search_changed)
        clear_filters_button = ttk.Button(
            search_options, text="Clear filters", command=self.clear_filters
        )
        advanced_search_button = ttk.Button(
            search_options, text="Advanced Search…", command=self.open_advanced_search
        )
        grouping_controls = ttk.Frame(extra_filters)
        ttk.Label(grouping_controls, text="Group by:").pack(side="left", padx=(0, 4))
        self.group_field = tk.StringVar(value="None")
        self.group_field_picker = ttk.Combobox(
            grouping_controls,
            textvariable=self.group_field,
            values=("None", *MOVIE_GROUP_FIELDS),
            state="readonly",
            width=10,
        )
        self.group_field_picker.pack(side="left")
        self.group_field_picker.bind("<<ComboboxSelected>>", self._change_movie_group_field)
        self.group_picker = ttk.Combobox(extra_filters, state="disabled", width=22)
        self.group_picker.bind("<<ComboboxSelected>>", self._change_movie_group)
        self._active_movie_group: str | None = None
        self._movie_group_keys: list[str] = []
        _wrap_toolbar(
            extra_filters,
            [
                field_group,
                whole_field_check,
                reverse_check,
                grouping_controls,
                self.group_picker,
            ],
        )

        def toggle_filters() -> None:
            if extra_filters.winfo_manager():
                extra_filters.pack_forget()
                more.configure(text=local(self, "More filters"))
                more.focus_set()
            else:
                extra_filters.pack(after=search_options, fill="x", pady=(0, 8))
                more.configure(text=local(self, "Fewer filters"))
                field_combo.focus_set()
            arrange_filters()

        more = ttk.Button(search_options, text="More filters", command=toggle_filters)
        self.filter_summary = ttk.Label(search_options)
        arrange_filters = _wrap_toolbar(
            search_options,
            [more, advanced_search_button, clear_filters_button, self.filter_summary],
        )
        self._arrange_filters = arrange_filters
        self.search_controls: dict[tk.Widget, str] = {
            field_combo: "Search in field",
            view: "View",
            layout: "Layout",
            self.group_field_picker: "Group by",
            self.group_picker: "Group",
        }

        # Keep catalog actions on their own row. Putting every action beside the
        # search field clipped the right-most controls on common 760px displays.
        # Every action below also has a menu entry (_build_menu_bar, grouped by
        # File/Edit/Movie/Tools) now that there is a menu bar; only the tightest
        # add/edit/remove/undo-redo loop — the buttons clicked over and over
        # while browsing — stays as a one-click toolbar button too. The rest are
        # still created (just not packed) so action_buttons/invoke_action/
        # update_action_states keep working unchanged for their keyboard
        # shortcuts and menu entries.
        actions = ttk.Frame(self)
        self.movie_toolbar = actions
        self.picture_toolbar = ttk.Frame(self)
        self.action_buttons: dict[str, ttk.Button] = {}
        picture_actions = DEFAULT_TOOLBAR_COMMANDS["Picture"]
        movie_buttons: list[ttk.Button] = []
        picture_buttons: list[ttk.Button] = []
        for text, command in (
            ("Add", self.add),
            ("Edit", self.edit),
            ("Remove", self.remove),
            ("Loan Out", self.loan_out),
            ("Loan In", self.loan_in),
            ("Toggle Checked", self.toggle_checked),
            ("Set Pictures", self.set_pictures),
            ("Assign Pictures", self.assign_pictures),
            ("Clear Pictures", self.clear_pictures),
            ("Undo", self.undo),
            ("Redo", self.redo),
            ("Open URL", self.open_url),
            ("Update from IMDb", self.update_from_imdb),
            ("Stats", self.show_statistics),
            ("Loan History", self.show_loan_history),
            ("Duplicates", self.show_duplicates),
            ("Renumber", self.renumber),
        ):
            parent = self.picture_toolbar if text in picture_actions else actions
            button = self._toolbar_button(parent, text, command)
            if text in picture_actions:
                picture_buttons.append(button)
            else:
                movie_buttons.append(button)
            self.action_buttons[text] = button
        self._configure_toolbar("Movie", actions, movie_buttons)
        self._configure_toolbar("Picture", self.picture_toolbar, picture_buttons)

        self.movie_column_visible = {
            name: tk.BooleanVar(self, value=name not in self._preferences.hidden_movie_columns)
            for name, _, _ in MOVIE_TABLE_COLUMNS
        }
        self.catalog_panes = ttk.Panedwindow(self, orient="vertical")
        self.catalog_panes.pack(fill="both", expand=True)
        table_frame = ttk.Frame(self.catalog_panes)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.catalog_panes.add(table_frame, weight=1)
        self.table = ttk.Treeview(
            table_frame,
            columns=tuple(name for name, _, _ in MOVIE_TABLE_COLUMNS),
            show="headings",
            selectmode="extended",
        )
        saved_widths = dict(self._preferences.movie_column_widths)
        heading_font = tkfont.nametofont("TkHeadingFont", root=self)
        for key, label, width in MOVIE_TABLE_COLUMNS:
            self.table.heading(key, text=label, command=functools.partial(self.sort, key))
            self.table.column(
                key,
                width=saved_widths.get(
                    key, max(width, heading_font.measure(local(self, label) + " ▼") + 16)
                ),
                stretch=key == "title",
                minwidth=20,
                anchor="e" if key in {"number", "year"} else "w",
            )
        for tag, (_, color) in enumerate(_COLOR_TAGS[1:], 1):
            self.table.tag_configure(
                f"color-{tag}", background=self._color_tag_tint(color), foreground="#17212b"
            )
        self._custom_columns: dict[str, str] = {}
        self._drag_column = ""
        self._update_movie_sort_headings()
        self._apply_movie_columns()
        self._resizing_movie_column = False
        self.table.bind("<ButtonPress-1>", self._start_movie_column_resize)
        self.table.bind("<ButtonRelease-1>", self._finish_movie_column_resize)
        vertical_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal_scroll = ttk.Scrollbar(
            table_frame, orient="horizontal", command=self.table.xview
        )
        self.table.configure(
            yscrollcommand=vertical_scroll.set, xscrollcommand=horizontal_scroll.set
        )
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self._table_widgets = (self.table, vertical_scroll, horizontal_scroll)
        self.catalog_panes.bind("<Configure>", self._keep_results_visible)
        self.catalog_panes.bind("<ButtonRelease-1>", self._keep_results_visible)
        self.thumbnail_view = ttk.Frame(table_frame)
        self.thumbnail_view.columnconfigure(0, weight=1)
        self.thumbnail_view.rowconfigure(0, weight=1)
        self.thumbnail_canvas = tk.Canvas(self.thumbnail_view, highlightthickness=0, takefocus=True)
        self.thumbnail_canvas.grid(row=0, column=0, sticky="nsew")
        thumbnail_scroll = ttk.Scrollbar(
            self.thumbnail_view, orient="vertical", command=self.thumbnail_canvas.yview
        )
        thumbnail_scroll.grid(row=0, column=1, sticky="ns")
        self.thumbnail_canvas.configure(yscrollcommand=thumbnail_scroll.set)
        self.thumbnail_tiles = ttk.Frame(self.thumbnail_canvas)
        self._thumbnail_window = self.thumbnail_canvas.create_window(
            0, 0, window=self.thumbnail_tiles, anchor="nw"
        )
        self.thumbnail_tiles.bind(
            "<Configure>",
            lambda _event: self.thumbnail_canvas.configure(
                scrollregion=self.thumbnail_canvas.bbox("all")
            ),
        )
        self.thumbnail_canvas.bind("<Configure>", self._reflow_thumbnails)
        self.thumbnail_canvas.bind("<MouseWheel>", self._scroll_thumbnails)
        navigation = ttk.Frame(self.thumbnail_view)
        navigation.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.thumbnail_previous = ttk.Button(
            navigation, text="Previous page", command=lambda: self._thumbnail_step(-1)
        )
        self.thumbnail_previous.pack(side="left")
        self.thumbnail_count = ttk.Label(navigation)
        self.thumbnail_count.pack(side="left", padx=8)
        self.thumbnail_next = ttk.Button(
            navigation, text="Next page", command=lambda: self._thumbnail_step(1)
        )
        self.thumbnail_next.pack(side="left")
        self._thumbnail_page = 0
        self._thumbnail_buttons: dict[str, tk.Button] = {}
        from .rescan import ThumbnailCache

        self._thumbnail_cache = ThumbnailCache()
        self._thumbnail_images: list[ImageTk.PhotoImage | tk.PhotoImage] = []
        self.table.bind("<Double-1>", lambda _event: self.edit())
        self.table.bind("<Return>", lambda _: self.edit() if self.table.selection() else None)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.selection_changed())
        details_frame = ttk.LabelFrame(self.catalog_panes, text="Movie details", padding=6)
        self.details_frame = details_frame
        self.poster = ttk.Label(details_frame, text="No poster", anchor="center")
        self.poster.bind("<Double-1>", lambda _: self.view_picture())
        self._picture_clipboard: bytes | None = None
        if getattr(master, "TkdndVersion", None):
            from tkinterdnd2 import DND_FILES

            for target in (self.poster, self.table):
                target.drop_target_register(DND_FILES)  # type: ignore[union-attr]
                target.dnd_bind("<<Drop>>", self._drop_picture)  # type: ignore[union-attr]
        self.details_tabs = ttk.Notebook(details_frame)
        self.details = tk.Text(self.details_tabs, height=6, wrap="word", state="disabled")
        self.custom_details = tk.Text(self.details_tabs, height=6, wrap="word", state="disabled")
        extra_tab = ttk.Frame(self.details_tabs)
        self.extra_details = tk.Text(extra_tab, height=6, wrap="word", state="disabled")
        self.extra_details.pack(fill="both", expand=True)
        self.extras_toolbar = ttk.Frame(extra_tab)
        extra_actions = ttk.Frame(self.extras_toolbar)
        extra_actions.pack(fill="x", pady=(4, 0))
        ttk.Label(extra_actions, text="Record").pack(side="left")
        self._extra_movie_number: int | None = None
        self.extra_picker = ttk.Combobox(extra_actions, state="readonly")
        self.extra_picker.pack(side="left", fill="x", expand=True, padx=6)
        self.edit_extra_button = self._toolbar_button(
            extra_actions, "Edit extra…", self.edit_extra, "Edit"
        )
        self.edit_extra_button.pack(side="right")
        record_actions = ttk.Frame(self.extras_toolbar)
        record_actions.pack(fill="x", pady=(4, 0))
        self.add_extra_button = self._toolbar_button(
            record_actions, "Add extra…", self.add_extra, "Add"
        )
        self.remove_extra_button = self._toolbar_button(
            record_actions, "Remove…", self.remove_extra, "Remove"
        )
        self.move_extra_up = self._toolbar_button(
            record_actions, "Move up", lambda: self.move_extra(-1)
        )
        self.move_extra_down = self._toolbar_button(
            record_actions, "Move down", lambda: self.move_extra(1)
        )
        for button in (
            self.add_extra_button,
            self.remove_extra_button,
            self.move_extra_up,
            self.move_extra_down,
        ):
            button.pack(side="left", padx=(0, 4))
        self.extra_picker.bind("<<ComboboxSelected>>", self._update_extra_actions)
        self.details_tabs.add(self.details, text="Overview")
        self.details_tabs.add(self.custom_details, text="Custom Fields")
        self.details_tabs.add(extra_tab, text=local(self, "Extras"))
        self.details_tabs.enable_traversal()
        self.html_view = HtmlFrame(details_frame, messages_enabled=False)
        self._action_result = ""
        self.status = ttk.Label(self, anchor="w")
        self._apply_toolbar_visibility()
        self._bind_shortcuts()
        self._build_menu_bar(master)
        self._build_context_menu()
        self._localize_menus()
        from .accessibility import install

        install(self)
        from .workspace import bind_keys, theme

        theme(self)
        bind_keys(self)
        if not self._restore_view():
            self.refresh()
            self.apply_layout()
        if (
            not self._preferences.remember_views
            and str(path.resolve()) == self._preferences.last_catalog
        ):
            rows = self._resolve_rows(
                (str(self._preferences.last_movie),), (self._preferences.last_movie_key,)
            )
            if rows and self.table.exists(row := rows[0]):
                self.table.selection_set(row)
                self.table.focus(row)
            self.table.yview_moveto(self._preferences.last_scroll / 1000000)
        master.protocol("WM_DELETE_WINDOW", self._on_close)
        if sys.platform == "darwin":
            master.createcommand("tk::mac::Quit", self._on_close)
            master.createcommand("tk::mac::ShowPreferences", self.open_preferences)
            master.createcommand(
                "tk::mac::OpenDocument", lambda filename, *_: self._open_catalog_path(filename)
            )

    def _localize_menus(self) -> None:
        from .translations import command_label

        language = self._preferences.language
        if language == "en":
            return

        def translate(menu: tk.Menu) -> None:
            for i in range((menu.index("end") or 0) + 1):
                if menu.type(i) not in ("command", "cascade", "checkbutton", "radiobutton"):
                    continue
                if menu.type(i) == "cascade":
                    child = menu.nametowidget(menu.entrycget(i, "menu"))
                    if isinstance(child, tk.Menu) and child is not self.recent_catalog_menu:
                        translate(child)
                label = menu.entrycget(i, "label")
                translated = command_label(language, label)
                if label != translated:
                    menu.entryconfigure(i, label=translated)

        translate(self.menubar)
        translate(self.context_menu)

        def localize_controls(parent: tk.Misc) -> None:
            for child in parent.winfo_children():
                if isinstance(child, (ttk.Label, ttk.Button, ttk.Checkbutton)) and not child.cget(
                    "textvariable"
                ):
                    original = str(child.cget("text"))
                    translated = command_label(language, original)
                    if translated != original:
                        child.configure(text=translated)
                if isinstance(child, (ttk.Frame, ttk.LabelFrame, tk.Frame, ttk.Panedwindow)):
                    localize_controls(child)

        localize_controls(self)
        for column in self.table["columns"]:
            self.table.heading(
                column, text=command_label(language, self.table.heading(column, "text"))
            )

    def _configure_style(self) -> None:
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

    @staticmethod
    def _color_tag_tint(color: str) -> str:
        rgb = [int(color[start : start + 2], 16) for start in (1, 3, 5)]
        return "#" + "".join(f"{round(255 * 0.76 + channel * 0.24):02x}" for channel in rgb)

    def _toolbar_button(
        self, parent: ttk.Frame, text: str, command: Callable[[], object], icon: str | None = None
    ) -> ttk.Button:
        button = ttk.Button(parent, text=text, command=command)
        name = icon or text
        if name in _TOOLBAR_STROKES:
            self._icon_buttons[button] = name
            self._set_toolbar_icon(button, name)
        return button

    def _set_toolbar_icon(self, button: ttk.Button, name: str) -> None:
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

    def _configure_toolbar(self, area: str, parent: ttk.Frame, buttons: list[ttk.Button]) -> None:
        self._toolbar_controls[area] = {str(button.cget("text")): button for button in buttons}
        controls: list[tk.Widget] = []
        self._toolbar_layouts[area] = (controls, _wrap_toolbar(parent, controls))
        self._refresh_toolbar_commands(area)

    def _refresh_toolbar_commands(self, area: str) -> None:
        selected = dict(self._preferences.toolbar_commands).get(
            area, DEFAULT_TOOLBAR_COMMANDS[area]
        )
        buttons = self._toolbar_controls[area]
        controls, reflow = self._toolbar_layouts[area]
        for button in buttons.values():
            button.place_forget()
        controls[:] = [buttons[label] for label in selected if label in buttons]
        reflow()

    def _change_icon_theme(self) -> None:
        self._toolbar_icons.clear()
        for button, name in self._icon_buttons.items():
            self._set_toolbar_icon(button, name)
        self.update_idletasks()
        for _, reflow in self._toolbar_layouts.values():
            reflow()
        self._preferences = replace(self._preferences, icon_theme=self.icon_theme.get())
        self._save_preferences()

    def _customize_toolbars(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Customize Toolbars")
        dialog.transient(self.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Toolbar").pack(anchor="w")
        area = ttk.Combobox(body, state="readonly", values=tuple(DEFAULT_TOOLBAR_COMMANDS))
        area.pack(fill="x")
        area.current(0)
        order = tk.Listbox(body, exportselection=False, height=8)
        order.pack(fill="both", expand=True, pady=6)
        available = ttk.Combobox(body, state="readonly")
        available.pack(fill="x")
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
            order.insert("end", *commands)
            if index is not None and 0 <= index < len(commands):
                order.selection_set(index)
            choices = tuple(
                label for label in AVAILABLE_TOOLBAR_COMMANDS[name] if label not in commands
            )
            available.configure(values=choices)
            available.set(choices[0] if choices else "")

        def add() -> None:
            if available.get():
                entries[area.get()].append(available.get())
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
        ttk.Button(body, text="Apply", command=apply).pack(side="right")
        ttk.Button(body, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
        area.bind("<<ComboboxSelected>>", lambda _event: display(0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        display(0)
        make_modal(dialog, focus=area)

    def _grid_settings_dialog(self) -> None:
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
            ttk.Combobox(body, textvariable=variable, values=choices, state="readonly").grid(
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
        ttk.Button(actions, text="Apply", command=apply).pack(side="left")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog)

    def _scroll_thumbnails(self, event: tk.Event) -> str:
        self.thumbnail_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def _reflow_thumbnails(self, _event: tk.Event | None = None) -> None:
        width = self.thumbnail_canvas.winfo_width()
        tile_width = _THUMBNAIL_WIDTHS[self._preferences.thumbnail_size] + 30
        columns = max(1, width // tile_width)
        self.thumbnail_canvas.itemconfigure(self._thumbnail_window, width=width)
        for index, tile in enumerate(self._thumbnail_buttons.values()):
            tile.grid(row=index // columns, column=index % columns, padx=4, pady=4, sticky="n")

    def _thumbnail_step(self, delta: int) -> None:
        self._thumbnail_page += delta
        self._render_thumbnails(follow_selection=False)

    def _select_thumbnail(self, item: str, *, toggle: bool = False) -> str:
        if toggle:
            self.table.selection_toggle(item)
        else:
            self.table.selection_set(item)
        self.table.focus(item)
        self._thumbnail_buttons[item].focus_set()
        self.selection_changed()
        return "break"

    def _toggle_thumbnail(self, item: str, _event: tk.Event) -> str:
        return self._select_thumbnail(item, toggle=True)

    def _edit_thumbnail(self, item: str, _event: tk.Event) -> str:
        self._select_thumbnail(item)
        if self.service.is_writable:
            self.edit()
        return "break"

    def _render_thumbnails(self, *, follow_selection: bool = True) -> None:
        rows = self.table.get_children()
        selection = self.table.selection()
        focus = self.table.focus()
        active = focus if focus in selection else selection[0] if selection else ""
        if follow_selection and active in rows:
            self._thumbnail_page = rows.index(active) // _THUMBNAIL_PAGE_SIZE
        pages = max(1, math.ceil(len(rows) / _THUMBNAIL_PAGE_SIZE))
        self._thumbnail_page = max(0, min(self._thumbnail_page, pages - 1))
        self.thumbnail_count.configure(
            text=f"Page {self._thumbnail_page + 1} of {pages}" if rows else "No movies to display"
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
            label = movie.display_title()
            color = movie.color_tag or 0
            button = tk.Button(
                self.thumbnail_tiles,
                image=photo,
                text=label if has_picture else f"{label}\nNo poster",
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

    def _sync_thumbnail_selection(self) -> None:
        selected = self.table.selection()
        focus = self.table.focus()
        active = focus if focus in selected else selected[0] if selected else ""
        if active and active not in self._thumbnail_buttons:
            self._render_thumbnails()
        else:
            for item, button in self._thumbnail_buttons.items():
                button.configure(relief="sunken" if item in selected else "raised")

    def apply_layout(self) -> None:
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

    def _view_filter_changed(self) -> None:
        self.refresh()
        self._save_preferences()

    def _keep_results_visible(self, _event=None) -> None:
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

    def _resize_catalog_list(self, direction: int) -> None:
        if len(self.catalog_panes.panes()) < 2:
            return
        step = round(self.winfo_fpixels("0.5i"))
        position = self.catalog_panes.sashpos(0) + direction * step
        self.catalog_panes.sashpos(
            0, max(step, min(position, self.catalog_panes.winfo_height() - step))
        )
        self._keep_results_visible()

    def _layout_changed(self) -> None:
        self.apply_layout()
        self._save_preferences()

    def _apply_movie_columns(self) -> None:
        self.table.configure(
            displaycolumns=tuple(
                name
                for name in self._preferences.movie_column_order
                if self.movie_column_visible[name].get()
            )
            + tuple(self._custom_columns)
        )

    def _movie_columns_changed(self) -> None:
        self._apply_movie_columns()
        self._preferences = replace(
            self._preferences,
            hidden_movie_columns=tuple(
                name for name, visible in self.movie_column_visible.items() if not visible.get()
            ),
        )
        self._save_preferences()

    def _fit_columns(self) -> None:
        for key in self.table["displaycolumns"]:
            width = self._grid_font.measure(self.table.heading(key, "text")) + 32
            for row in self.table.get_children():
                width = max(width, self._grid_font.measure(self.table.set(row, key)) + 22)
                if width >= 600:
                    break
            self.table.column(key, width=min(width, 600))
        self._resizing_movie_column = True
        self._finish_movie_column_resize(None)

    def _toggle_custom_columns(self) -> None:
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

    def _column_at(self, x: int) -> str:
        column = self.table.identify_column(x)
        return str(self.table.column(column, "id")) if column and column != "#0" else ""

    def _start_movie_column_resize(self, event: tk.Event) -> str | None:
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

    def _finish_movie_column_resize(self, _event: tk.Event | None) -> None:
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
                    (name, int(self.table.column(name, "width")))
                    for name, _, _ in MOVIE_TABLE_COLUMNS
                ),
            )
            self._save_preferences()

    def _arrange_movie_columns(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Arrange movie columns")
        dialog.transient(self.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        order = list(self._preferences.movie_column_order)
        labels = {name: label for name, label, _ in MOVIE_TABLE_COLUMNS}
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
        ttk.Button(actions, text="Apply", command=apply_order).pack(side="right")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=columns)

    def _save_preferences(self) -> None:
        """Persist the current view/layout and window size, best-effort.

        A write failure here must not block using or closing the window, so
        it is deliberately swallowed rather than shown to the user; the
        catalog itself is unaffected either way.
        """
        toplevel = self.winfo_toplevel()
        width = toplevel.winfo_width()
        height = toplevel.winfo_height()
        preferences = replace(
            self._preferences,
            view_filter=self.view_filter.get(),
            layout=self.layout.get(),
            window_width=width if width > 1 else self._preferences.window_width,
            window_height=height if height > 1 else self._preferences.window_height,
            history_limit=self.service.history_limit,
            html_preview_template=self.html_preview_template,
        )
        self._preferences = preferences
        try:
            save_preferences(preferences, self.preferences_path)
        except OSError:
            pass

    def _row_keys(self, rows: tuple[str, ...]) -> tuple[str, ...]:
        """Use the displayed catalog, even while the service switches to another file."""
        if self._row_ids:
            return tuple(self._row_ids.get(row, "") for row in rows)
        return (self._row_revision,)

    def _resolve_rows(self, rows: tuple[str, ...], keys: tuple[str, ...]) -> tuple[str, ...]:
        if not rows or not keys:
            return ()
        if not self._row_ids:
            return rows if self._row_revision and keys == (self._row_revision,) else ()
        if len(keys) != len(rows):
            return ()
        if all(self._row_ids.get(row) == key for row, key in zip(rows, keys, strict=True)):
            return rows
        wanted = set(keys)
        current = {key: row for row, key in self._row_ids.items() if key in wanted}
        # Never turn a saved batch into a different or partial batch.
        if not wanted.issubset(current):
            return ()
        return tuple(current[key] for key in keys)

    def _discard_untracked_selection(self) -> None:
        if not getattr(self, "_row_ids", None):
            self.table.selection_set()
            self.table.focus("")

    def _remember_view(self) -> None:
        if not self._preferences.remember_views:
            return
        path = str(self.path.resolve())
        panes = self.catalog_panes
        divider = 0
        if len(panes.panes()) == 2 and panes.winfo_height() > 1:
            divider = round(1000 * panes.sashpos(0) / panes.winfo_height())
        target = self.thumbnail_canvas if self.layout.get() == "Thumbnails" else self.table
        rows = self.table.selection()
        if len(rows) > MAX_HISTORY_LIMIT:
            rows = ()
        focus = self.table.focus()
        if focus not in rows:
            focus = rows[0] if rows else ""
        view = CatalogView(
            path,
            self.layout.get(),
            self._filter_record(""),
            tuple(map(int, rows)),
            int(focus or 0),
            round(target.yview()[0] * 1000000),
            self.details_tabs.index("current"),
            divider,
            self._thumbnail_page,
            self._row_keys(rows),
        )
        older = tuple(v for v in self._preferences.catalog_views if v.path != path)
        self._preferences = replace(
            self._preferences, catalog_views=(view, *older)[:RECENT_CATALOG_LIMIT]
        )

    def _reset_catalog_layout(self) -> None:
        self.layout.set("Details")
        self.details_tabs.select(0)
        self.apply_layout()
        self.update_idletasks()
        self.catalog_panes.sashpos(0, self.catalog_panes.winfo_height() // 2)
        self._keep_results_visible()
        self._save_preferences()

    def _restore_view(self) -> bool:
        if not self._preferences.remember_views:
            return False
        path = str(self.path.resolve())
        view = next((v for v in self._preferences.catalog_views if v.path == path), None)
        data = self._parse_filter(view.filters) if view else None
        self.layout.set(view.layout if view else "Details")
        self._thumbnail_page = view.page if view else 0
        self.details_tabs.select(
            view.tab if view and view.tab < len(self.details_tabs.tabs()) else 0
        )
        if data:
            self._load_filter(*data[1:], restoring=True)
        else:
            self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
        if view:
            saved = tuple(map(str, view.selection))
            rows = self._resolve_rows(saved, view.row_keys)
            if not all(self.table.exists(row) for row in rows):
                rows = ()
            self.table.selection_set(rows)
            index = saved.index(str(view.focus)) if str(view.focus) in saved else 0
            self.table.focus(rows[index] if rows else "")
        self.apply_layout()
        self.update_idletasks()
        if len(self.catalog_panes.panes()) == 2:
            ratio = view.divider if view and view.divider else 500
            self.catalog_panes.sashpos(
                0, round(self.catalog_panes.winfo_height() * max(100, min(900, ratio)) / 1000)
            )
            self._keep_results_visible()
            self.update_idletasks()
        target = self.thumbnail_canvas if self.layout.get() == "Thumbnails" else self.table
        target.yview_moveto(view.scroll / 1000000 if view else 0)
        return True

    def _on_close(self) -> None:
        if hasattr(self, "table"):
            self._remember_view()
            root = self.winfo_toplevel()
            zoom = root.state() == "zoomed" or (
                sys.platform.startswith("linux") and bool(root.attributes("-zoomed"))
            )
            last = next(iter(self.table.selection()), "0")
            self._preferences = replace(
                self._preferences,
                last_catalog=str(self.path.resolve()),
                last_movie=int(last),
                last_movie_key=self._row_keys((last,))[0] if last != "0" else "",
                last_scroll=round(self.table.yview()[0] * 1000000),
                maximized=zoom,
                position=f"+{max(0, root.winfo_x())}+{max(0, root.winfo_y())}",
            )
        self._save_preferences()
        self.winfo_toplevel().destroy()

    def edit_catalog_properties(self) -> None:
        properties = self.service.catalog.properties
        editable = self.service.is_writable
        dialog = tk.Toplevel(self)
        dialog.title("Catalog Properties")
        dialog.transient(self.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(3, weight=1)
        entries = []
        for row, (label, value) in enumerate(
            (("Owner", properties.owner), ("Email", properties.mail), ("Website", properties.site))
        ):
            ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
            entry = ttk.Entry(dialog, width=48)
            entry.insert(0, value)
            entry.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
            if not editable:
                entry.configure(state="readonly")
            entries.append(entry)
        ttk.Label(dialog, text=local(self, "Description")).grid(
            row=3, column=0, sticky="nw", padx=8, pady=4
        )
        description = tk.Text(dialog, width=48, height=6, wrap="word")
        description.insert("1.0", properties.description)
        description.grid(row=3, column=1, sticky="nsew", padx=8, pady=4)
        if not editable:
            description.configure(state="disabled")

        def save_edit() -> None:
            owner, mail, site = (entry.get() for entry in entries)
            replacement = CatalogProperties(owner, mail, site, description.get("1.0", "end-1c"))
            try:
                if replacement != properties:
                    self.service.set_catalog_properties(replacement)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not save catalog properties"), str(error), parent=dialog
                )
                return
            self.update_action_states()
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        close = ttk.Button(buttons, text="Cancel" if editable else "Close", command=dialog.destroy)
        close.pack(side="left")
        if editable:
            ttk.Button(buttons, text="Save", command=save_edit).pack(side="left", padx=(4, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=entries[0] if editable else close)

    def add_custom_field_definition(self) -> None:
        if not self.service.is_writable:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Add Custom Field")
        dialog.transient(self.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        fields: dict[str, ttk.Entry] = {}
        for row, label in enumerate(("Tag", "Display name")):
            ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
            fields[label] = ttk.Entry(dialog, width=36)
            fields[label].grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(dialog, text=local(self, "Type")).grid(
            row=2, column=0, sticky="w", padx=8, pady=4
        )
        kind = ttk.Combobox(dialog, state="readonly", values=tuple(CUSTOM_FIELD_TYPES))
        kind.current(0)
        kind.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

        names = {"Native": "native", "XML": "amc_xml"}
        metadata = self.service.catalog.metadata
        available = [label for label, namespace in names.items() if namespace in metadata] or [
            "Native" if self.service.path.suffix.casefold() == ".amc" else "XML"
        ]
        namespace = tk.StringVar(dialog, value=available[0])
        if len(available) > 1:
            ttk.Label(dialog, text="Definition set").grid(
                row=3, column=0, sticky="w", padx=8, pady=4
            )
            ttk.Combobox(dialog, state="readonly", textvariable=namespace, values=available).grid(
                row=3, column=1, sticky="ew", padx=8, pady=4
            )

        def accept() -> None:
            try:
                self.service.add_custom_field_definition(
                    namespace=names[namespace.get()],
                    tag=fields["Tag"].get().strip(),
                    label=fields["Display name"].get().strip(),
                    field_type=CUSTOM_FIELD_TYPES[kind.get()],
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not add custom field"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.update_action_states()
            self.show_selected()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text="Add", command=accept).pack(side="left", padx=(4, 0))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=fields["Tag"])

    def edit_custom_field_definitions(self) -> None:
        if not self.service.is_writable:
            return
        definitions = custom_field_definitions(self.service.catalog.metadata)
        if not definitions:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Custom Field Definitions")
        dialog.transient(self.winfo_toplevel())
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(2, weight=1)

        ttk.Label(dialog, text="Field").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        namespaces = {"native": "Native", "amc_xml": "XML"}
        picker = ttk.Combobox(
            dialog,
            state="readonly",
            width=44,
            values=[
                f"{item.label} ({item.tag}, {namespaces[item.namespace]} #{item.index + 1})"
                for item in definitions
            ],
        )
        picker.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(dialog, text="Display name").grid(row=1, column=0, sticky="w", padx=8, pady=4)
        name = ttk.Entry(dialog)
        name.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        choices_label = ttk.Label(dialog, text=local(self, "List choices\n(one per line)"))
        choices_label.grid(row=2, column=0, sticky="nw", padx=8, pady=4)
        choices = tk.Text(dialog, width=44, height=8, wrap="none")
        choices.grid(row=2, column=1, sticky="nsew", padx=8, pady=4)

        counts = Counter(
            key
            for movie in self.service.catalog
            for key in populated_custom_fields(movie, self.service.catalog.metadata)
        )
        usage = ttk.Label(dialog)
        usage.grid(row=3, column=0, columnspan=2, sticky="w", padx=8)
        active_index = 0

        def show_definition(_event: tk.Event | None = None) -> None:
            nonlocal active_index
            selected = picker.current()
            previous = definitions[active_index]
            if selected != active_index and (
                name.get() != previous.label
                or choices.get("1.0", "end-1c") != "\n".join(previous.choices or ())
            ):
                if not messagebox.askyesno(
                    local(dialog, "Discard changes?"),
                    local(dialog, "Discard unsaved changes to this field?"),
                    parent=dialog,
                ):
                    picker.current(active_index)
                    return
            active_index = selected
            definition = definitions[active_index]
            populated = counts[definition.namespace, definition.tag]
            usage.configure(
                text=f"Movies with a value — {populated}. Editing the label keeps the stored tag."
            )
            name.delete(0, tk.END)
            name.insert(0, definition.label)
            choices.configure(state="normal")
            choices.delete("1.0", tk.END)
            if definition.choices is not None:
                choices.insert("1.0", "\n".join(definition.choices))
            else:
                choices.configure(state="disabled")

        def save_edit() -> None:
            definition = definitions[picker.current()]
            label = name.get()
            updated_choices = definition.choices
            if updated_choices is not None:
                text = choices.get("1.0", "end-1c")
                if text != "\n".join(updated_choices):
                    updated_choices = tuple(text.split("\n")) if text else ()
            try:
                if label != definition.label or updated_choices != definition.choices:
                    self.service.edit_custom_field_definition(
                        definition, label=label, choices=updated_choices
                    )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not save custom field"), str(error), parent=dialog
                )
                return
            self.update_action_states()
            self.show_selected()
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text="Save", command=save_edit).pack(side="left", padx=(4, 0))
        from .review import structure_window

        def structure():
            field = definitions[active_index]
            if name.get() != field.label or choices.get("1.0", "end-1c") != "\n".join(
                field.choices or ()
            ):
                messagebox.showinfo(
                    "Change Field Structure",
                    local(self, "Save or revert the name and list choices first."),
                    parent=dialog,
                )
                return
            structure_window(self, dialog, field)

        ttk.Button(buttons, text=local(dialog, "Structure…"), command=structure).pack(
            side="left", padx=4
        )
        picker.bind("<<ComboboxSelected>>", show_definition)
        picker.current(0)
        show_definition()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=picker)

    def open_preferences(self) -> None:
        """Edit Python-owned desktop preferences."""
        dialog = tk.Toplevel(self)
        dialog.title("Preferences")
        dialog.transient(self.winfo_toplevel())
        ttk.Label(dialog, text="Undo/redo history limit").grid(
            row=0, column=0, sticky="w", padx=8, pady=8
        )
        limit = tk.IntVar(value=self.service.history_limit)
        spinbox = ttk.Spinbox(
            dialog,
            from_=MIN_HISTORY_LIMIT,
            to=MAX_HISTORY_LIMIT,
            textvariable=limit,
            width=8,
        )
        spinbox.grid(row=0, column=1, padx=8, pady=8)
        ttk.Label(dialog, text="Menu language (restart required)").grid(row=3, column=0, padx=8)
        language = ttk.Combobox(dialog, values=("en", "es", "fr"), state="readonly", width=8)
        language.set(self._preferences.language)
        language.grid(row=3, column=1, padx=8)
        backups = tk.IntVar(dialog, value=self.service.backup_limit)
        reopen = tk.BooleanVar(dialog, value=self._preferences.reopen_last)
        ttk.Label(dialog, text="Automatic backups per catalog (0 disables)").grid(
            row=1, column=0, padx=8
        )
        ttk.Spinbox(dialog, from_=0, to=100, textvariable=backups, width=8).grid(
            row=1, column=1, padx=8
        )
        ttk.Checkbutton(dialog, text="Reopen last catalog on startup", variable=reopen).grid(
            row=2, columnspan=2, pady=8, sticky="w"
        )

        remember = tk.BooleanVar(dialog, value=self._preferences.remember_views)
        ttk.Checkbutton(
            dialog,
            text=local(self, "Remember searches, selection and layout per catalog"),
            variable=remember,
        ).grid(row=4, columnspan=2, sticky="w", pady=6)

        def accept() -> None:
            try:
                value = parse_history_limit(limit.get())
                count = backups.get()
                if not 0 <= count <= 100:
                    raise ValueError("Choose 0 to 100 backups.")
            except (ValueError, tk.TclError) as error:
                messagebox.showerror(local(dialog, "Preferences"), str(error), parent=dialog)
                return
            self.service.history_limit = value
            self.service.backup_limit = count
            self._preferences = replace(
                self._preferences,
                language=language.get(),
                reopen_last=reopen.get(),
                remember_views=remember.get(),
                catalog_views=self._preferences.catalog_views if remember.get() else (),
                backup_limit=count,
            )
            self._save_preferences()
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", padx=8, pady=(0, 8))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Save", command=accept).pack(side="left")
        dialog.bind("<Return>", lambda _event: accept())
        make_modal(dialog, focus=spinbox)

    def _bind_shortcuts(self) -> None:
        root = self.winfo_toplevel()
        root.bind("<Control-o>", lambda _event: self.open_catalog())
        root.bind("<Control-Shift-S>", lambda _event: self.save_as())
        root.bind("<Control-f>", lambda _event: self.focus_search())
        root.bind("<Escape>", lambda _event: self.clear_search())
        root.bind("<Control-n>", lambda _event: self.invoke_action("Add"))
        root.bind("<Control-m>", lambda _event: self.import_media_button.invoke())
        root.bind("<F5>", lambda _event: self.reload_catalog())
        root.bind("<F3>", lambda _: self._find_result(1))
        root.bind("<Shift-F3>", lambda _: self._find_result(-1))
        self.search_entry.bind("<FocusOut>", lambda _: self._remember_search())
        self.search_entry.bind("<Return>", lambda _: self._find_result(1))
        if sys.platform == "darwin":
            for key, action in (
                ("o", self.open_catalog),
                ("f", self.focus_search),
                ("n", lambda: self.invoke_action("Add")),
                ("g", lambda: self._find_result(1)),
                ("comma", self.open_preferences),
            ):
                root.bind(f"<Command-{key}>", lambda _, fn=action: fn())
            root.bind("<Command-Shift-S>", lambda _: self.save_as())
        self._bind_results(self.table)
        self._bind_results(self.thumbnail_canvas)
        self.table.bind("<KeyPress>", self._type_title)

    def _bind_results(self, widget: tk.Widget) -> None:
        def shortcut(sequence: str, command: Callable[[], object]) -> None:
            def invoke(_event: tk.Event) -> str:
                command()
                return "break"

            widget.bind(sequence, invoke)

        shortcut("<Delete>", lambda: self.invoke_action("Remove"))
        shortcut("<space>", lambda: self.invoke_action("Toggle Checked"))
        shortcut("<Home>", lambda: self._edge(0))
        shortcut("<End>", lambda: self._edge(-1))
        for modifier in ("Control", "Command") if sys.platform == "darwin" else ("Control",):
            for key, command in (
                ("a", self.select_current_results),
                ("c", self.copy_movies),
                ("v", self.paste_movies),
                ("x", self.cut_movies),
                ("d", self.duplicate_movies),
                ("z", lambda: self.invoke_action("Undo")),
                ("y", lambda: self.invoke_action("Redo")),
                ("u", lambda: self.invoke_action("Open URL")),
                ("Prior", self.select_previous),
                ("Next", self.select_next),
            ):
                shortcut(f"<{modifier}-{key}>", command)
        if sys.platform == "darwin":
            shortcut("<Command-Shift-Z>", lambda: self.invoke_action("Redo"))

    def _edge(self, index: int) -> None:
        rows = self.table.get_children()
        if rows:
            self._reveal_movie_row(rows[index])

    def _type_title(self, event: tk.Event) -> str | None:
        if int(event.state) & (4 | 8 | 64) or not event.char.isprintable() or not event.char:
            return None
        now = time.monotonic()
        self._typed = (self._typed if now - self._typed_at < 1 else "") + event.char.casefold()
        self._typed_at = now
        for row in self.table.get_children():
            if self.table.set(row, "title").casefold().startswith(self._typed):
                self._reveal_movie_row(row)
                break
        return "break"

    def _remember_search(self) -> None:
        text = self.search_text.get().strip()
        if text and text not in self._preferences.search_history[:1]:
            self._preferences = replace(
                self._preferences,
                search_history=tuple(dict.fromkeys((text, *self._preferences.search_history)))[:20],
            )

    def _filter_record(self, name: str) -> str:
        return json.dumps(
            [
                name,
                self.search_text.get(),
                self.search_field.get(),
                self.view_filter.get(),
                self.search_whole_field.get(),
                self.search_reverse.get(),
                self._advanced_search,
                self.group_field.get(),
                self._active_movie_group,
                self._collection_rule,
            ]
        )

    @staticmethod
    def _parse_filter(record: str) -> list | None:
        try:
            data = json.loads(record)
        except (ValueError, RecursionError):
            return None
        if (
            isinstance(data, list)
            and (len(data) == 9 or (len(data) == 10 and isinstance(data[9], str)))
            and all(isinstance(data[i], str) for i in (0, 1, 2, 3, 6, 7))
            and data[2] in _SEARCH_FIELD_BY_LABEL
            and data[3] in VALID_VIEW_FILTERS
            and data[7] in ("None", *MOVIE_GROUP_FIELDS)
            and (data[8] is None or isinstance(data[8], str))
            and all(isinstance(data[i], bool) for i in (4, 5))
        ):
            return data
        return None

    def _save_filter(self) -> None:
        name = simpledialog.askstring(local(self, "Save Filter"), local(self, "Name"), parent=self)
        if not name or not name.strip():
            return
        record = self._filter_record(name.strip())
        saved = [record]
        for old in self._preferences.saved_filters:
            if not old.startswith("[" + json.dumps(name.strip()) + ","):
                saved.append(old)
        self._preferences = replace(self._preferences, saved_filters=tuple(saved[:20]))
        self._save_preferences()

    def _list_filters(self) -> None:
        menu = self._search_menu
        menu.delete(0, "end")
        menu.add_command(label="Save Current Filter...", command=self._save_filter)
        for record in self._preferences.saved_filters:
            data = self._parse_filter(record)
            if data:
                menu.add_command(
                    label=data[0], command=functools.partial(self._load_filter, *data[1:])
                )
        menu.add_separator()
        for text in self._preferences.search_history:
            menu.add_command(label=text, command=functools.partial(self.search_text.set, text))
        menu.add_command(label="Clear Saved Filters and History", command=self._clear_history)

    def _clear_history(self) -> None:
        if messagebox.askyesno(
            local(self, "Clear History"),
            local(self, "Remove all saved filters and search history?"),
            parent=self,
        ):
            self._preferences = replace(
                self._preferences, saved_filters=(), search_history=(), catalog_views=()
            )
            if self._preferences.remember_views:
                self.clear_filters()
            else:
                self._save_preferences()

    def _load_filter(
        self,
        text: str,
        field: str,
        view: str,
        whole: bool,
        reverse: bool,
        expression: str,
        group: str,
        active: str | None,
        rule: str = "",
        *,
        restoring: bool = False,
    ) -> None:
        try:
            predicate = (
                compile_search(expression, self.service.catalog.metadata) if expression else None
            )
        except (ValueError, RecursionError) as error:
            if restoring:
                self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
                return
            messagebox.showerror(local(self, "Saved Filter"), str(error), parent=self)
            return
        self._setting_filters = True
        try:
            self._collection_rule = rule
            self._advanced_search = expression
            self._advanced_predicate = predicate
            self.group_field.set(group)
            self._active_movie_group = active
            self.view_filter.set(view)
            self.search_field.set(field)
            self.search_whole_field.set(whole)
            self.search_reverse.set(reverse)
            self.search_text.set(text)
        finally:
            self._setting_filters = False
        self.refresh()

    def _find_result(self, delta: int) -> None:
        rows = self.table.get_children()
        if rows:
            active = self.table.focus()
            index = (
                rows.index(active) + delta
                if active in rows and self.table.selection()
                else (0 if delta > 0 else -1)
            )
            self._reveal_movie_row(rows[index % len(rows)])

    def _selection_menu(self, menu: tk.Menu) -> None:
        modifier = "Cmd+" if sys.platform == "darwin" else "Ctrl+"
        for label, mode in (
            ("Select All", "all"),
            ("Select None", "none"),
            ("Invert Selection", "invert"),
            ("Select Checked", "checked"),
            ("Select Unchecked", "unchecked"),
        ):
            menu.add_command(
                label=label,
                command=functools.partial(self.select_results, mode),
                accelerator=modifier + "A" if mode == "all" else "",
            )
        for label, value in (("Check All Results", True), ("Uncheck All Results", False)):
            self._add_tracked_menu_command(
                menu, label, label, functools.partial(self._check_results, value)
            )
        menu.add_separator()
        from .review import paste_fields_window

        for label, key, fn in (
            ("Copy Movies", "C", self.copy_movies),
            ("Cut Movies", "X", self.cut_movies),
            ("Paste Movies", "V", self.paste_movies),
            ("Paste Selected Fields...", "", lambda: paste_fields_window(self)),
            ("Duplicate Movies", "D", self.duplicate_movies),
            ("Edit Selected Movies...", "", self.edit_selection),
        ):
            self._add_tracked_menu_command(menu, label, label, fn, modifier + key if key else "")

    def _build_menu_bar(self, master: tk.Tk) -> None:
        """Group every action into a standard File/Edit/Movie/Tools menu bar.

        Before this, every action (24 of them) was a flat, ungrouped toolbar
        button row with no menu bar at all. Every entry here calls the same
        method the toolbar buttons and keyboard shortcuts already use — for
        actions backed by `action_buttons`, through `invoke_action` so a
        menu click respects the same disabled state a toolbar click would.
        `_menu_entries` records each such entry's `(menu, index)` pairs —
        a name can back more than one entry now that the right-click
        context menu (`_build_context_menu`) tracks some of the same
        action names — so `update_action_states` can gray them all out
        the same way it already grays out `action_buttons`.
        """
        self._menu_entries: dict[str, list[tuple[tk.Menu, int]]] = {}
        add_action = self._add_menu_action
        add_tracked = self._add_tracked_menu_command

        menubar = tk.Menu(master, tearoff=False)

        from .getting_started import assistant, welcome

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Get started...", command=lambda: welcome(self))
        file_menu.add_command(label="New Catalog...", command=self.new_catalog)
        file_menu.add_command(
            label="Open Catalog...", command=self.open_catalog, accelerator="Ctrl+O"
        )
        self.recent_catalog_menu = tk.Menu(file_menu, tearoff=False)
        file_menu.add_cascade(label="Recent Catalogs", menu=self.recent_catalog_menu)
        self._refresh_recent_catalogs()
        file_menu.add_command(label="Reload", command=self.reload_catalog, accelerator="F5")
        file_menu.add_command(label="Save As...", command=self.save_as, accelerator="Ctrl+Shift+S")
        file_menu.add_command(label="Catalog Properties...", command=self.edit_catalog_properties)
        add_tracked(
            file_menu,
            "Custom Field Definitions...",
            "Custom Field Definitions",
            self.edit_custom_field_definitions,
        )
        add_tracked(
            file_menu, "Add Custom Field...", "Add Custom Field", self.add_custom_field_definition
        )
        file_menu.add_separator()
        file_menu.add_command(label="Migrate an AMC collection...", command=lambda: assistant(self))
        add_tracked(file_menu, "Import Catalog...", "Import", self.import_catalog)
        add_tracked(
            file_menu, "Import DVD Profiler, GCstar or NFO...", "Import", self.import_external
        )
        add_tracked(file_menu, "Import Jellyfin...", "Import", self.import_jellyfin)
        add_tracked(file_menu, "Import Media...", "Import Media", self.import_media, "Ctrl+M")
        file_menu.add_separator()
        file_menu.add_command(label="HTML Template Editor...", command=self.edit_html_template)
        file_menu.add_command(label="Print Preview...", command=self.print_preview)
        file_menu.add_command(label="Recover from Snapshot...", command=self.recover_snapshot)
        file_menu.add_command(label="Export...", command=self.export_catalog)
        file_menu.add_command(
            label="Export HTML Template...", command=self.export_html_template_dialog
        )
        file_menu.add_separator()
        file_menu.add_command(label="Backup...", command=self.backup_catalog)
        from .portable import migration_wizard

        file_menu.add_command(
            label="Portable Collection...", command=lambda: migration_wizard(self)
        )
        add_tracked(file_menu, "Restore...", "Restore", self.restore_catalog)
        file_menu.add_separator()
        file_menu.add_command(label="Preferences...", command=self.open_preferences)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=False)
        add_action(edit_menu, "Add Movie", "Add", "Ctrl+N")
        add_action(edit_menu, "Edit Movie", "Edit")
        add_action(edit_menu, "Remove Movie", "Remove", "Delete")
        edit_menu.add_separator()
        add_action(edit_menu, "Undo", "Undo", "Ctrl+Z")
        add_action(edit_menu, "Redo", "Redo", "Ctrl+Y")
        edit_menu.add_separator()
        add_action(edit_menu, "Toggle Checked", "Toggle Checked", "Space")
        add_tracked(
            edit_menu,
            "Check Selection",
            "Check Selection",
            functools.partial(self.set_selection_checked, True),
        )
        add_tracked(
            edit_menu,
            "Uncheck Selection",
            "Uncheck Selection",
            functools.partial(self.set_selection_checked, False),
        )
        self._selection_menu(edit_menu)
        edit_menu.add_command(
            label="Find Next", command=lambda: self._find_result(1), accelerator="F3"
        )
        edit_menu.add_command(
            label="Find Previous", command=lambda: self._find_result(-1), accelerator="Shift+F3"
        )
        edit_menu.add_separator()
        edit_menu.add_command(label="Find", command=self.focus_search, accelerator="Ctrl+F")
        edit_menu.add_command(label="Clear Search", command=self.clear_search, accelerator="Esc")
        self._search_menu = tk.Menu(edit_menu, tearoff=False, postcommand=self._list_filters)
        edit_menu.add_cascade(label="Saved Filters and History", menu=self._search_menu)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        movie_menu = tk.Menu(menubar, tearoff=False)
        movie_menu.add_command(
            label="Previous Movie", command=self.select_previous, accelerator="Ctrl+PageUp"
        )
        movie_menu.add_command(
            label="Next Movie", command=self.select_next, accelerator="Ctrl+PageDown"
        )
        movie_menu.add_command(label="Go to Movie Number...", command=self.go_to_movie_number)
        movie_menu.add_command(label="Random Movie", command=self.select_random_movie)
        color_menu = tk.Menu(movie_menu, tearoff=False)
        for value, (label, _) in enumerate(_COLOR_TAGS):
            color_menu.add_command(
                label=label, command=functools.partial(self.set_selection_color_tag, value)
            )
        movie_menu.add_cascade(label="Color Tag", menu=color_menu)
        movie_menu.add_separator()
        add_action(movie_menu, "Loan Out...", "Loan Out")
        add_action(movie_menu, "Loan In", "Loan In")
        movie_menu.add_command(label="Loan History...", command=self.show_loan_history)
        movie_menu.add_separator()
        add_action(movie_menu, "Set Pictures...", "Set Pictures")
        add_action(movie_menu, "Assign Pictures...", "Assign Pictures")
        add_action(movie_menu, "Clear Pictures", "Clear Pictures")
        movie_menu.add_separator()
        add_action(movie_menu, "Open URL", "Open URL", "Ctrl+U")
        self._link_commands(movie_menu)
        self._add_tracked_menu_command(
            movie_menu, "Export Artwork...", "Export Artwork", self.export_artwork
        )
        movie_menu.add_command(label="Choose Player...", command=self.choose_player)
        self._add_tracked_menu_command(movie_menu, "Export NFO...", "Export NFO", self.export_nfo)
        self._add_tracked_menu_command(
            movie_menu, "Play Media...", "Play Media", lambda: self.open_media(False)
        )
        self._add_tracked_menu_command(
            movie_menu, "Show Media Folder", "Show Media Folder", lambda: self.open_media(True)
        )
        pictures = tk.Menu(movie_menu, tearoff=False)
        movie_menu.add_cascade(label="Picture", menu=pictures)
        for label, callback in (
            ("View Picture...", self.view_picture),
            ("Copy Picture", self.copy_picture),
            ("Paste Picture", self.paste_picture),
            ("Paste System Image", lambda: self.paste_picture(system=True)),
            ("Repair Missing Links...", self.repair_links),
        ):
            self._add_tracked_menu_command(pictures, label, label, callback)
        movie_menu.add_separator()
        add_action(movie_menu, "Update from IMDb...", "Update from IMDb")
        movie_menu.add_command(label="AMC Script Manager...", command=self.run_catalog_script)
        movie_menu.add_separator()
        add_action(movie_menu, "Renumber", "Renumber")
        menubar.add_cascade(label="Movie", menu=movie_menu)

        tools_menu = tk.Menu(menubar, tearoff=False)
        # Maintenance commands share the selection and Undo history.
        tools_menu.add_command(label="Statistics...", command=self.show_statistics)
        from .review import insights_window

        tools_menu.add_command(
            label="Collection Insights...", command=lambda: insights_window(self)
        )
        from .review import (
            clean_window,
            collection_window,
            duplicate_window,
            health_window,
            media_window,
        )

        tools_menu.add_command(label="Rescan Media...", command=lambda: media_window(self))
        tools_menu.add_command(
            label="Smart Collections...", command=lambda: collection_window(self)
        )

        from .review import compare_window, script_sources_window, sync_window

        tools_menu.add_command(
            label="Script Sources...", command=lambda: script_sources_window(self)
        )

        tools_menu.add_command(
            label="Selective Rollback...", command=lambda: compare_window(self, True)
        )
        tools_menu.add_command(
            label="Sync from Catalog...", command=lambda: compare_window(self, False)
        )
        tools_menu.add_command(label="Three-Way Sync...", command=lambda: sync_window(self))
        tools_menu.add_command(label="Clean Selection...", command=lambda: clean_window(self))

        tools_menu.add_command(label="Duplicates...", command=self.show_duplicates)
        tools_menu.add_command(label="Review Duplicates...", command=lambda: duplicate_window(self))
        tools_menu.add_command(label="Catalog Health...", command=lambda: health_window(self))
        tools_menu.add_separator()
        tools_menu.add_command(
            label="Choose HTML Preview Template...", command=self.choose_html_preview_template
        )
        tools_menu.add_command(
            label="Use Built-in Movie Card", command=self.use_builtin_html_template
        )
        menubar.add_cascade(label="Tools", menu=tools_menu)

        view_menu = tk.Menu(menubar, tearoff=False)
        columns_menu = tk.Menu(view_menu, tearoff=False)
        for name, label, _ in MOVIE_TABLE_COLUMNS:
            if name != "title":
                columns_menu.add_checkbutton(
                    label=label,
                    variable=self.movie_column_visible[name],
                    command=self._movie_columns_changed,
                )
        view_menu.add_cascade(label="Movie Columns", menu=columns_menu)
        self._show_custom = tk.BooleanVar(self, value=False)
        view_menu.add_checkbutton(
            label="Show Custom Fields",
            variable=self._show_custom,
            command=self._toggle_custom_columns,
        )
        view_menu.add_command(label="Fit Columns to Contents", command=self._fit_columns)
        view_menu.add_command(label="Arrange Movie Columns...", command=self._arrange_movie_columns)
        view_menu.add_command(label="Sort Movies...", command=self._sort_movies_dialog)
        view_menu.add_command(label="Grid Settings...", command=self._grid_settings_dialog)
        view_menu.add_command(label="Customize Toolbars...", command=self._customize_toolbars)
        icon_menu = tk.Menu(view_menu, tearoff=False)
        for theme in ICON_THEMES:
            icon_menu.add_radiobutton(
                label=theme, value=theme, variable=self.icon_theme, command=self._change_icon_theme
            )
        view_menu.add_cascade(label="Toolbar Icon Theme", menu=icon_menu)
        view_menu.add_checkbutton(
            label="Show File Toolbar",
            variable=self.show_file_toolbar,
            command=self._toggle_file_toolbar,
        )
        for label, variable in (
            ("Show Movie Toolbar", self.show_movie_toolbar),
            ("Show Picture Toolbar", self.show_picture_toolbar),
            ("Show Extras Toolbar", self.show_extras_toolbar),
            ("Show Status Bar", self.show_status_bar),
        ):
            view_menu.add_checkbutton(
                label=label, variable=variable, command=self._toolbar_visibility_changed
            )
        view_menu.add_separator()
        view_menu.add_command(
            label="Give Movie List More Space", command=lambda: self._resize_catalog_list(1)
        )
        view_menu.add_command(
            label="Give Preview More Space", command=lambda: self._resize_catalog_list(-1)
        )
        from .workspace import customize, recent, workspace

        view_menu.add_command(label="Customize Workspace...", command=lambda: customize(self))
        view_menu.add_command(label="Save Workspace...", command=lambda: workspace(self, True))
        view_menu.add_command(label="Load Workspace...", command=lambda: workspace(self, False))
        view_menu.add_command(label="Reset catalog layout", command=self._reset_catalog_layout)
        view_menu.add_command(label="Recently Edited...", command=lambda: recent(self))
        self.quick_menu = tk.Menu(view_menu, tearoff=False)
        view_menu.add_cascade(label="Quick Commands", menu=self.quick_menu)
        self._resize_menu_indices = (
            view_menu.index("Give Movie List More Space"),
            view_menu.index("Give Preview More Space"),
        )
        self.view_menu = view_menu
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        from .accessibility import legacy_reference, palette

        help_menu.add_command(
            label="Find a Command...", accelerator="Ctrl+Shift+P", command=lambda: palette(self)
        )
        help_menu.add_command(
            label="Where is this feature?", command=lambda: legacy_reference(self)
        )
        help_menu.add_command(label="Check for Updates...", command=self.check_for_updates)
        help_menu.add_command(label="About AMC Python...", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        if sys.platform == "darwin":
            for menu in (file_menu, edit_menu, movie_menu):
                for i in range((menu.index("end") or 0) + 1):
                    if menu.type(i) == "command":
                        key = menu.entrycget(i, "accelerator")
                        if key.startswith("Ctrl+") and key != "Ctrl+M":
                            menu.entryconfigure(i, accelerator=key.replace("Ctrl+", "Cmd+"))
        master.config(menu=menubar)
        self.menubar = menubar

    def _toggle_file_toolbar(self) -> None:
        visible = self.show_file_toolbar.get()
        if visible:
            self.file_toolbar.pack(fill="x", pady=(0, 8), before=self.location_label)
        else:
            self.file_toolbar.pack_forget()
            self.search_entry.focus_set()
        self._preferences = replace(self._preferences, show_file_toolbar=visible)
        self._save_preferences()

    def _apply_toolbar_visibility(self) -> None:
        for toolbar, visible in (
            (self.movie_toolbar, self.show_movie_toolbar),
            (self.picture_toolbar, self.show_picture_toolbar),
        ):
            toolbar.pack_forget()
            if visible.get():
                toolbar.pack(fill="x", pady=(0, 8), before=self.catalog_panes)
        if self.show_extras_toolbar.get():
            self.extras_toolbar.pack(fill="x")
        else:
            self.extras_toolbar.pack_forget()
        if self.show_status_bar.get():
            self.status.pack(fill="x", pady=(6, 0))
        else:
            self.status.pack_forget()

    def _toolbar_visibility_changed(self) -> None:
        self._apply_toolbar_visibility()
        self._preferences = replace(
            self._preferences,
            show_movie_toolbar=self.show_movie_toolbar.get(),
            show_picture_toolbar=self.show_picture_toolbar.get(),
            show_extras_toolbar=self.show_extras_toolbar.get(),
            show_status_bar=self.show_status_bar.get(),
        )
        self._save_preferences()

    def _add_menu_action(self, menu: tk.Menu, label: str, name: str, accelerator: str = "") -> None:
        """Add a menu entry that invokes an `action_buttons` action, tracked
        for `update_action_states` under `name` alongside any other menu
        (menu bar, context menu) that already tracks the same name."""
        menu.add_command(
            label=label,
            accelerator=accelerator,
            command=lambda: self.invoke_action(name),
        )
        end_index = menu.index("end")
        assert end_index is not None  # add_command above always adds an entry
        self._menu_entries.setdefault(name, []).append((menu, end_index))

    def _add_tracked_menu_command(
        self,
        menu: tk.Menu,
        label: str,
        name: str,
        command: Callable[[], None],
        accelerator: str = "",
    ) -> None:
        """Like `_add_menu_action`, but for a command not in `action_buttons`
        (e.g. Import/Import Media/Restore, which have no toolbar button)."""
        menu.add_command(label=label, accelerator=accelerator, command=command)
        end_index = menu.index("end")
        assert end_index is not None  # add_command above always adds an entry
        self._menu_entries.setdefault(name, []).append((menu, end_index))

    def _link_commands(self, menu: tk.Menu) -> None:
        self._add_tracked_menu_command(menu, "Copy URL", "Copy URL", lambda: self.copy_link(False))
        self._add_tracked_menu_command(
            menu, "Copy File Path", "Copy File Path", lambda: self.copy_link(True)
        )

    def copy_link(self, file_path: bool) -> None:
        movies = self.selected_movies()
        if len(movies) != 1:
            return
        text = movies[0].file_path if file_path else movies[0].url
        if not text.strip():
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status.configure(text="File path copied" if file_path else "URL copied")
        except tk.TclError as error:
            messagebox.showerror(local(self, "Clipboard"), str(error), parent=self)

    def _build_context_menu(self) -> None:
        """Right-click the movie table for a selection-aware context menu.

        Mirrors the most commonly needed Edit/Movie menu entries rather than
        duplicating all of them, and shares their `_menu_entries` tracking —
        so e.g. Remove Movie is grayed out here in lockstep with the toolbar
        button and the Edit menu entry, not just one of them.
        """
        menu = tk.Menu(self, tearoff=False)
        self._add_menu_action(menu, "Add Movie", "Add")
        self._add_menu_action(menu, "Edit Movie", "Edit")
        self._add_menu_action(menu, "Remove Movie", "Remove")
        menu.add_separator()
        self._add_menu_action(menu, "Toggle Checked", "Toggle Checked")
        menu.add_separator()
        self._add_menu_action(menu, "Loan Out...", "Loan Out")
        self._add_menu_action(menu, "Loan In", "Loan In")
        menu.add_separator()
        self._add_menu_action(menu, "Open URL", "Open URL")
        self._link_commands(menu)
        menu.add_separator()
        self._selection_menu(menu)
        self.context_menu = menu
        self.table.bind("<Button-3>", self._show_context_menu)

    def _show_context_menu(self, event: tk.Event) -> None:
        """Select the right-clicked row (if it isn't already selected) and
        pop up the context menu there, matching common file-manager UX."""
        row = self.table.identify_row(event.y)
        if row and row not in self.table.selection():
            self.table.selection_set(row)
            self.table.focus(row)
            self.selection_changed()
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def invoke_action(self, name: str) -> str:
        """Invoke a toolbar action while respecting its disabled state."""
        self.action_buttons[name].invoke()
        return "break"

    def focus_search(self) -> None:
        """Focus and select the search text for keyboard-driven filtering."""
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, tk.END)

    def clear_search(self) -> None:
        """Clear filtering and return keyboard focus to the movie table."""
        self.search_text.set("")
        self._focus_catalog_results()

    def _focus_catalog_results(self) -> None:
        if self.layout.get() == "Thumbnails":
            focused = self._thumbnail_buttons.get(self.table.focus())
            (focused if focused is not None else self.thumbnail_canvas).focus_set()
        else:
            self.table.focus_set()

    def clear_filters(self) -> None:
        self._load_filter("", SEARCH_FIELDS[0][0], "All", False, False, "", "None", None)
        self._save_preferences()
        self._focus_catalog_results()

    def open_advanced_search(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Advanced Search")
        dialog.transient(self.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Search expression").pack(anchor="w")
        expression = tk.StringVar(dialog, value=self._advanced_search)
        entry = ttk.Entry(body, textvariable=expression, width=48)
        entry.pack(fill="x", pady=(4, 6))
        insertions = ttk.Frame(body)
        insertions.pack(fill="x", pady=4)
        fields = [key for key in Movie.__dataclass_fields__ if key != "extras"]
        fields.extend(item.tag for item in custom_field_definitions(self.service.catalog.metadata))

        def insert(event):
            box = event.widget
            entry.insert("insert", box.get())
            entry.focus_set()

        for caption, options in (
            ("Insert field", [f"[{key}]" for key in sorted(fields)]),
            (
                "Insert operator",
                [
                    " = ",
                    " <> ",
                    " <-- ",
                    " >= ",
                    " <= ",
                    " > ",
                    " < ",
                    " and ",
                    " or ",
                    "not ",
                    "if(",
                    "concat(",
                    "number(",
                    "length(",
                    "upper(",
                    "lower(",
                    "date(",
                ],
            ),
        ):
            picker = ttk.Combobox(insertions, values=options, state="readonly")
            picker.set(local(dialog, caption))
            picker.bind("<<ComboboxSelected>>", insert)
            picker.pack(side="left", expand=True, fill="x")
        ttk.Label(
            body, text=local(self, 'Example: [Year] >= 2000 and [Director] <-- "Scott"')
        ).pack(anchor="w")
        error_text = tk.StringVar(dialog)
        ttk.Label(body, textvariable=error_text, wraplength=320).pack(anchor="w")

        def apply() -> None:
            text = expression.get().strip()
            try:
                predicate = compile_search(text, self.service.catalog.metadata) if text else None
            except ValueError as error:
                error_text.set(str(error))
                entry.focus_set()
                return
            self._advanced_search = text
            self._advanced_predicate = predicate
            dialog.destroy()
            self.refresh()
            self._focus_catalog_results()

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Apply", command=apply).pack(side="right")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: apply())
        make_modal(dialog, focus=entry)

    def _change_movie_group_field(self, _event: tk.Event) -> None:
        self._active_movie_group = None
        self.refresh()

    def _change_movie_group(self, _event: tk.Event) -> None:
        index = self.group_picker.current()
        self._active_movie_group = self._movie_group_keys[index - 1] if index > 0 else None
        self.refresh()

    def _filter_movie_group(self, movies: list[Movie]) -> list[Movie]:
        field = self.group_field.get()
        if field == "None":
            self.group_picker.configure(values=(), state="disabled")
            self.group_picker.set("")
            self._movie_group_keys.clear()
            return movies

        groups = group_movies(movies, field)
        active = self._active_movie_group
        if active is not None:
            groups.setdefault(active, [])
        self._movie_group_keys = sorted(groups, key=lambda name: (not name, name.casefold(), name))
        labels = [
            f"{name or '(No value)'} ({len(groups[name])})" for name in self._movie_group_keys
        ]
        self.group_picker.configure(
            values=(f"All groups ({len(movies)})", *labels), state="readonly"
        )
        self.group_picker.current(0 if active is None else self._movie_group_keys.index(active) + 1)
        return movies if active is None else groups[active]

    def selection_changed(self) -> None:
        """Refresh selection-dependent details and action availability."""
        if self.layout.get() == "Thumbnails":
            self._sync_thumbnail_selection()
        self.show_selected()
        self._update_counts()
        self.update_action_states()

    def update_action_states(self) -> None:
        """Disable actions that cannot succeed in the current GUI state."""
        movies = self.selected_movies()
        selected = len(movies)
        writable = self.service.is_writable
        can_open_url = False
        if selected == 1:
            try:
                movie_web_url(movies[0])
            except ValueError:
                pass
            else:
                can_open_url = True
        selection_actions = {
            "Edit": selected == 1 and writable,
            "Remove": selected > 0 and writable,
            "Loan Out": selected > 0 and writable,
            "Loan In": selected > 0 and all(movie.borrower for movie in movies) and writable,
            "Toggle Checked": selected > 0 and writable,
            "Set Pictures": selected > 0 and writable,
            "Assign Pictures": selected > 0 and writable,
            "Clear Pictures": selected > 0 and writable,
            "Open URL": can_open_url,
            "Update from IMDb": selected == 1 and writable,
        }
        for name, enabled in selection_actions.items():
            self._set_action_state(name, enabled)
        self._set_action_state("Add", writable)
        self._set_menu_state(
            "Check Selection", writable and any(not movie.checked for movie in movies)
        )
        self._set_menu_state(
            "Uncheck Selection", writable and any(movie.checked for movie in movies)
        )
        single = movies[0] if selected == 1 else None
        self._set_menu_state("Export NFO", selected == 1)
        self._set_menu_state("Copy URL", bool(single and single.url.strip()))
        for label in ("Copy File Path", "Play Media", "Show Media Folder"):
            self._set_menu_state(label, bool(single and single.file_path.strip()))
        for label in ("Copy Picture", "View Picture...", "Export Artwork"):
            self._set_menu_state(
                label,
                bool(single and (single.picture or single.extras.get("native_picture_base64"))),
            )
        self._set_menu_state(
            "Paste Picture",
            writable and selected == 1 and bool(getattr(self, "_picture_clipboard", None)),
        )
        self._set_menu_state("Paste System Image", writable and selected == 1)
        self._set_menu_state("Repair Missing Links...", writable)
        self._set_menu_state("Copy Movies", bool(selected))
        for name in ("Cut Movies", "Duplicate Movies", "Edit Selected Movies..."):
            self._set_menu_state(name, writable and bool(selected))
        self._set_menu_state(
            "Paste Selected Fields...",
            writable and bool(selected) and len(getattr(self, "_clipboard", [])) == 1,
        )
        self._set_menu_state("Paste Movies", writable and bool(getattr(self, "_clipboard", [])))
        for name in ("Check All Results", "Uncheck All Results"):
            self._set_menu_state(name, writable and bool(self.table.get_children()))
        self._set_menu_state("Import", writable)
        self._set_menu_state("Import Media", writable)
        self._set_menu_state("Restore", writable)
        self._set_menu_state("Add Custom Field", writable)
        if "Custom Field Definitions" in getattr(self, "_menu_entries", {}):
            self._set_menu_state(
                "Custom Field Definitions",
                writable and bool(custom_field_definitions(self.service.catalog.metadata)),
            )
        self.import_button.configure(state="normal" if writable else "disabled")
        self.import_media_button.configure(state="normal" if writable else "disabled")
        self.restore_button.configure(state="normal" if writable else "disabled")
        self._set_action_state("Renumber", writable and len(self.service.catalog) > 0)
        self._set_action_state("Undo", writable and self.service.can_undo)
        self._set_action_state("Redo", writable and self.service.can_redo)

    def _set_action_state(self, name: str, enabled: bool) -> None:
        """Enable/disable a toolbar button and its matching menu entry together."""
        self.action_buttons[name].configure(state="normal" if enabled else "disabled")
        self._set_menu_state(name, enabled)

    def _set_menu_state(self, name: str, enabled: bool) -> None:
        # getattr, not self._menu_entries directly: headless tests build a
        # CatalogWindow via object.__new__ and never run __init__/
        # _build_menu_bar, so there is no menu bar (or _menu_entries) to sync.
        for menu, index in getattr(self, "_menu_entries", {}).get(name, []):
            menu.entryconfigure(index, state="normal" if enabled else "disabled")

    def refresh(self, *, reveal: int | None = None) -> None:
        self._action_result = ""
        selection = self.table.selection()
        focused = self.table.focus()
        metadata = self.service.catalog.metadata
        ids = identity.identity_maps(metadata)[0] if identity.KEY in metadata else {}
        if self._row_ids and self._row_ids is not ids and selection:
            row_keys = self._row_keys(selection)
            self._row_ids = ids
            index = selection.index(focused) if focused in selection else 0
            selection = self._resolve_rows(selection, row_keys)
            focused = selection[index] if selection else ""
        self._row_ids = ids
        revision = self.service.file_revision
        self._row_revision = repr(revision) if revision else ""
        scroll_position = self.table.yview()[0]
        self.table.delete(*self.table.get_children())
        movies = self.service.catalog.search(
            self.search_text.get(),
            field=_SEARCH_FIELD_BY_LABEL.get(self.search_field.get()),
            whole_field=self.search_whole_field.get(),
            reverse=self.search_reverse.get() and not self.sort_field,
        )
        movies = filter_movies(movies, self.view_filter.get())
        if self._collection_rule:
            from .identity import matches

            movies = [
                m
                for m in movies
                if matches(self.service.catalog.metadata, m.number, self._collection_rule)
            ]
        if self._advanced_predicate is not None:
            movies = [movie for movie in movies if self._advanced_predicate(movie)]
        if self.sort_field:
            reverse_results = self.search_reverse.get()
            keys = ((self.sort_field, self.sort_reverse), *self._preferences.movie_secondary_sort)
            for field, descending in reversed(keys):
                if field.startswith("custom_"):
                    movies = sort_custom_values(
                        movies,
                        self.service.catalog.metadata,
                        field.removeprefix("custom_"),
                        reverse=descending != reverse_results,
                    )
                else:
                    movies = sort_movies(movies, field, reverse=descending != reverse_results)
        movies = self._filter_movie_group(movies)
        for index, movie in enumerate(movies):
            tags = (
                (f"color-{movie.color_tag}",)
                if self._preferences.show_color_tags and movie.color_tag
                else ()
            )
            if not tags and index % 2 and self._preferences.stripes:
                tags = ("stripe",)
            values = list(movie_row(movie))
            values[4] = "☑" if movie.checked else "☐"
            if self._custom_columns:
                custom = {
                    field.tag: field.value
                    for field in editable_custom_fields(movie, self.service.catalog.metadata)
                }
                values.extend(custom.get(tag, "") for tag in self._custom_columns.values())
            self.table.insert("", "end", iid=str(movie.number), values=values, tags=tags)
        visible = {str(movie.number) for movie in movies}
        retained = [item for item in selection if item in visible]
        if retained:
            self.table.selection_set(retained)
            self.table.focus(focused if focused in retained else retained[0])
        if retained or reveal is not None:
            self.table.yview_moveto(scroll_position)
        if reveal is not None and str(reveal) in retained and not self.table.bbox(str(reveal)):
            self.table.see(str(reveal))
        active = sum(
            (
                self.search_field.get() != SEARCH_FIELDS[0][0],
                self.search_whole_field.get(),
                self.search_reverse.get(),
                self.group_field.get() != "None",
                bool(self._advanced_search),
                bool(self._collection_rule),
            )
        )
        summary = local(self, "Active options {count}").format(count=active) if active else ""
        if not movies:
            summary = local(self, "No matches" if len(self.service.catalog) else "Empty catalog")
        if summary != self.filter_summary.cget("text"):
            self.filter_summary.configure(text=summary)
            self._arrange_filters()
        self._checked_count = sum(m.checked for m in self.service.catalog)
        self._update_counts()
        if self.layout.get() == "Thumbnails":
            self._render_thumbnails()
        self.update_action_states()

    def _update_counts(self) -> None:
        mode = self.view_filter.get()
        language = self._preferences.language
        summary = local(
            self,
            "Showing {visible} of {total} movie(s) — {mode} view"
            " — {selected} selected · {checked} checked overall",
        ).format(
            visible=len(self.table.get_children()),
            total=len(self.service.catalog),
            mode=local(self, mode) if language in {"es", "fr"} else mode.lower(),
            selected=len(self.table.selection()),
            checked=self._checked_count,
        )
        self.status.configure(
            text=self._action_result
            + summary
            + (f" — {self._collection_rule}" if self._collection_rule else "")
            + (
                f" — {local(self, 'advanced search active')}"
                if self._advanced_predicate is not None
                else ""
            )
            + (
                f" — {local(self, 'read-only; use Save As to edit')}"
                if not self.service.is_writable
                else ""
            )
        )

    def selected(self) -> Movie | None:
        selection = self.table.selection()
        return self.service.catalog.get(int(selection[0])) if selection else None

    def selected_movies(self) -> list[Movie]:
        """Return every selected table movie in selection order."""
        return [self.service.catalog.get(int(item)) for item in self.table.selection()]

    def select_next(self) -> None:
        """Select the next row, matching upstream's ActionMovieNext."""
        self._step_selection(1)

    def select_previous(self) -> None:
        """Select the previous row, matching upstream's ActionMoviePrevious."""
        self._step_selection(-1)

    def go_to_movie_number(self) -> None:
        number = simpledialog.askinteger(
            local(self, "Go to Movie Number"),
            "Movie number in the current results:",
            minvalue=1,
            parent=self,
        )
        if number is None:
            return
        target = str(number)
        if not self.table.exists(target):
            messagebox.showinfo(
                local(self, "Go to Movie Number"),
                f"Movie {number} is outside the current results.",
                parent=self,
            )
            return
        self._reveal_movie_row(target)

    def select_random_movie(self) -> None:
        rows = self.table.get_children()
        if rows:
            self._reveal_movie_row(random.choice(rows))

    def select_current_results(self) -> None:
        self.select_results("all")

    def select_results(self, mode: str) -> None:
        rows = self.table.get_children()
        old = set(self.table.selection())
        checked = {str(m.number) for m in self.service.catalog if m.checked}
        match = {
            "all": lambda row: True,
            "none": lambda row: False,
            "invert": lambda row: row not in old,
            "checked": lambda row: row in checked,
            "unchecked": lambda row: row not in checked,
        }
        selected = [row for row in rows if match[mode](row)]
        self.table.selection_set(selected)
        if selected and self.table.focus() not in selected:
            self.table.focus(
                next((r for r in selected if r in self._thumbnail_buttons), selected[0])
                if self.layout.get() == "Thumbnails"
                else selected[0]
            )
        self.selection_changed()
        self._focus_catalog_results()

    def _check_results(self, value: bool) -> None:
        if not self.service.is_writable:
            return
        rows = set(self.table.get_children())
        changes = [m for m in self.service.catalog if str(m.number) in rows and m.checked != value]
        if changes:
            self._set_checked_movies(changes, value)

    def copy_movies(self) -> None:
        selected = self.selected_movies()
        if selected:
            self._clipboard = [Movie.from_dict(m.to_dict()) for m in selected]
            self._clipboard_dir = self.path.resolve().parent
            self.update_action_states()

    def cut_movies(self) -> None:
        movies = self.selected_movies()
        if (
            not movies
            or not self.service.is_writable
            or not messagebox.askyesno(
                local(self, "Cut Movies"),
                f"Remove {len(movies)} movies and keep them in the AMC clipboard until you copy again or close AMC?",
                parent=self,
            )
        ):
            return
        copies = [Movie.from_dict(m.to_dict()) for m in movies]
        try:
            self.service.remove_many(m.number for m in movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not cut movies"), str(error), parent=self)
            return
        self._clipboard = copies
        self._clipboard_dir = self.path.resolve().parent
        self.refresh()

    def paste_movies(self) -> None:
        movies = []
        for m in self._clipboard:
            if (
                m.picture
                and self._clipboard_dir != self.path.resolve().parent
                and not Path(m.picture).is_absolute()
            ):
                m = replace(m, picture=str(self._clipboard_dir / m.picture.replace(chr(92), "/")))
            movies.append(m)
        self._insert_movies(movies)

    def duplicate_movies(self) -> None:
        self._insert_movies(self.selected_movies())

    def _insert_movies(self, movies: list[Movie]) -> None:
        if not movies or not self.service.is_writable:
            return
        try:
            added = self.service.add_many(movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not add movies"), str(error), parent=self)
            return
        self.refresh()
        visible = [str(m.number) for m in added if self.table.exists(str(m.number))]
        self.table.selection_set(visible)
        if visible:
            self.table.focus(visible[0])
            self.table.see(visible[0])
        else:
            messagebox.showinfo(
                local(self, "Movies added"),
                local(self, "The added movies are outside the current filters."),
                parent=self,
            )

    def _report_batch(self, changed: int, total: int) -> None:
        self._action_result = (
            local(self, "Updated {changed} of {total} selected.").format(
                changed=changed, total=total
            )
            + " "
        )
        if self.service.can_undo:
            self._action_result += local(self, "Undo reverses the entire batch.") + " "
        self._update_counts()

    def _report_catalog_action(self, caption: str, **details: str) -> None:
        self._action_result = local(self, caption).format(**details) + " "
        self._update_counts()

    def edit_selection(self) -> None:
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

        hint = ttk.Label(
            dialog, text=local(self, "Undo reverses the entire batch."), wraplength=480
        )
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

    def _reveal_movie_row(self, target: str) -> None:
        self.table.selection_set(target)
        self.table.focus(target)
        self.table.see(target)
        if self.layout.get() == "Thumbnails":
            self._sync_thumbnail_selection()
            self._thumbnail_buttons[target].focus_set()
        else:
            self.table.focus_set()

    def set_selection_color_tag(self, value: int) -> None:
        if not self.service.is_writable:
            return
        replacements = [
            replace(movie, color_tag=value)
            for movie in self.selected_movies()
            if (movie.color_tag or 0) != value
        ]
        if not replacements:
            return
        try:
            self.service.replace_many(replacements)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not save color tags"), str(error), parent=self)
            return
        self.refresh()

    def _step_selection(self, delta: int) -> None:
        """Move the current row selection by one, matching upstream
        (`main.pas`'s `ActionMovieNext`/`ActionMoviePreviousExecute`): with
        nothing selected, Next starts at the first row and Previous at the
        last; otherwise each steps by exactly one row with no wraparound —
        stepping past either end clears the selection instead of wrapping.
        """
        children = self.table.get_children()
        if not children:
            return
        current = self.table.selection()
        if current:
            try:
                index = children.index(current[0]) + delta
            except ValueError:
                index = 0 if delta > 0 else len(children) - 1
        else:
            index = 0 if delta > 0 else len(children) - 1
        if 0 <= index < len(children):
            target = children[index]
            self.table.selection_set(target)
            self.table.focus(target)
            self.table.see(target)
        else:
            self.table.selection_set()

    def show_selected(self) -> None:
        """Render the selected movie's useful summary fields read-only."""
        movie = self.selected()
        lines: list[str] = []
        if movie is not None:
            values = (
                ("Title", movie.display_title()),
                ("Original title", movie.original_title),
                ("Director", movie.director),
                ("Category", movie.category),
                (
                    "Color tag",
                    _COLOR_TAGS[movie.color_tag][0]
                    if movie.color_tag and 0 < movie.color_tag < len(_COLOR_TAGS)
                    else movie.color_tag,
                ),
                ("Actors", movie.actors),
                ("Borrower", movie.borrower),
                ("URL", movie.url),
                ("Description", movie.description),
                ("Comments", movie.comments),
            )
            from .translations import command_label

            mapping: dict[str, object] = dict(values)
            mapping.update(
                {
                    "Year": movie.year,
                    "Country": movie.country,
                    "Rating": movie.rating,
                    "Languages": movie.languages,
                    "Source": movie.source,
                    "File path": movie.file_path,
                }
            )
            prefs = getattr(self, "_preferences", None)
            labels = (prefs.detail_fields if prefs else ()) or tuple(key for key, _ in values)
            lines = [
                f"{command_label(prefs.language if prefs else 'en', label)}: {mapping[label]}"
                for label in labels
                if mapping.get(label)
            ]
        self.details.configure(state="normal")
        self.details.delete("1.0", tk.END)
        self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state="disabled")
        if self.layout.get() == "Details":
            self._show_retained_details(movie)
        self._show_poster(movie)
        if self.layout.get() == "HTML":
            self._show_html_preview(movie)

    def _show_retained_details(self, movie: Movie | None) -> None:
        custom = (
            [
                f"{field.label}: {field.value or '—'}"
                for field in editable_custom_fields(movie, self.service.catalog.metadata)
            ]
            if movie is not None
            else []
        )
        extras = supplementary_rows(movie) if movie is not None else []
        summaries = [
            "\n".join(
                item
                for item in (
                    f"{'☑ ' if row.checked else ''}{row.title or f'Extra {index}'}",
                    row.description,
                    row.picture,
                    *(
                        f"{local(self, label)}: {getattr(row, key)}"
                        for key, (_, label) in EXTRA_DETAILS.items()
                        if getattr(row, key)
                    ),
                )
                if item
            )
            for index, row in enumerate(extras, 1)
        ]
        names = [f"{index}. {row.title or 'Untitled'}" for index, row in enumerate(extras, 1)]
        number = movie.number if movie is not None else None
        index = self.extra_picker.current() if number == self._extra_movie_number else 0
        self._extra_movie_number = number
        self.extra_picker.configure(values=names, state="readonly" if names else "disabled")
        if names:
            self.extra_picker.current(max(0, min(index, len(names) - 1)))
        else:
            self.extra_picker.set("")
        self._update_extra_actions()
        for widget, value in (
            (self.custom_details, "\n".join(custom) or "No custom fields to display."),
            (self.extra_details, "\n\n".join(summaries) or "No supplementary records to display."),
        ):
            widget.configure(state="normal")
            widget.delete("1.0", tk.END)
            widget.insert("1.0", value)
            widget.configure(state="disabled")

    def _update_extra_actions(self, _event: tk.Event | None = None) -> None:
        movie = self.selected()
        writable = movie is not None and self.service.is_writable
        rows = supplementary_rows(movie) if movie is not None else []
        index = self.extra_picker.current()
        selected = writable and 0 <= index < len(rows)
        for button, enabled in (
            (self.add_extra_button, writable),
            (self.edit_extra_button, selected),
            (self.remove_extra_button, selected),
            (
                self.move_extra_up,
                selected and index > 0 and rows[index].can_swap_with(rows[index - 1]),
            ),
            (
                self.move_extra_down,
                selected and index + 1 < len(rows) and rows[index].can_swap_with(rows[index + 1]),
            ),
        ):
            button.configure(state="normal" if enabled else "disabled")

    def _save_extra(self, replacement: Movie, index: int, *, parent: tk.Misc) -> bool:
        try:
            self.service.replace(replacement.number, replacement)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(parent, "Could not save supplementary record"), str(error), parent=parent
            )
            return False
        self.refresh(reveal=replacement.number)
        self.show_selected()
        if 0 <= index < len(supplementary_rows(replacement)):
            self.extra_picker.current(index)
            self._update_extra_actions()
        return True

    def add_extra(self) -> None:
        movie = self.selected()
        if movie is None or not self.service.is_writable:
            return
        xml = (
            "amc_xml" in self.service.catalog.metadata
            and "native" not in self.service.catalog.metadata
        )
        row = new_supplementary_row(movie, xml=xml)
        self._extra_dialog(movie, row, len(supplementary_rows(movie)), adding=True)

    def remove_extra(self) -> None:
        movie = self.selected()
        if movie is None or not self.service.is_writable:
            return
        rows = supplementary_rows(movie)
        index = self.extra_picker.current()
        if 0 <= index < len(rows) and messagebox.askyesno(
            local(self, "Remove supplementary record"),
            f"Remove {rows[index].title or 'this supplementary record'}?",
            parent=self,
        ):
            self._save_extra(rows[index].remove_or_swap(movie), index, parent=self)

    def move_extra(self, delta: int) -> None:
        movie = self.selected()
        if movie is None or not self.service.is_writable:
            return
        rows = supplementary_rows(movie)
        index = self.extra_picker.current()
        target = index + delta
        if (
            0 <= index < len(rows)
            and 0 <= target < len(rows)
            and rows[index].can_swap_with(rows[target])
        ):
            self._save_extra(rows[index].remove_or_swap(movie, rows[target]), target, parent=self)

    def edit_extra(self) -> None:
        movie = self.selected()
        if movie is None or not self.service.is_writable:
            return
        rows = supplementary_rows(movie)
        index = self.extra_picker.current()
        if not 0 <= index < len(rows):
            return
        self._extra_dialog(movie, rows[index], index)

    def _extra_dialog(
        self, movie: Movie, row: SupplementaryRow, index: int, *, adding: bool = False
    ) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Add supplementary record" if adding else "Edit supplementary record")
        dialog.columnconfigure(1, weight=1)
        dialog.rowconfigure(1, weight=1)
        ttk.Label(dialog, text="Title").grid(row=0, column=0, sticky="nw", padx=8, pady=8)
        entry = ttk.Entry(dialog, width=48)
        entry.insert(0, row.title)
        entry.grid(row=0, column=1, sticky="ew", padx=8, pady=8)
        ttk.Label(dialog, text=local(self, "Description")).grid(
            row=1, column=0, sticky="nw", padx=8
        )
        description = tk.Text(dialog, width=48, height=6, wrap="word")
        description.insert("1.0", row.description)
        description.grid(row=1, column=1, sticky="nsew", padx=8)

        ttk.Label(dialog, text="Picture path").grid(row=2, column=0, sticky="nw", padx=8, pady=8)
        picture = tk.StringVar(dialog, value=row.picture)
        picture_entry = ttk.Entry(dialog, textvariable=picture)
        picture_entry.grid(row=2, column=1, sticky="ew", padx=8, pady=8)
        clear_picture = False

        def browse() -> None:
            selected = filedialog.askopenfilename(
                parent=dialog, title=local(dialog, "Choose supplementary picture")
            )
            if selected:
                picture.set(selected)

        def clear() -> None:
            nonlocal clear_picture
            clear_picture = True
            picture.set("")

        picture_buttons = ttk.Frame(dialog)
        picture_buttons.grid(row=2, column=2, sticky="w", padx=(0, 8))
        ttk.Button(picture_buttons, text="Browse…", command=browse).pack(side="left")
        ttk.Button(picture_buttons, text="Clear", command=clear).pack(side="left")

        details: dict[str, ttk.Entry | tk.Text] = {}
        for line, (key, (_, label)) in enumerate(EXTRA_DETAILS.items(), 3):
            ttk.Label(dialog, text=local(self, label)).grid(
                row=line, column=0, sticky="nw", padx=8, pady=4
            )
            field: ttk.Entry | tk.Text
            if key == "comments":
                field = tk.Text(dialog, width=48, height=3, wrap="word")
                field.insert("1.0", row.comments)
            else:
                field = ttk.Entry(dialog)
                field.insert(0, getattr(row, key))
            field.grid(row=line, column=1, sticky="ew", padx=8, pady=4)
            details[key] = field
        checked = tk.BooleanVar(dialog, value=row.checked)
        last = 3 + len(details)
        ttk.Checkbutton(dialog, text=local(self, "Checked"), variable=checked).grid(
            row=last, column=1, sticky="w", padx=8
        )

        def save_edit() -> None:
            path = picture.get()
            replacement = row.update(
                movie,
                entry.get(),
                description.get("1.0", "end-1c"),
                path if clear_picture or path != row.picture else None,
                checked=checked.get(),
                details={
                    key: field.get("1.0", "end-1c") if isinstance(field, tk.Text) else field.get()
                    for key, field in details.items()
                },
            )
            if self._save_extra(replacement, index, parent=dialog):
                dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=last + 1, column=1, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Save", command=save_edit).pack(side="left")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=entry)

    def _show_poster(self, movie: Movie | None) -> None:
        source = poster_source(movie, self.service.path) if movie is not None else None
        image = None
        status = "No poster assigned"
        if source is not None:
            try:
                raw = (
                    io.BytesIO(base64.b64decode(source[1], validate=True))
                    if source[0] == "data"
                    else source[1]
                )
                with Image.open(raw) as opened:
                    opened.thumbnail((320, 420), Image.Resampling.LANCZOS)
                    image = _tk_photo(opened.copy(), master=self)
            except (OSError, ValueError, UnidentifiedImageError, tk.TclError) as error:
                image = None
                status = f"Poster could not be displayed: {error}"
        elif movie is not None and movie.picture:
            status = f"Poster file not found: {movie.picture}"
        self.poster_image = image
        self.poster.configure(image=image or "", text="" if image is not None else status)

    def _show_html_preview(self, movie: Movie | None) -> None:
        """Render the selected movie through the chosen Individual template.

        Matches upstream's own main window, which shows the selected movie's
        page live in a pane next to the list. `base_url` is set to the
        template's own directory so its relative CSS/image references
        resolve the same way they would in a real HTML export.
        """
        if movie is None:
            self.html_view.load_html("<p>No movie selected.</p>")
            return
        if not self.html_preview_template:
            self.html_view.load_html(render_movie_card(movie))
            return
        template_path = Path(self.html_preview_template)
        try:
            source = _read_template(template_path, 1024 * 1024)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            self.html_view.load_html(f"<p>Could not read template: {error}</p>")
            return
        record_number = next(
            (
                index
                for index, candidate in enumerate(self.service.catalog, start=1)
                if candidate.number == movie.number
            ),
            1,
        )
        rendered = render_individual_template(
            movie,
            self.service.catalog,
            source,
            source_name=self.service.path.name,
            record_number=record_number,
        )
        directory_url = template_path.resolve().parent.as_uri()
        if not directory_url.endswith("/"):
            directory_url += "/"
        self.html_view.load_html(rendered, base_url=directory_url)

    def use_builtin_html_template(self) -> None:
        self.html_preview_template = ""
        self._save_preferences()
        self.layout.set("HTML")
        self._layout_changed()

    def choose_html_preview_template(self) -> None:
        """Pick the Individual-template file the HTML layout renders live."""
        chosen = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Choose an individual-movie template for the HTML preview"),
            filetypes=(("HTML template", "*.html *.htm"), ("All files", "*")),
        )
        if not chosen:
            return
        self.html_preview_template = chosen
        self._save_preferences()
        if self.layout.get() == "HTML":
            self.show_selected()

    def _forget_recent(self, path: str) -> None:
        self._preferences = replace(
            self._preferences,
            recent_catalogs=tuple(p for p in self._preferences.recent_catalogs if p != path),
            catalog_views=tuple(v for v in self._preferences.catalog_views if v.path != path),
        )
        self._refresh_recent_catalogs()
        self._save_preferences()

    def new_catalog(self) -> None:
        selected = filedialog.asksaveasfilename(
            title=local(self, "New Catalog"),
            defaultextension=".amc",
            filetypes=(("AMC 4.2", "*.amc"), ("JSON", "*.json")),
            parent=self,
        )
        if not selected:
            return
        target = Path(selected)
        try:
            if target.exists() or target.is_symlink():
                raise ValueError(
                    "Choose a new filename. Existing catalogs are never replaced here."
                )
            service = CatalogService(target, history_limit=self.service.history_limit)
            service.backup_limit = self.service.backup_limit
            service.save()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not create catalog"), str(error), parent=self)
            return
        self.service = service
        if not self._preferences.remember_views:
            self.clear_filters()
        self._path_changed()

    def open_catalog(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Open catalog"),
            filetypes=(("Catalogs", "*.json *.xml *.csv *.amc"), ("All files", "*")),
        )
        if not selected:
            return
        self._open_catalog_path(selected)

    def _open_catalog_path(self, selected: str) -> None:
        try:
            self.service.open(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not open catalog"), str(error), parent=self)
            return
        self._path_changed()
        if not self.service.is_writable:
            messagebox.showinfo(
                local(self, "Catalog opened read-only"),
                local(self, "Use Save As to create an editable AMC 4.2 or JSON copy."),
                parent=self,
            )

    def reload_catalog(self) -> None:
        try:
            self.service.reload()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not reload catalog"), str(error), parent=self)
            return
        self._discard_untracked_selection()
        self.refresh()

    def save_as(self) -> None:
        selected = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Save catalog as"),
            defaultextension=".amc",
            filetypes=(
                ("Ant Movie Catalog", "*.amc"),
                ("AMC Python JSON", "*.json"),
                ("All files", "*"),
            ),
        )
        if not selected:
            return
        try:
            self.service.save_as(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not save catalog"), str(error), parent=self)
            return
        self._path_changed()

    def _path_changed(self) -> None:
        self._remember_view()
        self._advanced_search = ""
        self._collection_rule = ""
        self._advanced_predicate = None
        self.path = self.service.path
        self.table.selection_set()
        path = str(self.path.resolve())
        recent = tuple(item for item in self._preferences.recent_catalogs if item != path)
        self._preferences = replace(
            self._preferences, recent_catalogs=(path, *recent)[:RECENT_CATALOG_LIMIT]
        )
        self._refresh_recent_catalogs()
        if self._show_custom.get():
            self._toggle_custom_columns()
        self.location_label.configure(text=str(self.path))
        self.winfo_toplevel().title(f"AMC Python — {self.path.name}")
        if not self._restore_view():
            self.refresh()
        self._save_preferences()

    def _refresh_recent_catalogs(self) -> None:
        menu = self.recent_catalog_menu
        menu.delete(0, "end")
        for path in self._preferences.recent_catalogs:
            menu.add_command(label=path, command=functools.partial(self._open_catalog_path, path))
        if self._preferences.recent_catalogs:
            menu.add_separator()
            remove = tk.Menu(menu, tearoff=False)
            for item in self._preferences.recent_catalogs:
                remove.add_command(label=item, command=functools.partial(self._forget_recent, item))
            menu.add_cascade(label="Remove from Recent", menu=remove)
            menu.add_command(label="Clear Recent Catalogs", command=self._clear_recent_catalogs)
        else:
            menu.add_command(label="No recent catalogs", state="disabled")

    def _clear_recent_catalogs(self) -> None:
        self._preferences = replace(self._preferences, recent_catalogs=(), catalog_views=())
        self._refresh_recent_catalogs()
        self._save_preferences()

    def import_external(self) -> None:
        from .connectors import import_external

        path = filedialog.askopenfilename(
            parent=self, filetypes=[("Movie data", "*.xml *.gcs *.nfo")]
        )
        if path:
            try:
                self._show_import_preview(import_external(Path(path)))
            except _SERVICE_ERRORS as exc:
                messagebox.showerror(local(self, "Import"), str(exc), parent=self)

    def import_jellyfin(self) -> None:
        from .connectors import jellyfin_movies
        from .review import run_scan

        server = simpledialog.askstring(
            "Jellyfin", local(self, "HTTPS address of your trusted server"), parent=self
        )
        if not server:
            return
        token = simpledialog.askstring("Jellyfin", f"API key for {server}", show="*", parent=self)
        if token:
            run_scan(
                self,
                "Jellyfin",
                lambda cancel, progress: jellyfin_movies(server, token, cancel),
                self._show_import_preview,
            )

    def import_catalog(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Import catalog"),
            filetypes=(("Catalogs", "*.json *.xml *.csv *.amc"), ("All files", "*")),
        )
        if not selected:
            return
        try:
            if Path(selected).suffix.casefold() == ".csv":
                delimiter = simpledialog.askstring(
                    local(self, "CSV import"),
                    local(self, "Column separator (comma, semicolon or tab)"),
                    initialvalue=self._preferences.csv_delimiter,
                    parent=self,
                )
                if delimiter is None:
                    return
                separator = {"comma": ",", "semicolon": ";", "tab": "\t"}.get(
                    delimiter.casefold(), delimiter
                )
                if separator not in (",", ";", "\t"):
                    raise ValueError("Choose comma, semicolon or tab.")
                encoding = simpledialog.askstring(
                    local(self, "CSV import"),
                    "Text encoding (utf-8-sig or cp1252)",
                    initialvalue=self._preferences.csv_encoding,
                    parent=self,
                )
                if encoding is None:
                    return
                if encoding not in ("cp1252", "utf-8-sig", "utf-8"):
                    raise ValueError("Choose UTF-8 or Windows-1252.")
                incoming = self.service.prepare_import(
                    selected, csv_delimiter=separator, csv_encoding=encoding
                )
                self._preferences = replace(
                    self._preferences, csv_delimiter=delimiter, csv_encoding=encoding
                )
                self._save_preferences()
            else:
                incoming = self.service.prepare_import(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not import catalog"), str(error), parent=self)
            return
        self._show_import_preview(incoming)

    def _show_import_preview(self, incoming: Catalog) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Review catalog import")
        dialog.transient(self.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        counts = ttk.Label(body)
        counts.pack(anchor="w")
        current_numbers = {movie.number for movie in self.service.catalog}
        collisions = [movie for movie in incoming if movie.number in current_numbers]
        policies = {
            "Keep both (renumber incoming)": "renumber",
            "Skip incoming duplicates": "skip",
            "Replace existing movies": "replace",
        }
        policy = tk.StringVar(dialog, value=next(iter(policies)))
        chooser = None
        if collisions:
            ttk.Label(body, text=f"Matching movie numbers: {len(collisions)}").pack(
                anchor="w", pady=(8, 0)
            )
            chooser = ttk.Combobox(
                body, textvariable=policy, values=tuple(policies), state="readonly", width=34
            )
            chooser.pack(fill="x", pady=(4, 0))

        def update_counts(*_args: str) -> None:
            mode = policies[policy.get()]
            affected = len(collisions)
            added = len(incoming) if mode == "renumber" else len(incoming) - affected
            replaced = affected if mode == "replace" else 0
            skipped = affected if mode == "skip" else 0
            counts.configure(text=f"Add {added}  ·  Replace {replaced}  ·  Skip {skipped}")

        def apply_import() -> None:
            try:
                count = self.service.merge(incoming, collision=policies[policy.get()])
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not import catalog"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.refresh()
            messagebox.showinfo(
                local(self, "Import complete"), f"Imported {count} movie(s).", parent=self
            )

        policy.trace_add("write", update_counts)
        update_counts()
        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(12, 0))
        cancel = ttk.Button(actions, text="Cancel", command=dialog.destroy)
        cancel.pack(side="right")
        ttk.Button(actions, text="Import", command=apply_import).pack(side="right", padx=(0, 6))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=chooser if chooser is not None else cancel)

    def import_media(self) -> None:
        """Batch-add movies from chosen media files or a folder.

        Mirrors the CLI's ``import-media``/``--recursive``, including its
        folder-expansion bound (see `amc.media.discover_media`).
        """
        from_folder = messagebox.askyesnocancel(
            local(self, "Import media"),
            local(self, "Import from a folder (Yes) or choose individual files (No)?"),
            parent=self.winfo_toplevel(),
        )
        if from_folder is None:
            return
        if from_folder:
            selected_folder = filedialog.askdirectory(
                parent=self.winfo_toplevel(),
                title=local(self, "Choose a media folder"),
            )
            if not selected_folder:
                return
            recursive = messagebox.askyesno(
                local(self, "Import media"),
                local(self, "Include files in subfolders?"),
                parent=self.winfo_toplevel(),
            )
            max_depth = None
            if recursive:
                depth_text = simpledialog.askstring(
                    local(self, "Import media"),
                    "Maximum subfolder depth (0 = this folder only)?\nLeave blank for unlimited.",
                    parent=self.winfo_toplevel(),
                )
                if depth_text and depth_text.strip():
                    try:
                        max_depth = int(depth_text)
                    except ValueError:
                        messagebox.showerror(
                            local(self, "Could not import media"),
                            local(self, "Maximum depth must be a non-negative integer."),
                            parent=self,
                        )
                        return
            extensions_text = simpledialog.askstring(
                local(self, "Import media"),
                "Limit to these extensions (comma-separated, e.g. mkv,mp4,wav)?\n"
                "Enter 'default' for common video types; leave blank for every file.",
                parent=self.winfo_toplevel(),
            )
            extensions = parse_extensions(extensions_text) if extensions_text else None
            title_filter_pattern = simpledialog.askstring(
                local(self, "Import media"),
                "Filename cleanup regex (matching text is removed)?\n"
                "Leave blank to keep the original filename-derived title.",
                parent=self.winfo_toplevel(),
            )
            title_filter_pattern = title_filter_pattern or None
            merge_parts = messagebox.askyesno(
                local(self, "Import media"),
                local(self, "Merge adjacent CD1/CD2-style files into one movie?"),
                parent=self.winfo_toplevel(),
            )
            import_pictures = messagebox.askyesno(
                local(self, "Import media"),
                local(self, "Attach same-name or folder poster images?"),
                parent=self.winfo_toplevel(),
            )
            embed_pictures = import_pictures and messagebox.askyesno(
                local(self, "Import media"),
                local(
                    self,
                    "Embed found poster images in the catalog?\nChoose No to keep links to the image files.",
                ),
                parent=self.winfo_toplevel(),
            )
            extraction = simpledialog.askstring(
                local(self, "Import media"),
                "Metadata extraction mode: full, defer, or skip?",
                initialvalue="full",
                parent=self.winfo_toplevel(),
            )
            if extraction is None:
                return
            extraction = extraction.strip().casefold()
            if extraction not in {"full", "defer", "skip"}:
                messagebox.showerror(
                    local(self, "Could not import media"),
                    local(self, "Extraction mode must be full, defer, or skip."),
                    parent=self,
                )
                return
            try:
                paths = discover_media(
                    [Path(selected_folder)],
                    recursive=recursive,
                    max_depth=max_depth,
                    extensions=extensions,
                )
            except ValueError as error:
                messagebox.showerror(local(self, "Could not import media"), str(error), parent=self)
                return
            if not paths:
                messagebox.showinfo(
                    local(self, "Import media"),
                    local(self, "No media files were found."),
                    parent=self,
                )
                return
        else:
            selected = filedialog.askopenfilenames(
                parent=self.winfo_toplevel(),
                title=local(self, "Choose media files"),
            )
            if not selected:
                return
            paths = [Path(item) for item in selected]
            merge_parts = False
            import_pictures = False
            embed_pictures = False
            extraction = "full"
            title_filter_pattern = None
        self._import_media_paths(
            paths,
            merge_parts=merge_parts,
            import_pictures=import_pictures,
            embed_pictures=embed_pictures,
            extraction=extraction,
            title_filter_pattern=title_filter_pattern,
        )

    def _import_media_paths(
        self,
        paths: list[Path],
        *,
        merge_parts: bool = False,
        import_pictures: bool = False,
        embed_pictures: bool = False,
        extraction: str = "full",
        title_filter_pattern: str | None = None,
    ) -> None:
        """Inspect resolved media paths with progress/cancel, then add atomically."""
        total = len(paths)
        dialog = tk.Toplevel(self)
        dialog.title("Import media")
        dialog.transient(self.winfo_toplevel())
        status = ttk.Label(
            dialog,
            text=f"Ready to inspect {total} file(s).",
            width=48,
            anchor="w",
        )
        status.grid(row=0, column=0, padx=8, pady=8)
        cancelled = {"value": False}
        cancel_button = ttk.Button(
            dialog, text="Cancel", command=lambda: cancelled.__setitem__("value", True)
        )
        cancel_button.grid(row=1, column=0, sticky="e", padx=8, pady=(0, 8))
        make_modal(dialog, focus=cancel_button)

        movies: list[Movie] = []
        for index, path in enumerate(paths, start=1):
            if cancelled["value"]:
                break
            status.configure(text=f"Inspecting {index}/{total}: {path.name}")
            dialog.update()
            try:
                movies.append(
                    movie_from_media(
                        path,
                        extraction=extraction,
                        title_filter_pattern=title_filter_pattern,
                    )
                )
            except ValueError as error:
                messagebox.showerror(
                    local(dialog, "Could not import media"), str(error), parent=dialog
                )
                dialog.destroy()
                return
        if cancelled["value"]:
            dialog.destroy()
            return
        source_count = len(movies)
        if import_pictures:
            try:
                movies = attach_media_pictures(list(zip(paths, movies)), embed=embed_pictures)
            except (OSError, ValueError) as error:
                messagebox.showerror(
                    local(dialog, "Could not import media"), str(error), parent=dialog
                )
                dialog.destroy()
                return
        if merge_parts:
            movies = merge_media_parts(list(zip(paths, movies)))
        try:
            self.service.add_many(movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(dialog, "Could not import media"), str(error), parent=dialog)
            dialog.destroy()
            return
        dialog.destroy()
        self.refresh()
        summary = (
            f"Imported {len(movies)} movie(s) from {source_count} media file(s)."
            if merge_parts
            else f"Imported {len(movies)} media file(s)."
        )
        messagebox.showinfo(local(self, "Import complete"), summary, parent=self)

    def export_catalog(self) -> None:
        selected = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Export catalog"),
            defaultextension=".xml",
            filetypes=(
                ("AMC Python JSON", "*.json"),
                ("AMC XML", "*.xml"),
                ("CSV", "*.csv"),
                ("HTML", "*.html"),
                ("AMC native", "*.amc"),
            ),
        )
        if not selected:
            return
        suffix = Path(selected).suffix.casefold()
        formats = {
            ".json": "json",
            ".xml": "xml",
            ".csv": "csv",
            ".html": "html",
            ".htm": "html",
            ".amc": "amc",
        }
        try:
            format_name = formats[suffix]
        except KeyError:
            messagebox.showerror(
                local(self, "Could not export catalog"),
                local(self, "Choose a .json, .xml, .csv, .html, or .amc destination."),
                parent=self,
            )
            return
        if Path(selected).resolve() == self.service.path.resolve():
            messagebox.showerror(
                local(self, "Export"),
                local(self, "Choose a separate file for the export."),
                parent=self,
            )
            return
        destination_exists = Path(selected).exists()
        if format_name == "html" and messagebox.askyesno(
            local(self, "Export HTML"),
            local(
                self,
                "Use an Ant Movie Catalog template — a real .html file with $$TAG_NAME placeholders from AMC's own HTML export? Choose No for AMC Python's own default table export.",
            ),
            parent=self,
        ):
            self._export_html_template(selected)
            return
        if format_name == "amc":
            backup_note = (
                f"\n\nThe existing file will be preserved as {Path(selected).with_suffix('.bak')}."
                if destination_exists
                else ""
            )
            if not messagebox.askyesno(
                local(self, "Export AMC 4.2 catalog?"),
                "Windows-1252 export was verified with AMC 4.2.3.2 beta. "
                "Keep your AMC Python JSON catalog and test the exported file "
                f"in your AMC version before relying on it.{backup_note}\n\n"
                "Continue?",
                parent=self,
            ):
                return
        self._export_with_scope(selected, format_name, destination_exists=destination_exists)

    def export_html_template_dialog(self) -> None:
        """Open the two-template HTML exporter through a discoverable direct action."""
        destination = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Export HTML template — choose full catalog page"),
            defaultextension=".html",
            filetypes=(("HTML", "*.html *.htm"),),
        )
        if destination:
            self._export_html_template(destination)

    def _movies_by_scope(self, scope: str) -> list[Movie] | None:
        """Resolve a "Movies to include" choice to an explicit list, or
        None for the whole catalog, matching upstream's Export dialog."""
        if scope == "all":
            return None
        if scope == "selected":
            return self.selected_movies()
        if scope == "checked":
            return [movie for movie in self.service.catalog if movie.checked]
        if scope == "visible":
            return [self.service.catalog.get(int(iid)) for iid in self.table.get_children()]
        raise ValueError(f"unknown export scope: {scope!r}")

    def _build_export_scope_controls(
        self, dialog: tk.Toplevel, start_row: int
    ) -> tuple[tk.StringVar, tk.StringVar, tk.BooleanVar, int]:
        """Build the "Movies to include"/"Sort by" controls shared by both
        export dialogs, matching upstream's own Export screen (All/Selected/
        Checked/Visible, each with a live count, plus an export-time sort
        order independent of the catalog's current order). Returns the
        scope/sort-by/reverse variables and the next unused grid row."""
        counts = {
            "all": len(self.service.catalog),
            "selected": len(self.selected_movies()),
            "checked": sum(1 for movie in self.service.catalog if movie.checked),
            "visible": len(self.table.get_children()),
        }
        scope = tk.StringVar(value="all")
        row = start_row
        ttk.Label(dialog, text="Movies to include:").grid(
            row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0)
        )
        row += 1
        for key in ("all", "selected", "checked", "visible"):
            ttk.Radiobutton(
                dialog, text=f"{key.capitalize()} ({counts[key]})", variable=scope, value=key
            ).grid(row=row, column=0, columnspan=3, sticky="w", padx=24)
            row += 1
        sort_by = tk.StringVar(value="")
        ttk.Label(dialog, text="Sort by:").grid(row=row, column=0, sticky="w", padx=8, pady=(8, 0))
        sort_combo = ttk.Combobox(
            dialog,
            textvariable=sort_by,
            values=("", *_EXPORT_SORT_FIELDS),
            state="readonly",
            width=14,
        )
        sort_combo.grid(row=row, column=1, sticky="w", pady=(8, 0))
        reverse = tk.BooleanVar(value=False)
        ttk.Checkbutton(dialog, text="Reverse", variable=reverse).grid(
            row=row, column=2, sticky="w", pady=(8, 0)
        )
        return scope, sort_by, reverse, row + 1

    def _export_with_scope(
        self, destination: str, format_name: str, *, destination_exists: bool
    ) -> None:
        """Ask "Movies to include" and an export sort order, then export."""
        dialog = tk.Toplevel(self)
        dialog.title("Export options")
        dialog.transient(self.winfo_toplevel())
        scope, sort_by, reverse, next_row = self._build_export_scope_controls(dialog, 0)

        compatible = None
        if format_name == "csv":
            compatible = tk.BooleanVar(dialog, value=False)
            ttk.Checkbutton(dialog, text="Use original AMC field tags", variable=compatible).grid(
                row=next_row, columnspan=3
            )
            next_row += 1

        def preview() -> None:
            try:
                report = self.service.preview_export(
                    format=format_name,
                    movies=self._movies_by_scope(scope.get()),
                    sort_by=sort_by.get() or None,
                    sort_reverse=reverse.get(),
                    csv_amc_compatible=bool(compatible and compatible.get()),
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(local(dialog, "Export options"), str(error), parent=dialog)
                return
            messagebox.showinfo(local(dialog, "Preview Export"), report, parent=dialog)

        def accept() -> None:
            movies = self._movies_by_scope(scope.get())
            if movies is not None and not movies:
                messagebox.showerror(
                    local(dialog, "Export options"),
                    local(dialog, "No movies match that scope."),
                    parent=dialog,
                )
                return
            try:
                export = self.service.export
                if compatible is not None and compatible.get():
                    export = functools.partial(export, csv_amc_compatible=True)
                export(
                    destination,
                    format=format_name,
                    movies=movies,
                    sort_by=sort_by.get() or None,
                    sort_reverse=reverse.get(),
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not export catalog"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            completion = f"Exported to {destination}."
            if format_name == "amc" and destination_exists:
                completion += f"\nPrevious file: {Path(destination).with_suffix('.bak')}"
            messagebox.showinfo(local(self, "Export complete"), completion, parent=self)

        buttons = ttk.Frame(dialog)
        buttons.grid(row=next_row, column=0, columnspan=3, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
        if format_name != "html":
            ttk.Button(buttons, text=local(dialog, "Preview Export"), command=preview).pack(
                side="left", padx=4
            )
        ttk.Button(buttons, text="Export...", command=accept).pack(side="left")
        make_modal(dialog)

    def _export_html_template(self, destination: str) -> None:
        """Render Ant Movie Catalog's own $$TAG_NAME HTML templates.

        Distinct from AMC Python's own {{MOVIES}}-template export: this asks
        for a real AMC template file, so a template the user already has
        keeps working. Mirrors upstream's own Export dialog, which treats
        the full-catalog page and the individual-movie page as two
        independently selected templates (its "Full" and "Individual" tabs);
        this dialog offers the same two-template choice without upstream's
        in-place template editor, since selecting a template file is all
        this port's renderer needs. See amc.html_template for exact tag
        coverage and scope.
        """
        dialog = tk.Toplevel(self)
        dialog.title("Export HTML template")
        dialog.transient(self.winfo_toplevel())

        full_enabled = tk.BooleanVar(value=True)
        full_template = tk.StringVar()
        individual_enabled = tk.BooleanVar(value=False)
        individual_template = tk.StringVar()
        individual_dir = tk.StringVar()
        individual_filename = tk.StringVar(value="{number}.html")
        copy_pictures = tk.BooleanVar(value=False)
        picture_directory = tk.StringVar(value="pictures")
        pictures_only_if_missing = tk.BooleanVar(value=False)

        def browse_template(target: tk.StringVar, title: str) -> None:
            chosen = filedialog.askopenfilename(
                parent=dialog,
                title=title,
                filetypes=(("HTML template", "*.html *.htm"), ("All files", "*")),
            )
            if chosen:
                target.set(chosen)

        def browse_dir(target: tk.StringVar) -> None:
            chosen = filedialog.askdirectory(
                parent=dialog, title=local(dialog, "Choose a folder for individual movie pages")
            )
            if chosen:
                target.set(chosen)

        def set_row_state(widgets: list[ttk.Widget], enabled: bool) -> None:
            flag = "!disabled" if enabled else "disabled"
            for widget in widgets:
                widget.state([flag])

        full_check = ttk.Checkbutton(dialog, text="Full catalog page", variable=full_enabled)
        full_check.grid(row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
        ttk.Label(dialog, text="Template:").grid(row=1, column=0, sticky="w", padx=(24, 8))
        full_entry = ttk.Entry(dialog, textvariable=full_template, width=40)
        full_entry.grid(row=1, column=1, sticky="we", pady=(0, 8))
        full_browse = ttk.Button(
            dialog,
            text="Browse...",
            command=lambda: browse_template(full_template, "Choose a full-catalog template"),
        )
        full_browse.grid(row=1, column=2, padx=8, pady=(0, 8))

        individual_check = ttk.Checkbutton(
            dialog, text="Individual movie pages", variable=individual_enabled
        )
        individual_check.grid(row=2, column=0, columnspan=3, sticky="w", padx=8)
        ttk.Label(dialog, text="Template:").grid(row=3, column=0, sticky="w", padx=(24, 8))
        individual_entry = ttk.Entry(dialog, textvariable=individual_template, width=40)
        individual_entry.grid(row=3, column=1, sticky="we")
        individual_browse = ttk.Button(
            dialog,
            text="Browse...",
            command=lambda: browse_template(
                individual_template, "Choose an individual-movie template"
            ),
        )
        individual_browse.grid(row=3, column=2, padx=8)
        ttk.Label(dialog, text="Folder:").grid(
            row=4, column=0, sticky="w", padx=(24, 8), pady=(4, 0)
        )
        dir_entry = ttk.Entry(dialog, textvariable=individual_dir, width=40)
        dir_entry.grid(row=4, column=1, sticky="we", pady=(4, 0))
        dir_browse = ttk.Button(
            dialog, text="Browse...", command=lambda: browse_dir(individual_dir)
        )
        dir_browse.grid(row=4, column=2, padx=8, pady=(4, 0))
        ttk.Label(dialog, text="Filename pattern:").grid(
            row=5, column=0, sticky="w", padx=(24, 8), pady=(4, 8)
        )
        filename_entry = ttk.Entry(dialog, textvariable=individual_filename, width=40)
        filename_entry.grid(row=5, column=1, sticky="we", pady=(4, 8))

        individual_widgets = [
            individual_entry,
            individual_browse,
            dir_entry,
            dir_browse,
            filename_entry,
        ]
        set_row_state(individual_widgets, individual_enabled.get())
        individual_enabled.trace_add(
            "write", lambda *_args: set_row_state(individual_widgets, individual_enabled.get())
        )
        full_widgets = [full_entry, full_browse]
        set_row_state(full_widgets, full_enabled.get())
        full_enabled.trace_add(
            "write", lambda *_args: set_row_state(full_widgets, full_enabled.get())
        )

        copy_check = ttk.Checkbutton(dialog, text="Copy pictures", variable=copy_pictures)
        copy_check.grid(row=6, column=0, columnspan=3, sticky="w", padx=8)
        ttk.Label(dialog, text="Picture folder:").grid(
            row=7, column=0, sticky="w", padx=(24, 8), pady=(4, 8)
        )
        picture_dir_entry = ttk.Entry(dialog, textvariable=picture_directory, width=40)
        picture_dir_entry.grid(row=7, column=1, sticky="we", pady=(4, 8))
        missing_check = ttk.Checkbutton(
            dialog,
            text="Only if missing",
            variable=pictures_only_if_missing,
        )
        missing_check.grid(row=7, column=2, sticky="w", padx=8, pady=(4, 8))
        picture_widgets = [picture_dir_entry, missing_check]
        set_row_state(picture_widgets, copy_pictures.get())
        copy_pictures.trace_add(
            "write", lambda *_args: set_row_state(picture_widgets, copy_pictures.get())
        )

        scope, sort_by, reverse, next_row = self._build_export_scope_controls(dialog, 8)

        def accept() -> None:
            if not full_enabled.get() and not individual_enabled.get():
                messagebox.showerror(
                    local(dialog, "Export HTML template"),
                    local(
                        self, "Choose at least one of Full catalog page or Individual movie pages."
                    ),
                    parent=dialog,
                )
                return
            if full_enabled.get() and not full_template.get():
                messagebox.showerror(
                    local(dialog, "Export HTML template"),
                    local(self, "Choose a template file for the full catalog page."),
                    parent=dialog,
                )
                return
            if individual_enabled.get() and not individual_template.get():
                messagebox.showerror(
                    local(dialog, "Export HTML template"),
                    local(self, "Choose a template file for individual movie pages."),
                    parent=dialog,
                )
                return
            movies = self._movies_by_scope(scope.get())
            if movies is not None and not movies:
                messagebox.showerror(
                    local(dialog, "Export HTML template"),
                    local(dialog, "No movies match that scope."),
                    parent=dialog,
                )
                return
            try:
                written = self.service.export_html_template(
                    destination,
                    full_template=full_template.get() if full_enabled.get() else None,
                    individual_template=(
                        individual_template.get() if individual_enabled.get() else None
                    ),
                    individual_dir=individual_dir.get() or None,
                    individual_filename=individual_filename.get() or "{number}.html",
                    movies=movies,
                    sort_by=sort_by.get() or None,
                    sort_reverse=reverse.get(),
                    copy_pictures=copy_pictures.get(),
                    picture_directory=picture_directory.get() or "pictures",
                    pictures_only_if_missing=pictures_only_if_missing.get(),
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not export catalog"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            messagebox.showinfo(
                local(self, "Export complete"), f"Wrote {len(written)} file(s).", parent=self
            )

        buttons = ttk.Frame(dialog)
        buttons.grid(row=next_row, column=0, columnspan=3, sticky="e", padx=8, pady=(0, 8))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Export...", command=accept).pack(side="left")
        dialog.columnconfigure(1, weight=1)
        make_modal(dialog, focus=full_entry)

    def backup_catalog(self) -> None:
        selected = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Back up catalog"),
            defaultextension=self.path.suffix or ".json",
            initialfile=f"{self.path.stem}.backup{self.path.suffix or '.json'}",
            filetypes=((local(self, "Catalog backup"), "*.*"),),
        )
        if not selected:
            return

        try:
            self.service.backup(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not back up catalog"), str(error), parent=self)
            return
        self._report_catalog_action("Backed up to {path}.", path=selected)
        messagebox.showinfo(
            local(self, "Backup complete"),
            local(self, "Backed up to {path}.").format(path=selected),
            parent=self,
        )

    def restore_catalog(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Restore catalog"),
            filetypes=(
                (local(self, "Catalogs"), "*.json *.xml *.csv *.amc"),
                (local(self, "All files"), "*"),
            ),
        )
        if not selected:
            return
        if not messagebox.askyesno(
            local(self, "Restore catalog"),
            local(self, "Replace the current catalog with this validated backup?"),
            parent=self,
        ):
            return
        try:
            self.service.restore(selected)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not restore catalog"), str(error), parent=self)
            return
        self._discard_untracked_selection()
        self.refresh()
        self._report_catalog_action("Restored from {path}.", path=selected)
        messagebox.showinfo(
            local(self, "Restore complete"),
            local(self, "Restored from {path}.").format(path=selected),
            parent=self,
        )

    def add(self) -> None:
        from .schema_review import new_movie

        try:
            movie = new_movie(self.service.catalog.metadata)
        except ValueError as exc:
            messagebox.showerror(local(self, "Add movie"), str(exc), parent=self)
            return
        self._dialog(movie, is_new=True)

    def edit(self) -> None:
        movie = self.selected()
        if movie:
            self._dialog(movie, is_new=False)

    def remove(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        description = (
            movies[0].display_title()
            if len(movies) == 1
            else f"these {len(movies)} selected movies"
        )
        if messagebox.askyesno("Remove movie", f"Remove {description}?"):
            try:
                self.service.remove_many(movie.number for movie in movies)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(local(self, "Could not remove movie"), str(error), parent=self)
                return
            self.refresh()

    def loan_out(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Check out movie")
        dialog.transient(self.winfo_toplevel())
        existing = {movie.borrower for movie in movies if movie.borrower}
        borrower = tk.StringVar(value=existing.pop() if len(existing) == 1 else "")
        ttk.Label(dialog, text="Borrower").grid(row=0, column=0, padx=8, pady=8)
        entry = ttk.Combobox(
            dialog,
            textvariable=borrower,
            values=tuple(self.service.borrowers()),
            width=34,
        )
        entry.grid(row=0, column=1, padx=8, pady=8)

        group = tk.BooleanVar(value=False)
        summary = ttk.Label(dialog, wraplength=460)
        summary.grid(row=2, columnspan=2, sticky="w", padx=8, pady=6)

        def preview_group() -> None:
            total = len(movies)
            if group.get():
                total = len(
                    self.service._expand_loan_groups(
                        self.service.catalog,
                        [m.number for m in movies],
                        include_media_label=True,
                        include_native_number=False,
                    )
                )
            summary.configure(
                text=local(self, "Selected {selected} · Loan includes {total}").format(
                    selected=len(movies), total=total
                )
            )

        ttk.Checkbutton(
            dialog,
            text="Include movies with the same media label",
            variable=group,
            command=preview_group,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=8)
        preview_group()

        def accept() -> None:
            try:
                loaned = self.service.check_out_many(
                    (movie.number for movie in movies),
                    borrower.get(),
                    include_media_label=group.get(),
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not check out movie"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.refresh()
            if len(loaned) > 1:
                self._action_result = (
                    local(self, "Selected {selected} · Loan includes {total}").format(
                        selected=len(movies), total=len(loaned)
                    )
                    + " · "
                    + local(self, "Undo reverses the entire batch.")
                    + " "
                )
                self._update_counts()

        ttk.Button(dialog, text="Cancel", command=dialog.destroy).grid(row=3, column=0, padx=8)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        ttk.Button(dialog, text="Check Out", command=accept).grid(
            row=3, column=1, sticky="e", padx=8, pady=(0, 8)
        )
        dialog.bind("<Return>", lambda _event: accept())
        make_modal(dialog, focus=entry)

    def loan_in(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        try:
            self.service.check_in_many(movie.number for movie in movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not check in movie"), str(error), parent=self)
            return
        self.refresh()

    def toggle_checked(self) -> None:
        movies = self.selected_movies()
        if not movies:
            return
        checked = not all(movie.checked for movie in movies)
        self._set_checked_movies(movies, checked)

    def set_selection_checked(self, checked: bool) -> None:
        movies = [movie for movie in self.selected_movies() if movie.checked != checked]
        if movies:
            self._set_checked_movies(movies, checked)

    def _set_checked_movies(self, movies: list[Movie], checked: bool) -> None:
        try:
            self.service.set_checked_many((movie.number for movie in movies), checked)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not update checked state"), str(error), parent=self
            )
            return
        self.refresh()

    def _single_movie(self) -> Movie:
        movies = self.selected_movies()
        if len(movies) != 1:
            raise ValueError("Select exactly one movie.")
        return movies[0]

    def _drop_picture(self, event) -> str:
        try:
            files = self.tk.splitlist(event.data)
            if len(files) != 1 or not self.service.is_writable:
                return "refuse_drop"
            path = Path(files[0])
            if not path.is_file() or path.suffix.casefold() not in {
                ".png",
                ".jpg",
                ".jpeg",
                ".webp",
                ".gif",
                ".bmp",
            }:
                raise ValueError("Drop one image file.")
            row = (
                self.table.identify_row(int(event.y_root) - self.table.winfo_rooty())
                if event.widget == self.table
                else ""
            )
            movie = self.service.catalog.get(int(row)) if row else self._single_movie()
            if messagebox.askyesno(
                local(self, "Set Picture"),
                f"Embed {path.name} for {movie.display_title()}?",
                parent=self,
            ):
                self.service.set_picture(movie.number, path, embed=True)
                self.refresh(reveal=movie.number)
                return "copy"
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Set Picture"), str(error), parent=self)
        return "refuse_drop"

    def copy_picture(self) -> None:
        try:
            image = picture_image(self._single_movie(), self.path)
            data = io.BytesIO()
            image.save(data, format="PNG")
            self._picture_clipboard = data.getvalue()
            self.update_action_states()
            self.status.configure(text="Picture copied to AMC clipboard")
        except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
            messagebox.showerror(local(self, "Copy Picture"), str(error), parent=self)

    def paste_picture(self, *, system: bool = False) -> None:
        try:
            movie = self._single_movie()
            data = self._picture_clipboard
            if system:
                image = ImageGrab.grabclipboard()
                if isinstance(image, list) and len(image) == 1:
                    file = Path(image[0])
                    if not file.is_file() or file.suffix.lower() not in {
                        ".png",
                        ".jpg",
                        ".jpeg",
                        ".webp",
                        ".gif",
                        ".bmp",
                    }:
                        raise ValueError("Copy one supported image file.")
                    if not messagebox.askyesno(
                        local(self, "Paste Picture"), f"Embed {file.name}?", parent=self
                    ):
                        return
                    self.service.set_picture(movie.number, file, embed=True)
                    self.refresh(reveal=movie.number)
                    return
                if not isinstance(image, Image.Image):
                    raise ValueError("Copy one image to the system clipboard first.")
                if image.width * image.height > 40_000_000:
                    raise ValueError("Picture exceeds 40 megapixels")
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                data = buf.getvalue()
            if not data:
                raise ValueError("Copy a picture in AMC first.")
            self.service.upload_picture(movie.number, data, embed=True)
            self.refresh(reveal=movie.number)
        except (
            *_SERVICE_ERRORS,
            RuntimeError,
            NotImplementedError,
            subprocess.SubprocessError,
        ) as error:
            messagebox.showerror(local(self, "Paste Picture"), str(error), parent=self)

    def view_picture(self) -> None:
        try:
            movie = self._single_movie()
            original = picture_image(movie, self.path)
        except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
            messagebox.showerror(local(self, "View Picture"), str(error), parent=self)
            return
        dialog = tk.Toplevel(self)
        dialog.title(movie.display_title())
        dialog.geometry("800x600")
        bar = ttk.Frame(dialog)
        bar.pack(fill="x")
        canvas = tk.Canvas(dialog, background="#17212b", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        scale = 0.0
        angle = 0
        photo = None

        def draw(action: str) -> None:
            nonlocal photo, scale, angle
            if action == "Rotate":
                angle = (angle + 90) % 360
            width, height = original.size if angle % 180 == 0 else original.size[::-1]
            fit = min(canvas.winfo_width() / width, canvas.winfo_height() / height, 1.0)
            if action == "Fit":
                scale = 0
            elif action == "100%":
                scale = 1
            elif action in ("+", "−"):
                scale = (scale or fit) * (1.25 if action == "+" else 0.8)
            factor = min(scale or fit, 8, math.sqrt(40000000 / (width * height)))
            size = max(1, int(original.width * factor)), max(1, int(original.height * factor))
            photo = _tk_photo(
                original.resize(size, Image.Resampling.LANCZOS).rotate(-angle, expand=True),
                master=dialog,
            )
            canvas.delete("all")
            canvas.create_image(
                max(photo.width(), canvas.winfo_width()) // 2,
                max(photo.height(), canvas.winfo_height()) // 2,
                image=photo,
            )
            canvas.configure(scrollregion=canvas.bbox("all"))

        for label in ("Fit", "100%", "−", "+", "Rotate"):
            ttk.Button(bar, text=label, command=functools.partial(draw, label)).pack(side="left")
        ttk.Label(bar, text="Drag to pan").pack(side="right")
        canvas.bind("<Configure>", lambda _: draw(""))
        canvas.bind("<ButtonPress-1>", lambda e: canvas.scan_mark(e.x, e.y))
        canvas.bind("<B1-Motion>", lambda e: canvas.scan_dragto(e.x, e.y, gain=1))
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def repair_links(self) -> None:
        try:
            missing = missing_links(self.service.catalog, self.path)
            if not missing:
                messagebox.showinfo(
                    local(self, "Picture Links"),
                    local(self, "No broken picture links."),
                    parent=self,
                )
                return
            directory = filedialog.askdirectory(
                title=f"Find {len(missing)} missing pictures", parent=self
            )
            if not directory:
                return
            matches = repair_candidates(missing, self.path, Path(directory))
            if not matches:
                messagebox.showinfo(
                    local(self, "Picture Links"),
                    local(self, "No unique filename matches."),
                    parent=self,
                )
                return
            if messagebox.askyesno(
                local(self, "Repair Picture Links"),
                f"Relink {len(matches)} of {len(missing)} pictures? Ambiguous names will be skipped.\n"
                + "\n".join(f"#{n} → {path}" for n, path in list(matches.items())[:8]),
                parent=self,
            ):
                self.service.set_picture_many(matches.items())
                self.refresh()
        except (*_SERVICE_ERRORS, Image.DecompressionBombError, SyntaxError) as error:
            messagebox.showerror(local(self, "Picture Links"), str(error), parent=self)

    def export_artwork(self) -> None:
        try:
            movie = self._single_movie()
            target = filedialog.asksaveasfilename(
                parent=self,
                title=local(self, "Export Artwork"),
                initialfile=Path(movie.picture).name or "poster.jpg",
            )
            if target:
                if Path(target).resolve() == self.path.resolve():
                    raise ValueError("Choose a separate file for the artwork.")
                self.service.export_picture(movie.number, target)
        except _SERVICE_ERRORS as exc:
            messagebox.showerror(local(self, "Artwork"), str(exc), parent=self)

    def choose_player(self) -> None:
        choice = messagebox.askyesnocancel(
            local(self, "Choose Player"),
            local(self, "Yes to choose an executable, No to use the system default."),
            parent=self,
        )
        if choice is None:
            return
        player = (
            filedialog.askopenfilename(parent=self, title=local(self, "Player executable"))
            if choice
            else ""
        )
        if choice and not player:
            return
        self._preferences = replace(self._preferences, player=str(player))
        self._save_preferences()

    def export_nfo(self) -> None:
        from .rescan import write_nfo

        target = filedialog.asksaveasfilename(
            parent=self, defaultextension=".nfo", filetypes=[("Kodi NFO", "*.nfo")]
        )
        if not target:
            return
        try:
            if Path(target).resolve() == self.path.resolve():
                raise ValueError("Choose a separate file.")
            write_nfo(self._single_movie(), Path(target))
        except _SERVICE_ERRORS as exc:
            messagebox.showerror(local(self, "Export NFO"), str(exc), parent=self)

    def open_media(self, folder: bool) -> None:
        try:
            path = media_file(self._single_movie(), self.path)
            player = self._preferences.player
            if folder:
                path = path.parent
            elif not messagebox.askyesno(
                local(self, "Play Media"),
                f"Open {path} with {player or 'the default player'}?",
                parent=self,
            ):
                return
            if player and not folder:
                if not Path(player).is_absolute() or not Path(player).is_file():
                    raise ValueError("Choose an existing player executable.")
                subprocess.Popen([player, str(path.resolve())])
            elif sys.platform == "win32":
                os.startfile(str(path))
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Media"), str(error), parent=self)

    def recover_snapshot(self) -> None:
        folder = self.path.parent / ".amc-backups" / self.path.name
        source = filedialog.askopenfilename(
            title=local(self, "Recover from Snapshot"), initialdir=str(folder), parent=self
        )
        if not source:
            return
        try:
            if not Path(source).is_file():
                raise ValueError("Snapshot no longer exists.")
            snapshot = CatalogService(source)
            target = filedialog.asksaveasfilename(
                title=local(self, "Save recovered catalog as a new file"),
                initialdir=str(self.path.parent),
                defaultextension=self.path.suffix,
                parent=self,
            )
            if not target:
                return
            if Path(target).exists() or Path(target).is_symlink():
                raise ValueError("Choose a new file for the recovered catalog.")
            snapshot.save_as(target)
            self._open_catalog_path(target)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Recovery"), str(error), parent=self)

    def edit_html_template(self) -> None:
        from .template_editor import open_editor

        movie = next(iter(self.selected_movies()), None) or next(
            iter(self.service.catalog), Movie(title="Example")
        )
        dialog = open_editor(
            self, self.service.catalog, self.path, movie, self._preferences.language
        )
        make_modal(dialog)

    def print_preview(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title(local(dialog, "Print Preview"))
        scope, sort, reverse, row = self._build_export_scope_controls(dialog, 0)

        def picker(name: str, choices: tuple[str, ...], index: int) -> ttk.Combobox:
            ttk.Label(dialog, text=local(dialog, name)).grid(
                row=index, column=0, sticky="w", padx=8
            )
            box = ttk.Combobox(dialog, values=choices, state="readonly")
            box.current(0)
            box.grid(row=index, column=1, pady=4)
            return box

        template = picker("Template", REPORTS, row)
        language = picker("Language", tuple(LABELS), row + 1)
        language.set(self._preferences.language)
        orientation = picker(
            "Orientation",
            tuple(local(dialog, value) for value in ("Portrait", "Landscape")),
            row + 2,
        )
        paper = picker("Paper", PRINT_PAPERS, row + 3)
        margin = picker("Margin (mm)", tuple(map(str, PRINT_MARGINS)), row + 4)
        artwork = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(
            dialog,
            text=local(dialog, "Include artwork in Details reports"),
            variable=artwork,
        ).grid(row=row + 5, column=0, columnspan=2, sticky="w", padx=8)

        presets = {item.name.casefold(): item for item in self._preferences.print_presets}
        ttk.Label(dialog, text=local(dialog, "Print preset")).grid(
            row=row + 6, column=0, sticky="w", padx=8
        )
        preset_box = ttk.Combobox(
            dialog, state="readonly", values=tuple(item.name for item in presets.values())
        )
        preset_box.grid(row=row + 6, column=1, pady=4)

        def apply_preset(_event: tk.Event) -> None:
            preset = presets.get(preset_box.get().casefold())
            if preset is not None:
                orientation.current(int(preset.landscape))
                paper.set(preset.paper)
                margin.set(str(preset.margin))

        preset_box.bind("<<ComboboxSelected>>", apply_preset)

        def write_presets(updated: dict[str, PrintPreset], selected: str) -> None:
            preferences = replace(self._preferences, print_presets=tuple(updated.values()))
            try:
                save_preferences(preferences, self.preferences_path)
            except OSError as error:
                messagebox.showerror(
                    local(dialog, "Could not save print presets"), str(error), parent=dialog
                )
                return
            self._preferences = preferences
            presets.clear()
            presets.update(updated)
            preset_box.configure(values=tuple(item.name for item in presets.values()))
            preset_box.set(selected)

        def save_preset() -> None:
            caption = local(dialog, "Save Print Preset")
            name = simpledialog.askstring(
                caption, local(dialog, "Name"), initialvalue=preset_box.get(), parent=dialog
            )
            if name is None or not name.strip():
                return
            name = name.strip()
            key = name.casefold()
            if len(name) > PRINT_PRESET_NAME_LIMIT or (
                key not in presets and len(presets) >= PRINT_PRESET_LIMIT
            ):
                messagebox.showerror(
                    caption,
                    local(
                        dialog,
                        "Use a name of at most {length} characters and keep at most {count} print presets.",
                    ).format(length=PRINT_PRESET_NAME_LIMIT, count=PRINT_PRESET_LIMIT),
                    parent=dialog,
                )
                return
            if key in presets and not messagebox.askyesno(
                caption, local(dialog, "Replace this print preset?"), parent=dialog
            ):
                return
            item = PrintPreset(name, paper.get(), orientation.current() == 1, int(margin.get()))
            write_presets({**presets, key: item}, name)

        def remove_preset() -> None:
            key = preset_box.get().casefold()
            caption = local(dialog, "Remove Print Preset")
            if key in presets and messagebox.askyesno(
                caption, local(dialog, "Remove this print preset?"), parent=dialog
            ):
                write_presets({name: item for name, item in presets.items() if name != key}, "")

        preset_actions = ttk.Frame(dialog)
        preset_actions.grid(row=row + 7, columnspan=2, sticky="e", padx=8)
        ttk.Button(
            preset_actions, text=local(dialog, "Save Print Preset"), command=save_preset
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            preset_actions, text=local(dialog, "Remove Print Preset"), command=remove_preset
        ).pack(side="left")

        def render() -> None:
            try:
                items = self._movies_by_scope(scope.get())
                if items is None:
                    items = list(self.service.catalog)
                if sort.get():
                    items = sort_movies(items, sort.get(), reverse=reverse.get())
                content = render_report(
                    items,
                    template.get(),
                    language.get(),
                    landscape=orientation.current() == 1,
                    paper=paper.get(),
                    margin=int(margin.get()),
                    catalog_path=self.path if artwork.get() else None,
                )
                target = filedialog.asksaveasfilename(
                    title=local(dialog, "Save printable preview"),
                    defaultextension=".html",
                    filetypes=(("HTML", "*.html"),),
                    parent=dialog,
                )
                if not target:
                    return
                dest = Path(target)
                if (
                    dest.suffix.lower() not in (".htm", ".html")
                    or dest.resolve() == self.path.resolve()
                ):
                    raise ValueError("Choose a separate HTML file.")
                with _atomic_text(dest) as stream:
                    stream.write(content)
                webbrowser.open(dest.resolve().as_uri())
                dialog.destroy()
            except _SERVICE_ERRORS as error:
                messagebox.showerror(local(dialog, "Report"), str(error), parent=dialog)

        ttk.Button(dialog, text=local(dialog, "Save and Preview"), command=render).grid(
            row=row + 8, column=1, pady=8
        )
        make_modal(dialog)

    def set_pictures(self) -> None:
        """Link or embed one chosen picture for every selected movie."""
        movies = self.selected_movies()
        if not movies:
            return
        selected = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Choose poster"),
            filetypes=_IMAGE_FILETYPES,
        )
        if not selected:
            return
        description = (
            movies[0].display_title()
            if len(movies) == 1
            else f"these {len(movies)} selected movies"
        )
        embed = messagebox.askyesno(
            local(self, "Set pictures"),
            f"Embed this picture in the catalog for {description}? Choose "
            "No to store a linked path instead.",
            parent=self,
        )
        try:
            self.service.set_picture_many(
                [(movie.number, selected) for movie in movies], embed=embed
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not set pictures"), str(error), parent=self)
            return
        self.refresh()

    def assign_pictures(self) -> None:
        """Assign a distinct picture file to each selected movie in one write."""
        movies = self.selected_movies()
        if not movies:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Assign pictures")
        dialog.transient(self.winfo_toplevel())
        ttk.Label(
            dialog,
            text=local(
                self,
                "Browse a picture for each movie below, then Apply. Movies left unassigned keep their current picture. Crop is optional and only applies to embedded pictures.",
            ),
            wraplength=520,
            justify="left",
        ).grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))

        canvas = tk.Canvas(
            dialog, highlightthickness=0, width=520, height=min(320, 32 * len(movies) + 8)
        )
        scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
        rows_frame = ttk.Frame(canvas)
        rows_frame.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=rows_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=4)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=4)
        dialog.rowconfigure(1, weight=1)
        dialog.columnconfigure(0, weight=1)

        assignments: dict[int, str] = {}
        crops: dict[int, tuple[int, int, int, int]] = {}
        first_browse_button: ttk.Button | None = None
        for row, movie in enumerate(movies):
            ttk.Label(rows_frame, text=movie.display_title(), width=30, anchor="w").grid(
                row=row, column=0, sticky="w", pady=2
            )
            status = ttk.Label(rows_frame, text="(unassigned)", width=24, anchor="w")
            status.grid(row=row, column=1, sticky="w", padx=(4, 4))

            def describe(number: int, status: ttk.Label = status) -> None:
                name = Path(assignments[number]).name
                status.configure(text=f"{name} (cropped)" if number in crops else name)

            def choose(number: int = movie.number, status: ttk.Label = status) -> None:
                selected = filedialog.askopenfilename(
                    parent=dialog,
                    title=local(dialog, "Choose poster"),
                    filetypes=_IMAGE_FILETYPES,
                )
                if not selected:
                    return
                assignments[number] = selected
                crops.pop(number, None)
                describe(number, status)

            def crop(number: int = movie.number, status: ttk.Label = status) -> None:
                if number not in assignments:
                    messagebox.showerror(
                        local(dialog, "Crop picture"),
                        local(self, "Choose a picture for this movie before cropping."),
                        parent=dialog,
                    )
                    return

                def apply_crop(box: tuple[int, int, int, int]) -> None:
                    crops[number] = box
                    describe(number, status)

                try:
                    image_bytes = Path(assignments[number]).read_bytes()
                    open_crop_dialog(dialog, image_bytes, on_apply=apply_crop)
                except (OSError, UnidentifiedImageError) as error:
                    messagebox.showerror(local(dialog, "Crop picture"), str(error), parent=dialog)

            browse_button = ttk.Button(rows_frame, text="Browse", command=choose)
            browse_button.grid(row=row, column=2, padx=(0, 4))
            if first_browse_button is None:
                first_browse_button = browse_button
            ttk.Button(rows_frame, text="Crop", command=crop).grid(row=row, column=3, padx=(0, 8))

        embed = tk.BooleanVar(value=False)
        ttk.Checkbutton(dialog, text="Embed", variable=embed).grid(
            row=2, column=0, sticky="w", padx=8, pady=(4, 0)
        )

        def accept() -> None:
            if not assignments:
                messagebox.showerror(
                    local(dialog, "Assign pictures"),
                    local(self, "Choose a picture for at least one movie."),
                    parent=dialog,
                )
                return
            try:
                self.service.set_picture_many(assignments.items(), embed=embed.get(), crops=crops)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not assign pictures"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.refresh()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=3, column=0, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Apply", command=accept).pack(side="left")
        make_modal(dialog, focus=first_browse_button)

    def clear_pictures(self) -> None:
        """Remove linked and embedded pictures from every selected movie."""
        movies = self.selected_movies()
        if not movies:
            return
        description = (
            movies[0].display_title()
            if len(movies) == 1
            else f"these {len(movies)} selected movies"
        )
        if not messagebox.askyesno("Clear pictures", f"Remove the picture for {description}?"):
            return
        try:
            self.service.clear_picture_many(movie.number for movie in movies)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not clear pictures"), str(error), parent=self)
            return
        self.refresh()

    def update_from_imdb(self) -> None:
        """Preview, then optionally apply, an OMDb-sourced IMDb metadata
        update for the selected movie.

        Reuses `amc.omdb.preview_omdb_update`'s isolated candidate-preview
        contract exactly as `amc cli imdb-lookup` does: nothing is written
        to the catalog until the user reviews the field changes and clicks
        Apply. The API key defaults to the `OMDB_API_KEY` environment
        variable (matching the CLI's `--api-key` default) and is never
        persisted by this dialog or written to GUI preferences.
        """
        movie = self.selected()
        if movie is None:
            return
        dialog = tk.Toplevel(self)
        dialog.title("Update from IMDb")
        dialog.transient(self.winfo_toplevel())
        api_key = tk.StringVar(value=os.environ.get("OMDB_API_KEY", ""))
        imdb_id = tk.StringVar(value=imdb_id_from_url(movie.url))
        ttk.Label(dialog, text="OMDb API key").grid(
            row=0, column=0, sticky="w", padx=8, pady=(8, 4)
        )
        ttk.Entry(dialog, textvariable=api_key, width=42, show="*").grid(
            row=0, column=1, padx=8, pady=(8, 4)
        )
        ttk.Label(dialog, text="IMDb ID (optional)").grid(
            row=1, column=0, sticky="w", padx=8, pady=4
        )
        id_entry = ttk.Entry(dialog, textvariable=imdb_id, width=42)
        id_entry.grid(row=1, column=1, padx=8, pady=4)
        ttk.Label(
            dialog,
            text=f'Falls back to a title/year search for "{movie.display_title()}" '
            "when no IMDb ID is given.",
            wraplength=420,
            justify="left",
            foreground="gray",
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=8)
        results = tk.Text(dialog, height=8, width=56, state="disabled", wrap="word")
        results.grid(row=3, column=0, columnspan=2, padx=8, pady=8)

        current_preview: ScriptMergePreview | None = None

        def show_lines(lines: list[str]) -> None:
            results.configure(state="normal")
            results.delete("1.0", "end")
            results.insert("1.0", "\n".join(lines) if lines else "No changes.")
            results.configure(state="disabled")

        def fetch() -> None:
            nonlocal current_preview
            current_preview = None
            apply_button.configure(state="disabled")
            candidate_id = imdb_id.get().strip()
            try:
                record = fetch_omdb_record(
                    api_key=api_key.get().strip(),
                    imdb_id=candidate_id,
                    title="" if candidate_id else movie.display_title(),
                    year=None if candidate_id else movie.year,
                    timeout=DEFAULT_OMDB_TIMEOUT,
                )
                preview = preview_omdb_update(movie, record)
            except (OSError, ValueError) as error:
                messagebox.showerror(
                    local(dialog, "Could not fetch IMDb metadata"), str(error), parent=dialog
                )
                show_lines([])
                return
            current_preview = preview
            show_lines(
                [
                    f"{change.field}: {change.before!r} -> {change.after!r}"
                    for change in preview.changes
                ]
            )
            apply_button.configure(state="normal" if preview.changes else "disabled")

        def accept() -> None:
            preview = current_preview
            if preview is None:
                return
            try:
                self.service.replace(movie.number, preview.movie)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not apply IMDb update"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.refresh()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=(0, 8))
        ttk.Button(buttons, text="Fetch Preview", command=fetch).pack(side="left", padx=(0, 4))
        apply_button = ttk.Button(buttons, text="Apply", command=accept, state="disabled")
        apply_button.pack(side="left")
        make_modal(dialog, focus=id_entry)

    def undo(self) -> None:
        try:
            self.service.undo()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not undo change"), str(error), parent=self)
            return
        self.refresh()
        self._report_catalog_action("Last change undone.")

    def redo(self) -> None:
        try:
            self.service.redo()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not redo change"), str(error), parent=self)
            return
        self.refresh()
        self._report_catalog_action("Last change reapplied.")

    def open_url(self) -> None:
        movie = self.selected()
        if movie is None:
            return
        try:
            url = movie_web_url(movie)
            opened = webbrowser.open(url)
            if not opened:
                raise OSError("no web browser accepted the movie URL")
        except (OSError, ValueError) as error:
            messagebox.showerror(local(self, "Could not open movie URL"), str(error), parent=self)

    def run_catalog_script(self) -> None:
        from .script_runtime import (
            ScriptCancelled,
            ScriptSession,
            _pinned_units,
            _read_source,
            preview_catalog_script,
            save_catalog_script,
            validate_catalog_script,
        )

        parent = self.winfo_toplevel()
        title = "AMC Script Manager"
        movies = self.selected_movies()
        if not movies:
            messagebox.showinfo(
                title, local(parent, "Select one or more movies first."), parent=parent
            )
            return

        dialog = tk.Toplevel(parent)
        dialog.title(title)
        dialog.transient(parent)
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(5, weight=1)
        scope = movies[0].display_title() if len(movies) == 1 else f"{len(movies)} selected movies"
        ttk.Label(dialog, text=scope).grid(row=0, column=0, sticky="w", padx=12, pady=4)

        paths: list[Path] = []
        user_scripts = self.preferences_path.parent / "Scripts"
        script_choice = ttk.Combobox(dialog, width=52, state="readonly")
        script_choice.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        sources = ttk.Frame(dialog)
        sources.grid(row=2, column=0, sticky="ew", padx=12, pady=4)
        details = tk.StringVar()
        ttk.Label(dialog, textvariable=details, wraplength=480, justify="left").grid(
            row=3, column=0, sticky="ew", padx=12, pady=4
        )
        recording_label = tk.StringVar(value="Local execution")
        recording = ttk.Frame(dialog)
        recording.grid(row=4, column=0, sticky="ew", padx=12, pady=4)
        execution = ttk.Label(recording, textvariable=recording_label, wraplength=220)
        results_panel = ttk.Frame(dialog)
        results_panel.grid(row=5, column=0, sticky="nsew", padx=12, pady=4)
        results_panel.columnconfigure(0, weight=1)
        results_panel.rowconfigure(0, weight=1)
        results = tk.Text(results_panel, width=55, height=10, state="disabled", wrap="word")
        results.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(results_panel, orient="vertical", command=results.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        results.configure(yscrollcommand=scrollbar.set)

        response_file: Path | None = None
        current_previews: list[ScriptMergePreview] = []
        script_exports: tuple[tuple[str, bytes], ...] = ()
        input_files: dict[str, str] = {}
        output_names: tuple[str, ...] = ()
        preview_running = False
        cancel_requested = False

        def cancel_or_close() -> None:
            nonlocal cancel_requested
            if preview_running:
                cancel_requested = True
            else:
                dialog.destroy()

        def poll_cancel() -> bool:
            dialog.update()
            return cancel_requested

        def show(text: str) -> None:
            results.configure(state="normal")
            results.delete("1.0", "end")
            results.insert("1.0", text)
            results.configure(state="disabled")

        def clear_preview() -> None:
            nonlocal script_exports
            current_previews.clear()
            script_exports = ()
            apply_button.configure(state="disabled")
            save_files_button.configure(state="disabled")

        def selected_path() -> Path | None:
            index = script_choice.current()
            return paths[index] if index >= 0 else None

        def select_script(_event: tk.Event | None = None) -> None:
            clear_preview()
            path = selected_path()
            preview_button.configure(state="disabled")
            if path is None:
                details.set("Open a script file or folder to get started.")
                show("")
                return
            try:
                info = inspect_script(path)
                validate_catalog_script(path, fallback_units_dir=BUNDLED_SCRIPTS)
            except _SERVICE_ERRORS as error:
                details.set(path.name)
                show(f"Script could not be loaded.\n{error}")
                return
            details.set(
                " · ".join(item for item in (info.title, info.version, info.description) if item)
            )
            evidence = "No provider verification for this copy."
            if path.parent == BUNDLED_SCRIPTS:
                evidence = {
                    "SwapFields.ifs": "Offline field swap tested.",
                    "Add Actor Extra.ifs": "Offline actor example tested.",
                    "omdb.ifs": "Compatibility revision tested with a recording. Live provider unverified.",
                }.get(path.name, "Bundled for discovery. Provider and apply behavior unverified.")
            notes = [
                "Syntax and shared units loaded.",
                evidence,
                *(f"Option {option.name} = {option.value}" for option in info.options),
                *(f"Parameter {item.name}: {item.description}" for item in info.parameters),
                *info.metadata_warnings,
            ]
            show("\n".join(notes))
            preview_button.configure(state="normal")

        def add_paths(new_paths: list[Path]) -> None:
            if not new_paths:
                return
            for path in new_paths:
                if path not in paths:
                    paths.append(path)
            script_choice.configure(
                values=[
                    f"{path.name} — {'Bundled' if path.parent == BUNDLED_SCRIPTS else path.parent.name}"
                    for path in paths
                ]
            )
            script_choice.current(paths.index(new_paths[0]))
            select_script()

        def open_script() -> None:
            picked = filedialog.askopenfilename(
                parent=dialog,
                title=local(dialog, "Open AMC script"),
                filetypes=[("AMC scripts", "*.ifs")],
            )
            if picked:
                add_paths([Path(picked)])

        def open_folder() -> None:
            picked = filedialog.askdirectory(
                parent=dialog, title=local(dialog, "Open scripts folder")
            )
            if not picked:
                return
            try:
                candidates = sorted(Path(picked).glob("*.ifs"))
                if not candidates:
                    messagebox.showinfo(
                        title, local(self, "No .ifs scripts found in this folder."), parent=dialog
                    )
                    return
                add_paths(candidates)
            except OSError as error:
                messagebox.showerror(title, str(error), parent=dialog)

        def save_script(destination: Path, payload: bytes, units: dict[str, str]) -> None:
            save_catalog_script(
                destination,
                payload,
                fallback_units_dir=BUNDLED_SCRIPTS,
                pinned_units=units or None,
            )

        def edit_script() -> None:
            path = selected_path()
            if path is None:
                return
            try:
                source = _read_source(path)
                # An edited revision keeps the private companions of the one it started from.
                units = _pinned_units(path, source)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(title, str(error), parent=dialog)
                return
            bundled = path.parent.resolve() == BUNDLED_SCRIPTS.resolve()
            destination = user_scripts / path.name if bundled else path
            editor = tk.Toplevel(dialog)
            editor.title(f"Edit Script — {path.name}")
            editor.transient(dialog)
            editor.rowconfigure(0, weight=1)
            editor.columnconfigure(0, weight=1)
            code = tk.Text(editor, width=78, height=22, wrap="none", undo=True)
            code.grid(row=0, column=0, sticky="nsew")
            code.insert("1.0", source)
            scroll = ttk.Scrollbar(editor, command=code.yview)
            scroll.grid(row=0, column=1, sticky="ns")
            horizontal = ttk.Scrollbar(editor, orient="horizontal", command=code.xview)
            horizontal.grid(row=1, column=0, sticky="ew")
            code.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
            actions = ttk.Frame(editor, padding=8)
            actions.grid(row=2, column=0, columnspan=2, sticky="ew")

            def close_editor() -> None:
                editor.destroy()
                dialog.grab_set()

            def save_source() -> None:
                if (
                    bundled
                    and destination.exists()
                    and not messagebox.askyesno(
                        local(editor, "Save User Copy"),
                        f"Replace the existing user copy of {path.name}?",
                        parent=editor,
                    )
                ):
                    return
                try:
                    save_script(destination, code.get("1.0", "end-1c").encode("utf-8"), units)
                except _SERVICE_ERRORS as error:
                    messagebox.showerror(
                        local(editor, "Could not save script"), str(error), parent=editor
                    )
                    return
                close_editor()
                add_paths([destination])

            ttk.Button(actions, text="Cancel", command=close_editor).pack(side="right")
            ttk.Button(
                actions, text="Save User Copy" if bundled else "Save Script", command=save_source
            ).pack(side="right", padx=4)
            editor.protocol("WM_DELETE_WINDOW", close_editor)
            editor.bind("<Escape>", lambda _event: close_editor())
            make_modal(editor, focus=code)

        def get_script_update() -> None:
            path = selected_path()
            if path is None:
                return
            if not messagebox.askyesno(
                local(dialog, "Check for Script Update"),
                f"Check the AMC publisher for {path.name}?",
                parent=dialog,
            ):
                return
            destination = user_scripts / path.name
            try:
                from difflib import unified_diff

                from .script_runtime import decode_script_source, review_script_update
                from .write_guard import revision, writing

                expected = revision(destination)
                payload = download_script_update(path.name)
                comparison = destination if destination.exists() else path
                previous = _read_source(comparison)
                downloaded: dict[str, str] = {}
                publisher = PublisherUnits()

                def fetch_unit(name: str) -> str:
                    source = decode_script_source(publisher.download(name))
                    downloaded[name] = source
                    return source

                updated, units = review_script_update(
                    destination, payload, BUNDLED_SCRIPTS, fetch_unit=fetch_unit
                )
                if previous == updated and not downloaded:
                    show("The publisher's copy matches the local script.")
                    return
                review = tk.Toplevel(dialog)
                review.title(local(dialog, "Install Script Revision"))
                review.transient(dialog)
                local_units = ", ".join(sorted(units.keys() - downloaded.keys())) or "none"
                bundled_units = ", ".join(sorted(downloaded)) or "none"
                explanation = (
                    f"Publisher: update.antp.be • Destination: {destination}\n"
                    f"Existing units: {local_units}\nPrivate companions for this revision: {bundled_units}\n"
                    "Installing does not run code or grant network access. "
                    "The previous user copy is saved as .ifs.bak."
                )
                ttk.Label(review, text=explanation, wraplength=620, padding=6).pack()
                diff = tk.Text(review, width=84, height=24, wrap="word")
                diff.pack(fill="both", expand=True)
                diff.insert(
                    "1.0",
                    "\n".join(
                        unified_diff(
                            previous.splitlines(),
                            updated.splitlines(),
                            fromfile=str(comparison),
                            tofile=path.name,
                            lineterm="",
                        )
                    ),
                )
                diff.configure(state="disabled")
                confirmed = False

                def accept():
                    nonlocal confirmed
                    confirmed = True
                    review.destroy()

                cancel = ttk.Button(review, text=local(dialog, "Cancel"), command=review.destroy)
                cancel.pack(side="left")
                ttk.Button(
                    review, text=local(dialog, "Install Script Revision"), command=accept
                ).pack(side="right")
                review.bind("<Escape>", lambda event: review.destroy())
                make_modal(review, focus=cancel)
                review.wait_window()
                if not confirmed:
                    return
                with writing(destination, expected):
                    if (
                        review_script_update(
                            destination, payload, BUNDLED_SCRIPTS, pinned_units=downloaded or None
                        )[1]
                        != units
                    ):
                        raise ValueError("Shared units changed. Review the update again.")
                    save_catalog_script(
                        destination,
                        payload,
                        fallback_units_dir=BUNDLED_SCRIPTS,
                        pinned_units=downloaded or None,
                    )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not install script update"), str(error), parent=dialog
                )
                return
            add_paths([destination])

        def open_recording() -> None:
            nonlocal response_file
            picked = filedialog.askopenfilename(
                parent=dialog,
                title=local(dialog, "Open response recording"),
                filetypes=[("JSON recordings", "*.json")],
            )
            if picked:
                response_file = Path(picked)
                recording_label.set(response_file.name)
                select_script()

        def clear_recording() -> None:
            nonlocal response_file
            response_file = None
            recording_label.set("Local execution")
            select_script()

        def choose_field(
            labels: tuple[str, ...], default: int = 0, caption: str = title, message: str = ""
        ) -> int | None:
            options = "\n".join(f"{i}. {label}" for i, label in enumerate(labels, 1))
            index = simpledialog.askinteger(
                caption,
                f"{message}\n\n{options}" if message else options,
                initialvalue=default + 1,
                minvalue=1,
                maxvalue=len(labels),
                parent=dialog,
            )
            return index - 1 if index is not None else None

        remember_options = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(sources, text="Remember options", variable=remember_options).pack(
            side="left"
        )
        approved_hosts: tuple[str, ...] = ()

        def choose_hosts() -> None:
            nonlocal approved_hosts
            raw = simpledialog.askstring(
                local(dialog, "Live HTTPS"),
                "Approved hostnames for this preview, separated by commas. Scripts can send movie data to these hosts. Leave blank for offline use.",
                parent=dialog,
            )
            if raw is not None:
                clear_preview()
                approved_hosts = tuple(h.strip() for h in raw.split(",") if h.strip())
                recording_label.set("Live HTTPS" if approved_hosts else "Local execution")

        def choose_files() -> None:
            """Approve the files a script may read, and name those it may create."""
            window = tk.Toplevel(dialog)
            window.title(local(dialog, "Script Files"))
            window.transient(dialog)
            window.columnconfigure(0, weight=1)
            body = ttk.Frame(window, padding=12)
            body.grid(sticky="nsew")
            chosen = dict(input_files)
            ttk.Label(body, text=local(dialog, "Files the script may read")).grid(sticky="w")
            listing = tk.Listbox(body, width=70, height=5)
            listing.grid(sticky="ew")

            def refill() -> None:
                listing.delete(0, "end")
                for name, source in chosen.items():
                    listing.insert("end", f"{name}  ←  {source}")

            def add_file() -> None:
                picked = filedialog.askopenfilename(
                    parent=window, title=local(dialog, "Add a file for the script")
                )
                if not picked:
                    return
                name = simpledialog.askstring(
                    local(dialog, "Script Files"),
                    "Path the script uses for this file.",
                    initialvalue=Path(picked).name,
                    parent=window,
                )
                if name and name.strip():
                    chosen[name.strip()] = picked
                    refill()

            def remove_file() -> None:
                if selection := listing.curselection():
                    del chosen[list(chosen)[selection[0]]]
                    refill()

            buttons = ttk.Frame(body)
            buttons.grid(sticky="w", pady=6)
            add_button = ttk.Button(buttons, text=local(dialog, "Add File…"), command=add_file)
            add_button.pack(side="left")
            ttk.Button(buttons, text=local(dialog, "Remove"), command=remove_file).pack(
                side="left", padx=6
            )
            ttk.Label(
                body, text=local(dialog, "Files the script may create, one path per line")
            ).grid(sticky="w")
            outputs = tk.Text(body, width=70, height=4)
            outputs.grid(sticky="ew")
            outputs.insert("1.0", "\n".join(output_names))
            ttk.Label(
                body,
                text="The script never writes to your folders. Use Save Files after the preview.",
                wraplength=520,
            ).grid(sticky="w", pady=6)

            def accept() -> None:
                nonlocal output_names
                names = tuple(
                    line.strip() for line in outputs.get("1.0", "end").splitlines() if line.strip()
                )
                try:
                    ScriptFiles(load_script_inputs(chosen.items()), names)
                except _SERVICE_ERRORS as error:
                    messagebox.showerror(local(dialog, "Script Files"), str(error), parent=window)
                    return
                input_files.clear()
                input_files.update(chosen)
                output_names = names
                clear_preview()
                close()

            def close() -> None:
                window.destroy()
                dialog.grab_set()

            footer = ttk.Frame(body)
            footer.grid(sticky="e")
            ttk.Button(footer, text=local(dialog, "Cancel"), command=close).pack(side="left")
            ttk.Button(footer, text=local(dialog, "Use These Files"), command=accept).pack(
                side="left", padx=6
            )
            window.protocol("WM_DELETE_WINDOW", close)
            window.bind("<Escape>", lambda _event: close())
            refill()
            make_modal(window, focus=add_button)

        def save_files() -> None:
            picked = filedialog.asksaveasfilename(
                parent=dialog,
                title=local(dialog, "Save script files"),
                defaultextension=".zip",
                filetypes=[("ZIP", "*.zip")],
            )
            if not picked:
                return
            try:
                write_script_export(Path(picked), script_exports)
            except _SERVICE_ERRORS as error:
                messagebox.showerror(local(dialog, "Save script files"), str(error), parent=dialog)

        def preview_script() -> None:
            nonlocal approved_hosts
            clear_preview()
            path = selected_path()
            if path is None:
                return
            try:
                info = inspect_script(path)
                if approved_hosts and (
                    response_file
                    or not messagebox.askyesno(
                        local(dialog, "Live HTTPS"),
                        f"Allow {path.name} to send requests for {len(movies)} movies to {', '.join(approved_hosts)}?",
                        parent=dialog,
                    )
                ):
                    if response_file:
                        show("Clear the recording before using live HTTPS.")
                    return
                settings = self.preferences_path.parent / "script-options" / (path.name + ".json")
                if remember_options.get() and settings.is_file():
                    info = load_script_configuration(info, settings)
                options = {}
                for option in info.options:
                    if option.values:
                        default = next(
                            (
                                i
                                for i, (value, _) in enumerate(option.values)
                                if value == option.value
                            ),
                            0,
                        )
                        index = choose_field(
                            tuple(label for _, label in option.values), default, option.name
                        )
                        if index is None:
                            return
                        options[option.name] = option.values[index][0]
                    else:
                        value = simpledialog.askinteger(
                            title, option.name, initialvalue=option.value, parent=dialog
                        )
                        if value is None:
                            return
                        options[option.name] = value
                if remember_options.get() and options:
                    save_script_configuration(
                        replace(configure_script(info, options=options), parameters=()), settings
                    )
                parameters = {}
                for parameter in info.parameters:
                    parameter_value = simpledialog.askstring(
                        title,
                        parameter.description or parameter.name,
                        initialvalue="" if sensitive_parameter(parameter.name) else parameter.value,
                        parent=dialog,
                        **({"show": "*"} if sensitive_parameter(parameter.name) else {}),
                    )
                    if parameter_value is None:
                        return
                    parameters[parameter.name] = parameter_value
                if any(self.service.catalog.get(movie.number) != movie for movie in movies):
                    show(
                        "The selected movies changed. Reopen the Script Manager and preview again."
                    )
                    return
            except _SERVICE_ERRORS as error:
                show(str(error))
                return
            nonlocal preview_running, cancel_requested
            preview_running = True
            cancel_requested = False
            controls = (
                *sources.winfo_children(),
                *recording.winfo_children(),
                preview_button,
            )
            for control in controls:
                if isinstance(control, ttk.Button):
                    control.state(["disabled"])
            script_choice.state(["disabled"])
            close_button.configure(text="Cancel Preview")
            try:
                preview_batch(path, options, parameters)
            finally:
                approved_hosts = ()
                if not response_file:
                    recording_label.set("Local execution")
                preview_running = False
                close_button.configure(text="Close")
                script_choice.state(["!disabled"])
                for control in controls:
                    if isinstance(control, ttk.Button):
                        control.state(["!disabled"])

        def preview_batch(path: Path, options: dict[str, int], parameters: dict[str, str]) -> None:
            nonlocal script_exports
            outcomes = []
            failures = 0
            script_session = ScriptSession()
            catalog_path = self.service.path
            try:
                file_inputs = load_script_inputs(input_files.items())
            except _SERVICE_ERRORS as error:
                show(f"Failed: {error}")
                return
            for index, movie in enumerate(movies, 1):
                heading = f"#{movie.number} {movie.display_title()}"
                show(f"Previewing {index} of {len(movies)}\n{heading}")
                dialog.update_idletasks()
                try:
                    preview = preview_catalog_script(
                        path,
                        movie,
                        iteration=index - 1,
                        iteration_count=len(movies),
                        session=script_session,
                        catalog_name=catalog_path.name if catalog_path else "",
                        file_inputs=file_inputs,
                        file_outputs=output_names,
                        web_hosts=approved_hosts,
                        choose_field=choose_field,
                        choose_tree=lambda caption, message, labels: choose_field(
                            labels, caption=caption, message=message
                        ),
                        prompt_input=lambda caption, message, default: simpledialog.askstring(
                            caption, message, initialvalue=default, parent=dialog
                        ),
                        options=options,
                        parameters=parameters,
                        responses=response_file,
                        metadata=self.service.catalog.metadata,
                        confirm=lambda caption, message: messagebox.askyesnocancel(
                            caption, message, parent=dialog
                        ),
                        # Cancel stops the run, like Abort in AMC's own message window.
                        notify=lambda message: messagebox.askokcancel(
                            title, message, parent=dialog
                        ),
                        cancelled=poll_cancel,
                        fallback_units_dir=BUNDLED_SCRIPTS,
                    )
                except ScriptCancelled:
                    clear_preview()
                    show("Preview cancelled. The catalog has not changed.")
                    return
                except _SERVICE_ERRORS as error:
                    failures += 1
                    error_text = str(error)
                    if error_text.startswith("no recorded script"):
                        error_text += "\nOpen a response recording for this script."
                    outcomes.append(f"{heading}\nFailed: {error_text}")
                    continue
                if preview.changes:
                    current_previews.append(preview)
                    changes = "\n\n".join(
                        f"{item.field.replace('_', ' ').title()}\n"
                        f"Before: {str(item.before)[:1200]}\nAfter: {str(item.after)[:1200]}"
                        for item in preview.changes
                    )
                    outcomes.append(f"{heading}\n{changes}")
                else:
                    outcomes.append(f"{heading}\nThe script made no changes.")
            if len(movies) > 1:
                unchanged = len(movies) - len(current_previews) - failures
                outcomes.insert(
                    0,
                    f"{len(current_previews)} to change · {unchanged} unchanged · {failures} failed",
                )
            if poll_cancel():
                clear_preview()
                show("Preview cancelled. The catalog has not changed.")
                return
            script_exports = script_session.exports
            if script_exports:
                save_files_button.configure(state="normal")
                outcomes.append(
                    "Files to save: " + ", ".join(name for name, _data in script_exports)
                )
            show("\n\n".join(outcomes))
            if current_previews and self.service.is_writable:
                apply_button.configure(state="normal")

        def apply() -> None:
            if not current_previews:
                return
            try:
                if any(self.service.catalog.get(movie.number) != movie for movie in movies):
                    clear_preview()
                    show("The selected movies changed. Reopen the Script Manager before applying.")
                    return
                first = current_previews[0]
                if any(p.source_hash != first.source_hash for p in current_previews):
                    raise ValueError("Script changed during preview. Preview again.")
                numbers = ScriptSession.new_numbers(current_previews)
                self.service.apply_script_movies(
                    (preview.movie for preview in current_previews),
                    script_name=first.script_name,
                    source_hash=first.source_hash,
                    numbers=numbers,
                )
            except _SERVICE_ERRORS as error:
                messagebox.showerror(
                    local(dialog, "Could not save script changes"), str(error), parent=dialog
                )
                return
            dialog.destroy()
            self.refresh(reveal=numbers.get(movies[0].number, movies[0].number))
            if numbers:
                # Row IDs are movie numbers, so follow the same movies to their new rows.
                renumbered = [str(numbers.get(m.number, m.number)) for m in movies]
                rows = [row for row in renumbered if self.table.exists(row)]
                self.table.selection_set(rows)
                if rows:
                    self.table.focus(rows[0])
                    self.table.see(rows[0])
            if len(movies) > 1:
                self._report_batch(len(current_previews), len(movies))

        def lock_fields():
            old = self.service.catalog.metadata.get("script_field_locks", [])
            fields = simpledialog.askstring(
                local(dialog, "Catalog script locks"),
                "Comma-separated field names, e.g. original_title, rating, picture, extras. Empty clears locks.",
                initialvalue=", ".join(old) if isinstance(old, list) else "",
                parent=dialog,
            )
            if fields is not None:
                try:
                    self.service.set_script_locks(fields.split(","))
                    clear_preview()
                    show("Locks saved. Preview the script again.")
                except _SERVICE_ERRORS as error:
                    messagebox.showerror(
                        local(dialog, "Catalog script locks"), str(error), parent=dialog
                    )

        open_button = ttk.Button(sources, text=local(self, "Open Script…"), command=open_script)
        arrange_sources = _wrap_toolbar(
            sources,
            [
                ttk.Button(sources, text=local(self, "Lock Fields…"), command=lock_fields),
                open_button,
                ttk.Button(sources, text=local(self, "Open Folder…"), command=open_folder),
                ttk.Button(sources, text=local(self, "Edit Script…"), command=edit_script),
                ttk.Button(
                    sources, text=local(self, "Check for Update…"), command=get_script_update
                ),
                ttk.Button(
                    sources,
                    text=local(self, "Publisher’s Scripts"),
                    command=lambda: webbrowser.open(SCRIPT_UPDATE_URL),
                ),
            ],
        )
        arrange_recording = _wrap_toolbar(
            recording,
            [
                execution,
                ttk.Button(recording, text=local(self, "Open Recording…"), command=open_recording),
                ttk.Button(recording, text=local(self, "Live HTTPS…"), command=choose_hosts),
                ttk.Button(recording, text=local(self, "Script Files…"), command=choose_files),
                ttk.Button(recording, text=local(self, "Clear"), command=clear_recording),
            ],
        )
        recording_label.trace_add("write", lambda *_: recording.after_idle(arrange_recording))
        actions = ttk.Frame(dialog)
        actions.grid(row=6, column=0, sticky="e", padx=12, pady=4)
        close_button = ttk.Button(actions, text="Close", command=cancel_or_close)
        close_button.pack(side="left")
        preview_button = ttk.Button(actions, text="Preview", command=preview_script)
        preview_button.pack(side="left", padx=6)
        apply_button = ttk.Button(actions, text="Apply", command=apply, state="disabled")
        apply_button.pack(side="left")
        save_files_button = ttk.Button(
            actions, text=local(self, "Save Files…"), command=save_files, state="disabled"
        )
        save_files_button.pack(side="left", padx=6)
        script_choice.bind("<<ComboboxSelected>>", select_script)
        dialog.bind("<Escape>", lambda _event: cancel_or_close())
        dialog.protocol("WM_DELETE_WINDOW", cancel_or_close)

        add_paths([*sorted(BUNDLED_SCRIPTS.glob("*.ifs")), *sorted(user_scripts.glob("*.ifs"))])
        if not paths:
            select_script()
        dialog.maxsize(
            max(480, dialog.winfo_screenwidth() - 48), max(380, dialog.winfo_screenheight() - 80)
        )
        make_modal(dialog, focus=script_choice if paths else open_button)
        arrange_sources()
        arrange_recording()

    def show_statistics(self) -> None:
        statistics = self.service.statistics()
        duplicates = self.service.duplicates()
        labels = {
            "movies": "Movies",
            "checked": "Checked",
            "total_length": "Total length (minutes)",
            "average_rating": "Average rating",
            "earliest_year": "Earliest year",
            "latest_year": "Latest year",
        }
        lines = [
            f"{labels[name]}: {value if value is not None else '—'}"
            for name, value in statistics.items()
        ]
        lines.append(f"Duplicate groups: {len(duplicates)}")
        messagebox.showinfo(local(self, "Catalog statistics"), "\n".join(lines), parent=self)

    def show_loan_history(self) -> None:
        """Show retained check-out and check-in events in a scrollable table."""
        try:
            events = self.service.loan_history()
        except (TypeError, ValueError) as error:
            messagebox.showerror(
                local(self, "Could not read loan history"), str(error), parent=self
            )
            return
        dialog = tk.Toplevel(self)
        dialog.title("Loan history")
        dialog.transient(self.winfo_toplevel())
        dialog.geometry("900x420")
        frame = ttk.Frame(dialog, padding=10)
        footer = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        footer.pack(side="bottom", fill="x")
        frame.pack(fill="both", expand=True)
        ttk.Button(footer, text="Export History", command=self.export_loan_history).pack(
            side="left"
        )
        ttk.Button(footer, text="Close", command=dialog.destroy).pack(side="right")
        table = ttk.Treeview(
            frame,
            columns=("timestamp", "action", "number", "title", "borrower"),
            show="headings",
        )
        for name, label, width in (
            ("timestamp", "Date and time", 190),
            ("action", "Action", 100),
            ("number", "#", 55),
            ("title", "Movie", 300),
            ("borrower", "Borrower", 180),
        ):
            table.heading(name, text=label)
            table.column(name, width=width, anchor="e" if name == "number" else "w")
        for event in reversed(events):
            table.insert("", "end", values=loan_event_row(event))
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        if not events:
            self.status.configure(text="No loan history has been recorded.")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        table.focus_set()

    def export_loan_history(self) -> None:
        """Export retained loan events using the upstream-compatible TSV shape."""
        selected = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title=local(self, "Export loan history"),
            defaultextension=".csv",
            initialfile=f"{self.service.path.stem} loan history.csv",
            filetypes=(("Tab-separated history", "*.csv"), ("All files", "*")),
        )
        if not selected:
            return
        try:
            self.service.export_loan_history(selected)
        except (OSError, TypeError, ValueError) as error:
            messagebox.showerror(
                local(self, "Could not export loan history"), str(error), parent=self
            )
            return
        messagebox.showinfo(
            local(self, "Loan history exported"), f"Exported to {selected}.", parent=self
        )

    def show_duplicates(self) -> None:
        groups = self.service.duplicates()
        if not groups:
            messagebox.showinfo(
                local(self, "Duplicate movies"),
                local(self, "No duplicate title/year groups found."),
                parent=self,
            )
            return
        lines = []
        for group in groups:
            lines.append(
                ", ".join(
                    f"#{movie.number} {movie.display_title()}"
                    + (f" ({movie.year})" if movie.year else "")
                    for movie in group
                )
            )
        messagebox.showinfo(local(self, "Duplicate movies"), "\n".join(lines), parent=self)

    def check_for_updates(self) -> None:
        """Check release metadata off the Tk thread and offer a browser download."""
        if self._checking_updates:
            return
        self._checking_updates = True
        parent = self.winfo_toplevel()
        result: Queue[updates.AvailableUpdate | updates.UpdateCheckError | None] = Queue()

        def request() -> None:
            try:
                result.put(
                    updates.check_for_update(
                        __version__, native_package=bool(getattr(sys, "frozen", False))
                    )
                )
            except updates.UpdateCheckError as error:
                result.put(error)

        def finish() -> None:
            try:
                update = result.get_nowait()
            except Empty:
                self.after(100, finish)
                return
            self._checking_updates = False
            title = "AMC Python Updates"
            if isinstance(update, updates.UpdateCheckError):
                notice = str(update)
                target = updates.RELEASES_URL
                prompt = "Open GitHub Releases in your browser?"
            elif update is not None:
                notice = f"AMC Python {update.tag} is available."
                target = update.download_url or update.release_url
                prompt = (
                    "Download the installer from GitHub in your browser?"
                    if update.download_url
                    else "Open the GitHub release for downloads and installation instructions?"
                )
            if update is None:
                messagebox.showinfo(
                    title, f"No newer stable release is available for {__version__}.", parent=parent
                )
                return
            else:
                if not messagebox.askyesno(title, f"{notice}\n\n{prompt}", parent=parent):
                    return
                try:
                    opened = webbrowser.open(target)
                except (OSError, webbrowser.Error):
                    opened = False
                if not opened:
                    messagebox.showwarning(
                        title,
                        f"Could not open your browser. Visit {target}",
                        parent=parent,
                    )

        Thread(target=request, daemon=True).start()
        self.after(100, finish)

    def show_about(self) -> None:
        """Version, license, and a project link, matching upstream's own
        Help menu (`main.dfm`) — this port previously had neither a Help
        menu nor an About dialog anywhere in the desktop GUI."""
        dialog = tk.Toplevel(self)
        dialog.title("About AMC Python")
        dialog.transient(self.winfo_toplevel())
        ttk.Label(dialog, text="AMC Python", font=("TkDefaultFont", 12, "bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 0)
        )
        ttk.Label(dialog, text=f"Version {__version__}").grid(row=1, column=0, sticky="w", padx=12)
        ttk.Label(
            dialog,
            text="A portable Python port of Ant Movie Catalog.",
            wraplength=320,
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(4, 0))
        ttk.Label(dialog, text=local(self, "License: GPL-2.0-or-later")).grid(
            row=3, column=0, sticky="w", padx=12, pady=(8, 0)
        )
        link = ttk.Label(
            dialog,
            text="github.com/luisriverag/amc_python",
            foreground="blue",
            cursor="hand2",
        )
        link.grid(row=4, column=0, sticky="w", padx=12, pady=(0, 12))
        link.bind(
            "<Button-1>",
            lambda _event: webbrowser.open("https://github.com/luisriverag/amc_python"),
        )
        ttk.Button(dialog, text="Close", command=dialog.destroy).grid(
            row=5, column=0, sticky="e", padx=12, pady=(0, 12)
        )
        make_modal(dialog, focus=link)

    def renumber(self) -> None:
        if not len(self.service.catalog):
            return
        if not messagebox.askyesno(
            local(self, "Renumber movies"),
            local(self, "Assign consecutive numbers in the current catalog order?"),
            parent=self,
        ):
            return
        try:
            self.service.renumber()
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not renumber movies"), str(error), parent=self)
            return
        self._discard_untracked_selection()
        self.refresh()

    def sort(self, field: str) -> None:
        reverse = self.sort_field == field and not self.sort_reverse
        try:
            if self.service.is_writable and not field.startswith("custom_"):
                self.service.sort(field, reverse=reverse)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Could not sort movies"), str(error), parent=self)
            return
        self.sort_field = field
        self.sort_reverse = reverse
        self._preferences = replace(
            self._preferences,
            movie_sort_field=field,
            movie_sort_reverse=reverse,
            movie_secondary_sort=(),
        )
        self._update_movie_sort_headings()
        self.refresh()
        self._save_preferences()

    def _update_movie_sort_headings(self) -> None:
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

    def _sort_movies_dialog(self) -> None:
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
            controls.append((field, descending))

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
        ttk.Button(actions, text="Apply", command=apply).pack(side="right")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right", padx=4)
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=controls[0][0])

    def _dialog(self, movie: Movie, *, is_new: bool) -> None:
        dialog = tk.Toplevel(self)
        dialog.title(local(self, "Add movie" if is_new else "Edit movie"))
        dialog.transient(self.winfo_toplevel())
        field_names = _EDIT_TEXT_FIELDS + _EDIT_INTEGER_FIELDS + _EDIT_FLOAT_FIELDS
        values = {
            name: tk.StringVar(
                value="" if getattr(movie, name) is None else str(getattr(movie, name))
            )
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
                        text = tk.Text(
                            row_frame, width=_EDIT_FIELD_FULL_WIDTH, height=5, wrap="word"
                        )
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
        checked_check = ttk.Checkbutton(
            checked_group, text=local(dialog, "Checked"), variable=checked
        )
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
                    field_labels[name].grid(
                        row=current_row, column=0, sticky="w", padx=8, pady=(4, 0)
                    )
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
                bottom_target.winfo_rooty()
                - fields_frame.winfo_rooty()
                + bottom_target.winfo_height()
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

        names = {
            widget: str(field_labels[key].cget("text")) for key, widget in field_widgets.items()
        }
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
                    poster_entry.focus_set
                    if widget is field_widgets["picture"]
                    else widget.focus_set,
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
                values[name].get().strip()
                for name in ("title", "translated_title", "original_title")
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
                {
                    name: value.get()
                    for name, value in values.items()
                    if name not in multiline_widgets
                },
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
        ttk.Button(buttons, text=local(dialog, "Cancel"), command=cancel).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(buttons, text=local(dialog, "Save"), command=accept).pack(side="left")
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.bind("<Escape>", cancel)
        dialog.bind("<Control-s>", save_shortcut)
        if sys.platform == "darwin":
            dialog.bind("<Command-s>", save_shortcut)
        dialog.bind("<Return>", lambda _event: accept())
        make_modal(dialog, focus=title_entry)


BUNDLED_SCRIPTS = Path(__file__).with_name("assets") / "amc-extras" / "Scripts"


def set_app_icon(root: tk.Tk) -> None:
    """Apply the shared application mark to the desktop window."""
    icon = tk.PhotoImage(
        master=root, file=str(Path(__file__).with_name("assets") / "amc-python.png")
    )
    root.iconphoto(True, icon)


def run(path: Path) -> None:
    root = tk.Tk()
    try:
        from tkinterdnd2 import TkinterDnD

        root.TkdndVersion = TkinterDnD._require(root)  # type: ignore[attr-defined]
    except (ImportError, RuntimeError, tk.TclError):
        pass
    set_app_icon(root)
    root.title(f"AMC Python — {path.name}")
    root.minsize(760, 480)
    window = CatalogWindow(root, path)
    if (
        path in (default_catalog_path(), default_catalog_path(default_preferences_path().parent))
        and not path.exists()
        and not window.preferences_path.exists()
    ):
        from .getting_started import welcome

        root.after_idle(lambda: welcome(window))
    root.mainloop()


def startup_catalog(default: Path) -> Path:
    prefs = load_preferences(default_preferences_path())
    if prefs.reopen_last and prefs.last_catalog and Path(prefs.last_catalog).is_file():
        return Path(prefs.last_catalog)
    return default


def main(argv: list[str] | None = None) -> None:
    """Launch the installed desktop entry point."""
    parser = argparse.ArgumentParser(prog="amc-gui", description="AMC Python desktop")
    parser.add_argument(
        "catalog", nargs="?", type=Path, default=startup_catalog(default_catalog_path())
    )
    args = parser.parse_args(argv)
    run(args.catalog)
