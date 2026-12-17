"""Desktop editor for printable AMC movie layouts."""

from __future__ import annotations

import html
import re
import tkinter as tk
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tkinterweb import HtmlFrame

from .catalog import Catalog
from .custom_fields import custom_field_definitions, editable_custom_fields
from .html_template import _LABELS, _read_template, render_individual_template
from .model import Movie
from .storage import _atomic_text
from .translations import command_label

DEFAULT = """<h2>$$ITEM_FORMATTEDTITLE</h2>
<p><strong>$$ITEM_YEAR</strong> · $$ITEM_DIRECTOR</p>
<p>$$ITEM_DESCRIPTION</p>"""
LIMIT = 1024 * 1024
_TAG = re.compile(r"\$\$(?:ITEM_CF_[\w.-]+|LABEL_CF_[\w.-]+|[A-Z_0-9]+)")


class _Layout(HTMLParser):
    """Keep structural HTML only. No fetching, scripting, forms or raw attributes."""

    allowed = frozenset(
        "h1 h2 h3 h4 h5 h6 p br hr b i u em strong small div span section article blockquote ul ol li table tr th td thead tbody pre code".split()
    )

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.hidden = True
        elif tag in self.allowed:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.hidden = False
        elif tag in self.allowed:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(html.escape(data))


def layout_html(
    source: str,
    catalog: Catalog,
    movie: Movie,
    *,
    paper: str = "A4",
    landscape: bool = False,
    margin: int = 14,
) -> str:
    if paper not in ("A4", "Letter", "A5") or not 5 <= margin <= 40:
        raise ValueError("Choose A4, A5 or Letter and margins of 5–40 mm.")
    if len(source.encode()) > LIMIT:
        raise ValueError("Templates are limited to 1 MiB.")
    parser = _Layout()
    parser.feed(source)
    parser.close()
    custom = {field.tag: field for field in editable_custom_fields(movie, catalog.metadata)}
    sample = Catalog(metadata={k: v for k, v in catalog.metadata.items() if k == "amc_xml"})

    def value(match: re.Match[str]) -> str:
        tag = match[0]
        if tag.startswith(("$$ITEM_CF_", "$$LABEL_CF_")):
            field = custom.get(tag.split("_", 2)[2])
            if not field:
                return ""
            return html.escape(field.label if tag.startswith("$$LABEL") else field.value)
        if tag not in _LABELS and tag.replace("$$ITEM_", "$$LABEL_") not in _LABELS:
            return tag
        return html.escape(render_individual_template(movie, sample, tag, line_break="\n")).replace(
            "\n", "<br>"
        )

    body = _TAG.sub(value, "".join(parser.parts))
    orientation = "landscape" if landscape else "portrait"
    return f"""<!doctype html><meta charset="utf-8"><title>AMC Python</title>
<style>@page{{size:{paper} {orientation};margin:{margin}mm}}
body{{font:11pt/1.5 sans-serif;color:#142f40;margin:20px}}h2{{color:#125d61}}
td,th{{padding:5px;border-bottom:1px solid #ccc}}</style><body>{body}</body>"""


def write_html(path: Path, text: str, catalog_path: Path) -> None:
    if path.suffix.casefold() not in (".html", ".htm") or path.resolve() == catalog_path.resolve():
        raise ValueError("Choose a separate HTML file.")
    with _atomic_text(path) as output:
        output.write(text)


def open_editor(
    parent: tk.Widget, catalog: Catalog, path: Path, movie: Movie, language: str
) -> tk.Toplevel:
    dialog = tk.Toplevel(parent)

    def tr(text: str) -> str:
        return command_label(language, text)

    dialog.title(tr("HTML Template Editor"))
    dialog.geometry("950x570")
    dialog.minsize(660, 400)
    bar = ttk.Frame(dialog, padding=6)
    bar.pack(fill="x")
    fields = [key.replace("$$LABEL_", "$$ITEM_") for key in _LABELS]
    fields += ["$$ITEM_CF_" + item.tag for item in custom_field_definitions(catalog.metadata)]
    picker = ttk.Combobox(bar, values=fields, state="readonly", width=24)
    picker.set("$$ITEM_FORMATTEDTITLE")
    controls = ttk.Frame(dialog, padding=6)
    controls.pack(side="bottom", fill="x")
    paper = ttk.Combobox(controls, values=("A4", "Letter", "A5"), state="readonly", width=8)
    paper.current(0)
    paper.pack(side="left")
    landscape = tk.BooleanVar(dialog)
    margin = tk.StringVar(dialog, "14")
    ttk.Checkbutton(controls, text=tr("Landscape"), variable=landscape).pack(side="left", padx=6)
    ttk.Label(controls, text=tr("Margin (mm)")).pack(side="left")
    ttk.Spinbox(controls, from_=5, to=40, textvariable=margin, width=4).pack(side="left", padx=6)
    status = ttk.Label(dialog, padding=5)
    status.pack(side="bottom", fill="x")
    split = ttk.Panedwindow(dialog, orient="horizontal")
    split.pack(fill="both", expand=True)
    source = tk.Text(split, undo=True, wrap="word", width=42, padx=10, pady=10)
    preview = HtmlFrame(split, messages_enabled=False)
    split.add(source, weight=1)
    split.add(preview, weight=1)
    saved = DEFAULT
    template_path: Path | None = None
    pending: str | None = None

    def text() -> str:
        return source.get("1.0", "end-1c")

    def render() -> str:
        return layout_html(
            text(),
            catalog,
            movie,
            paper=paper.get(),
            landscape=landscape.get(),
            margin=int(margin.get()),
        )

    def refresh() -> None:
        nonlocal pending
        pending = None
        try:
            preview.load_html(render())
            status.configure(
                text=f"{movie.display_title()}   ·   {tr('Preview')}   ·   {template_path or ''}"
            )
        except (ValueError, tk.TclError) as error:
            status.configure(text=str(error))

    def changed(*_args) -> None:
        nonlocal pending
        if pending:
            dialog.after_cancel(pending)
        pending = dialog.after(240, refresh)

    def modified(_event) -> None:
        if source.edit_modified():
            source.edit_modified(False)
            changed()

    def discard() -> bool:
        return text() == saved or messagebox.askyesno(
            dialog.title(), tr("Discard unsaved changes?"), parent=dialog
        )

    def load_file() -> None:
        nonlocal saved, template_path
        if not discard():
            return
        chosen = filedialog.askopenfilename(parent=dialog, filetypes=[("HTML", "*.htm *.html")])
        if not chosen:
            return
        try:
            loaded = _read_template(Path(chosen), LIMIT)
        except (OSError, ValueError) as error:
            messagebox.showerror(dialog.title(), str(error), parent=dialog)
            return
        saved, template_path = loaded, Path(chosen)
        source.delete("1.0", "end")
        source.insert("1.0", loaded)
        source.edit_reset()
        changed()

    def save(printing: bool = False) -> None:
        nonlocal saved, template_path
        try:
            content = render() if printing else text()
            if not printing and len(content.encode()) > LIMIT:
                raise ValueError("Templates are limited to 1 MiB.")
            chosen = filedialog.asksaveasfilename(
                parent=dialog,
                defaultextension=".html",
                filetypes=[("HTML", "*.html *.htm")],
                title=tr("Save and Preview" if printing else "Save As..."),
            )
            if not chosen:
                return
            target = Path(chosen)
            if printing and template_path and target.resolve() == template_path.resolve():
                raise ValueError("Choose a separate file for the printable page.")
            write_html(target, content, path)
            if printing:
                webbrowser.open(target.resolve().as_uri())
            else:
                saved, template_path = content, target
                changed()
        except (OSError, ValueError) as error:
            messagebox.showerror(dialog.title(), str(error), parent=dialog)

    def close() -> None:
        if discard():
            if pending:
                dialog.after_cancel(pending)
            dialog.destroy()

    for title, callback in (("Open...", load_file), ("Save As...", save)):
        ttk.Button(bar, text=tr(title), command=callback).pack(side="left", padx=2)
    picker.pack(side="left", padx=6)
    ttk.Button(
        bar, text=tr("Insert Field"), command=lambda: source.insert("insert", picker.get())
    ).pack(side="left")
    ttk.Button(controls, text=tr("Close"), command=close).pack(side="right")
    ttk.Button(controls, text=tr("Save and Preview"), command=lambda: save(True)).pack(
        side="right", padx=5
    )
    source.bind("<<Modified>>", modified)
    source.insert("1.0", DEFAULT)
    source.edit_reset()
    source.focus_set()
    dialog.protocol("WM_DELETE_WINDOW", close)
    return dialog
