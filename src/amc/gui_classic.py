"""Classic AMC presentation. Keep the normal toolbar commands and column profile intact."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


class ClassicBar:
    """Place actual command buttons in one row. Overflow uses their live state."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.frame = window.file_toolbar
        self.separators = [ttk.Separator(self.frame, orient="vertical") for _ in range(2)]
        self.hidden: list[ttk.Button] = []
        self.more = ttk.Menubutton(self.frame, text=local(window, "More"), width=-3)
        self.menu = tk.Menu(self.more, tearoff=False, postcommand=self.populate)
        self.more.configure(menu=self.menu)
        self.frame.bind("<Configure>", self.arrange)
        for group in window._toolbar_controls.values():
            for button in group.values():
                button.configure(width=-2)
                for sequence in ("<Enter>", "<FocusIn>"):
                    button.bind(sequence, self.hint, add="+")
                for sequence in ("<Leave>", "<FocusOut>"):
                    button.bind(sequence, self.clear, add="+")
        self.arrange()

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
        for group in w._toolbar_controls.values():
            for button in group.values():
                button.place_forget()
        x = 0
        height = self.more.winfo_reqheight()
        limit = self.frame.winfo_width() - self.more.winfo_reqwidth() - 3
        for index, (area, enabled) in enumerate(
            (
                ("File", w.show_file_toolbar),
                ("Movie", w.show_movie_toolbar),
                ("Picture", w.show_picture_toolbar),
            )
        ):
            if not enabled.get():
                continue
            if x and index and x + 8 < limit:
                self.separators[index - 1].place(x=x + 3, y=2, height=height - 4)
                x += 8
            for control in w._toolbar_layouts[area][0]:
                if not isinstance(control, ttk.Button):
                    continue
                width = control.winfo_reqwidth()
                if self.hidden or x + width > limit:
                    self.hidden.append(control)
                    continue
                height = max(height, control.winfo_reqheight())
                control.place(x=x, y=0)
                x += width + 2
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
