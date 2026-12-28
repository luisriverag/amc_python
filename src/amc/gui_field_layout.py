"""Position and size custom fields without changing the catalog or rebuilding inputs."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from functools import partial
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import CustomField
from .gui_common import make_modal
from .gui_custom_values import build_custom_field
from .preferences import FieldLayout, FieldPlacement, save_preferences
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui_editor import MovieEditor


class FieldGrid:
    def __init__(self, editor: MovieEditor, group: ttk.LabelFrame, fields: list[CustomField]):
        self.editor = editor
        self.group = group
        self.labels = {field.tag: field.label for field in fields}
        self.default = FieldLayout("", 1, tuple(FieldPlacement(f.tag, f.kind) for f in fields))
        self.current = next((item for item in self.layouts() if not item.name), self.default)
        self.editing = False
        self.floating = False
        self.handles: dict[str, ttk.Frame] = {}
        self.start_bounds: dict[str, tuple[int, int, int, int]] = {}
        self.space = ttk.Frame(group)
        bar = ttk.Frame(group)
        bar.grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        self.arranger = ttk.Button(
            bar, text=local(group, "Arrange fields"), command=lambda: ArrangeFields(self)
        )
        self.arranger.pack(side="left")
        self.free = ttk.Button(bar, text=local(group, "Move and resize"), command=self.begin)
        self.free.pack(side="left", padx=4)
        self.tools = ttk.Frame(bar)
        ttk.Button(self.tools, text=local(group, "Apply"), command=lambda: self.finish(True)).pack(
            side="left"
        )
        ttk.Button(
            self.tools, text=local(group, "Cancel"), command=lambda: self.finish(False)
        ).pack(side="left", padx=4)
        ttk.Label(
            self.tools,
            text=local(group, "Drag a field to move it or its corner to resize."),
            wraplength=280,
        ).pack(side="left")
        self.widgets = {field.tag: build_custom_field(editor, group, field) for field in fields}
        for widget in self.widgets.values():
            if isinstance(widget, tk.Text):
                for event in ("<Configure>", "<KeyRelease>", "<FocusIn>"):
                    widget.bind(event, self.fit_text)
        self.columns = 0
        self.arrange(self.current)
        group.bind("<Configure>", self.resize)

    def layouts(self) -> list[FieldLayout]:
        return [
            layout
            for layout in self.editor.window._preferences.field_layouts
            if layout.matches(self.default)
        ]

    def resize(self, _event: tk.Event) -> None:
        if self.editing:
            return
        columns = self.column_count(self.current)
        if columns != self.columns or self.can_place(self.current) != self.floating:
            self.arrange(self.current)
        else:
            for widget in self.widgets.values():
                if (
                    not self.floating
                    and isinstance(widget, ttk.Label)
                    and isinstance(widget.master, ttk.Frame)
                ):
                    span = int(widget.master.grid_info()["columnspan"])
                    wrap = max(100, self.group.winfo_width() * span // columns - 170)
                    if str(widget.cget("wraplength")) != str(wrap):
                        widget.configure(wraplength=wrap)

    def column_count(self, layout: FieldLayout) -> int:
        # Keep each input usable with long labels and at high display scaling.
        minimum = max(270, round(205 * float(self.group.tk.call("tk", "scaling"))))
        return max(1, min(layout.columns, self.group.winfo_width() // minimum))

    def can_place(self, layout: FieldLayout) -> bool:
        return all(
            f.bounds and f.bounds[0] + f.bounds[2] <= self.group.winfo_width() - 6
            for f in layout.fields
        )

    def begin(self) -> None:
        """Overlay the real inputs so movement never mutates the field contents."""
        self.group.update_idletasks()
        self.editing = True
        self.arranger.pack_forget()
        self.free.pack_forget()
        self.tools.pack(side="left")
        self.original = self.current
        top = min(w.master.winfo_y() for w in self.widgets.values())
        existing = {f.tag: f.bounds for f in self.current.fields if self.floating}
        for tag, w in self.widgets.items():
            frame = w.master
            self.start_bounds[tag] = existing.get(tag) or (
                max(0, frame.winfo_x() - 3),
                max(0, frame.winfo_y() - top),
                max(
                    120,
                    min(
                        self.group.winfo_width() - 8 - max(0, frame.winfo_x() - 3),
                        frame.winfo_width(),
                    ),
                ),
                max(24, min(2048, frame.winfo_height())),
            )
            overlay = ttk.Frame(
                frame, relief="solid", borderwidth=1, cursor="fleur", takefocus=True
            )
            overlay.place(relwidth=1, relheight=1)
            label = ttk.Label(overlay, text=self.labels[tag], anchor="center")
            label.pack(fill="both", expand=True)
            grip = ttk.Sizegrip(overlay)
            grip.place(relx=1, rely=1, anchor="se")
            self.handles[tag] = overlay
            for part in (label, overlay, grip):
                part.bind("<ButtonPress-1>", partial(self.press_field, tag, part is grip))
                part.bind("<B1-Motion>", partial(self.drag_field, tag))
                part.bind("<ButtonRelease-1>", lambda e: "break")
            for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
                overlay.bind("<" + key + ">", partial(self.nudge, tag, dx, dy))
            overlay.bind("<Escape>", lambda e: self.finish(False))
        self.arrange(self.positioned())
        next(iter(self.handles.values())).focus_set()

    def positioned(self) -> FieldLayout:
        fields = tuple(replace(f, bounds=self.start_bounds[f.tag]) for f in self.current.fields)
        return replace(self.current, name="", fields=fields)

    def press_field(self, tag: str, size: bool, event: tk.Event) -> str:
        self.handles[tag].focus_set()
        self.drag_origin = (event.x_root, event.y_root, size, self.start_bounds[tag])
        return "break"

    def drag_field(self, tag: str, event: tk.Event) -> str:
        x, y, size, bounds = self.drag_origin
        return self.change(tag, event.x_root - x, event.y_root - y, size, bounds)

    def nudge(self, tag: str, dx: int, dy: int, event: tk.Event) -> str:
        return self.change(tag, dx, dy, bool(int(event.state) & 1), self.start_bounds[tag])

    def change(
        self, tag: str, dx: int, dy: int, size: bool, bounds: tuple[int, int, int, int]
    ) -> str:
        x, y, w, h = bounds
        limit = min(8192, self.group.winfo_width() - 6)
        if size:
            w = max(120, min(limit - x, w + dx))
            h = max(24, min(2048, h + dy))
        else:
            x = max(0, min(limit - w, x + dx))
            y = max(0, min(30000, y + dy))
        self.start_bounds[tag] = (x, y, w, h)
        self.arrange(self.positioned())
        self.widgets[tag].master.tkraise()
        return "break"

    def finish(self, save: bool) -> str:
        if save and not _store_layout(self, self.editor.dialog, ""):
            return "break"
        self.editing = False
        for overlay in self.handles.values():
            overlay.destroy()
        self.handles.clear()
        self.tools.pack_forget()
        self.arranger.pack(side="left")
        self.free.pack(side="left", padx=4)
        self.arrange(self.current if save else self.original)
        self.free.focus_set()
        return "break"

    def arrange(self, layout: FieldLayout) -> None:
        self.current = layout
        self.columns = self.column_count(layout)
        for i in range(4):
            self.group.columnconfigure(
                i, weight=int(i < self.columns), uniform="field" if i < self.columns else ""
            )
        self.floating = self.editing or self.can_place(layout)
        if self.floating:
            height = 0
            for field in layout.fields:
                assert field.bounds is not None
                x, y, width, h = field.bounds
                widget = self.widgets[field.tag]
                frame = widget.master
                assert isinstance(frame, ttk.Frame)
                frame.grid_forget()
                frame.place(in_=self.space, x=x, y=y, width=width, height=h)
                frame.rowconfigure(0, weight=1)
                widget.grid_configure(sticky="nsew" if isinstance(widget, tk.Text) else "ew")
                height = max(height, y + h)
            self.space.configure(height=height)
            self.space.grid(row=1, column=0, columnspan=self.columns, sticky="ew")
            return
        self.space.grid_forget()
        row = 1
        column = 0
        for field in layout.fields:
            if column and (field.new_row or field.full_width or column == self.columns):
                column = 0
                row += 1
            span = self.columns if field.full_width else 1
            widget = self.widgets[field.tag]
            frame = widget.master
            assert isinstance(frame, ttk.Frame)
            frame.place_forget()
            frame.rowconfigure(0, weight=0)
            frame.grid(row=row, column=column, columnspan=span, sticky="new")
            # Tk tab traversal follows stacking order.
            frame.tkraise()
            if isinstance(widget, ttk.Label):
                widget.configure(
                    wraplength=max(100, self.group.winfo_width() * span // self.columns - 170)
                )
            column += span
            if field.kind != "ftVirtual":
                widget["width"] = field.width or 20
                widget.grid_configure(sticky="w" if field.width else "ew")
            if isinstance(widget, tk.Text):
                widget.configure(height=field.height or 3)
                if not field.height:
                    widget.after_idle(self.fit_box, widget)
        self.editor.section_targets["Custom Fields"] = (self.group, self.first())

    def first(self) -> tk.Widget:
        for field in self.current.fields:
            if field.kind != "ftVirtual":
                return self.widgets[field.tag]
        return self.widgets[self.current.fields[0].tag]

    def fit_text(self, event: tk.Event) -> None:
        if isinstance(event.widget, tk.Text):
            self.fit_box(event.widget)

    def fit_box(self, widget: tk.Text) -> None:
        if not any(self.widgets[f.tag] is widget and not f.height for f in self.current.fields):
            return
        lines = widget.count("1.0", "end-1c", "displaylines")
        height = min(20, 1 + (lines[0] if lines else 0))
        if widget.cget("height") != height:
            widget.configure(height=height)


class ArrangeFields:
    """Preview changes on the original widgets. Cancel restores the starting grid."""

    def __init__(self, grid: FieldGrid) -> None:
        self.grid = grid
        self.original = grid.current
        self.dialog = d = tk.Toplevel(grid.editor.dialog)
        d.transient(grid.editor.dialog)
        d.title(local(d, "Arrange fields"))
        body = ttk.Frame(d, padding=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)
        presets = ttk.Frame(body)
        presets.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(presets, text=local(d, "Layout name")).pack(side="left")
        self.name = ttk.Combobox(presets, width=16)
        self.name.pack(side="left", padx=4, expand=True, fill="x")
        self.names()
        for name, command in (
            ("Load layout", self.load),
            ("Save layout", self.save),
            ("Delete layout", self.delete),
        ):
            ttk.Button(presets, text=local(d, name), command=command).pack(side="left", padx=2)

        panel = ttk.Frame(body)
        panel.grid(row=1, column=0, sticky="nsew")
        self.list = ttk.Treeview(
            panel,
            show="headings",
            columns=("title", "width", "height", "break", "full"),
            height=7,
            selectmode="browse",
        )
        for key, title, width in (
            ("title", "Field", 165),
            ("width", "Width", 85),
            ("height", "Height", 85),
            ("break", "Start new row", 125),
            ("full", "Full width", 130),
        ):
            self.list.heading(key, text=local(d, title), anchor="w")
            self.list.column(key, width=width, stretch=key == "title")
        scroll = ttk.Scrollbar(panel, command=self.list.yview)
        scroll.pack(side="right", fill="y")
        self.list.configure(yscrollcommand=scroll.set)
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", self.select)
        self.list.bind("<Alt-Up>", lambda _: self.move(-1))
        self.list.bind("<Alt-Down>", lambda _: self.move(1))
        self.drag = ""
        self.list.bind("<ButtonPress-1>", self.press, add="+")
        self.list.bind("<ButtonRelease-1>", self.drop, add="+")
        order = ttk.Frame(body)
        order.grid(row=2, column=0, sticky="ew", pady=6)
        for label, delta in (("Move up", -1), ("Move down", 1)):
            ttk.Button(order, text=local(d, label), command=partial(self.move, delta)).pack(
                side="left", padx=(0, 4)
            )
        self.new = tk.BooleanVar(d)
        self.full = tk.BooleanVar(d)
        for title, variable in (("Start new row", self.new), ("Full width", self.full)):
            ttk.Checkbutton(
                order, text=local(d, title), variable=variable, command=self.update
            ).pack(side="left", padx=4)

        sizing = ttk.Frame(body)
        sizing.grid(row=3, column=0, sticky="ew")

        def picker(label: str, choices: tuple[str, ...]) -> ttk.Combobox:
            ttk.Label(sizing, text=local(d, label)).pack(side="left")
            box = ttk.Combobox(sizing, state="readonly", values=choices, width=10)
            box.pack(side="left", padx=(4, 12))
            box.bind("<<ComboboxSelected>>", self.update)
            return box

        self.columns = picker("Columns", tuple(map(str, range(1, 5))))
        self.width = picker("Width", (local(d, "Automatic"), *map(str, range(4, 101))))
        self.height = picker("Height", (local(d, "Fit text"), *map(str, range(1, 21))))
        self.list.bind("<Alt-Left>", lambda _: self.adjust(self.width, -1))
        self.list.bind("<Alt-Right>", lambda _: self.adjust(self.width, 1))
        self.list.bind("<Control-Up>", lambda _: self.adjust(self.height, -1))
        self.list.bind("<Control-Down>", lambda _: self.adjust(self.height, 1))
        ttk.Label(
            body,
            text=local(
                d,
                "Drag fields or press Alt+Up or Alt+Down. Width uses characters and height uses lines.",
            ),
            wraplength=580,
        ).grid(row=4, column=0, sticky="w", pady=8)
        footer = ttk.Frame(body)
        footer.grid(row=5, column=0, sticky="ew")
        ttk.Button(
            footer, text=local(d, "Reset layout"), command=lambda: self.display(grid.default)
        ).pack(side="left")
        for key, label in (("width", "Fit all widths"), ("height", "Fit all heights")):
            ttk.Button(
                footer, text=local(d, label), command=partial(self.fit_all, key), width=-5
            ).pack(side="left", padx=3)
        ttk.Button(footer, text=local(d, "Apply"), command=self.apply).pack(side="right")
        ttk.Button(footer, text=local(d, "Cancel"), command=self.cancel).pack(side="right", padx=6)
        d.protocol("WM_DELETE_WINDOW", self.cancel)
        d.bind("<Escape>", lambda _: self.cancel())
        self.display(grid.current)
        make_modal(d, focus=self.list)

    def fit_all(self, key: str) -> None:
        layout = self.grid.current
        fields = tuple(
            replace(field, width=0) if key == "width" else replace(field, height=0)
            for field in layout.fields
        )
        self.display(replace(layout, name="", fields=fields), self.list.selection()[0])

    def press(self, event: tk.Event) -> None:
        self.drag = self.list.identify_row(event.y)

    def drop(self, event: tk.Event) -> None:
        target = self.list.identify_row(event.y)
        if self.drag and target and self.drag != target:
            self.move(self.list.index(target) - self.list.index(self.drag), self.drag)
        self.drag = ""

    def adjust(self, box: ttk.Combobox, delta: int) -> str:
        index = box.current() + delta
        if self.list.selection() and box.instate(["!disabled"]) and 0 <= index < len(box["values"]):
            box.current(index)
            self.update()
        return "break"

    def move(self, delta: int, tag: str = "") -> str:
        tag = tag or self.list.selection()[0]
        index = self.list.index(tag)
        fields = list(self.grid.current.fields)
        if 0 <= index + delta < len(fields):
            fields.insert(index + delta, fields.pop(index))
            self.display(replace(self.grid.current, name="", fields=tuple(fields)), tag)
        return "break"

    def display(self, layout: FieldLayout, tag: str = "") -> None:
        if layout is not self.original and layout.name == "":
            layout = replace(layout, fields=tuple(replace(f, bounds=None) for f in layout.fields))
        self.grid.arrange(layout)
        self.columns.set(str(layout.columns))
        self.list.delete(*self.list.get_children())
        for f in layout.fields:
            self.list.insert(
                "",
                "end",
                iid=f.tag,
                values=(
                    self.grid.labels[f.tag],
                    ("—" if f.kind == "ftVirtual" else f.width or local(self.dialog, "Automatic")),
                    (f.height or local(self.dialog, "Fit text")) if f.kind == "ftText" else "—",
                    "✓" if f.new_row else "",
                    "✓" if f.full_width else "",
                ),
            )
        tag = tag or layout.fields[0].tag
        self.list.selection_set(tag)
        self.list.focus(tag)
        self.list.see(tag)
        self.select()

    def select(self, _event: tk.Event | None = None) -> None:
        if not self.list.selection():
            return
        f = self.grid.current.fields[self.list.index(self.list.selection()[0])]
        self.width.current(f.width - 3 if f.width else 0)
        self.height.current(f.height)
        self.width.configure(state="disabled" if f.kind == "ftVirtual" else "readonly")
        self.height.configure(state="readonly" if f.kind == "ftText" else "disabled")
        self.new.set(f.new_row)
        self.full.set(f.full_width)

    def update(self, _event: tk.Event | None = None) -> None:
        tag = self.list.selection()[0]
        fields = list(self.grid.current.fields)
        i = self.list.index(tag)
        fields[i] = replace(
            fields[i],
            width=int(self.width.get()) if self.width.current() else 0,
            height=self.height.current(),
            new_row=self.new.get(),
            full_width=self.full.get(),
        )
        self.display(FieldLayout("", int(self.columns.get()), tuple(fields)), tag)

    def names(self) -> None:
        self.saved = {item.name.casefold(): item for item in self.grid.layouts() if item.name}
        self.name.configure(values=tuple(item.name for item in self.saved.values()))

    def load(self) -> None:
        item = self.saved.get(self.name.get().strip().casefold())
        if item:
            self.display(item)
        else:
            self.name.focus_set()
            self.dialog.bell()

    def save(self) -> None:
        name = self.name.get().strip()
        if not name or len(name) > 60:
            messagebox.showerror(
                self.dialog.title(),
                local(self.dialog, "Use a layout name of 1 to 60 characters."),
                parent=self.dialog,
            )
            return
        if name.casefold() in self.saved and not messagebox.askyesno(
            self.dialog.title(), local(self.dialog, "Replace this layout?"), parent=self.dialog
        ):
            return
        self.store(name)

    def delete(self) -> None:
        name = self.name.get().strip()
        if (
            name.casefold() in self.saved
            and messagebox.askyesno(
                self.dialog.title(), local(self.dialog, "Delete this layout?"), parent=self.dialog
            )
            and self.store(name, delete=True)
        ):
            self.name.set("")

    def store(self, name: str, *, delete: bool = False) -> bool:
        if not _store_layout(self.grid, self.dialog, name, delete):
            return False
        self.names()
        return True

    def apply(self) -> None:
        if self.store("", delete=self.grid.current == self.grid.default):
            self.close()

    def cancel(self) -> None:
        self.grid.arrange(self.original)
        self.close()

    def close(self) -> None:
        self.dialog.destroy()
        self.grid.editor.dialog.grab_set()
        self.grid.editor.jump_to_section(self.grid.group, self.grid.first())


def _store_layout(grid: FieldGrid, dialog: tk.Toplevel, name: str, delete: bool = False) -> bool:
    window = grid.editor.window
    layouts = [
        item
        for item in window._preferences.field_layouts
        if not (item.matches(grid.default) and item.name.casefold() == name.casefold())
    ]
    if not delete:
        if len(layouts) >= 64:
            # Retire an old auto-saved view only, never silently delete a named preset.
            old = next((x for x in layouts if not x.name), None)
            if old is None:
                messagebox.showerror(
                    dialog.title(),
                    local(dialog, "Delete a saved layout to make room."),
                    parent=dialog,
                )
                return False
            layouts.remove(old)
        layouts.append(replace(grid.current, name=name))
    prefs = replace(window._preferences, field_layouts=tuple(layouts))
    try:
        save_preferences(prefs, window.preferences_path)
    except OSError as error:
        messagebox.showerror(dialog.title(), local_error(dialog, error), parent=dialog)
        return False
    window._preferences = prefs
    return True
