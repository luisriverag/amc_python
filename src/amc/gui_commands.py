"""Commands shared by the desktop workspace, menus and preview pane."""

from __future__ import annotations

import sqlite3
import sys
import tkinter as tk
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
from tkinter import messagebox
from typing import TYPE_CHECKING

from PIL import __version__ as pillow_version

from .gui_common import _SERVICE_ERRORS
from .gui_extras import _ask_linked_file, _open_link_folder
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def component_versions(parent: tk.Toplevel) -> None:
    components = [
        ("Python", sys.version.split()[0]),
        ("Tk", parent.tk.call("package", "provide", "Tk")),
        ("Tcl", parent.tk.call("info", "patchlevel")),
        ("Pillow", pillow_version),
        ("SQLite", sqlite3.sqlite_version),
    ]
    for package in ("tkinterweb", "tkinterdnd2", "defusedxml", "certifi"):
        try:
            components.append((package, version(package)))
        except PackageNotFoundError:
            continue
    messagebox.showinfo(
        local(parent, "Component versions"),
        "\n".join(f"{key}  {value}" for key, value in components),
        parent=parent,
    )


def link_action(window: CatalogWindow, *, browse: bool) -> None:
    try:
        movie = window._single_movie()
        if not browse:
            _open_link_folder(window, movie.url, window)
            return
        if not window.service.is_writable:
            return
        link = _ask_linked_file(window, movie.url, window)
        if not link or link == movie.url:
            return
        if movie.url and not messagebox.askyesno(
            local(window, "Choose Linked File…"),
            local(window, "Replace the existing URL?") + "\n\n" + movie.url + "\n→ " + link,
            parent=window,
        ):
            return
        if window.service.catalog.get(movie.number) != movie:
            raise ValueError("The movie changed. Review the files again.")
        window.service.replace(movie.number, replace(movie, url=link))
        window.refresh(reveal=movie.number)
        window._report_catalog_action("Movie saved. Undo reverses this change.")
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(window, "URL"), local_error(window, error), parent=window)


def get_information(window: CatalogWindow) -> None:
    """Start a selected-movie lookup, creating a record first when needed."""
    if window.selected_movies():
        window.run_catalog_script()
    elif window.service.is_writable:
        window.add(get_information=True)


def display_html(window: CatalogWindow) -> None:
    window.layout.set("HTML")
    window._layout_changed()


def preview_menu(window: CatalogWindow) -> None:
    menu = tk.Menu(window, tearoff=False)
    menu.add_command(
        label=local(window, "Edit Preview Template…"),
        command=lambda: window.edit_html_template(current=True),
    )
    menu.add_command(
        label=local(window, "Choose HTML Preview Template..."),
        command=window.choose_html_preview_template,
    )
    menu.add_command(
        label=local(window, "Use Built-in Movie Card"), command=window.use_builtin_html_template
    )

    def popup(event: tk.Event) -> str:
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    window.html_view.html.bind("<Button-3>", popup)
