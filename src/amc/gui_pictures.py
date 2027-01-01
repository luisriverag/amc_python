"""Picture viewer, cropping, assignment and repair."""

from __future__ import annotations

import functools
import io
import math
import subprocess
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any

from PIL import Image, ImageGrab, ImageTk, UnidentifiedImageError

from .gui_common import (
    _IMAGE_FILETYPES,
    _SERVICE_ERRORS,
    _tk_photo,
    copy_png,
    make_modal,
    poster_size,
)
from .gui_folders import pick
from .gui_picture_files import (
    NamingFields,
    TransferRoute,
    ask_storage,
    movie_scopes,
    result_text,
    scope_numbers,
    storage_box,
)
from .library_tools import missing_links, picture_image, repair_candidates
from .media import DEFAULT_MEDIA_EXTENSIONS, inspect_media
from .model import Movie
from .picture_tools import (
    ACTIONS,
    INCLUDE,
    SOURCES,
    PictureJob,
    PictureResult,
    PictureWorkCancelled,
    picture_details,
    preview_picture_names,
    shared_rename_scope,
)
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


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
            messagebox.showerror(
                local(dialog, "Crop picture"), local_error(dialog, error), parent=dialog
            )
            return
        dialog.destroy()
        on_apply(box)

    buttons = ttk.Frame(dialog)
    buttons.pack(fill="x", padx=8, pady=(0, 8))
    cancel_button = ttk.Button(buttons, text="Cancel", command=dialog.destroy)
    cancel_button.pack(side="right")
    ttk.Button(buttons, text="Apply Crop", command=accept).pack(side="right", padx=(0, 4))
    make_modal(dialog, focus=cancel_button)


def _volume_label(file: Path) -> str | None:
    """Return a known volume name, an empty label, or None when unavailable."""
    import sys

    try:
        if sys.platform == "win32":
            import ctypes

            buffer = ctypes.create_unicode_buffer(261)
            if ctypes.windll.kernel32.GetVolumeInformationW(
                file.resolve().anchor, buffer, len(buffer), None, None, None, None, 0
            ):
                return buffer.value
        elif sys.platform == "darwin":
            path = file.resolve()
            if path.is_relative_to("/Volumes") and len(path.parts) > 3:
                return path.parts[2]
        elif sys.platform.startswith("linux"):
            import re

            device = file.stat().st_dev
            for label in Path("/dev/disk/by-label").iterdir():
                if label.stat().st_rdev == device:
                    decoded = re.sub(
                        rb"\\x([0-9a-fA-F]{2})",
                        lambda m: bytes([int(m[1], 16)]),
                        label.name.encode(),
                    )
                    return decoded.decode()
    except (OSError, UnicodeError):
        return None
    return None


def _review_media(window: CatalogWindow, movie: Movie, files: list[Path]) -> bool:
    """Preview a single update for all the dropped parts of a movie."""
    infos = [inspect_media(file) for file in files]
    first = infos[0]
    lengths = [info.length_seconds for info in infos if info.length_seconds is not None]
    changes: dict[str, Any] = {
        "file_path": str(files[0]),
        "media_count": len(files),
        "file_size": sum(i.size for i in infos),
        "length": round(sum(lengths) / 60) if len(lengths) == len(files) else None,
        **{
            name: getattr(first, name)
            for name in (
                "audio_format",
                "audio_bitrate",
                "video_format",
                "video_bitrate",
                "resolution",
                "framerate",
                "languages",
                "subtitles",
            )
        },
    }
    prefs = window._preferences
    from .custom_fields import editable_custom_fields, with_custom_values
    from .field_options import convert_value

    options = prefs.options
    volume = _volume_label(files[0]) if options.drop_volume_label else None
    if volume is not None:
        changes["media_label"] = volume
    if not options.drop_languages:
        del changes["languages"]
    if not options.drop_subtitles:
        del changes["subtitles"]
    if not options.drop_channels and first.audio_channels:
        changes["audio_format"] = (
            first.audio_codec or first.audio_format.removesuffix(first.audio_channels).strip()
        )
    if prefs.drop_size_parts and len(files) > 1:
        changes["file_size"] = "+".join(str(info.size) for info in infos)
    sizes = ("native_file_size_text", "xml_file_size_text")
    current = {name: getattr(movie, name) for name in changes}
    metadata = window.service.catalog.metadata
    labels = {}
    properties = {
        "audiochannels": first.audio_channels if options.drop_channels else None,
        "languages": changes.get("languages"),
        "subtitles": changes.get("subtitles"),
        "sizestr": "+".join(str(i.size) for i in infos),
        "volumelabel": volume,
    }
    for field in editable_custom_fields(movie, metadata):
        raw = properties.get(field.options.media_info.casefold())
        if raw is not None:
            value = convert_value(raw, field.kind)
            if raw and not value:
                continue
            key = "custom:" + field.tag
            changes[key] = value
            current[key] = field.value
            labels[key] = field.label

    def caption(name: str) -> str:
        return labels.get(name) or local(window, name.replace("_", " ").capitalize())

    if current["file_size"] is None:
        current["file_size"] = next(
            (movie.extras[key] for key in sizes if key in movie.extras), None
        )
    chosen = {
        k: v
        for k, v in changes.items()
        if current[k] != v and (prefs.drop_allow_clear or v not in (None, ""))
    }
    title = local(window, "Get information from files")
    if not chosen:
        messagebox.showinfo(title, local(window, "No changes"), parent=window)
        return False
    dialog = tk.Toplevel(window)
    dialog.title(title)
    dialog.transient(window.winfo_toplevel())
    ttk.Label(dialog, text=f"#{movie.number}  ·  {shown_title(movie)}", width=1).pack(
        fill="x", padx=10, pady=8
    )
    panel = ttk.Frame(dialog)
    panel.pack(fill="both", expand=True, padx=10)
    table = ttk.Treeview(
        panel, columns=("name", "old", "new"), show="headings", height=min(12, len(chosen))
    )
    for key, label in (("name", "Field"), ("old", "Before"), ("new", "After")):
        table.heading(key, text=local(window, label), anchor="w")
    scroll = ttk.Scrollbar(panel, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    for name, value in chosen.items():
        table.insert(
            "",
            "end",
            iid=name,
            values=(
                "☑ " + caption(name),
                current[name] if current[name] is not None else "—",
                value if value not in (None, "") else "—",
            ),
        )
    accepted = False

    def accept() -> None:
        nonlocal accepted
        accepted = bool(chosen)
        dialog.destroy()

    actions = ttk.Frame(dialog, padding=8)
    actions.pack(fill="x")
    ttk.Button(actions, text=local(window, "Cancel"), command=dialog.destroy).pack(side="right")
    apply = ttk.Button(actions, text=local(window, "Apply"), command=accept)
    apply.pack(side="right", padx=6)

    def toggle(event: tk.Event) -> str:
        for name in (
            (table.identify_row(event.y),) if event.keysym != "space" else table.selection()
        ):
            if not name:
                continue
            if name in chosen:
                del chosen[name]
            else:
                chosen[name] = changes[name]
            table.set(
                name,
                "name",
                ("☑ " if name in chosen else "☐ ") + caption(name),
            )
        apply.state(["!disabled" if chosen else "disabled"])
        return "break"

    table.bind("<space>", toggle)
    table.bind("<ButtonRelease-1>", toggle)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    make_modal(dialog, focus=table)
    dialog.wait_window()
    if not accepted:
        return False
    extras = dict(movie.extras)
    if "file_size" in chosen:
        for key in sizes:
            extras.pop(key, None)
        if isinstance(chosen["file_size"], str):
            extras["native_file_size_text"] = chosen["file_size"]
            chosen["file_size"] = None
    if movie != window.service.catalog.get(movie.number):
        raise ValueError("The movie changed. Review the files again.")
    custom = {key[7:]: chosen.pop(key) for key in labels if key in chosen}
    updated = replace(movie, extras=extras, **chosen)
    if custom:
        updated = with_custom_values(updated, metadata, custom)
    window.service.replace(movie.number, updated)
    window.refresh(reveal=movie.number)
    return True


def _drop_picture(self: CatalogWindow, event) -> str:
    try:
        files = self.tk.splitlist(event.data)
        if not 1 <= len(files) <= 100 or not self.service.is_writable:
            return "refuse_drop"
        paths = [Path(item) for item in files]
        path = paths[0]
        media = DEFAULT_MEDIA_EXTENSIONS | {
            "wav",
            "mp3",
            "ogg",
            "flac",
            "m4a",
            "aiff",
            "ifo",
            "clpi",
        }
        is_media = all(item.suffix.casefold()[1:] in media for item in paths)
        if not is_media and (
            len(files) != 1
            or not path.is_file()
            or path.suffix.casefold() not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
        ):
            raise ValueError("Drop one image file.")
        row = (
            self.table.identify_row(int(event.y_root) - self.table.winfo_rooty())
            if event.widget == self.table
            else ""
        )
        movie = self.service.catalog.get(int(row)) if row else self._single_movie()
        if is_media:
            return "copy" if _review_media(self, movie, paths) else "refuse_drop"
        question = local(self, "Use {name} for {description}?").format(
            name=path.name, description=shown_title(movie)
        )
        if storage := ask_storage(self, question, dropped=True):
            self.service.set_picture(movie.number, path, storage=storage)
            self.refresh(reveal=movie.number)
            return "copy"
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(self, "Set Picture"), local_error(self, error), parent=self)
    return "refuse_drop"


def copy_picture(self: CatalogWindow) -> None:
    try:
        image = picture_image(self._single_movie(), self.path)
        data = io.BytesIO()
        image.save(data, format="PNG")
        self._picture_clipboard = data.getvalue()
        self.update_action_states()
        shared = copy_png(self, self._picture_clipboard)
        text = "Picture copied" if shared else "Picture copied to AMC clipboard"
        self.status.configure(text=local(self, text))
    except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
        messagebox.showerror(local(self, "Copy Picture"), local_error(self, error), parent=self)


def paste_picture(self: CatalogWindow, *, system: bool = False) -> None:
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
                question = local(self, "Use {name} for {description}?").format(
                    name=file.name, description=shown_title(movie)
                )
                storage = ask_storage(self, question)
                if storage is None:
                    return
                self.service.set_picture(movie.number, file, storage=storage)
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
        storage = self._preferences.picture_storage
        folder = storage if storage in {"catalog_folder", "pictures_folder"} else None
        metadata = self.service.catalog.metadata
        xml = "amc_xml" in metadata and "native" not in metadata
        self.service.upload_picture(movie.number, data, embed=not xml, storage=folder)
        self.refresh(reveal=movie.number)
    except (
        *_SERVICE_ERRORS,
        RuntimeError,
        NotImplementedError,
        subprocess.SubprocessError,
    ) as error:
        messagebox.showerror(local(self, "Paste Picture"), local_error(self, error), parent=self)


def view_picture(self: CatalogWindow) -> None:
    try:
        movie = self._single_movie()
        original = picture_image(movie, self.path)
        details = picture_details(movie, self.path, stored=local(self, "Stored in the catalog"))
    except (*_SERVICE_ERRORS, Image.DecompressionBombError) as error:
        messagebox.showerror(local(self, "View Picture"), local_error(self, error), parent=self)
        return
    self.show_picture(shown_title(movie), original, details)


def _ink(color: str) -> str:
    """Use the higher WCAG contrast ratio of black and white."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return "#000000" if luminance > 0.1791287847 else "#ffffff"


def picture_colors(window: CatalogWindow) -> tuple[str, str]:
    color = window._preferences.options.picture_background
    if color:
        return color, _ink(color)
    style = ttk.Style(window)
    return style.lookup("TLabel", "background") or "#ffffff", style.lookup(
        "TLabel", "foreground"
    ) or "#000000"


def apply_backgrounds(window: CatalogWindow) -> None:
    color = window._preferences.options.details_background
    dark = window._preferences.desktop_theme == "Dark"
    paper, ink = (
        (color, _ink(color)) if color else (("#121b25", "#ecf1f8") if dark else ("white", "black"))
    )
    for control in (window.details, window.custom_details, window.extra_details):
        control.configure(background=paper, foreground=ink)
    background, foreground = picture_colors(window)
    window.poster.configure(background=background, foreground=foreground)
    if window.floating_picture is not None:
        window.floating_label.configure(background=background, foreground=foreground)


def show_picture(self: CatalogWindow, title: str, original: Image.Image, details: str = "") -> None:
    dialog = tk.Toplevel(self)
    dialog.title(title)
    dialog.geometry("800x600")
    bar = ttk.Frame(dialog)
    bar.pack(fill="x")
    if details:
        ttk.Label(dialog, text=details, padding=4).pack(side="bottom", fill="x")
    paper, _ = picture_colors(self)
    canvas = tk.Canvas(dialog, background=paper, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    scale = 0.0 if self._preferences.options.fit_picture else 1.0
    angle = 0
    photo = None

    zoom = ttk.Label(bar)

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
        zoom.configure(text=f"{factor:.0%}")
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
        button = ttk.Button(bar, text=label, command=functools.partial(draw, label))
        if len(label) == 1:
            button.configure(width=3)
        button.pack(side="left")
    zoom.pack(side="left", padx=6)
    for key, action in (
        ("<Key-0>", "Fit"),
        ("<Key-1>", "100%"),
        ("<plus>", "+"),
        ("<minus>", "−"),
        ("<r>", "Rotate"),
    ):

        def shortcut(event: tk.Event, action: str = action) -> None:
            draw(action)

        dialog.bind(key, shortcut)
    ttk.Label(bar, text=local(self, "Drag to pan")).pack(side="right")
    canvas.bind("<Configure>", lambda _: draw(""))
    canvas.bind("<ButtonPress-1>", lambda e: canvas.scan_mark(e.x, e.y))
    canvas.bind("<B1-Motion>", lambda e: canvas.scan_dragto(e.x, e.y, gain=1))
    dialog.bind("<Escape>", lambda _: dialog.destroy())


def repair_links(self: CatalogWindow) -> None:
    try:
        missing = missing_links(self.service.catalog, self.path)
        if not missing:
            messagebox.showinfo(
                local(self, "Picture Links"),
                local(self, "No broken picture links."),
                parent=self,
            )
            return
        directory = pick(
            self,
            "pictures",
            filedialog.askdirectory,
            title=local(self, "Find {count} missing pictures").format(count=len(missing)),
            parent=self,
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
            local(
                self, "Relink {count} of {total} pictures? Ambiguous names will be skipped."
            ).format(count=len(matches), total=len(missing))
            + "\n"
            + "\n".join(f"#{n} → {path}" for n, path in list(matches.items())[:8]),
            parent=self,
        ):
            self.service.set_picture_many(matches.items())
            self.refresh()
    except (*_SERVICE_ERRORS, Image.DecompressionBombError, SyntaxError) as error:
        messagebox.showerror(local(self, "Picture Links"), local_error(self, error), parent=self)


def export_artwork(self: CatalogWindow) -> None:
    try:
        movie = self._single_movie()
        target = pick(
            self,
            "export",
            filedialog.asksaveasfilename,
            parent=self,
            title=local(self, "Export Artwork"),
            initialfile=Path(movie.picture).name or "poster.jpg",
        )
        if target:
            if Path(target).resolve() == self.path.resolve():
                raise ValueError("Choose a separate file for the artwork.")
            self.service.export_picture(movie.number, target)
    except _SERVICE_ERRORS as exc:
        messagebox.showerror(local(self, "Artwork"), local_error(self, exc), parent=self)


def set_pictures(self: CatalogWindow) -> None:
    """Link or embed one chosen picture for every selected movie."""
    movies = self.selected_movies()
    if not movies:
        return
    selected = pick(
        self,
        "pictures",
        filedialog.askopenfilename,
        parent=self.winfo_toplevel(),
        title=local(self, "Choose poster"),
        filetypes=_IMAGE_FILETYPES,
    )
    if not selected:
        return
    description = (
        shown_title(movies[0])
        if len(movies) == 1
        else local(self, "these {count} selected movies").format(count=len(movies))
    )
    storage = ask_storage(
        self,
        local(self, "Use {name} for {description}?").format(
            name=Path(selected).name, description=description
        ),
    )
    if storage is None:
        return
    try:
        self.service.set_picture_many(
            [(movie.number, selected) for movie in movies], storage=storage
        )
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(self, "Could not set pictures"), local_error(self, error), parent=self
        )
        return
    self.refresh()
    self._report_batch(len(movies), len(movies))


def assign_pictures(self: CatalogWindow) -> None:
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
            "Browse a picture for each movie below, then Apply. Movies left unassigned keep their current picture. Crop is optional and only applies to stored or copied pictures.",
        ),
        wraplength=520,
        justify="left",
    ).grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))

    canvas = tk.Canvas(
        dialog, highlightthickness=0, width=520, height=min(320, 32 * len(movies) + 8)
    )
    scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
    rows_frame = ttk.Frame(canvas)

    def fit_rows(_event: tk.Event) -> None:
        # The buttons at the end of each row stay in view with large text too.
        width = min(rows_frame.winfo_reqwidth(), dialog.winfo_screenwidth() - 40)
        canvas.configure(scrollregion=canvas.bbox("all"), width=max(520, width))

    rows_frame.bind("<Configure>", fit_rows)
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
        ttk.Label(rows_frame, text=shown_title(movie), width=30, anchor="w").grid(
            row=row, column=0, sticky="w", pady=2
        )
        status = ttk.Label(rows_frame, text="(unassigned)", width=24, anchor="w")
        status.grid(row=row, column=1, sticky="w", padx=(4, 4))

        def describe(number: int, status: ttk.Label = status) -> None:
            name = Path(assignments[number]).name
            status.configure(
                text=local(dialog, "{name} (cropped)").format(name=name)
                if number in crops
                else name
            )

        def choose(number: int = movie.number, status: ttk.Label = status) -> None:
            selected = pick(
                self,
                "pictures",
                filedialog.askopenfilename,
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
                messagebox.showerror(
                    local(dialog, "Crop picture"), local_error(dialog, error), parent=dialog
                )

        browse_button = ttk.Button(rows_frame, text="Browse", command=choose)
        browse_button.grid(row=row, column=2, padx=(0, 4))
        if first_browse_button is None:
            first_browse_button = browse_button
        ttk.Button(rows_frame, text="Crop", command=crop).grid(row=row, column=3, padx=(0, 8))

    keep = ttk.Frame(dialog)
    keep.grid(row=2, column=0, sticky="w", padx=8, pady=(4, 0))
    ttk.Label(keep, text=local(self, "Keep pictures")).pack(side="left", padx=(0, 4))
    box, read_storage = storage_box(keep, self, start="link")
    box.pack(side="left")

    def accept() -> None:
        if not assignments:
            messagebox.showerror(
                local(dialog, "Assign pictures"),
                local(self, "Choose a picture for at least one movie."),
                parent=dialog,
            )
            return
        try:
            self.service.set_picture_many(assignments.items(), storage=read_storage(), crops=crops)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not assign pictures"),
                local_error(dialog, error),
                parent=dialog,
            )
            return
        dialog.destroy()
        self.refresh()
        self._report_batch(len(assignments), len(movies))

    buttons = ttk.Frame(dialog)
    buttons.grid(row=3, column=0, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="Apply", command=accept).pack(side="left")
    make_modal(dialog, focus=first_browse_button)


def clear_pictures(self: CatalogWindow) -> None:
    """Remove linked and embedded pictures from every selected movie."""
    movies = self.selected_movies()
    if not movies:
        return
    description = (
        shown_title(movies[0])
        if len(movies) == 1
        else local(self, "these {count} selected movies").format(count=len(movies))
    )
    if not messagebox.askyesno(
        local(self, "Clear pictures"),
        local(self, "Remove the picture for {description}?").format(description=description),
    ):
        return
    try:
        self.service.clear_picture_many(movie.number for movie in movies)
    except _SERVICE_ERRORS as error:
        messagebox.showerror(
            local(self, "Could not clear pictures"), local_error(self, error), parent=self
        )
        return
    self.refresh()
    self._report_batch(len(movies), len(movies))


def manage_pictures(self: CatalogWindow) -> None:
    """Move, resize or relink the pictures of many movies."""
    PictureManager(self)


class PictureManager:
    """The window that changes how a catalog keeps its pictures."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.running = False
        self.stopped = False
        self.dialog = tk.Toplevel(window)
        self.reviewed: tuple[list[int], PictureJob, PictureResult] | None = None
        self.dialog.title(local(window, "Manage Pictures"))
        self.dialog.transient(window.winfo_toplevel())
        self.dialog.columnconfigure(1, weight=1)
        self.scopes = movie_scopes(window)
        self.actions = {local(window, label): key for key, label in ACTIONS.items()}
        self.includes = {local(window, label): key for key, label in INCLUDE.items()}
        self.action = self._choice(0, "Action", self.actions)
        self.scope = self._choice(1, "Movies", self.scopes)
        if len(window.selected_movies()) > 1:
            self.scope.current(1)
        self.include = self._choice(2, "Pictures", self.includes)
        self.sources = {}
        frame = ttk.LabelFrame(self.dialog, text=local(window, "Change pictures that are"))
        frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.source_boxes = {}
        for key, label in SOURCES.items():
            self.sources[key] = tk.BooleanVar(self.dialog, value=True)
            box = ttk.Checkbutton(
                frame, text=local(window, label), variable=self.sources[key], command=self.clear
            )
            box.pack(anchor="w", padx=6)
            self.source_boxes[key] = box
        self._build_size()
        self._build_names()
        self.route = TransferRoute(self.dialog, window.path.name, "")
        self.route.frame.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8)
        self.status = ttk.Label(self.dialog, wraplength=460, justify="left")
        self.status.grid(row=7, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        ttk.Label(
            self.dialog,
            text=local(window, "Existing picture files are never changed or deleted."),
            wraplength=460,
        ).grid(row=8, column=0, columnspan=2, sticky="w", padx=8)
        buttons = ttk.Frame(self.dialog)
        buttons.grid(row=9, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        self.review_button = ttk.Button(
            buttons, text=local(window, "Review names"), command=self.review_names
        )
        self.review_button.pack(side="left", padx=(4, 0))
        self.preview_button = ttk.Button(
            buttons, text=local(window, "Preview"), command=self.preview
        )
        self.apply_button = ttk.Button(buttons, text=local(window, "Apply"), command=self.apply)
        self.cancel_button = ttk.Button(buttons, text=local(window, "Cancel"), command=self.close)
        for button in (self.preview_button, self.apply_button, self.cancel_button):
            button.pack(side="left", padx=(4, 0))
        self.action.bind("<<ComboboxSelected>>", self.action_changed)
        for choice in (self.scope, self.include):
            choice.bind("<<ComboboxSelected>>", self.clear)
        self.dialog.bind("<Escape>", lambda _event: self.close())
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.action_changed()
        make_modal(self.dialog, focus=self.action)

    def _choice(self, row: int, label: str, values: dict[str, str]) -> ttk.Combobox:
        ttk.Label(self.dialog, text=local(self.window, label)).grid(
            row=row, column=0, sticky="w", padx=8, pady=4
        )
        box = ttk.Combobox(self.dialog, values=tuple(values), state="readonly", width=40)
        box.current(0)
        box.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        return box

    def _build_size(self) -> None:
        window = self.window
        frame = ttk.LabelFrame(self.dialog, text=local(window, "Size"))
        frame.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.size_labels: list[ttk.Label] = []
        self.width, self.height = ttk.Entry(frame, width=8), ttk.Entry(frame, width=8)
        for column, (label, entry) in enumerate(
            (("Maximum width", self.width), ("Maximum height", self.height))
        ):
            caption = ttk.Label(frame, text=local(window, label))
            caption.grid(row=0, column=column * 2, padx=6)
            self.size_labels.append(caption)
            entry.grid(row=0, column=column * 2 + 1, pady=4)
        self.jpeg = tk.BooleanVar(self.dialog, value=True)
        self.jpeg_box = ttk.Checkbutton(
            frame, text=local(window, "Convert to JPEG"), variable=self.jpeg
        )
        self.jpeg_box.grid(row=1, column=0, columnspan=4, sticky="w", padx=6)

    def _build_names(self) -> None:
        window = self.window
        frame = ttk.LabelFrame(self.dialog, text=local(window, "File names"))
        frame.grid(row=5, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.rename = tk.BooleanVar(self.dialog, value=False)
        self.rename_box = ttk.Checkbutton(
            frame,
            text=local(window, "Choose new file names"),
            variable=self.rename,
            command=self.action_changed,
        )
        self.rename_box.grid(row=0, column=0, sticky="w", padx=6)
        self.shared = tk.BooleanVar(self.dialog, value=False)
        self.shared_box = ttk.Checkbutton(
            frame,
            text=local(window, "Update every movie and Extra using these copies"),
            variable=self.shared,
            command=self.clear,
        )
        names = ttk.Frame(frame)
        names.grid(row=1, column=0, sticky="w", padx=12)
        self.names = NamingFields(names, window, folder=False)

    def action_changed(self, _event: tk.Event | None = None) -> None:
        action = self.actions[self.action.get()]
        for key, box in self.source_boxes.items():
            box.state(["disabled" if action == "rename" and key != "copied" else "!disabled"])
        if action == "rename":
            self.sources["copied"].set(True)
            self.rename_box.grid_remove()
            self.shared_box.grid(row=0, column=0, sticky="w", padx=6)
        else:
            self.shared_box.grid_remove()
            self.rename_box.grid()
        copying = action in {"catalog_folder", "pictures_folder"}
        self.rename_box.state(["!disabled" if copying else "disabled"])
        self.naming = action == "rename" or (copying and self.rename.get())
        self.names.enable(self.naming)
        state = "!disabled" if self.actions[self.action.get()] == "resize" else "disabled"
        for control in (*self.size_labels, self.width, self.height, self.jpeg_box):
            control.state([state])
        self.clear()

    def clear(self, _event: tk.Event | None = None) -> None:
        self.reviewed = None
        path = self.window.path
        targets = {
            "catalog_folder": str(path.parent),
            "pictures_folder": str(path.parent / f"{path.stem}_pics"),
        }
        self.route.source.configure(text=f"{path.name} · {self.scope.get()}")
        self.route.target.configure(
            text=targets.get(self.actions[self.action.get()], self.action.get())
        )
        self.status.configure(text="")
        self.review_button.state(
            ["!disabled" if self.actions[self.action.get()] == "rename" else "disabled"]
        )

    def review_names(self) -> None:
        result = self.preview()
        if not result or not result.renamed:
            return
        dialog = tk.Toplevel(self.dialog)
        dialog.transient(self.dialog)
        dialog.title(local(self.window, "Review names"))
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)
        names = tk.Text(dialog, wrap="word", height=14, width=68, padx=8, pady=8)
        names.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(dialog, command=names.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        names.configure(yscrollcommand=scroll.set)
        names.insert("1.0", "\n".join(f"{before} → {after}" for before, after in result.renamed))
        names.configure(state="disabled")

        def close(_event: tk.Event | None = None) -> None:
            dialog.destroy()
            self.dialog.grab_set()
            self.review_button.focus_set()

        ttk.Button(dialog, text=local(self.window, "Close"), command=close).grid(
            row=1, column=0, sticky="e", padx=8, pady=6
        )
        dialog.bind("<Escape>", close)
        dialog.protocol("WM_DELETE_WINDOW", close)
        make_modal(dialog, focus=names)

    def job(self) -> tuple[list[int], PictureJob]:
        numbers = scope_numbers(self.window, self.scopes[self.scope.get()])
        sides: list[int | None] = []
        for entry in (self.width, self.height):
            text = entry.get().strip()
            if text and not text.isdecimal():
                raise ValueError("Enter picture sizes as whole numbers.")
            sides.append(int(text) if text else None)
        action = self.actions[self.action.get()]
        if action != "resize":
            sides = [None, None]
        job = PictureJob(
            action,
            frozenset({"copied"})
            if action == "rename"
            else frozenset(key for key, value in self.sources.items() if value.get()),
            self.includes[self.include.get()],
            max_width=sides[0],
            max_height=sides[1],
            jpeg=self.jpeg.get(),
            naming=self.names.read() if self.naming else None,
        )
        if action == "rename" and self.shared.get():
            service = self.window.service
            return shared_rename_scope(service.catalog, service.path, numbers, job)
        return numbers, job

    def show(self, result: PictureResult, *, done: bool = False) -> None:
        summary = local_error(self.window, result_text(result, done=done))
        for before, after in result.renamed[:3]:
            summary += f"\n{before} → {after}"
        self.status.configure(text=summary)

    def plan(self, *, reuse: bool = False) -> tuple[list[int], PictureJob, PictureResult] | None:
        service = self.window.service
        try:
            numbers, job = self.job()
            if job.action == "rename":
                if reuse and self.reviewed and self.reviewed[:2] == (numbers, job):
                    return self.reviewed
                result = preview_picture_names(service.catalog, service.path, numbers, job)
                self.reviewed = numbers, job, result
            else:
                result = service.preview_pictures(numbers, job)
        except _SERVICE_ERRORS as error:
            self.failed(error)
            return None
        self.show(result)
        return numbers, job, result

    def preview(self) -> PictureResult | None:
        plan = self.plan()
        return plan[2] if plan else None

    def failed(self, error: BaseException) -> None:
        messagebox.showerror(
            local(self.window, "Manage Pictures"),
            local_error(self.dialog, error),
            parent=self.dialog,
        )

    def progress(self, done: int, total: int) -> bool:
        if done % 5 == 0:
            self.status.configure(text=f"{done} / {total}")
            self.dialog.update()
        return not self.stopped

    def apply(self) -> None:
        plan = self.plan(reuse=True)
        if not plan:
            return
        numbers, job, result = plan
        self.reviewed = None
        if not result.changed:
            return
        summary = local_error(self.window, result.summary())
        if job.action == "rename":
            job = replace(job, expected_renames=tuple(result.renamed))
            for before, after in result.renamed[:3]:
                summary += f"\n{before} → {after}"
        if not messagebox.askyesno(
            local(self.window, "Manage Pictures"),
            f"{self.action.get()}?\n\n{summary}",
            parent=self.dialog,
        ):
            return
        self.running, self.stopped = True, False
        self.review_button.state(["disabled"])
        for button in (self.preview_button, self.apply_button):
            button.state(["disabled"])
        try:
            result = self.window.service.convert_pictures(numbers, job, self.progress)
        except PictureWorkCancelled:
            self.status.configure(text=local(self.window, "Stopped. Nothing was changed."))
            return
        except _SERVICE_ERRORS as error:
            self.clear()
            self.failed(error)
            return
        finally:
            self.running = False
            self.review_button.state(
                ["!disabled" if self.actions[self.action.get()] == "rename" else "disabled"]
            )
            for button in (self.preview_button, self.apply_button):
                button.state(["!disabled"])
        self.window.refresh()
        self.show(result, done=True)
        self.cancel_button.configure(text=local(self.window, "Close"))

    def close(self) -> None:
        if self.running:
            self.stopped = True
        else:
            self.dialog.destroy()
