"""Small helpers shared by the desktop windows."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable, Sequence
from pathlib import Path
from tkinter import ttk
from typing import Any
from urllib.parse import urlparse

from PIL import Image, ImageTk
from PIL.PngImagePlugin import PngInfo

from .catalog import SEARCH_FIELDS
from .errors import CatalogError
from .loans import LoanEvent
from .model import Movie
from .preferences import MAX_HISTORY_LIMIT, MIN_HISTORY_LIMIT
from .title_display import shown_title
from .translations import local

_SEARCH_FIELD_BY_LABEL = dict(SEARCH_FIELDS)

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


def limit_grid_text(values: list[object], limit: int) -> None:
    """Apply AMC's grid limit to detail columns while keeping identifiers visible."""
    if limit:
        for index, value in enumerate(values):
            # Leave the number, formatted title and checkbox intact.
            if index not in (0, 1, 4) and isinstance(value, str) and len(value) > limit:
                values[index] = value[: limit - 1] + "…"


def movie_row(movie: Movie) -> tuple[object, ...]:
    """Return the stable table values for one movie."""
    return (
        movie.number,
        shown_title(movie),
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


def suggestion_box(
    parent: tk.Misc, suggest: Callable[[], Sequence[str]], **options: Any
) -> ttk.Combobox:
    """Return a text field whose list is filled when it opens. Any other text is allowed."""
    box = ttk.Combobox(parent, **options)
    box.configure(postcommand=lambda: box.configure(values=list(suggest())))
    # Scrolling a form must not change the value under the pointer.
    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        box.bind(event, lambda _event: "break")
    return box


def open_with_default(path: Path) -> None:
    """Open a local file with its default program. No shell reads the name."""
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


# Tk cuts a selection of fewer than 4,000 bytes at its first zero byte.
_PNG_PADDING = " " * 4_000


def _copy_dib(hwnd: int, picture: Image.Image) -> bool:
    """Pass a movable CF_DIB block to Windows, which owns it on success."""
    stream = io.BytesIO()
    picture.convert("RGB").save(stream, format="BMP")
    data = stream.getvalue()[14:]
    return _copy_windows_bytes(hwnd, 8, data)


def _copy_windows_bytes(hwnd: int, format_id: int, data: bytes) -> bool:
    """Transfer a movable block to Windows, retaining ownership on failure."""
    import ctypes as c

    library = getattr(c, "windll", None)
    if library is None:
        return False
    kernel, user = library.kernel32, library.user32
    kernel.GlobalAlloc.argtypes = [c.c_uint, c.c_size_t]
    kernel.GlobalAlloc.restype = c.c_void_p
    kernel.GlobalLock.argtypes = [c.c_void_p]
    kernel.GlobalLock.restype = c.c_void_p
    kernel.GlobalUnlock.argtypes = [c.c_void_p]
    kernel.GlobalFree.argtypes = [c.c_void_p]
    kernel.GlobalFree.restype = c.c_void_p
    user.OpenClipboard.argtypes = [c.c_void_p]
    user.SetClipboardData.argtypes = [c.c_uint, c.c_void_p]
    user.SetClipboardData.restype = c.c_void_p
    # Windows can round up the allocation. Zero padding keeps unrelated
    # memory out of the public record and permits exact self-copy checks.
    handle = kernel.GlobalAlloc(0x0042, len(data))
    if not handle:
        return False
    try:
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            return False
        try:
            c.memmove(pointer, data, len(data))
        finally:
            kernel.GlobalUnlock(handle)
        if not user.OpenClipboard(hwnd):
            return False
        try:
            if user.EmptyClipboard() and user.SetClipboardData(format_id, handle):
                handle = None
                return True
        finally:
            user.CloseClipboard()
    finally:
        if handle:
            kernel.GlobalFree(handle)
    return False


def _copy_mac(picture: Image.Image) -> bool:
    """Use a private PNG file, passing its path separately from the AppleScript."""
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "image.png"
        picture.save(path, format="PNG")
        result = subprocess.run(
            [
                "/usr/bin/osascript",
                "-e",
                "on run argv",
                "-e",
                "set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)",
                "-e",
                "end run",
                str(path),
            ],
            timeout=5,
            capture_output=True,
            check=False,
        )
        return result.returncode == 0


def copy_png(window: Any, image: Image.Image | bytes) -> bool:
    """Offer a native clipboard bitmap on Windows and PNG on X11 or macOS."""
    if isinstance(image, bytes):
        try:
            picture: Image.Image = Image.open(io.BytesIO(image))
            picture.load()
        except (OSError, ValueError, Image.DecompressionBombError):
            return False
    else:
        picture = image
    if picture.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
        picture = picture.convert("RGB")
    system = window.tk.call("tk", "windowingsystem")
    try:
        if system == "win32":
            return _copy_dib(window.winfo_id(), picture)
        if system == "aqua":
            return _copy_mac(picture)
        if system != "x11":
            return False
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    notes = PngInfo()
    notes.add_text("Comment", _PNG_PADDING)
    data = io.BytesIO()
    picture.save(data, format="PNG", pnginfo=notes)
    new = not hasattr(window, "_copied_png")
    window._copied_png = data.getvalue().decode("latin-1")
    if new:

        def part(offset: str, size: str) -> str:
            return window._copied_png[int(offset) : int(offset) + int(size)]

        window.selection_handle(part, selection="CLIPBOARD", type="image/png")
    window.selection_own(selection="CLIPBOARD")
    return True


_TOPICS = {
    "Print Preview": "Choose the movies and columns, then save an HTML preview or export an RTF document. Empty columns use the template defaults.",
    "HTML Template Editor": "Insert a field at the cursor. Use Ctrl+F to find text, F3 to continue and Ctrl+S to save the template.",
    "Set Picture": "Store the image inside the catalog, copy it beside the catalog or keep a link. Relative links travel with the folder.",
    "About AMC Python": "Open the project link for releases and credits. The Help menu also contains the User Guide and command search.",
    "AMC Script Manager": "Choose a script and movie scope. Preview changes and check protected fields before applying.",
    "Script Properties": "Check the script name, version and options. Save a separate copy before changing a supplied script.",
    "Export options": "Choose which movies to include, set their order and save to a separate file.",
    "Review catalog import": "Review matching movies and the duplicate policy. Uncheck any rows you want to skip before importing.",
    "Loans": "Select movies and enter a borrower to check them out. Select active loans to check them in.",
    "Preferences": "Select a category, change its options and confirm to save. Cancel leaves the previous settings in place.",
}


def show_context_help(dialog: tk.Toplevel, topic: str) -> str:
    from tkinter import messagebox

    messagebox.showinfo(
        local(dialog, "Help") + " · " + local(dialog, topic),
        local(dialog, _TOPICS[topic]),
        parent=dialog,
    )
    return "break"


def bind_context_help(dialog: tk.Toplevel) -> None:
    """Keep local dialog shortcuts and use the translated title for contextual help."""
    if dialog.bind("<F1>"):
        return
    title = dialog.title().split(" — ", 1)[0]
    for topic in _TOPICS:
        if title in (topic, local(dialog, topic)):

            def show(event: tk.Event, topic: str = topic) -> str:
                return show_context_help(dialog, topic)

            dialog.bind("<F1>", show)
            return


def make_modal(dialog: tk.Toplevel, *, focus: tk.Widget | None = None) -> None:
    """Wait for a child window to become viewable before taking the Tk grab."""
    bind_context_help(dialog)
    dialog.update_idletasks()
    dialog.wait_visibility()
    if focus is not None:
        focus.focus_set()
    dialog.grab_set()


def translate_choices(
    owner: tk.Misc, box: ttk.Combobox, variable: tk.StringVar | None = None
) -> ttk.Combobox:
    """Show fixed choices in the interface language. Code still reads the English names.

    *variable* is the variable of the box, which keeps its English value.
    """
    names = tuple(map(str, box["values"]))
    captions = tuple(local(owner, name) for name in names)
    if captions == names:
        return box
    chosen = variable or tk.StringVar(box, value=box.get())
    shown = tk.StringVar(box)
    to_caption = dict(zip(names, captions))
    to_name = dict(zip(captions, names))

    def show(*_args: str) -> None:
        caption = to_caption.get(chosen.get(), chosen.get())
        if shown.get() != caption:
            shown.set(caption)

    def choose(*_args: str) -> None:
        name = to_name.get(shown.get(), shown.get())
        if chosen.get() != name:
            chosen.set(name)

    show()
    trace = chosen.trace_add("write", show)
    box.bind("<Destroy>", lambda _event: chosen.trace_remove("write", trace), add="+")
    shown.trace_add("write", choose)
    width = min(24, max(map(len, captions)))
    box.configure(textvariable=shown, values=captions, width=max(int(box["width"]), width))
    box.get = chosen.get  # type: ignore[method-assign]
    box.set = chosen.set  # type: ignore[method-assign]
    box.shown_choice = shown  # type: ignore[attr-defined]
    return box


def _tk_photo(image: Image.Image, *, master: tk.Misc) -> ImageTk.PhotoImage | tk.PhotoImage:
    """Use Tk's PNG decoder when Pillow's native Tk bridge cannot load."""
    try:
        return ImageTk.PhotoImage(image, master=master)
    except (ImportError, TypeError):
        data = io.BytesIO()
        image.convert("RGBA").save(data, format="PNG")
        return tk.PhotoImage(data=data.getvalue(), format="png", master=master)


def movie_web_url(movie: Movie) -> str:
    """Return a browser-safe HTTP(S) URL from a movie record."""
    url = movie.url.strip()
    if not url:
        raise ValueError("the selected movie has no URL")
    parsed = urlparse(url)
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("movie URL must be an absolute HTTP or HTTPS URL")
    return url


BUNDLED_SCRIPTS = Path(__file__).with_name("assets") / "amc-extras" / "Scripts"


def scrollable_settings(dialog: tk.Toplevel) -> ttk.Frame:
    """Keep the output actions visible on small screens and at high scaling."""
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(0, weight=1)
    canvas = tk.Canvas(dialog, highlightthickness=0)
    canvas.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
    horizontal = ttk.Scrollbar(dialog, orient="horizontal", command=canvas.xview)
    canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    body = ttk.Frame(canvas)
    item = canvas.create_window(0, 0, anchor="nw", window=body)

    def resize(event: tk.Event) -> None:
        width, height = body.winfo_reqwidth(), body.winfo_reqheight()
        canvas.configure(
            width=min(width, dialog.winfo_screenwidth() - 96),
            height=min(height, dialog.winfo_screenheight() - 180),
        )
        canvas.itemconfigure(
            item, width=max(width, canvas.winfo_width()), height=max(height, canvas.winfo_height())
        )
        canvas.configure(scrollregion=canvas.bbox(item))
        if height > canvas.winfo_height():
            vertical.grid(row=0, column=1, sticky="ns")
        else:
            vertical.grid_remove()
        if width > canvas.winfo_width():
            horizontal.grid(row=1, column=0, sticky="ew")
        else:
            horizontal.grid_remove()

    def reveal(event: tk.Event) -> None:
        widget = event.widget
        if not str(widget).startswith(str(body) + "."):
            return
        for start, size, extent, total, offset, move in (
            (
                widget.winfo_rootx() - body.winfo_rootx(),
                widget.winfo_width(),
                canvas.winfo_width(),
                body.winfo_width(),
                canvas.canvasx(0),
                canvas.xview_moveto,
            ),
            (
                widget.winfo_rooty() - body.winfo_rooty(),
                widget.winfo_height(),
                canvas.winfo_height(),
                body.winfo_height(),
                canvas.canvasy(0),
                canvas.yview_moveto,
            ),
        ):
            if total > extent and (start < offset or start + size > offset + extent):
                move(max(0, start - (extent - size) // 2) / total)

    body.bind("<Configure>", resize)
    canvas.bind("<Configure>", resize)
    dialog.bind("<FocusIn>", reveal, add="+")
    return body
