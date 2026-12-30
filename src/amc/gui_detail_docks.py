"""AMC's picture dock under the list and the collapsible right Extras pane."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from PIL import Image, ImageTk

from .gui_common import _tk_photo
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


class Cover(ttk.Label):
    """Fit the selected cover using its decoded thumbnail, even while resizing."""

    def __init__(self, window: CatalogWindow) -> None:
        super().__init__(
            window.catalog_panes if window.classic else window.details_frame,
            text=local(window, "No poster assigned"),
            anchor="center",
        )
        self.source: Image.Image | None = None
        self.fitted: tk.PhotoImage | ImageTk.PhotoImage | None = None
        self.bind("<Configure>", self.fit)
        self.slot = ttk.Frame(window.table.master)
        self.slot.master.bind("<Configure>", self.resize_slot, add="+")

    def resize_slot(self, event: tk.Event) -> None:
        # Keep headings and movie rows available even in a short window.
        self.slot.configure(height=min(424, event.height * 2 // 5))

    def fit(self, event: tk.Event | None = None) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        if self.source is None:
            self.configure(
                wraplength=max(32, width - 8) if self.winfo_manager() == "place" else 260
            )
            return
        if self.winfo_manager() == "pack" and self.pack_info()["fill"] == "y":
            # The packed label's width comes from the photo itself.
            width = self.source.width + 4
        if width <= 4 or height <= 4:
            return
        if self.source.width <= width - 4 and self.source.height <= height - 4:
            if self.fitted and self.source.size == (self.fitted.width(), self.fitted.height()):
                return
        photo = self.source.copy()
        photo.thumbnail((width - 4, height - 4), Image.Resampling.LANCZOS)
        if self.fitted and photo.size == (self.fitted.width(), self.fitted.height()):
            return
        self.fitted = _tk_photo(photo, master=self)
        self.configure(image=self.fitted)

    def hide(self) -> None:
        self.place_forget()
        self.pack_forget()
        self.slot.grid_remove()

    def under_list(self) -> None:
        self.slot.configure(height=min(424, self.slot.master.winfo_height() * 2 // 5))
        self.slot.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(4, 0))
        self.place(in_=self.slot, relwidth=1, relheight=1)
        self.tkraise()


class ExtrasDock:
    """Move one set of controls between the notebook and side dock."""

    def __init__(self, window: CatalogWindow, content: ttk.Frame) -> None:
        self.window = window
        self.visible = tk.BooleanVar(window, window._preferences.options.classic_extras)
        self.content = content
        self.tabs = window.details_tabs
        self.caption = local(window, "Extras")
        self.frame = ttk.LabelFrame(window.details_frame, text=self.caption, padding=3)
        self.frame.pack_propagate(False)
        window.details_frame.bind("<Configure>", self.arrange, add="+")

    def toggle(self) -> None:
        self.window._set_options(classic_extras=self.visible.get())
        self.arrange()
        if self.visible.get() and not self.frame.winfo_manager():
            self.tabs.select(self.content)

    def arrange(self, event: tk.Event | None = None) -> None:
        if not self.visible.get():
            if self.frame.winfo_manager():
                self.content.pack_forget()
                self.frame.pack_forget()
            if str(self.content) in self.tabs.tabs():
                self.tabs.forget(self.content)
            return
        if not self.frame.winfo_manager() and str(self.content) not in self.tabs.tabs():
            self.tabs.add(self.content, text=self.caption)
        width = self.frame.master.winfo_width()
        # Leave at least 440 pixels for the editor even on a 1024-wide desktop.
        roomy = width >= 690 and self.frame.master.winfo_height() >= 300
        if roomy and self.tabs.winfo_manager():
            self.frame.configure(width=min(360, width // 3))
            if not self.frame.winfo_manager():
                if self.tabs.select() == str(self.content):
                    self.tabs.select(0)
                self.tabs.forget(self.content)
                self.frame.pack(side="right", fill="y", before=self.tabs, padx=(6, 0))
                self.content.pack(in_=self.frame, fill="both", expand=True)
                self.content.tkraise()
        elif self.frame.winfo_manager():
            self.content.pack_forget()
            self.frame.pack_forget()
            self.tabs.add(self.content, text=self.caption)


class Overview(ttk.Frame):
    """Selectable, read-only field summary with an explicit edit command."""

    def __init__(self, window: CatalogWindow) -> None:
        super().__init__(window.details_tabs)
        bar = ttk.Frame(self, padding=(6, 3))
        bar.pack(fill="x")
        self.edit = ttk.Button(bar, text=local(window, "Edit"), width=-5, command=window.edit)
        self.edit.pack(side="right")
        self.title = ttk.Label(bar, font="TkHeadingFont", width=1)
        self.title.pack(side="left", fill="x", expand=True)
        self.body = tk.Text(
            self,
            height=6,
            width=1,
            wrap="word",
            state="disabled",
            font="TkDefaultFont",
            padx=8,
            pady=4,
            spacing1=5,
            borderwidth=0,
        )
        self.body.tag_configure("caption", font="TkHeadingFont")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.body.yview)
        scroll.pack(side="right", fill="y")
        self.body.configure(yscrollcommand=scroll.set)
        self.body.pack(side="left", fill="both", expand=True)

    def render(self, title: str, lines: list[str], editable: bool) -> None:
        self.title.configure(text=title)
        self.edit.state(["!disabled" if editable else "disabled"])
        for i, line in enumerate(lines):
            label, _, value = line.partition(": ")
            if i:
                self.body.insert("end", "\n")
            self.body.insert("end", label + ": ", "caption")
            self.body.insert("end", value, ())
        self.body.yview_moveto(0)
