"""The desktop Statistics window."""

from __future__ import annotations

import io
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Literal

from .charts import (
    CHARTS,
    Drawing,
    draw_chart,
    hint_at,
    render_image,
    render_png,
    render_svg,
    render_wmf,
)
from .collection_stats import (
    Breakdown,
    count_by,
    figure_rows,
    general_figures,
    rows_csv,
    rows_text,
    stat_fields,
    table_rows,
)
from .gui_common import _SERVICE_ERRORS, _tk_photo, copy_png, make_modal
from .gui_folders import pick
from .gui_layout import _wrap_toolbar
from .gui_picture_files import movie_scopes
from .model import Movie
from .storage import _atomic_binary
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def show_statistics(self: CatalogWindow) -> None:
    """Show totals, and charts of the movies by field."""
    StatisticsWindow(self)


DESKTOP_CHARTS = {**CHARTS, "pie": "Pie chart"}


class StatisticsWindow:
    """Totals and charts for all, selected, checked or visible movies."""

    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.fields = list(stat_fields(window.service.catalog.metadata).values())
        self.breakdown: Breakdown | None = None
        self.drawing: Drawing | None = None
        self.rows: list[tuple[str, ...]] = []
        self.photo: object = None
        self.drawn_width = 0
        self.redraw: str | None = None
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title(self.say("Catalog statistics"))
        dialog.transient(window.winfo_toplevel())
        dialog.geometry("1000x680")
        dialog.minsize(640, 420)
        buttons = ttk.Frame(dialog, padding=8)
        buttons.pack(side="bottom", fill="x")
        self.status = ttk.Label(buttons)
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(buttons, text=self.say("Close"), command=dialog.destroy).pack(side="right")
        if not window.classic:
            for label, command in (("Copy", self.copy), ("Save As...", self.save)):
                ttk.Button(buttons, text=self.say(label), command=command).pack(
                    side="right", padx=(0, 4)
                )
        self._build_choices()
        self._build_results()
        dialog.bind("<Control-s>", lambda _event: self.save())
        dialog.bind("<Control-c>", lambda _event: self.copy())
        if window.classic:
            dialog.bind("<Control-Shift-C>", lambda event: self.copy_chart())
            if sys.platform == "win32":
                dialog.bind(
                    "<Control-c>",
                    lambda event: self.copy_metafile() if self.drawing else self.copy(),
                )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.show()
        make_modal(dialog, focus=self.field_list)

    def say(self, text: str) -> str:
        return local(self.window, text)

    def _build_choices(self) -> None:
        side = ttk.Frame(self.dialog, padding=(8, 8, 4, 0))
        side.pack(side="left", fill="y")
        options = ttk.Frame(side)
        options.pack(side="bottom", fill="x")
        self.scopes = movie_scopes(self.window)
        self.charts = {self.say(label): key for key, label in DESKTOP_CHARTS.items()}
        self.scope = self._choice(options, "Movies", tuple(self.scopes))
        ttk.Label(side, text=self.say("Count by")).pack(anchor="w")
        self.field_list = tk.Listbox(side, width=30, exportselection=False, activestyle="dotbox")
        scroll = ttk.Scrollbar(side, orient="vertical", command=self.field_list.yview)
        self.field_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.field_list.pack(side="left", fill="both", expand=True)
        names = [self.say("General information"), *(item.name(self.say) for item in self.fields)]
        self.field_list.insert("end", *names)
        last = self.window._preferences.options
        keys = ["", *(item.key for item in self.fields)]
        chosen = keys.index(last.chart_field) if last.chart_field in keys else 0
        self.field_list.selection_set(chosen)
        self.field_list.activate(chosen)
        self.field_list.see(chosen)
        self.field_list.bind("<<ListboxSelect>>", lambda _event: self.changed())

    def _choice(self, parent: ttk.Frame, label: str, values: tuple[str, ...]) -> ttk.Combobox:
        ttk.Label(parent, text=self.say(label)).pack(anchor="w", pady=(6, 0))
        box = ttk.Combobox(parent, values=values, state="readonly")
        box.current(0)
        box.pack(fill="x")
        box.bind("<<ComboboxSelected>>", lambda _event: self.changed())
        return box

    def _build_results(self) -> None:
        if self.window.classic:
            self.tools = ttk.Frame(self.dialog)
            self.tools.pack(fill="x", padx=4, pady=4)
        self.panes = ttk.PanedWindow(self.dialog, orient="vertical")
        self.panes.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=(8, 0))
        self.chart_frame = ttk.Frame(self.panes)
        options = ttk.Frame(self.chart_frame)
        options.pack(fill="x", pady=(0, 4))
        self.chart = ttk.Combobox(options, width=15, values=tuple(self.charts), state="readonly")
        self.chart.current(0)
        self.chart.bind("<<ComboboxSelected>>", lambda _event: self.changed())
        controls: list[tk.Widget] = [ttk.Label(options, text=self.say("Chart")), self.chart]
        last = self.window._preferences.options
        if last.chart_kind in DESKTOP_CHARTS:
            self.chart.current(list(DESKTOP_CHARTS).index(last.chart_kind))
        self.group = tk.BooleanVar(self.dialog, value=last.chart_group)
        self.months = tk.BooleanVar(self.dialog, value=last.chart_empty_months)
        self.group_box = ttk.Checkbutton(
            options, text=self.say("Group values"), variable=self.group, command=self.changed
        )
        controls.append(self.group_box)
        self.months_box = ttk.Checkbutton(
            options, text=self.say("Show empty months"), variable=self.months, command=self.changed
        )
        controls.append(self.months_box)
        self.legend = tk.BooleanVar(self.dialog, value=last.chart_legend)
        self.labels = tk.BooleanVar(self.dialog, value=last.chart_labels)
        for label, variable in (("Show legend", self.legend), ("Show labels", self.labels)):
            controls.append(
                ttk.Checkbutton(
                    options, text=self.say(label), variable=variable, command=self.changed
                )
            )
        self.copy_picture = ttk.Button(
            options, text=self.say("Copy Chart"), width=-5, command=self.copy_chart
        )
        self.svg = ttk.Button(options, text=self.say("Copy SVG"), width=-5, command=self.copy_svg)
        controls.extend([self.copy_picture, self.svg])
        self.metafile = ttk.Button(
            options, text=self.say("Copy WMF"), width=-5, command=self.copy_metafile
        )
        if sys.platform == "win32":
            controls.append(self.metafile)
        if self.window.classic:
            self._classic_tools()
            controls = controls[:2]
        _wrap_toolbar(options, controls)
        self.canvas = tk.Canvas(self.chart_frame, background="white", highlightthickness=0)
        across = ttk.Scrollbar(self.chart_frame, orient="horizontal", command=self.canvas.xview)
        down = ttk.Scrollbar(self.chart_frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        across.pack(side="bottom", fill="x")
        down.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", self._resized)
        self.canvas.bind("<Destroy>", lambda _event: self._cancel_redraw())
        self.canvas.bind("<Motion>", self.point)
        self.canvas.bind("<Leave>", lambda _event: self.status.configure(text=""))
        self.canvas.bind("<Button-4>", lambda _event: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda _event: self.canvas.yview_scroll(1, "units"))
        self.canvas.bind(
            "<MouseWheel>",
            lambda event: self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units"),
        )
        self.table_frame = ttk.Frame(self.panes)
        self.table = ttk.Treeview(self.table_frame, show="headings", height=8)
        scroll = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.panes.add(self.table_frame, weight=1)

    def _classic_tools(self) -> None:
        save = ttk.Button(self.tools, text=self.say("Save As..."), command=self.save, width=-3)
        copy = ttk.Menubutton(self.tools, text=self.say("Copy"), width=-3)
        options = ttk.Menubutton(self.tools, text=self.say("Options"), width=-3)
        self.copy_menu = tk.Menu(copy, tearoff=False)
        copy.configure(menu=self.copy_menu)
        if sys.platform == "win32":
            self.copy_menu.add_command(
                label=self.say("Copy WMF"), command=self.copy_metafile, accelerator="Ctrl+C"
            )
        self.copy_menu.add_command(
            label=self.say("Copy Chart"), command=self.copy_chart, accelerator="Ctrl+Shift+C"
        )
        self.copy_menu.add_command(label=self.say("Copy SVG"), command=self.copy_svg)
        self.copy_menu.add_separator()
        self.copy_menu.add_command(
            label=self.say("Copy"),
            command=self.copy,
            accelerator="" if sys.platform == "win32" else "Ctrl+C",
        )
        self.chart_options = tk.Menu(options, tearoff=False)
        options.configure(menu=self.chart_options)
        for label, variable in (
            ("Show legend", self.legend),
            ("Show labels", self.labels),
            ("Show empty months", self.months),
            ("Group values", self.group),
        ):
            self.chart_options.add_checkbutton(
                label=self.say(label), variable=variable, command=self.changed
            )
        _wrap_toolbar(
            self.tools, [save, copy, ttk.Separator(self.tools, orient="vertical"), options]
        )

    def movies(self) -> list[Movie]:
        chosen = self.window._movies_by_scope(self.scopes[self.scope.get()])
        return list(self.window.service.catalog) if chosen is None else chosen

    def show(self) -> None:
        """Count again and redraw after any choice."""
        selection = self.field_list.curselection()
        field = self.fields[selection[0] - 1] if selection and selection[0] else None
        chart_shown = str(self.chart_frame) in self.panes.panes()
        if field is None:
            self.breakdown = self.drawing = None
            figures = figure_rows(general_figures(self.movies()), self.say)
            self.rows = [(self.say("General information"), self.say("Value")), *figures]
            if chart_shown:
                self.panes.forget(self.chart_frame)
        else:
            self.breakdown = count_by(
                self.movies(),
                self.window.service.catalog.metadata,
                field,
                group=self.group.get(),
                empty_months=self.months.get(),
            )
            self.rows = [*table_rows(self.breakdown, self.say)]
            if not chart_shown:
                self.panes.insert(0, self.chart_frame, weight=3)
                self.dialog.update_idletasks()
            self.draw()
        self._enable(self.chart, field is not None)
        self._enable(self.copy_picture, field is not None)
        self._enable(self.svg, field is not None)
        self._enable(self.metafile, field is not None)
        self._enable(self.group_box, field is not None and field.kind != "date")
        self._enable(self.months_box, field is not None and field.kind == "date")
        if self.window.classic:
            for index in range(3 if sys.platform == "win32" else 2):
                self.copy_menu.entryconfigure(index, state="normal" if field else "disabled")
            for index, enabled in enumerate(
                (field, field, field and field.kind == "date", field and field.kind != "date")
            ):
                self.chart_options.entryconfigure(index, state="normal" if enabled else "disabled")
        self.status.configure(text="")
        self._fill_table()

    def changed(self) -> None:
        """Show another choice, and remember it for the next time."""
        self.show()
        selection = self.field_list.curselection()
        field = self.fields[selection[0] - 1] if selection and selection[0] else None
        self.window._set_options(
            chart_field="" if field is None else field.key,
            chart_kind=self.charts[self.chart.get()],
            chart_group=self.group.get(),
            chart_empty_months=self.months.get(),
            chart_legend=self.legend.get(),
            chart_labels=self.labels.get(),
        )

    def draw(self) -> None:
        """Draw the chart as wide as its pane."""
        self.redraw = None
        # The window can close while a redraw waits.
        if self.breakdown is None or not self.canvas.winfo_exists():
            return
        self.drawn_width = self.canvas.winfo_width()
        kind = self.charts[self.chart.get()]
        self.drawing = draw_chart(
            self.breakdown,
            "share" if kind == "pie" else kind,
            pie=kind == "pie",
            legend=self.legend.get(),
            labels=self.labels.get(),
            source=self.window.path.name,
            say=self.say,
            width=self.drawn_width,
        )
        self.photo = _tk_photo(render_image(self.drawing), master=self.dialog)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.canvas.configure(scrollregion=(0, 0, self.drawing.width, self.drawing.height))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def _resized(self, event: tk.Event) -> None:
        if event.width != self.drawn_width:
            self._cancel_redraw()
            self.redraw = self.window.after(80, self.draw)

    def _cancel_redraw(self) -> None:
        if self.redraw is not None:
            self.window.after_cancel(self.redraw)
            self.redraw = None

    @staticmethod
    def _enable(control: ttk.Widget, enabled: bool) -> None:
        control.state(["!disabled" if enabled else "disabled"])

    def _fill_table(self) -> None:
        self.table.delete(*self.table.get_children())
        header = self.rows[0]
        self.table.configure(columns=[str(index) for index in range(len(header))])
        for index, label in enumerate(header):
            side: Literal["e", "w"] = "e" if index and self.breakdown else "w"
            self.table.heading(str(index), text=label, anchor=side)
            self.table.column(str(index), width=130 if index else 300, anchor=side)
        for row in self.rows[1:]:
            self.table.insert("", "end", values=row)

    def point(self, event: tk.Event) -> None:
        """Describe the bar under the pointer."""
        if self.drawing is not None:
            x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
            self.status.configure(text=hint_at(self.drawing, x, y))

    def save(self) -> None:
        """Save the chart as a picture, or the numbers as CSV."""
        types = [("CSV", "*.csv")]
        if self.breakdown is not None:
            types = [("PNG", "*.png"), ("SVG", "*.svg"), ("BMP", "*.bmp"), ("WMF", "*.wmf"), *types]
        name = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=self.say("Save As"),
            defaultextension=types[0][1][1:],
            initialfile=f"{self.window.path.stem} statistics{types[0][1][1:]}",
            filetypes=types,
        )
        if not name:
            return
        path = Path(name)
        try:
            if path.resolve() == self.window.path.resolve():
                raise ValueError("Choose another name. This file is the open catalog.")
            suffix = path.suffix.casefold()
            if self.drawing is not None and suffix == ".bmp":
                output = io.BytesIO()
                render_image(self.drawing).save(output, format="BMP")
                data = output.getvalue()
            elif self.drawing is not None and suffix == ".wmf":
                data = render_wmf(self.drawing)
            elif self.drawing is not None and suffix == ".svg":
                data = render_svg(self.drawing).encode()
            elif self.drawing is not None and suffix == ".png":
                data = render_png(self.drawing)
            elif path.suffix.casefold() == ".csv":
                data = rows_csv(self.rows)
            else:
                raise ValueError("Choose a file name that ends in .csv.")
            with _atomic_binary(path) as stream:
                stream.write(data)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                self.say("Could not save statistics"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.status.configure(text=self.say("Saved: {path}").format(path=path))

    def copy_metafile(self) -> None:
        if self.drawing is None:
            return
        try:
            copied = _copy_metafile(self.dialog.winfo_id(), self.drawing)
        except _SERVICE_ERRORS:
            copied = False
        self.status.configure(
            text=self.say("Chart copied" if copied else "Clipboard unavailable. Use Save As.")
        )

    def copy_svg(self) -> None:
        if self.drawing:
            self.dialog.clipboard_clear()
            self.dialog.clipboard_append(render_svg(self.drawing))
            self.status.configure(text=self.say("Chart copied"))

    def copy_chart(self) -> None:
        """Copy the chart as a picture. The main window keeps it after this one closes."""
        if self.drawing is not None:
            if copy_png(self.window, render_image(self.drawing)):
                self.status.configure(text=self.say("Chart copied"))
            else:
                self.status.configure(text=self.say("Clipboard unavailable. Use Save As."))

    def copy(self) -> None:
        """Copy the numbers as text that a spreadsheet can read."""
        self.dialog.clipboard_clear()
        self.dialog.clipboard_append(rows_text(self.rows))
        self.status.configure(text=self.say("Numbers copied"))


def _copy_metafile(hwnd: int, drawing: Drawing) -> bool:
    """Publish a Windows enhanced metafile converted from our own WMF drawing."""
    import ctypes as c

    library = getattr(c, "windll", None)
    if library is None:
        return False
    user, gdi = library.user32, library.gdi32

    # METAFILEPICT dimensions are hundredths of a millimeter in MM_ANISOTROPIC.
    class Picture(c.Structure):
        _fields_ = [
            ("mapping", c.c_int),
            ("width", c.c_int),
            ("height", c.c_int),
            ("handle", c.c_void_p),
        ]

    info = Picture(8, round(drawing.width * 2540 / 96), round(drawing.height * 2540 / 96), None)
    gdi.SetWinMetaFileBits.argtypes = [c.c_uint, c.c_void_p, c.c_void_p, c.POINTER(Picture)]
    gdi.SetWinMetaFileBits.restype = c.c_void_p
    gdi.DeleteEnhMetaFile.argtypes = [c.c_void_p]
    user.OpenClipboard.argtypes = [c.c_void_p]
    user.SetClipboardData.argtypes = [c.c_uint, c.c_void_p]
    user.SetClipboardData.restype = c.c_void_p
    data = render_wmf(drawing)[22:]
    handle = gdi.SetWinMetaFileBits(len(data), data, None, c.byref(info))
    if not handle:
        return False
    try:
        if not user.OpenClipboard(hwnd):
            return False
        try:
            if user.EmptyClipboard() and user.SetClipboardData(14, handle):
                handle = None
                return True
        finally:
            user.CloseClipboard()
    finally:
        if handle:
            gdi.DeleteEnhMetaFile(handle)
    return False
