"""Classic AMC presentation. Keep the normal toolbar commands and column profile intact."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from functools import partial
from tkinter import ttk
from typing import TYPE_CHECKING

from .translations import local
from .updates import GUIDE_URL

if TYPE_CHECKING:
    from .gui import CatalogWindow


class ClassicBar:
    """Place actual command buttons in one row. Overflow uses their live state."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = w = window
        self.frame = w.file_toolbar
        self.separators = [ttk.Separator(self.frame, orient="vertical") for _ in range(7)]
        self.hidden: list[ttk.Button] = []
        self.more = ttk.Menubutton(self.frame, text=local(w, "More"), width=-3)
        self.menu = tk.Menu(self.more, tearoff=False, postcommand=self.populate)
        self.more.configure(menu=self.menu)
        self.frame.bind("<Configure>", self.arrange)
        self.buttons = {k: b for group in w._toolbar_controls.values() for k, b in group.items()}
        for name, callback in (
            ("New Catalog", w.new_catalog),
            ("Find", w.focus_search),
            ("Random Movie", w.select_random_movie),
            ("Display extras", self.extras),
            ("Sort by", w._sort_movies_dialog),
            ("Group by", w.open_group_options),
            ("Grid", lambda: self.layout("Table")),
            ("Thumbnails", lambda: self.layout("Thumbnails")),
            ("Loans", w.manage_loans),
            ("User Guide", lambda: webbrowser.open(GUIDE_URL)),
            ("Export Artwork", w.export_artwork),
            ("Copy Picture", w.copy_picture),
            ("Paste Picture", w.paste_picture),
        ):
            self.buttons[name] = w._toolbar_button(self.frame, name, callback)
        # Font coverage for a down triangle varies between Windows and X11.
        size = max(3, round(w.winfo_fpixels("3p")))
        self.triangle = tk.PhotoImage(master=w, width=2 * size - 1, height=size)
        # PhotoImage cannot parse Windows system colors such as SystemWindowText.
        color = ttk.Style(w).lookup("TButton", "foreground") or "black"
        ink = "#" + "".join(f"{channel // 257:02x}" for channel in w.winfo_rgb(color))
        for y in range(size):
            self.triangle.put(ink, to=(y, y, 2 * size - 1 - y, y + 1))
        self.arrows = {}
        self.split: dict[ttk.Button, ttk.Button] = {}
        for name in ("Open", "Get Information"):
            arrow = ttk.Button(
                self.frame,
                image=self.triangle,
                style="AMC.TButton",
                command=partial(self.popup, name),
            )
            self.arrows[name] = arrow
            self.split[self.buttons[name]] = arrow
            arrow.configure(
                text="Recent Catalogs" if name == "Open" else "Get Information", compound="image"
            )
            self.buttons[name].bind("<Alt-Down>", partial(self.popup, name))
        for button in self.buttons.values():
            button.configure(width=-2, style="AMC.TButton")
        for button in (*self.buttons.values(), *self.arrows.values()):
            for sequence in ("<Enter>", "<FocusIn>"):
                button.bind(sequence, self.hint, add="+")
            for sequence in ("<Leave>", "<FocusOut>"):
                button.bind(sequence, self.clear, add="+")
        self.arrange()

    def layout(self, name: str) -> None:
        self.window.layout.set(name)
        self.window._layout_changed()

    def extras(self) -> None:
        menus = self.window.classic_menus
        if menus:
            menus.movie_menu.invoke(local(self.window, "Display extras"))

    def popup(self, name: str, event: tk.Event | None = None) -> str:
        w = self.window
        if w.classic_menus:
            menu = w.recent_catalog_menu if name == "Open" else w.classic_menus.lookup_menu
            anchor = self.arrows[name]
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        return "break"

    def update_state(self) -> None:
        w = self.window
        for label in ("Export Artwork", "Copy Picture", "Paste Picture"):
            entries = w._menu_entries.get(label)
            if entries:
                menu, index = entries[0]
                self.buttons[label].configure(state=menu.entrycget(index, "state"))
        self.arrows["Get Information"].configure(
            state=self.buttons["Get Information"].cget("state")
        )

    def groups(self) -> list[list[ttk.Button]]:
        w = self.window
        custom = dict(w._preferences.toolbar_commands)
        result = []
        for area, visible, groups in (
            (
                "File",
                w.show_file_toolbar,
                (("New Catalog", "Open", "Save", "Print Preview", "Export"),),
            ),
            (
                "Movie",
                w.show_movie_toolbar,
                (
                    ("Add", "Remove", "Find", "Random Movie", "Show Picture", "Display extras"),
                    ("Copy Movies", "Paste Movies"),
                    ("Get Information",),
                    ("Sort by", "Group by", "Stretch List", "Grid", "Thumbnails", "HTML"),
                    ("Custom Field Definitions", "Loans", "Stats", "Preferences"),
                    ("User Guide",),
                ),
            ),
            (
                "Picture",
                w.show_picture_toolbar,
                (
                    (
                        "Set Pictures",
                        "Export Artwork",
                        "Copy Picture",
                        "Paste Picture",
                        "Clear Pictures",
                        "Undock Picture",
                    ),
                ),
            ),
        ):
            if not visible.get():
                continue
            for names in (custom[area],) if area in custom else groups:
                if names:
                    result.append([self.buttons[n] for n in names if n in self.buttons])
        return result

    def hint(self, event: tk.Event) -> None:
        self.window.status.configure(text=event.widget.cget("text"))

    def clear(self, event: tk.Event) -> None:
        self.window._update_counts()

    def populate(self) -> None:
        self.menu.delete(0, "end")
        for button in self.hidden:
            self.menu.add_command(
                label=button.cget("text"),
                command=button.invoke,
                state="disabled" if button.instate(["disabled"]) else "normal",
            )

    def arrange(self, event: tk.Event | None = None) -> None:
        w = self.window
        self.hidden.clear()
        for separator in self.separators:
            separator.place_forget()
        for button in (*self.buttons.values(), *self.arrows.values()):
            button.place_forget()
        groups = self.groups()
        gap = max(4, round(w.winfo_fpixels("5p")))
        height = max(
            self.more.winfo_reqheight(), *(b.winfo_reqheight() for b in self.buttons.values())
        )

        def size(button: ttk.Button) -> int:
            arrow = self.split.get(button)
            return button.winfo_reqwidth() + (arrow.winfo_reqwidth() if arrow else 0) + 1

        limit = self.frame.winfo_width()
        if sum(size(b) for g in groups for b in g) + gap * (len(groups) - 1) > limit:
            limit -= self.more.winfo_reqwidth() + 1
        x = 0
        for index, group in enumerate(groups):
            for i, control in enumerate(group):
                width = size(control)
                divider = gap if index and not i else 0
                if self.hidden or x + divider + width > limit:
                    self.hidden.append(control)
                    continue
                if divider:
                    self.separators[index - 1].place(x=x + gap // 2, y=2, height=height - 4)
                    x += gap
                control.place(x=x, y=0, height=height)
                arrow = self.split.get(control)
                if arrow:
                    arrow.place(x=x + control.winfo_reqwidth(), y=0, height=height)
                x += width
        if self.hidden:
            self.more.place(relx=1, anchor="ne", y=0)
        else:
            self.more.place_forget()
        self.frame.configure(height=height)
        if x or self.hidden:
            if not self.frame.winfo_manager():
                self.frame.pack(before=w.catalog_panes, fill="x", pady=(0, 4))
        else:
            self.frame.pack_forget()


def restore_split(window: CatalogWindow) -> None:
    panes = window.catalog_panes
    if window._classic_ratio and len(panes.panes()) == 2 and panes.winfo_width() > 1:
        ratio = window._classic_ratio
        window._classic_ratio = 0
        panes.sashpos(0, round(panes.winfo_width() * ratio / 1000))
        window._keep_results_visible()


def counts(window: CatalogWindow) -> str:
    row = window.table.focus()
    selected = window.table.selection()
    current = row if row in selected else next(iter(selected), "")
    window.classic_current.configure(text=f"#{current}" if current else "—")
    window.classic_selected.configure(text=f"{local(window, 'Selected')}  {len(selected)}")
    window.classic_checked.configure(text=f"{local(window, 'Checked')}  {window._checked_count}")
    return f"{local(window, 'Movies')}  {len(window.table.get_children())} / {len(window.service.catalog)}"


def choose(window: CatalogWindow) -> None:
    """Preview the startup preset without rebuilding a live catalog or disturbing drafts."""
    from .gui_common import make_modal

    panel = tk.Toplevel(window)
    panel.title(local(window, "Classic AMC"))
    panel.transient(window.winfo_toplevel())
    body = ttk.Frame(panel, padding=12)
    body.pack(fill="both", expand=True)
    enabled = tk.BooleanVar(panel, window._preferences.options.classic_amc)
    example = ttk.Frame(body, padding=5, relief="sunken")
    example.pack(fill="x", pady=(0, 8))
    for label, row, column, span in (
        ("Movies", 0, 0, 1),
        ("Picture", 1, 0, 1),
        ("Movie details", 0, 1, 2),
        ("Extras", 0, 2, 2),
    ):
        ttk.Label(
            example, text=local(window, label), relief="ridge", padding=(12, 15), anchor="center"
        ).grid(row=row, column=column, rowspan=span, sticky="nsew", padx=1, pady=1)
    example.columnconfigure(1, weight=1)
    switch = ttk.Checkbutton(
        body, text=local(window, "Classic AMC (restart required)"), variable=enabled
    )
    switch.pack(anchor="w")
    ttk.Label(
        body,
        wraplength=390,
        text=local(
            window,
            "Use compact tools, a fitted cover and an inline editor. Clear this option to return to your usual layout.",
        ),
    ).pack(fill="x", pady=6)

    def accept() -> None:
        window._set_options(classic_amc=enabled.get())
        panel.destroy()

    ttk.Button(body, text=local(window, "Save"), command=accept).pack(side="right")
    ttk.Button(body, text=local(window, "Cancel"), command=panel.destroy).pack(side="right", padx=5)
    panel.bind("<Escape>", lambda event: panel.destroy())
    panel.bind("<Return>", lambda event: accept())
    make_modal(panel, focus=switch)
