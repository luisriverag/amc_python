"""Movie copies, relative artwork and explicit Windows AMC 4.2 interchange."""

from __future__ import annotations

import ctypes as c
import hashlib
from dataclasses import replace
from pathlib import Path, PureWindowsPath
from tkinter import messagebox
from typing import TYPE_CHECKING

from .custom_fields import editable_custom_fields
from .gui_common import _SERVICE_ERRORS, _copy_windows_bytes
from .import_pictures import move_links
from .model import Movie
from .native import CLIPBOARD_LIMIT, decode_clipboard_movie, encode_clipboard_movie
from .supplementary import copy_extras, supplementary_rows
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def expand_links(movie: Movie, folder: Path, *, standalone: bool = False) -> Movie:
    """Anchor linked pictures at the source, preserving embedded file suffixes."""

    def absolute(name: str) -> str:
        if not name or Path(name).is_absolute() or PureWindowsPath(name).drive:
            return name
        return str(folder / name.replace("\\", "/"))

    movie = move_links(movie, absolute)
    extras = dict(movie.extras)
    if standalone:
        extras["native_supplementary_records"] = copy_extras(
            movie, range(len(supplementary_rows(movie)))
        )
        # Standalone AMC records hold all Extras in the native list above.
        extras.pop("xml_movie_sections", None)
    return replace(
        movie,
        picture=movie.picture if extras.get("native_picture_base64") else absolute(movie.picture),
        extras=extras,
    )


def _read_windows_bytes(hwnd: int, fmt: int) -> bytes:
    library = getattr(c, "windll", None)
    if library is None:
        return b""
    kernel, user = library.kernel32, library.user32
    user.OpenClipboard.argtypes = [c.c_void_p]
    user.GetClipboardData.argtypes = [c.c_uint]
    user.GetClipboardData.restype = c.c_void_p
    kernel.GlobalSize.argtypes = [c.c_void_p]
    kernel.GlobalSize.restype = c.c_size_t
    kernel.GlobalLock.argtypes = [c.c_void_p]
    kernel.GlobalLock.restype = c.c_void_p
    kernel.GlobalUnlock.argtypes = [c.c_void_p]
    if not user.OpenClipboard(hwnd):
        return b""
    try:
        handle = user.GetClipboardData(fmt)
        size = kernel.GlobalSize(handle) if handle else 0
        if not 0 < size <= CLIPBOARD_LIMIT:
            return b""
        address = kernel.GlobalLock(handle)
        if not address:
            return b""
        try:
            return c.string_at(address, size)
        finally:
            kernel.GlobalUnlock(handle)
    finally:
        user.CloseClipboard()


def exchange(window: CatalogWindow, *, copy: bool) -> None:
    from .review import paste_fields_window

    label = local(window, "Copy for AMC 4.2" if copy else "Paste from AMC 4.2")
    try:
        library = getattr(c, "windll", None)
        if library is None:
            return
        register = library.user32.RegisterClipboardFormatW
        register.argtypes = [c.c_wchar_p]
        register.restype = c.c_uint
        fmt = register("MOVIE_AMC42")
        hwnd = window.winfo_toplevel().winfo_id()
        if fmt and copy:
            movie = window._single_movie()
            fields = {
                item.tag: item.value
                for item in editable_custom_fields(movie, window.service.catalog.metadata)
            }
            data = encode_clipboard_movie(
                expand_links(movie, window.path.resolve().parent, standalone=True), fields, "mbcs"
            )
            if _copy_windows_bytes(hwnd, fmt, data):
                # A local round trip can keep relative links and lossless text.
                # Never trust a path taken from an external clipboard record.
                window._published_movie = (
                    hashlib.sha256(data).digest()
                    if window._clipboard == [movie]
                    and window._clipboard_dir == window.path.resolve().parent
                    and window._copied_custom == fields
                    else None
                )
                window._report_catalog_action("Movie copied.")
                return
        elif fmt and window.service.is_writable and window.selected_movies():
            data = _read_windows_bytes(hwnd, fmt)
            if data:
                if window._published_movie == hashlib.sha256(data).digest():
                    paste_fields_window(window, private=True)
                else:
                    paste_fields_window(window, external=decode_clipboard_movie(data, "mbcs"))
                return
        messagebox.showerror(
            label, local(window, "AMC movie clipboard unavailable."), parent=window
        )
    except _SERVICE_ERRORS as error:
        messagebox.showerror(label, local_error(window, error), parent=window)
