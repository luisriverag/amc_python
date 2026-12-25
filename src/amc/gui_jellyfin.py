"""Ask for the Jellyfin server and import its movies through the review."""

from __future__ import annotations

import functools
import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .catalog import Catalog
from .dialog_keys import ask_before_close
from .export_settings import find_setting, make_setting, with_setting
from .gui_common import _SERVICE_ERRORS, make_modal
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_WIDTH = 420


def import_jellyfin(self: CatalogWindow) -> None:
    """Read the movies of a Jellyfin server and show the review."""
    JellyfinDialog(self)


class JellyfinDialog:
    """The address, the key and the pictures. Only the address is remembered."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        last = find_setting(window._preferences.export_settings, "jellyfin", "")
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(local(window, "Jellyfin"))
        dialog.transient(window.winfo_toplevel())
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text=local(window, "HTTPS address of your trusted server")).grid(
            row=0, column=0, sticky="w"
        )
        self.server = ttk.Entry(body, width=38)
        self.server.insert(0, dict(last.values).get("server", "") if last else "")
        self.server.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(body, text=local(window, "API key")).grid(row=1, column=0, sticky="w")
        self.token = ttk.Entry(body, width=38, show="*")
        self.token.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.pictures = tk.BooleanVar(dialog, value=False)
        ttk.Checkbutton(
            body, text=local(window, "Also get the posters"), variable=self.pictures
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=3)
        ttk.Label(
            body,
            text=local(
                window,
                "The key is sent only to this address and is not saved. Nothing on the server "
                "changes. You see the movies before the import.",
            ),
            wraplength=_WIDTH,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons,
            text=local(window, "Cancel"),
            command=lambda: dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW")),
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            buttons, text=local(window, "Continue"), default="active", command=self.accept
        ).pack(side="left")
        ask_before_close(window, dialog)
        make_modal(dialog, focus=self.token if self.server.get() else self.server)

    def accept(self) -> None:
        from .connectors import check_server, jellyfin_movies
        from .review import run_scan

        window, server = self.window, self.server.get().strip()
        token, pictures = self.token.get().strip(), self.pictures.get()
        try:
            check_server(server, token)
        except ValueError as error:
            messagebox.showerror(
                local(window, "Jellyfin"), local_error(self.dialog, error), parent=self.dialog
            )
            return
        window._preferences = replace(
            window._preferences,
            export_settings=with_setting(
                window._preferences.export_settings,
                make_setting("jellyfin", "", {"server": server}),
            ),
        )
        window._save_preferences()
        self.dialog.destroy()
        run_scan(
            window,
            local(window, "Jellyfin"),
            lambda cancel, progress: jellyfin_movies(
                server, token, cancel, pictures=pictures, progress=progress
            ),
            functools.partial(_show, window),
        )


def _show(window: CatalogWindow, incoming: Catalog) -> None:
    try:
        window._show_import_preview(window.service.for_review(incoming))
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(window, "Jellyfin"), local_error(window, error), parent=window)
