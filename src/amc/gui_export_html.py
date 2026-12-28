"""The export dialog for Ant Movie Catalog's own HTML templates."""

from __future__ import annotations

import os
import re
import tkinter as tk
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import custom_field_definitions
from .dialog_keys import keep_tab
from .gui_common import _SERVICE_ERRORS, make_modal, scrollable_settings
from .gui_export import ExportDialog, flag_text, open_exported, remember_export
from .gui_folders import pick
from .gui_saved_choices import SettingsBar
from .html_template import FilesExistError, TemplateDraft, _read_template, template_tags
from .template_editor import DEFAULT, LIMIT, highlight_source, insert_tag, number_lines, write_html
from .template_files import recent_templates, remember_templates
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def _pixels(text: str) -> int | None:
    """Read a picture size. A blank field means no limit."""
    text = text.strip()
    if not text:
        return None
    if not text.isdecimal() or len(text) > 8:
        raise ValueError("Enter picture sizes as whole numbers.")
    return int(text)


_SERVER_SUFFIXES = (".php", ".asp", ".shtml")
_PAGE_SUFFIXES = (".html", ".htm", *_SERVER_SUFFIXES)
_TEXTS = (
    "full_template",
    "individual_template",
    "individual_filename",
    "picture_directory",
    "max_width",
    "max_height",
    "extra_width",
    "extra_height",
)
_FLAGS = ("full", "individual", "copy_pictures", "pictures_only_if_missing", "extra_pictures")


def _export_html_template(self: CatalogWindow, destination: str) -> None:
    """Render Ant Movie Catalog's own $$TAG_NAME HTML templates."""
    HtmlTemplateDialog(self, destination)


def _set_state(widgets: list[ttk.Widget], enabled: bool) -> None:
    for widget in widgets:
        widget.state(["!disabled" if enabled else "disabled"])


class HtmlTemplateDialog:
    """Choose templates for the full catalog page and for one page per movie.

    Distinct from AMC Python's own {{MOVIES}} export: this takes real AMC template files,
    like the "Full" and "Individual" tabs of the original. See amc.html_template for the tags.
    """

    def __init__(self, window: CatalogWindow, destination: str) -> None:
        self.window = window
        self.destination = destination
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title("Export HTML template")
        dialog.transient(window.winfo_toplevel())
        self.formats = ttk.Notebook(scrollable_settings(dialog))
        self.formats.pack(fill="both", expand=True)
        self.body = body = ttk.Frame(self.formats)
        self.formats.add(body, text="HTML")
        self.panels: dict[str, ttk.Frame] = {}
        self.exports: dict[str, ExportDialog] = {}
        for name in ("csv", "xml", "sql", "json", "amc"):
            page = ttk.Frame(self.formats)
            self.panels[name] = page
            self.formats.add(page, text=name.upper())
        self.full = tk.BooleanVar(value=True)
        self.full_template = tk.StringVar()
        self.individual = tk.BooleanVar(value=False)
        self.individual_template = tk.StringVar()
        self.individual_dir = tk.StringVar()
        self.individual_filename = tk.StringVar(value="{number}.html")
        self.copy_pictures = tk.BooleanVar(value=False)
        self.picture_directory = tk.StringVar(value="pictures")
        self.pictures_only_if_missing = tk.BooleanVar(value=False)
        self.extra_pictures = tk.BooleanVar(value=False)
        self.include_path = tk.BooleanVar(dialog)
        self.drafts: dict[bool, tk.Text] = {}
        self.originals: dict[bool, Path | None] = {}
        self.baseline: dict[bool, str] = {}
        self.max_width = tk.StringVar()
        self.max_height = tk.StringVar()
        self.extra_width = tk.StringVar()
        self.extra_height = tk.StringVar()
        self.line_break = tk.StringVar(value="<br>")
        full_entry = self._build_templates()
        self._build_pictures()
        self.scope, self.sort, row = window._build_export_scope_controls(body, 10)
        ttk.Label(body, text=local(window, "The template decides which fields appear.")).grid(
            row=row, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0)
        )
        self.open_after = tk.BooleanVar(value=False)
        line = ttk.Frame(body)
        line.grid(row=row + 1, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
        ttk.Checkbutton(
            line, text=local(window, "Open the exported file"), variable=self.open_after
        ).pack(side="left")
        ttk.Label(line, text=local(window, "Replace line breaks with")).pack(
            side="left", padx=(16, 4)
        )
        ttk.Entry(line, textvariable=self.line_break, width=10).pack(side="left")
        self.saved = SettingsBar(
            window,
            dialog,
            body,
            "html_template",
            read=self.values,
            apply=self.apply,
            check=self.check,
        )
        self.saved.frame.grid(row=row + 2, column=0, columnspan=3, sticky="w", padx=8, pady=(12, 0))
        buttons = ttk.Frame(dialog)
        buttons.grid(row=2, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=local(window, "Cancel"), command=self.cancel).pack(
            side="left", padx=(0, 4)
        )
        self.preview_button = ttk.Button(
            buttons, text=local(window, "Preview Export"), command=self.preview_format
        )
        self.preview_button.pack(side="left", padx=4)
        self.preview_button.state(["disabled"])
        ttk.Button(buttons, text=local(window, "Export..."), command=self.export_format).pack(
            side="left"
        )
        self.formats.bind("<<NotebookTabChanged>>", self.select_format)
        formats = ttk.Menubutton(buttons, text=local(dialog, "Open separately…"))
        choices = tk.Menu(formats, tearoff=False)
        formats.configure(menu=choices)
        for name in ("csv", "xml", "sql", "json", "amc"):
            choices.add_command(label=name.upper(), command=partial(self.other_format, name))
        formats.pack(side="left", padx=4)
        self.build_editor(row + 3)
        dialog.protocol("WM_DELETE_WINDOW", self.cancel)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(3, weight=1)

        def help_text() -> None:
            messagebox.showinfo(
                local(dialog, "Help"),
                local(
                    dialog,
                    "Edit each template in its own tab. Preview shows the chosen scope or the first movie. Export selected writes only the current tab.",
                ),
                parent=dialog,
            )

        dialog.bind("<F1>", lambda event: help_text())
        ttk.Button(buttons, text=local(window, "Help"), width=-4, command=help_text).pack(
            side="left", padx=4
        )
        make_modal(dialog, focus=full_entry)

    def format_name(self) -> str:
        # Select by widget identity, independent of how the tab is labeled.
        selected = self.formats.select()
        return next((name for name, panel in self.panels.items() if str(panel) == selected), "html")

    def select_format(self, event: tk.Event | None = None) -> None:
        name = self.format_name()
        self.preview_button.state(["disabled" if name in ("html", "sql") else "!disabled"])
        if name == "html" or name in self.exports:
            return
        export = ExportDialog(
            self.window,
            "",
            name,
            destination_exists=False,
            embedded=(self.dialog, self.panels[name]),
        )
        export.scope.set(self.scope.get())
        export.sort.set_text(self.sort.text())
        self.exports[name] = export

    def preview_format(self) -> None:
        self.select_format()
        if self.format_name() not in ("html", "sql"):
            self.exports[self.format_name()].preview()

    def export_format(self) -> None:
        name = self.format_name()
        if name == "html":
            self.accept()
            return
        self.select_format()
        target = self.choose_target(name)
        if target:
            export = self.exports[name]
            export.destination = target
            export.destination_exists = Path(target).exists()
            export.accept()

    def choose_target(self, name: str) -> str | None:
        target = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=local(self.dialog, "Export catalog"),
            defaultextension="." + name,
            filetypes=((name.upper(), "*." + name),),
        )
        if not target:
            return None
        path = Path(target)
        if path.suffix.casefold() != "." + name or path.resolve() == self.window.path.resolve():
            self._refuse(
                "Choose another name. This file is the open catalog."
                if path.resolve() == self.window.path.resolve()
                else "Check the file extension."
            )
            return None
        return str(target)

    def other_format(self, name: str) -> None:
        target = self.choose_target(name)
        if not target:
            return
        export = ExportDialog(self.window, target, name, destination_exists=Path(target).exists())
        export.scope.set(self.scope.get())
        export.sort.set_text(self.sort.text())
        export.dialog.transient(self.dialog)

        def restore(event: tk.Event) -> None:
            if event.widget == export.dialog and self.dialog.winfo_exists():
                self.dialog.grab_set()

        export.dialog.bind("<Destroy>", restore, add="+")

    def display(self, full: bool) -> None:
        """Show the active draft without saving files or running template code."""
        from tkinterweb import HtmlFrame

        from .catalog import Catalog
        from .sorting import sort_by_keys
        from .template_editor import layout_html

        try:
            if self.use_draft[full].get():
                source = self.text(full)
            elif name := self.path_controls[full].get():
                source = _read_template(Path(name), LIMIT)
            else:
                source = ""
            if not source.strip():
                self._refuse(
                    "Choose a template file for the full catalog page."
                    if full
                    else "Choose a template file for individual movie pages."
                )
                return
            catalog = self.window.service.catalog
            items = self.window._movies_by_scope(self.scope.get())
            records = list(catalog) if items is None else items
            if not records:
                self._refuse("No movies match that scope.")
                return
            movies = sort_by_keys(records, catalog.metadata, self.sort.keys())
            preview = layout_html(
                source,
                Catalog(movies, metadata=catalog.metadata),
                movies[0],
                whole_catalog=full,
                source_name=str(self.window.path.resolve())
                if self.include_path.get()
                else self.window.path.name,
                individual_filename=self.pattern() if self.individual.get() else "{number}.html",
            )
        except _SERVICE_ERRORS as error:
            self._refuse(local_error(self.dialog, error))
            return
        panel = tk.Toplevel(self.dialog)
        panel.transient(self.dialog)
        panel.title(local(self.dialog, "Full catalog page" if full else "Individual movie pages"))
        panel.geometry("760x520")

        def close() -> None:
            panel.destroy()
            self.dialog.grab_set()
            self.drafts[full].focus_set()

        ttk.Button(panel, text=local(panel, "Close"), command=close).pack(side="bottom", pady=4)
        html = HtmlFrame(panel, messages_enabled=False)
        html.pack(fill="both", expand=True)
        html.load_html(preview)
        panel.bind("<Escape>", lambda event: close())
        panel.protocol("WM_DELETE_WINDOW", close)
        make_modal(panel)

    def build_editor(self, span: int) -> None:
        """A draft overrides a template path only when the user explicitly enables it."""
        panel = ttk.Frame(self.body, padding=8)
        panel.grid(row=0, column=3, rowspan=span, sticky="nsew")
        self.tabs = ttk.Notebook(panel)
        self.use_draft: dict[bool, tk.BooleanVar] = {}
        self.path_controls = {True: self.full_template, False: self.individual_template}
        self.include = {True: self.full, False: self.individual}
        say = partial(local, self.window)
        for full, title in ((True, "Full catalog page"), (False, "Individual movie pages")):
            page = ttk.Frame(self.tabs, padding=6)
            self.tabs.add(page, text=say(title))
            self.use_draft[full] = tk.BooleanVar(page)
            ttk.Checkbutton(
                page,
                text=say("Use edited source instead of file"),
                variable=self.use_draft[full],
                command=partial(self.enable, full),
            ).pack(anchor="w")
            bar = ttk.Frame(page)
            bar.pack(fill="x", pady=4)
            for label, action in (
                ("New", self.new_draft),
                ("Load", self.load_draft),
                ("Save As...", self.save_draft),
                ("Preview", self.display),
            ):
                ttk.Button(bar, text=say(label), width=-6, command=partial(action, full)).pack(
                    side="left", padx=2
                )
            frame = ttk.Frame(page)
            frame.pack(fill="both", expand=True)
            source = tk.Text(
                frame,
                undo=True,
                maxundo=100,
                wrap="word",
                width=36,
                height=12,
                font="TkFixedFont",
                padx=4,
            )
            self.drafts[full] = source
            keep_tab(source)
            number_lines(frame, source)
            source.bind("<<Modified>>", partial(self.edited, full))
        self.tabs.pack(fill="both", expand=True)
        tags = ttk.Frame(panel)
        tags.pack(fill="x", pady=5)
        custom = [
            field.tag for field in custom_field_definitions(self.window.service.catalog.metadata)
        ]
        self.picker = ttk.Combobox(tags, values=template_tags(custom), state="readonly", width=22)
        self.picker.set("$$ITEM_FORMATTEDTITLE")
        self.picker.pack(side="left", fill="x", expand=True)
        ttk.Button(
            tags,
            text=say("Insert Field"),
            command=lambda: insert_tag(self.drafts[self.active()], self.picker.get()),
        ).pack(side="left", padx=4)
        ttk.Checkbutton(
            panel, text=say("Include local catalog path in $$FILEPATH"), variable=self.include_path
        ).pack(anchor="w")
        self.example = ttk.Label(panel, text="", wraplength=310)
        self.example.pack(anchor="w", pady=5)
        self.individual_filename.trace_add("write", self.example_name)
        self.example_name()
        actions = ttk.Frame(panel)
        actions.pack(fill="x")
        ttk.Button(
            actions, text=say("Export selected"), command=partial(self.export_tabs, False)
        ).pack(side="right")
        ttk.Button(actions, text=say("Export both"), command=partial(self.export_tabs, True)).pack(
            side="right", padx=6
        )

    def active(self) -> bool:
        return self.tabs.index("current") == 0

    def enable(self, full: bool) -> None:
        if self.use_draft[full].get():
            self.include[full].set(True)

    def edited(self, full: bool, _event: tk.Event) -> None:
        source = self.drafts[full]
        if source.edit_modified():
            source.edit_modified(False)
            highlight_source(source)
            self.use_draft[full].set(True)
            self.enable(full)

    def text(self, full: bool) -> str:
        return self.drafts[full].get("1.0", "end-1c")

    def set_draft(self, full: bool, draft: TemplateDraft) -> None:
        self.tabs.select(0 if full else 1)
        self.originals[full] = draft.path
        source = self.drafts[full]
        source.delete("1.0", "end")
        source.insert("1.0", draft.text)
        highlight_source(source)
        source.edit_reset()
        source.edit_modified(False)
        self.baseline[full] = self.text(full)
        self.use_draft[full].set(True)
        self.enable(full)
        source.focus_set()

    def discard(self, *tabs: bool) -> bool:
        return all(self.text(t) == self.baseline.get(t, "") for t in tabs) or messagebox.askyesno(
            self.dialog.title(),
            local(self.window, "Discard unsaved changes?"),
            parent=self.dialog,
            default=messagebox.NO,
        )

    def cancel(self) -> None:
        if self.discard(True, False):
            self.dialog.destroy()

    def new_draft(self, full: bool) -> None:
        if self.discard(full):
            self.set_draft(
                full,
                TemplateDraft("$$ITEM_BEGIN\n" + DEFAULT + "\n$$ITEM_END" if full else DEFAULT),
            )

    def load_draft(self, full: bool) -> None:
        name = self.path_controls[full].get()
        if not name:
            self.browse_template(self.path_controls[full], local(self.window, "HTML template"))
            name = self.path_controls[full].get()
        if not name or not self.discard(full):
            return
        try:
            path = Path(name)
            self.set_draft(full, TemplateDraft(_read_template(path, LIMIT), path))
        except _SERVICE_ERRORS as error:
            self._refuse(local_error(self.dialog, error))

    def save_draft(self, full: bool) -> None:
        name = pick(
            self.window,
            "templates",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=local(self.window, "Save As..."),
            defaultextension=".html",
            filetypes=(("HTML", "*.html *.htm"),),
        )
        if not name:
            return
        try:
            content = self.text(full)
            if len(content.encode()) > LIMIT:
                raise ValueError("Templates are limited to 1 MiB.")
            path = Path(name)
            if path.resolve() == Path(self.destination).resolve():
                raise ValueError("Choose a separate file for the printable page.")
            write_html(path, content, self.window.path)
            self.path_controls[full].set(str(path))
            self.originals[full] = path
            self.baseline[full] = content
            remember_templates(self.window, str(path))
        except _SERVICE_ERRORS as error:
            self._refuse(local_error(self.dialog, error))

    def pattern(self) -> str:
        pattern = self.individual_filename.get() or "{number}"
        if not Path(pattern).suffix:
            extension = Path(self.destination).suffix.lower()
            pattern += extension if extension in _PAGE_SUFFIXES else ".html"
        if not re.fullmatch(
            r'[^{}\\/:*?"<>|\x00-\x1f]{0,80}\{number(?::0[1-9]d)?\}[^{}\\/:*?"<>|\x00-\x1f]{0,80}\.(?:html?|php|asp|shtml)',
            pattern,
        ):
            raise ValueError("Use a filename such as movie-{number}.html.")
        return pattern

    def example_name(self, *_args: str) -> None:
        try:
            first = next(iter(self.window.service.catalog), None)
            text = self.pattern().format(number=first.number if first else 1)
            self.example.configure(text=local(self.window, "Filename pattern:") + " " + text)
        except ValueError as error:
            self.example.configure(text=local_error(self.dialog, error))

    def export_tabs(self, both: bool) -> None:
        self.full.set(both or self.active())
        self.individual.set(both or not self.active())
        self.accept()

    def template(self, full: bool) -> str | TemplateDraft | None:
        if not self.include[full].get():
            return None
        if self.use_draft[full].get():
            text = self.text(full)
            return TemplateDraft(text, self.originals.get(full)) if text.strip() else None
        return self.path_controls[full].get() or None

    def browse_template(self, target: tk.StringVar, title: str) -> None:
        chosen = pick(
            self.window,
            "templates",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=title,
            filetypes=(("HTML template", "*.html *.htm"), ("All files", "*")),
        )
        if chosen:
            target.set(chosen)

    def browse_dir(self) -> None:
        chosen = pick(
            self.window,
            "export",
            filedialog.askdirectory,
            parent=self.dialog,
            title=local(self.dialog, "Choose a folder for individual movie pages"),
        )
        if chosen:
            self.individual_dir.set(chosen)

    def _build_templates(self) -> ttk.Combobox:
        dialog = self.body
        recent = recent_templates(self.window)

        def label(text: str, row: int, pady: tuple[int, int] = (0, 0)) -> None:
            ttk.Label(dialog, text=text).grid(
                row=row, column=0, sticky="w", padx=(24, 8), pady=pady
            )

        ttk.Checkbutton(dialog, text="Full catalog page", variable=self.full).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0)
        )
        label("Template:", 1)
        full_entry = ttk.Combobox(dialog, textvariable=self.full_template, values=recent, width=40)
        full_entry.grid(row=1, column=1, sticky="we", pady=(0, 8))
        full_browse = ttk.Button(
            dialog,
            text="Browse...",
            command=lambda: self.browse_template(
                self.full_template, "Choose a full-catalog template"
            ),
        )
        full_browse.grid(row=1, column=2, padx=8, pady=(0, 8))
        ttk.Checkbutton(dialog, text="Individual movie pages", variable=self.individual).grid(
            row=2, column=0, columnspan=3, sticky="w", padx=8
        )
        label("Template:", 3)
        page_entry = ttk.Combobox(
            dialog, textvariable=self.individual_template, values=recent, width=40
        )
        page_entry.grid(row=3, column=1, sticky="we")
        page_browse = ttk.Button(
            dialog,
            text="Browse...",
            command=lambda: self.browse_template(
                self.individual_template, "Choose an individual-movie template"
            ),
        )
        page_browse.grid(row=3, column=2, padx=8)
        label("Folder:", 4, (4, 0))
        dir_entry = ttk.Entry(dialog, textvariable=self.individual_dir, width=40)
        dir_entry.grid(row=4, column=1, sticky="we", pady=(4, 0))
        dir_browse = ttk.Button(dialog, text="Browse...", command=self.browse_dir)
        dir_browse.grid(row=4, column=2, padx=8, pady=(4, 0))
        label("Filename pattern:", 5, (4, 8))
        filename_entry = ttk.Entry(dialog, textvariable=self.individual_filename, width=40)
        filename_entry.grid(row=5, column=1, sticky="we", pady=(4, 8))
        self._follow(self.individual, [page_entry, page_browse, dir_entry, dir_browse])
        extension = ttk.Combobox(dialog, values=(*_PAGE_SUFFIXES, ""), state="readonly", width=7)
        extension.grid(row=5, column=2, padx=8, pady=(4, 8))

        def update_extension(*_args: str) -> None:
            suffix = Path(self.individual_filename.get()).suffix
            extension.set(suffix if suffix in _PAGE_SUFFIXES else "")

        def set_extension(_event: tk.Event) -> None:
            current = self.individual_filename.get() or "{number}"
            self.individual_filename.set(
                re.sub(r"(?i)\.(?:html?|php|asp|shtml)$", "", current) + extension.get()
            )

        update_extension()
        extension.bind("<<ComboboxSelected>>", set_extension)
        self.individual_filename.trace_add("write", update_extension)
        self._follow(self.individual, [filename_entry, extension])
        self._follow(self.full, [full_entry, full_browse])
        return full_entry

    def _follow(self, variable: tk.BooleanVar, widgets: list[ttk.Widget]) -> None:
        """Enable the widgets while the box is ticked."""
        _set_state(widgets, variable.get())
        variable.trace_add("write", lambda *_args: _set_state(widgets, variable.get()))

    def _build_pictures(self) -> None:
        dialog, window = self.body, self.window
        ttk.Checkbutton(dialog, text="Copy pictures", variable=self.copy_pictures).grid(
            row=6, column=0, columnspan=3, sticky="w", padx=8
        )
        ttk.Label(dialog, text="Picture folder:").grid(
            row=7, column=0, sticky="w", padx=(24, 8), pady=(4, 8)
        )
        folder = ttk.Entry(dialog, textvariable=self.picture_directory, width=40)
        folder.grid(row=7, column=1, sticky="we", pady=(4, 8))
        missing = ttk.Checkbutton(
            dialog, text="Only if missing", variable=self.pictures_only_if_missing
        )
        missing.grid(row=7, column=2, sticky="w", padx=8, pady=(4, 8))
        extras = ttk.Checkbutton(
            dialog, text=local(window, "Include Extra pictures"), variable=self.extra_pictures
        )
        extras.grid(row=8, column=0, columnspan=3, sticky="w", padx=(24, 8))
        widgets: list[ttk.Widget] = [folder, missing, extras]
        sizes = ttk.Frame(dialog)
        sizes.grid(row=9, column=0, columnspan=3, sticky="w", padx=(24, 8), pady=(4, 0))
        extra_entries: list[ttk.Widget] = []
        for row, (caption, width, height) in enumerate(
            (
                ("Movies", self.max_width, self.max_height),
                ("Extras", self.extra_width, self.extra_height),
            )
        ):
            ttk.Label(sizes, text=local(window, caption)).grid(
                row=row, column=0, sticky="w", padx=(0, 8)
            )
            for col, (label, size) in enumerate(
                (("Maximum width", width), ("Maximum height", height))
            ):
                ttk.Label(sizes, text=local(window, label)).grid(
                    row=row, column=1 + 2 * col, sticky="w", padx=(0, 4)
                )
                entry = ttk.Entry(sizes, textvariable=size, width=7)
                entry.grid(row=row, column=2 + 2 * col, padx=(0, 12))
                (extra_entries if row else widgets).append(entry)
        ttk.Label(sizes, text=local(window, "Blank Extra limits use the movie limits.")).grid(
            row=2, columnspan=5, sticky="w"
        )
        self._follow(self.copy_pictures, widgets)

        def sync(*args: object) -> None:
            _set_state(extra_entries, self.copy_pictures.get() and self.extra_pictures.get())

        self.copy_pictures.trace_add("write", sync)
        self.extra_pictures.trace_add("write", sync)
        sync()

    def extra_limits(self) -> tuple[int | None, int | None] | None:
        if not (self.copy_pictures.get() and self.extra_pictures.get()):
            return None
        width, height = _pixels(self.extra_width.get()), _pixels(self.extra_height.get())
        return None if width is None and height is None else (width, height)

    def values(self) -> dict[str, str]:
        """Return the choices to remember. The page folder is left out on purpose."""
        return {
            "scope": self.scope.get(),
            "sort": self.sort.text(),
            "open": flag_text(self.open_after.get()),
            "line_break": self.line_break.get(),
            **{name: getattr(self, name).get() for name in _TEXTS},
            **{name: flag_text(getattr(self, name).get()) for name in _FLAGS},
        }

    def apply(self, values: Mapping[str, str]) -> list[str]:
        missing = self.sort.set_text(values.get("sort", ""))
        self.scope.set(values.get("scope", "all"))
        self.open_after.set(values.get("open") == "1")
        self.line_break.set(values.get("line_break", "<br>"))
        self.individual_dir.set("")
        for name in _TEXTS[:2]:
            path = values.get(name, "")
            if path and not os.path.isfile(path):
                missing.append(path)
                path = ""
            getattr(self, name).set(path)
        for name in _TEXTS[2:]:
            getattr(self, name).set(values.get(name, ""))
        for name in _FLAGS:
            getattr(self, name).set(values.get(name) == "1")
        return missing

    def check(self) -> None:
        self.sort.keys()
        self.extra_limits()
        for size in (self.max_width, self.max_height):
            _pixels(size.get())

    def _refuse(self, text: str) -> None:
        messagebox.showerror(
            local(self.dialog, "Export HTML template"),
            local(self.window, text),
            parent=self.dialog,
        )

    def _may_replace(self, paths: list[Path]) -> bool:
        """Name the files that would be lost. The save window already asked about the page."""
        page = Path(self.destination).absolute()
        paths = [path for path in paths if path.absolute() != page]
        if not paths:
            return True
        names = [str(path) for path in paths[:8]]
        if len(paths) > len(names):
            names.append(f"(+{len(paths) - len(names)})")
        return messagebox.askyesno(
            local(self.dialog, "Replace files?"),
            local(self.window, "This export replaces {count} existing files:").format(
                count=len(paths)
            )
            + "\n"
            + "\n".join(names),
            parent=self.dialog,
            default=messagebox.NO,
            icon=messagebox.WARNING,
        )

    def accept(self) -> None:
        full, individual = self.full.get(), self.individual.get()
        if not full and not individual:
            self._refuse("Choose at least one of Full catalog page or Individual movie pages.")
            return
        full_source = self.template(True)
        individual_source = self.template(False)
        if full and not full_source:
            self._refuse("Choose a template file for the full catalog page.")
            return
        if individual and not individual_source:
            self._refuse("Choose a template file for individual movie pages.")
            return
        movies = self.window._movies_by_scope(self.scope.get())
        if movies is not None and not movies:
            self._refuse("No movies match that scope.")
            return
        unresized: list[str] = []
        copying = self.copy_pictures.get()

        def export(replace_files: bool) -> list[Path]:
            unresized.clear()
            return self.window.service.export_html_template(
                self.destination,
                full_template=full_source,
                include_catalog_path=self.include_path.get(),
                individual_template=individual_source,
                individual_dir=self.individual_dir.get() or None,
                individual_filename=self.pattern() if individual else "{number}.html",
                line_break=self.line_break.get(),
                movies=movies,
                **self.sort.arguments(),
                copy_pictures=copying,
                picture_directory=self.picture_directory.get() or "pictures",
                pictures_only_if_missing=self.pictures_only_if_missing.get(),
                extra_pictures=copying and self.extra_pictures.get(),
                max_width=_pixels(self.max_width.get()) if copying else None,
                max_height=_pixels(self.max_height.get()) if copying else None,
                extra_limits=self.extra_limits(),
                unresized=unresized,
                replace_files=replace_files,
            )

        try:
            try:
                if individual and Path(self.pattern()).suffix in _SERVER_SUFFIXES:
                    if not messagebox.askyesno(
                        local(self.dialog, "Export HTML template"),
                        local(
                            self.dialog,
                            "A web server may execute these files. Only publish trusted templates and catalog data. Continue?",
                        ),
                        parent=self.dialog,
                        default=messagebox.NO,
                        icon=messagebox.WARNING,
                    ):
                        return
                written = export(False)
            except FilesExistError as existing:
                if not self._may_replace(existing.paths):
                    return
                written = export(True)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Could not export catalog"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.saved.remember()
        remember_export(self.window, self.destination)
        open_after = self.open_after.get()
        if all(self.text(t) == self.baseline.get(t, "") for t in (True, False)):
            self.dialog.destroy()
        remember_templates(
            self.window,
            *(path for path in (full_source, individual_source) if isinstance(path, str)),
        )
        message = "\n".join(
            [
                local(self.window, "Wrote {count} file(s).").format(count=len(written)),
                *unresized[:10],
            ]
        )
        if len(unresized) > 10:
            message += f"\n(+{len(unresized) - 10})"
        messagebox.showinfo(local(self.window, "Export complete"), message, parent=self.window)
        if open_after and full:
            open_exported(self.window, self.destination)
