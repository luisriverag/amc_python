"""Desktop editor for printable AMC movie layouts."""

from __future__ import annotations

import base64
import io
import re
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError
from tkinterweb import HtmlFrame

from .catalog import Catalog
from .custom_fields import custom_field_definitions
from .dialog_keys import keep_tab
from .gui_common import show_context_help
from .gui_folders import pick
from .html_template import (
    _Layout,
    _read_template,
    layout_fragment,
    layout_general_text,
    template_tags,
)
from .model import Movie
from .storage import _atomic_text
from .supplementary import SupplementaryRow, extra_picture, supplementary_rows
from .template_files import clear_templates, recent_templates, remember_templates
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

DEFAULT = """<h2>$$ITEM_FORMATTEDTITLE</h2>
<p><strong>$$ITEM_YEAR</strong> · $$ITEM_DIRECTOR</p>
<p>$$ITEM_DESCRIPTION</p>"""
LIMIT = 1024 * 1024


def _embedded_thumbnail(movie: Movie, label: str = "Poster") -> str:
    """Only decode embedded art. Templates cannot select filesystem or network paths."""
    raw = movie.extras.get("native_picture_base64")
    if not isinstance(raw, str) or not raw or len(raw) > 16 * 1024 * 1024:
        return ""
    try:
        with Image.open(io.BytesIO(base64.b64decode(raw, validate=True))) as image:
            if image.width * image.height > 16_000_000:
                return ""
            image.thumbnail((240, 320))
            output = io.BytesIO()
            image.convert("RGB").save(output, format="JPEG")
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return ""
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f'<img alt="{label}" src="data:image/jpeg;base64,{encoded}">'


def _extra_thumbnail(movie: Movie, rows: list[SupplementaryRow], index: int) -> str:
    return _embedded_thumbnail(extra_picture(movie, rows[index]), "Extra")


def layout_html(
    source: str,
    catalog: Catalog,
    movie: Movie,
    *,
    paper: str = "A4",
    landscape: bool = False,
    margin: int = 14,
    whole_catalog: bool = False,
    source_name: str = "",
    individual_filename: str = "{number}.html",
) -> str:
    if paper not in ("A4", "Letter", "A5") or not 5 <= margin <= 40:
        raise ValueError("Choose A4, A5 or Letter and margins of 5–40 mm.")
    if len(source.encode()) > LIMIT:
        raise ValueError("Templates are limited to 1 MiB.")
    parser = _Layout()
    parser.feed(source)
    parser.close()
    markup = "".join(parser.parts)
    before = after = ""
    loop = "$$ITEM_BEGIN" in markup or "$$ITEM_END" in markup
    if loop:
        if (
            markup.count("$$ITEM_BEGIN") != 1
            or markup.count("$$ITEM_END") != 1
            or markup.index("$$ITEM_END") < markup.index("$$ITEM_BEGIN")
        ):
            raise ValueError("Use one matching pair of movie loop markers.")
        before, rest = markup.split("$$ITEM_BEGIN")
        markup, after = rest.split("$$ITEM_END")
    pages = []
    size = 0
    for index, record in enumerate(catalog if whole_catalog else [movie], 1):
        poster = _embedded_thumbnail(record) if "$$ITEM_PICTURE" in markup else ""
        rows = supplementary_rows(record) if "$$ITEM_EXTRA_PICTURE" in markup else []
        page = layout_fragment(
            markup,
            catalog,
            record,
            record_number=index,
            individual_filename=individual_filename,
            poster=poster,
            source_name=source_name,
            extra_image=partial(_extra_thumbnail, record, rows),
        )
        size += len(page.encode())
        if size > 32 * LIMIT:
            raise ValueError("Printable catalog exceeds 32 MiB. Choose a smaller layout.")
        pages.append(page)
    separator = "" if loop else '<div style="break-before:page"></div>'
    body = (
        layout_general_text(before, catalog, source_name)
        + separator.join(pages)
        + layout_general_text(after, catalog, source_name)
    )
    orientation = "landscape" if landscape else "portrait"
    return f"""<!doctype html><meta charset="utf-8"><title>AMC Python</title>
<style>@page{{size:{paper} {orientation};margin:{margin}mm}}
body{{font:11pt/1.5 sans-serif;color:#142f40;margin:20px;overflow-wrap:anywhere}}
pre{{white-space:pre-wrap}}@media print{{body{{margin:0}}}}h2{{color:#125d61}}
td,th{{padding:5px;border-bottom:1px solid #ccc}}</style><body>{body}</body>"""


def write_html(path: Path, text: str, catalog_path: Path, *, newline: str | None = None) -> None:
    if path.suffix.casefold() not in (".html", ".htm") or path.resolve() == catalog_path.resolve():
        raise ValueError("Choose a separate HTML file.")
    with _atomic_text(path, newline=newline) as output:
        output.write(text)


def insert_tag(text: tk.Text, tag: str) -> None:
    """AMC inserts at the caret or replaces the selection as one undoable edit."""
    text.edit_separator()
    if text.tag_ranges("sel"):
        text.replace("sel.first", "sel.last", tag)
    else:
        text.insert("insert", tag)
    text.edit_separator()
    text.focus_set()
    text.see("insert")


def highlight_source(source: tk.Text) -> None:
    # Keep syntax feedback bounded even for generated HTML.
    for tag in ("html_tag", "amc_field"):
        source.tag_remove(tag, "1.0", "end")
    text = source.get("1.0", "1.0+100000c")
    for tag, pattern in (
        ("html_tag", r"</?[a-zA-Z][^<>]{0,255}>"),
        ("amc_field", r"\$\$[\w_]+"),
    ):
        ranges: list[str] = []
        for n, m in enumerate(re.finditer(pattern, text)):
            if n >= 1500:
                break
            ranges.extend((f"1.0+{m.start()}c", f"1.0+{m.end()}c"))
        if ranges:
            source.tag_add(tag, *ranges)


def number_lines(panel: ttk.Frame, source: tk.Text) -> tk.Canvas:
    """Number logical lines, skipping wrapped continuations and off-screen rows."""
    from tkinter import font

    source.tag_configure("html_tag", foreground="#245494")
    source.tag_configure("amc_field", foreground="#a13512")
    source.tag_raise("sel")
    face = font.nametofont("TkFixedFont", root=source)
    gutter = tk.Canvas(
        panel,
        width=face.measure("000000") + 8,
        borderwidth=0,
        highlightthickness=0,
        background="#e9eef4",
        takefocus=False,
    )
    gutter.pack(side="left", fill="y")
    scroll = ttk.Scrollbar(panel, orient="vertical", command=source.yview)
    scroll.pack(side="right", fill="y")
    source.pack(fill="both", expand=True)

    def draw(first: float, last: float) -> None:
        scroll.set(first, last)
        gutter.delete("all")
        index = source.index("@0,0 linestart")
        if not source.dlineinfo(index):
            index = source.index(index + "+1line")
        while info := source.dlineinfo(index):
            gutter.create_text(
                gutter.winfo_width() - 4,
                info[1],
                text=index.split(".")[0],
                anchor="ne",
                fill="#405369",
                font="TkFixedFont",
            )
            index = source.index(index + "+1line")
            if source.compare(index, ">=", "end"):
                break

    def select_line(event: tk.Event) -> None:
        start = source.index(f"@0,{event.y} linestart")
        source.tag_remove("sel", "1.0", "end")
        source.tag_add("sel", start, start + " lineend +1c")
        source.mark_set("insert", start)
        source.focus_set()

    def indent_line(event: tk.Event) -> str | None:
        if source.tag_ranges("sel") or source.cget("state") != "normal":
            return None
        before = source.get("insert linestart", "insert")
        if event.keysym == "BackSpace":
            if not before or before.strip():
                return None
            count = 2 if before.endswith("  ") and len(before.expandtabs(2)) % 2 == 0 else 1
            source.delete(f"insert-{count}c", "insert")
        else:
            source.insert("insert", "\n" + before[: len(before) - len(before.lstrip(" \t"))])
        source.see("insert")
        return "break"

    gutter.bind("<Button-1>", select_line)
    source.bind("<Return>", indent_line)
    source.bind("<BackSpace>", indent_line)
    source.configure(tabs=(face.measure("00"),), yscrollcommand=draw)
    return gutter


class TemplateEditor:
    """Edit one template beside a live preview of one movie."""

    def __init__(self, window: CatalogWindow, movie: Movie) -> None:
        self.window = window
        self.catalog = window.service.catalog
        self.path = window.path
        self.movie = movie
        self.saved = DEFAULT
        self.template_path: Path | None = None
        self.newline: str | None = None
        self.pending: str | None = None
        self.dialog = tk.Toplevel(window)
        self.dialog.title(self._tr("HTML Template Editor"))
        self.dialog.geometry("950x570")
        self.dialog.minsize(660, 400)
        self._build_files()
        self._build_fields()
        self._build_page_setup()
        self.search_bar = ttk.Frame(self.dialog, padding=(6, 4))
        self.needle = ttk.Entry(self.search_bar, width=18)
        self.needle.pack(side="left")
        self.needle.bind("<Return>", self.find_next)
        self.needle.bind("<Escape>", self.close_search)
        self._button(self.search_bar, "Find next", self.find_next)
        self.substitute = ttk.Entry(self.search_bar, width=18)
        self.substitute.pack(side="left")
        self.substitute.bind("<Escape>", self.close_search)
        self._button(self.search_bar, "Replace", self.replace_match)
        self._button(self.search_bar, "Close search", self.close_search)
        self.status = ttk.Label(self.dialog, padding=5)
        self.status.pack(side="bottom", fill="x")
        split = ttk.Panedwindow(self.dialog, orient="horizontal")
        split.pack(fill="both", expand=True)
        self.split = split
        text_panel = ttk.Frame(split)
        self.source = tk.Text(
            text_panel, undo=True, wrap="word", width=42, padx=6, pady=10, font="TkFixedFont"
        )
        self.source.tag_configure("match", background="#ffe299", foreground="#192633")
        self.source.tag_raise("sel")
        self.dialog.bind("<F3>", self.find_next)
        self.preview = HtmlFrame(split, messages_enabled=False)
        self.lines = number_lines(text_panel, self.source)
        split.add(text_panel, weight=1)
        split.add(self.preview, weight=1)
        # The preview asks for more room than the text, so start with equal halves. A pane
        # that gets no width is hidden and cannot take the focus.
        split.bind("<Configure>", partial(self._start_with_halves, split))
        keep_tab(self.source)
        self.source.bind("<<Modified>>", self._modified)
        self._bind_keys()
        self._show(DEFAULT, None)
        self.source.focus_set()
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)

    @staticmethod
    def _start_with_halves(split: ttk.Panedwindow, event: tk.Event) -> None:
        if event.width > 100:
            split.unbind("<Configure>")
            split.after_idle(split.sashpos, 0, event.width // 2)

    def _tr(self, text: str) -> str:
        return local(self.window, text)

    def _build_files(self) -> None:
        bar = ttk.Frame(self.dialog, padding=(6, 6, 6, 0))
        bar.pack(fill="x")
        self._button(bar, "New", self.new)
        self._button(bar, "Open...", self.open)
        recent = ttk.Menubutton(bar, text=self._tr("Recent Templates"))
        self.recent_menu = tk.Menu(recent, tearoff=False, postcommand=self._fill_recent)
        recent.configure(menu=self.recent_menu)
        recent.pack(side="left", padx=2)
        self._button(bar, "Save", self.save)
        self._button(bar, "Save As...", self.save_as)
        self._button(bar, "Find", self.show_search)
        self._button(bar, "Help", lambda: show_context_help(self.dialog, "HTML Template Editor"))

    def _build_fields(self) -> None:
        bar = ttk.Frame(self.dialog, padding=6)
        bar.pack(fill="x")
        custom = [item.tag for item in custom_field_definitions(self.catalog.metadata)]
        self.picker = ttk.Combobox(bar, values=template_tags(custom), state="readonly", width=30)
        self.picker.set("$$ITEM_FORMATTEDTITLE")
        self.picker.pack(side="left", padx=2)
        self._button(bar, "Insert Field", lambda: insert_tag(self.source, self.picker.get()))
        self._button(bar, "Export...", self.export_site)
        self.include_path = tk.BooleanVar(self.dialog)
        ttk.Checkbutton(
            self.dialog,
            text=self._tr("Include local catalog path in $$FILEPATH"),
            variable=self.include_path,
            command=self.changed,
        ).pack(anchor="w", padx=8)
        self.whole = tk.BooleanVar(self.dialog)
        ttk.Checkbutton(bar, text=self._tr("Print entire catalog"), variable=self.whole).pack(
            side="left", padx=8
        )

    def _build_page_setup(self) -> None:
        controls = ttk.Frame(self.dialog, padding=6)
        controls.pack(side="bottom", fill="x")
        self.paper = ttk.Combobox(
            controls, values=("A4", "Letter", "A5"), state="readonly", width=8
        )
        self.paper.current(0)
        self.paper.pack(side="left")
        self.landscape = tk.BooleanVar(self.dialog)
        self.margin = tk.StringVar(self.dialog, "14")
        ttk.Checkbutton(controls, text=self._tr("Landscape"), variable=self.landscape).pack(
            side="left", padx=6
        )
        ttk.Label(controls, text=self._tr("Margin (mm)")).pack(side="left")
        ttk.Spinbox(controls, from_=5, to=40, textvariable=self.margin, width=4).pack(
            side="left", padx=6
        )
        ttk.Button(controls, text=self._tr("Close"), command=self.close).pack(side="right")
        ttk.Button(controls, text=self._tr("Save and Preview"), command=self.print_page).pack(
            side="right", padx=5
        )

    def _button(self, bar: ttk.Frame, title: str, command: Callable[[], object]) -> None:
        ttk.Button(bar, text=self._tr(title), command=command).pack(side="left", padx=2)

    def _bind_keys(self) -> None:
        def run(action: Callable[[], object], _event: tk.Event) -> str:
            action()
            # The text box has its own actions for these keys.
            return "break"

        modifiers = ("Control", "Command") if sys.platform == "darwin" else ("Control",)
        for modifier in modifiers:
            for key, action in (
                ("f", self.show_search),
                ("n", self.new),
                ("o", self.open),
                ("s", self.save),
                ("Shift-S", self.save_as),
            ):
                for widget in (self.dialog, self.source):
                    widget.bind(f"<{modifier}-{key}>", partial(run, action))

    def show_search(self) -> None:
        self.search_bar.pack(before=self.split, fill="x")
        self.needle.focus_set()
        self.needle.selection_range(0, "end")

    def close_search(self, event: tk.Event | None = None) -> str:
        self.search_bar.pack_forget()
        self.source.tag_remove("match", "1.0", "end")
        self.source.focus_set()
        return "break"

    def find_next(self, event: tk.Event | None = None) -> str:
        text = self.needle.get()
        if not text:
            self.show_search()
            return "break"
        self.source.tag_remove("match", "1.0", "end")
        hit = self.source.search(text, "insert", nocase=True, exact=True)
        if hit:
            end = f"{hit}+{len(text)}c"
            self.source.tag_add("match", hit, end)
            self.source.mark_set("insert", end)
            self.source.see(hit)
        else:
            self.dialog.bell()
        return "break"

    def replace_match(self) -> None:
        span = self.source.tag_ranges("match")
        if span and self.source.get(*span).casefold() == self.needle.get().casefold():
            self.source.edit_separator()
            self.source.replace(span[0], span[1], self.substitute.get())
            self.source.edit_separator()
        self.find_next()

    def highlight(self) -> None:
        highlight_source(self.source)

    def text(self) -> str:
        return self.source.get("1.0", "end-1c")

    def render(self, printing: bool = False) -> str:
        return layout_html(
            self.text(),
            self.catalog,
            self.movie,
            paper=self.paper.get(),
            landscape=self.landscape.get(),
            margin=int(self.margin.get()),
            whole_catalog=printing and self.whole.get(),
            source_name=str(self.path.resolve()) if self.include_path.get() else self.path.name,
        )

    def refresh(self) -> None:
        self.pending = None
        self.highlight()
        parts = [shown_title(self.movie), self._tr("Preview")]
        if self.template_path:
            parts.append(str(self.template_path))
        if self.text() != self.saved:
            parts.append(self._tr("Unsaved changes"))
        try:
            self.preview.load_html(self.render())
            self.status.configure(text="   ·   ".join(parts))
        except (ValueError, tk.TclError) as error:
            self.status.configure(text=local_error(self.window, error))

    def changed(self) -> None:
        if self.pending:
            self.dialog.after_cancel(self.pending)
        self.pending = self.dialog.after(240, self.refresh)

    def _modified(self, _event: tk.Event) -> None:
        if self.source.edit_modified():
            self.source.edit_modified(False)
            self.changed()

    def discard(self) -> bool:
        return self.text() == self.saved or messagebox.askyesno(
            self.dialog.title(), self._tr("Discard unsaved changes?"), parent=self.dialog
        )

    def _error(self, error: Exception) -> None:
        messagebox.showerror(
            self.dialog.title(), local_error(self.dialog, error), parent=self.dialog
        )

    def _show(self, text: str, path: Path | None) -> None:
        self.include_path.set(False)
        self.source.delete("1.0", "end")
        self.source.insert("1.0", text)
        self.source.edit_reset()
        # Tk can change what it stores, so compare later edits with its own copy.
        self.saved, self.template_path = self.text(), path
        self.changed()

    def new(self) -> None:
        if self.discard():
            self.newline = None
            self._show(DEFAULT, None)

    def open(self) -> None:
        if not self.discard():
            return
        chosen = pick(
            self.window,
            "templates",
            filedialog.askopenfilename,
            parent=self.dialog,
            filetypes=[("HTML", "*.htm *.html")],
        )
        if chosen:
            self._load(chosen)

    def open_recent(self, path: str) -> None:
        if self.discard():
            self._load(path)

    def _load(self, chosen: str) -> None:
        try:
            loaded = _read_template(Path(chosen), LIMIT)
            with open(chosen, "rb") as stream:
                self.newline = "\r\n" if b"\r\n" in stream.read(LIMIT) else "\n"
        except (OSError, ValueError) as error:
            self._error(error)
            return
        self._show(loaded, Path(chosen))
        remember_templates(self.window, chosen)

    def _fill_recent(self) -> None:
        menu = self.recent_menu
        menu.delete(0, "end")
        for path in recent_templates(self.window):
            menu.add_command(label=path, command=partial(self.open_recent, path))
        if menu.index("end") is None:
            menu.add_command(label=self._tr("No recent templates"), state="disabled")
            return
        menu.add_separator()
        menu.add_command(
            label=self._tr("Clear Recent Templates"), command=partial(clear_templates, self.window)
        )

    def save(self) -> bool:
        """Save to the open file. A new template asks for a file."""
        return self._store(self.template_path) if self.template_path else self.save_as()

    def save_as(self) -> bool:
        target = self._ask_target("Save As...")
        return target is not None and self._store(target)

    def _ask_target(self, title: str) -> Path | None:
        chosen = pick(
            self.window,
            "templates",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            defaultextension=".html",
            filetypes=[("HTML", "*.html *.htm")],
            title=self._tr(title),
        )
        return Path(chosen) if chosen else None

    def _store(self, target: Path) -> bool:
        content = self.text()
        try:
            if len(content.encode()) > LIMIT:
                raise ValueError("Templates are limited to 1 MiB.")
            write_html(target, content, self.path, newline=self.newline)
        except (OSError, ValueError) as error:
            self._error(error)
            return False
        self.saved, self.template_path = content, target
        self.changed()
        remember_templates(self.window, target)
        return True

    def export_site(self) -> None:
        from .gui_export_html import HtmlTemplateDialog
        from .html_template import TemplateDraft

        path = self._ask_target("Export HTML template")
        if not path:
            return
        if self.template_path and path.resolve() == self.template_path.resolve():
            self._error(ValueError("Choose a separate file for the printable page."))
            return
        site = HtmlTemplateDialog(self.window, str(path))
        draft = TemplateDraft(self.text(), self.template_path)
        full = "$$ITEM_BEGIN" in draft.text
        site.include[not full].set(False)
        site.include_path.set(self.include_path.get())
        site.set_draft(full, draft)
        site.dialog.transient(self.dialog)

        def restore(event: tk.Event) -> None:
            if event.widget == site.dialog and self.dialog.winfo_exists():
                self.dialog.grab_set()
                self.source.focus_set()

        site.dialog.bind("<Destroy>", restore, add="+")

    def print_page(self) -> None:
        try:
            content = self.render(True)
            target = self._ask_target("Save and Preview")
            if target is None:
                return
            if self.template_path and target.resolve() == self.template_path.resolve():
                raise ValueError("Choose a separate file for the printable page.")
            write_html(target, content, self.path)
            webbrowser.open(target.resolve().as_uri())
        except (OSError, ValueError) as error:
            self._error(error)

    def close(self) -> None:
        if self.discard():
            if self.pending:
                self.dialog.after_cancel(self.pending)
            self.dialog.destroy()
