"""Look up the selected movie on a website, and edit the list of addresses."""

from __future__ import annotations

import functools
import tkinter as tk
import webbrowser
from dataclasses import replace
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .dialog_keys import ask_before_close
from .gui_common import make_modal
from .search_sites import (
    DEFAULT_SITES,
    SearchSite,
    check_site,
    check_sites,
    fill_address,
    tag_choices,
)
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def add_site_menu(self: CatalogWindow, parent: tk.Menu) -> None:
    """Add a menu of websites. It is filled when it opens."""
    menu = tk.Menu(parent, tearoff=False)
    menu.configure(postcommand=lambda: self._fill_site_menu(menu))
    parent.add_cascade(label="Search on the Web", menu=menu)


def _fill_site_menu(self: CatalogWindow, menu: tk.Menu) -> None:
    menu.delete(0, "end")
    single = len(self.selected_movies()) == 1
    for site in self._preferences.search_sites:
        if site.separator:
            menu.add_separator()
        else:
            menu.add_command(
                label=site.name,
                state="normal" if single else "disabled",
                command=functools.partial(self.search_site, site),
            )
    if self._preferences.search_sites:
        menu.add_separator()
    menu.add_command(label=local(self, "Edit Search Addresses..."), command=self.edit_search_sites)


def search_site(self: CatalogWindow, site: SearchSite) -> None:
    movie = self.selected()
    if movie is None:
        return
    try:
        if not webbrowser.open(fill_address(site, movie, self.service.catalog.metadata)):
            raise OSError(local(self, "No web browser opened the address."))
    except (OSError, ValueError, webbrowser.Error) as error:
        messagebox.showerror(
            local(self, "Search on the Web"), local_error(self, error), parent=self
        )


def edit_search_sites(self: CatalogWindow) -> None:
    SearchSitesDialog(self)


class SearchSitesDialog:
    """Add, change, remove and order the addresses. Nothing is saved before Save."""

    def __init__(self, window: CatalogWindow, *, parent: ttk.Frame | None = None) -> None:
        self.window = window
        self.sites = list(window._preferences.search_sites)
        self.dialog: tk.Toplevel | ttk.Frame = parent if parent is not None else tk.Toplevel(window)
        if isinstance(self.dialog, tk.Toplevel):
            self.dialog.title(self.say("Search Addresses"))
            self.dialog.transient(window.winfo_toplevel())
            self.dialog.geometry("720x460")
            self.dialog.minsize(560, 380)
        self.name = tk.StringVar(self.dialog)
        self.address = tk.StringVar(self.dialog)
        self._loading = False
        self._build_actions()
        self._build_form()
        self._build_table()
        for variable in (self.name, self.address):
            variable.trace_add("write", lambda *_args: self.change())
        self.fill(0)
        if isinstance(self.dialog, tk.Toplevel):
            ask_before_close(window, self.dialog, lambda: list(self.sites))
            make_modal(self.dialog, focus=self.table)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_actions(self) -> None:
        actions = ttk.Frame(self.dialog, padding=(12, 6, 12, 12))
        actions.pack(side="bottom", fill="x")
        ttk.Button(actions, text=self.say("Use the standard list"), command=self.reset).pack(
            side="left"
        )
        if not isinstance(self.dialog, tk.Toplevel):
            return
        ttk.Button(actions, text=self.say("Save"), command=self.save).pack(side="right")
        ttk.Button(actions, text=self.say("Cancel"), command=self.dialog.destroy).pack(
            side="right", padx=4
        )

    def _build_form(self) -> None:
        form = ttk.Frame(self.dialog, padding=(12, 6))
        form.pack(side="bottom", fill="x")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text=self.say("Name")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.name_entry = ttk.Entry(form, textvariable=self.name)
        self.name_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=2)
        ttk.Label(form, text=self.say("Address")).grid(row=1, column=0, sticky="w", padx=(0, 8))
        self.address_entry = ttk.Entry(form, textvariable=self.address)
        self.address_entry.grid(row=1, column=1, sticky="ew", pady=2)
        choices = tag_choices(self.window.service.catalog.metadata)
        self.tags = {f"{self.say(name)}   {tag}": tag for name, tag in choices}
        self.tag_list = ttk.Combobox(form, values=list(self.tags), state="readonly", width=26)
        self.tag_list.set(self.say("Insert field"))
        self.tag_list.bind("<<ComboboxSelected>>", self.insert_tag)
        self.tag_list.grid(row=1, column=2, padx=(4, 0))
        self.preview = ttk.Label(
            form, wraplength=520 if isinstance(self.dialog, ttk.Frame) else 660
        )
        self.preview.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(
            form,
            text=self.say("A name that starts with a dash (-) is a line in the menu."),
            wraplength=660,
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _build_table(self) -> None:
        frame = ttk.Frame(self.dialog, padding=(12, 12, 12, 0))
        frame.pack(fill="both", expand=True)
        buttons = ttk.Frame(frame)
        buttons.pack(side="right", fill="y", padx=(8, 0))
        for text, command in (
            ("Add", self.add),
            ("Remove", self.remove),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
        ):
            ttk.Button(buttons, text=self.say(text), command=command).pack(fill="x", pady=(0, 4))
        self.table = ttk.Treeview(
            frame, columns=("name", "address"), show="headings", selectmode="browse", height=8
        )
        for column, text, width in (("name", "Name", 150), ("address", "Address", 400)):
            self.table.heading(column, text=self.say(text))
            if column == "address" and isinstance(self.dialog, ttk.Frame):
                width = 270
            self.table.column(column, width=width, stretch=column == "address")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self.show())
        self.table.bind("<Delete>", lambda _event: self.remove())

    def index(self) -> int | None:
        chosen = self.table.selection()
        return int(chosen[0]) if chosen else None

    def fill(self, select: int) -> None:
        self.table.delete(*self.table.get_children())
        for index, site in enumerate(self.sites):
            self.table.insert("", "end", iid=str(index), values=(site.name, site.address))
        if self.sites:
            row = str(max(0, min(select, len(self.sites) - 1)))
            self.table.selection_set(row)
            self.table.focus(row)
            self.table.see(row)
        self.show()

    def show(self) -> None:
        """Show the chosen site in the form."""
        index = self.index()
        site = self.sites[index] if index is not None else SearchSite("")
        self._loading = True
        self.name.set(site.name)
        self.address.set(site.address)
        self._loading = False
        for widget in (self.name_entry, self.address_entry):
            widget.state(["disabled" if index is None else "!disabled"])
        self.tag_list.configure(state="disabled" if index is None else "readonly")
        self.show_preview()

    def show_preview(self) -> None:
        index = self.index()
        text = ""
        if index is not None and not self.sites[index].separator:
            movie = self.window.selected()
            metadata = self.window.service.catalog.metadata
            try:
                site = check_site(self.sites[index])
                if movie is not None:
                    text = f"{self.say('Selected movie:')} {fill_address(site, movie, metadata)}"
            except ValueError as error:
                text = local_error(self.window, error)
        self.preview.configure(text=text if len(text) <= 240 else text[:239] + "…")

    def change(self) -> None:
        index = self.index()
        if self._loading or index is None:
            return
        site = SearchSite(self.name.get(), self.address.get())
        self.sites[index] = site
        self.table.item(str(index), values=(site.name, site.address))
        self.show_preview()

    def insert_tag(self, _event: tk.Event) -> None:
        tag = self.tags[self.tag_list.get()]
        self.tag_list.set(self.say("Insert field"))
        self.address_entry.insert("insert", tag)
        self.address_entry.focus_set()

    def add(self) -> None:
        index = self.index()
        place = len(self.sites) if index is None else index
        self.sites.insert(place, SearchSite("", "https://"))
        self.fill(place)
        self.name_entry.focus_set()

    def remove(self) -> None:
        index = self.index()
        if index is not None:
            del self.sites[index]
            self.fill(index)

    def move(self, step: int) -> None:
        index = self.index()
        if index is not None and 0 <= index + step < len(self.sites):
            self.sites.insert(index + step, self.sites.pop(index))
            self.fill(index + step)

    def reset(self) -> None:
        self.sites = list(DEFAULT_SITES)
        self.fill(0)

    def save(self) -> None:
        try:
            sites = check_sites(self.sites)
        except ValueError as error:
            messagebox.showerror(
                self.say("Search Addresses"), local_error(self.dialog, error), parent=self.dialog
            )
            return
        self.window._preferences = replace(self.window._preferences, search_sites=sites)
        self.window._save_preferences()
        self.dialog.destroy()
