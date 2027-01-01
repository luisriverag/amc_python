"""Portable report layouts shared with the web report designer."""

from __future__ import annotations

import json
import re
import subprocess
import tkinter as tk
import webbrowser
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from tkinter import filedialog, messagebox, ttk

from .gui_common import _SERVICE_ERRORS, make_modal, translate_choices
from .library_tools import LABELS, REPORTS
from .preferences import PRINT_MARGINS, PRINT_PAPERS
from .report_design import ACCENTS, ALIGNMENTS, SLOTS, TYPEFACES, WIDTHS, ColumnStyle
from .report_recovery import recover_report
from .texts import local_error
from .translations import local

LAYOUTS = {"table": "Table", "compact": "Compact", "cards": "Movie cards"}
FLAG_KEYS = {"landscape", "covers", "grid_lines", "striped", "page_numbers", "group_pages"}
LIMIT = 128 * 1024


def _popup(menu: tk.Menu, event: tk.Event) -> str:
    keyboard = event.keysym == "F10"
    menu.tk_popup(
        event.widget.winfo_rootx() + 10 if keyboard else event.x_root,
        event.widget.winfo_rooty() + 10 if keyboard else event.y_root,
    )
    return "break"


class ReportTemplates(ttk.Frame):
    """The print window's template list. Opening the window only lists file names."""

    def __init__(
        self,
        parent: ttk.Frame,
        dialog: tk.Toplevel,
        folder: Path,
        load: Callable[[Path | None], None],
    ) -> None:
        super().__init__(parent, padding=(8, 4))
        self.dialog = dialog
        self.folder = folder
        self.load = load
        self.current: Path | None = None
        self.files: dict[Path, str] = {}
        self.tree = ttk.Treeview(self, height=4, selectmode="browse", show="tree headings")
        self.tree.heading("#0", text=local(dialog, "Available templates"))
        self.tree.column("#0", width=180)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.discover()
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.tree.bind("<Return>", self.reload)
        menu = tk.Menu(self.tree, tearoff=False)
        menu.add_command(label=local(dialog, "Refresh"), command=self.reload)
        menu.add_command(
            label=local(dialog, "Load layout"), accelerator="Ctrl+O", command=partial(load, None)
        )
        self.tree.bind("<Button-3>", partial(_popup, menu))
        self.tree.bind("<Shift-F10>", partial(_popup, menu))

    def discover(self) -> None:
        try:
            for path in self.folder.iterdir():
                if path.suffix.casefold() == ".frf" and not path.is_symlink() and path.is_file():
                    self._add(path)
        except OSError:
            # Load layout stays available even if a removable folder went away.
            pass
        self._sort()

    def _add(self, path: Path) -> None:
        if path not in self.files:
            label = path.stem if path.suffix.casefold() == ".frf" else path.name
            self.files[path] = self.tree.insert("", "end", text=label)

    def _sort(self) -> None:
        ordered = sorted(self.files, key=lambda p: (p.stem.casefold(), str(p)))
        self.tree.set_children("", *(self.files[path] for path in ordered))

    def select(self, path: Path | None) -> None:
        if path is not None and path not in self.files:
            self._add(path)
            self._sort()
        self.current = path
        caption = local(self.dialog, "Print Preview")
        if path is not None:
            row = self.files[path]
            if self.tree.selection() != (row,):
                self.tree.selection_set(row)
            self.tree.focus(row)
            self.tree.see(row)
            caption += " · " + str(path)
        elif self.tree.selection():
            self.tree.selection_remove(*self.tree.selection())
        self.dialog.title(caption)

    def _selected(self, event: tk.Event) -> None:
        selected = self.tree.selection()
        if selected and (self.current is None or selected[0] != self.files[self.current]):
            path = next(p for p, item in self.files.items() if item == selected[0])
            self.load(path)
            # If validation failed or the user cancelled, restore the active row.
            if path != self.current:
                self.select(self.current)

    def reload(self, event: tk.Event | None = None) -> str:
        self.discover()
        if self.current is not None:
            self.load(self.current)
        return "break"


def native_designer(
    parent: tk.Toplevel,
    templates: ReportTemplates,
    catalog: Path,
    preferences: Path,
    tags: list[str],
    selected: Path | None = None,
) -> Path | None:
    """Explicit Windows handoff using the AMCReport command-line format."""
    title = local(parent, "Open in AMCReport…")
    chosen = selected or filedialog.askopenfilename(
        parent=parent, title=title, filetypes=(("AMCReport.exe", "*.exe"),)
    )
    if not chosen:
        return None
    try:
        program = Path(chosen).resolve(strict=True)
        if (
            program.name.casefold() != "amcreport.exe"
            or not program.is_file()
            or program.samefile(catalog)
        ):
            raise ValueError("Choose AMCReport.exe from your AMC installation.")
        source = templates.current
        if source is not None and source.suffix.casefold() == ".frf":
            source = source.resolve(strict=True)
            if (
                source.suffix.casefold() != ".frf"
                or not source.is_file()
                or source.samefile(catalog)
            ):
                raise ValueError("Invalid report layout or format")
        else:
            folder = templates.folder if templates.folder.is_dir() else program.parent / "Templates"
            source = folder.resolve(strict=True)
            if not source.is_dir():
                raise ValueError("Invalid report layout or format")
        message = local(
            parent,
            "Only open trusted programs and templates. AMCReport can run template scripts. Send the template path and custom field tags?",
        )
        if not messagebox.askyesno(
            title, f"{message}\n\n{program}\n{source}", parent=parent, default="no"
        ):
            return None
        args = [str(program), str(source)]
        help_file = program.parent / "Languages/English.chm"
        if help_file.is_file() and not help_file.samefile(catalog) and not help_file.is_symlink():
            args.append(str(help_file))
        config = preferences.with_name("AMCReport.ini")
        if not config.is_symlink() and (not config.exists() or not config.samefile(catalog)):
            args.append(str(config.resolve()))
        args.extend("*" + tag for tag in tags)
        subprocess.Popen(args, cwd=program.parent)
        return program
    except (*_SERVICE_ERRORS, RuntimeError, subprocess.SubprocessError) as error:
        messagebox.showerror(title, local_error(parent, error), parent=parent)
        return None


def read_layout(path: Path, fields: list[str]) -> dict[str, str]:
    """Accept data only. Validate the entire layout before modifying any widget."""
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Invalid report layout or format")
    try:
        record = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid report layout or format") from exc
    if (
        not isinstance(record, dict)
        or record.get("kind") != "report"
        or not isinstance(record.get("values"), dict)
    ):
        raise ValueError("Invalid report layout or format")
    values = record["values"]
    allowed: dict[str, tuple[str, ...]] = {
        "template": REPORTS,
        "lang": tuple(LABELS),
        "layout": tuple(LAYOUTS),
        "paper": PRINT_PAPERS,
        "margin": tuple(map(str, PRINT_MARGINS)),
        "typeface": tuple(TYPEFACES),
        "accent": tuple(ACCENTS),
        "point_size": ("", *map(str, range(8, 19))),
        "report_group": ("", *fields),
    }
    text = {"page_header", "page_footer", "heading"}
    selected = []
    for slot in SLOTS:
        allowed[slot] = allowed["report_group"]
        allowed[slot + "_align"] = tuple(ALIGNMENTS)
        allowed[slot + "_width"] = tuple(WIDTHS)
        text.add(slot + "_label")
        if values.get(slot):
            selected.append(values[slot])
    out = {}
    for key, value in values.items():
        if key in FLAG_KEYS or key in (
            "omit_year",
            "omit_director",
            "omit_category",
            "omit_borrower",
        ):
            if type(value) is not bool:
                raise ValueError("Invalid report layout or format")
            out[key] = "1" if value else ""
        elif key in allowed or key in text:
            if (
                not isinstance(value, str)
                or len(value) > 256
                or "\0" in value
                or (key in allowed and value not in allowed[key])
            ):
                raise ValueError("Invalid report layout or format")
            value.encode("utf-8")  # Reject lone surrogates before passing text to Tcl.
            out[key] = value
    if not out or len(set(selected)) != len(selected):
        raise ValueError("Invalid report layout or format")
    return out


def column_settings(
    dialog: tk.Toplevel, title: str, current: ColumnStyle, save: Callable[[ColumnStyle], None]
) -> None:
    panel = tk.Toplevel(dialog)
    panel.title(title)
    panel.transient(dialog)
    for index, key in enumerate(("Column heading", "Relative width", "Alignment")):
        ttk.Label(panel, text=local(dialog, key)).grid(
            row=index, column=0, padx=8, pady=4, sticky="w"
        )
    caption = ttk.Entry(panel, width=28)
    caption.insert(0, current.caption)
    caption.grid(row=0, column=1, padx=8, pady=4)
    boxes: list[ttk.Combobox] = []
    for index, (options, choice) in enumerate(
        ((WIDTHS, str(current.weight or "")), (ALIGNMENTS, current.alignment)), 1
    ):
        box = ttk.Combobox(panel, values=tuple(options.values()), state="readonly")
        box.current(tuple(options).index(choice))
        translate_choices(panel, box)
        box.grid(row=index, column=1, padx=8, pady=4, sticky="ew")
        boxes.append(box)

    def close() -> None:
        panel.destroy()
        dialog.grab_set()

    def apply() -> None:
        save(
            ColumnStyle(
                caption.get().strip()[:80],
                int(tuple(WIDTHS)[boxes[0].current()] or 0),
                tuple(ALIGNMENTS)[boxes[1].current()],
            )
        )
        close()

    ttk.Button(panel, text=local(dialog, "Cancel"), command=close).grid(row=3, column=0, pady=8)
    ttk.Button(panel, text=local(dialog, "Apply"), command=apply).grid(row=3, column=1, pady=8)
    panel.protocol("WM_DELETE_WINDOW", close)
    panel.bind("<Escape>", lambda event: close())
    make_modal(panel, focus=caption)


@dataclass
class DesignerSettings:
    group: str
    size: int
    typeface: str
    flags: dict[str, tk.BooleanVar]
    paper: str
    margin: int
    landscape: bool


def designer(
    dialog: tk.Toplevel,
    options: Mapping[str, str],
    render: Callable[[str, str], str],
    commit: Callable[[str, str], None],
    columns: list[str],
    styles: dict[str, ColumnStyle],
    labels: dict[str, str],
    bands: dict[str, tk.StringVar],
    draft: DesignerSettings,
    native: Callable[[tk.Toplevel], None] | None = None,
) -> None:
    """Preview up to four movies with the same renderer used for the final file."""
    from tkinterweb import HtmlFrame

    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(local(dialog, "Report designer"))
    panel.geometry(
        f"{min(850, panel.winfo_screenwidth() - 48)}x{min(630, panel.winfo_screenheight() - 96)}"
    )
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(1, weight=1)
    bar = ttk.Frame(panel, padding=6)
    bar.grid(row=0, sticky="ew")
    boxes: list[ttk.Combobox] = []
    for name, key, choices in (
        ("Report layout", "layout", LAYOUTS),
        ("Accent color", "accent", ACCENTS),
    ):
        index = len(boxes)
        bar.columnconfigure(index, weight=1, uniform="selectors")
        ttk.Label(bar, text=local(panel, name)).grid(row=0, column=index, sticky="w", padx=5)
        box = ttk.Combobox(bar, state="readonly", values=tuple(choices.values()), width=14)
        box.current(tuple(choices).index(options[key]))
        translate_choices(panel, box)
        box.grid(row=1, column=index, sticky="ew", padx=5)
        boxes.append(box)
    typography = ttk.Frame(bar, padding=(5, 0))
    typography.grid(row=3, columnspan=2, sticky="ew")
    for pos, (caption, items, current) in enumerate(
        (
            ("Typeface", tuple(TYPEFACES.values()), tuple(TYPEFACES).index(draft.typeface)),
            ("Font size", tuple(map(str, range(8, 19))), draft.size - 8),
            ("Group by", ("", *labels.values()), ["", *labels].index(draft.group)),
            ("Paper", PRINT_PAPERS, PRINT_PAPERS.index(draft.paper)),
            ("Margin (mm)", tuple(map(str, PRINT_MARGINS)), PRINT_MARGINS.index(draft.margin)),
            (
                "Orientation",
                tuple(local(panel, n) for n in ("Portrait", "Landscape")),
                int(draft.landscape),
            ),
        )
    ):
        typography.columnconfigure(pos, weight=1)
        ttk.Label(typography, text=local(dialog, caption)).grid(row=0, column=pos, sticky="w")
        box = ttk.Combobox(typography, state="readonly", values=items, width=10)
        box.current(current)
        box.grid(row=1, column=pos, sticky="ew", padx=(0, 8))
        boxes.append(box)
    split = ttk.Panedwindow(panel, orient="horizontal")
    split.grid(row=1, sticky="nsew")
    controls = ttk.Frame(split, padding=6)
    split.add(controls, weight=0)
    preview = HtmlFrame(split, messages_enabled=False)
    split.add(preview, weight=1)
    field = ttk.Combobox(controls, values=tuple(labels.values()), state="readonly", width=22)
    field.current(0)
    field.pack(fill="x")
    chosen = tk.Listbox(controls, exportselection=False, height=6)
    actions = ttk.Frame(controls)
    actions.pack(side="bottom", fill="x", pady=4)
    chosen.pack(expand=True, fill="both", pady=5)
    keys = list(labels)

    def list_columns(index: int = 0) -> None:
        chosen.delete(0, "end")
        for key in columns:
            chosen.insert("end", styles.get(key, ColumnStyle()).caption or labels[key])
        if columns:
            index = min(index, len(columns) - 1)
            chosen.selection_set(index)
            chosen.see(index)

    def edit(action: str) -> None:
        index = next(iter(chosen.curselection()), 0)
        if action == "Add":
            key = keys[field.current()]
            if key in columns:
                list_columns(columns.index(key))
                return
            if len(columns) >= len(SLOTS):
                panel.bell()
                return
            index = len(columns)
            columns.append(key)
        elif not columns:
            field.focus_set()
            return
        elif action == "Remove":
            styles.pop(columns.pop(index), None)
        elif action == "Format…":
            key = columns[index]

            def update(style: ColumnStyle) -> None:
                styles[key] = style
                list_columns(index)
                refresh()

            column_settings(panel, labels[key], styles.get(key, ColumnStyle()), update)
            return
        else:
            target = index + (-1 if action == "Up" else 1)
            if not 0 <= target < len(columns):
                return
            columns.insert(target, columns.pop(index))
            index = target
        list_columns(index)
        refresh()

    actions.columnconfigure((0, 1), weight=1)
    for i, action in enumerate(("Add", "Remove", "Up", "Down", "Format…")):
        ttk.Button(actions, text=local(dialog, action), command=partial(edit, action)).grid(
            row=i // 2, column=i % 2, columnspan=2 if i == 4 else 1, sticky="ew"
        )
    chosen.bind("<Double-1>", lambda event: edit("Format…"))
    chosen.bind("<Return>", lambda event: edit("Format…"))
    chosen.bind("<Delete>", lambda event: edit("Remove"))
    list_columns()

    def drag(event: tk.Event) -> str:
        selection = chosen.curselection()
        if selection and columns:
            target = chosen.nearest(event.y)
            if target != selection[0] and 0 <= target < len(columns):
                columns.insert(target, columns.pop(selection[0]))
                list_columns(target)
                refresh()
        return "break"

    chosen.bind("<B1-Motion>", drag)

    def move_selected(event: tk.Event) -> str:
        edit(event.keysym)
        return "break"

    chosen.bind("<Control-Up>", move_selected)
    chosen.bind("<Control-Down>", move_selected)

    def settings() -> tuple[str, str]:
        draft.typeface = tuple(TYPEFACES)[boxes[2].current()]
        draft.size = int(boxes[3].get())
        draft.group = ["", *labels][boxes[4].current()]
        draft.paper = boxes[5].get()
        draft.margin = int(boxes[6].get())
        draft.landscape = boxes[7].current() == 1
        return tuple(LAYOUTS)[boxes[0].current()], tuple(ACCENTS)[boxes[1].current()]

    def refresh(event: tk.Event | None = None) -> None:
        try:
            preview.load_html(render(*settings()))
        except _SERVICE_ERRORS as error:
            messagebox.showerror(panel.title(), local_error(panel, error), parent=panel)

    strip = ttk.Frame(bar, padding=(5, 4))
    strip.grid(row=2, columnspan=2, sticky="ew")
    for col, (key, label) in enumerate(
        (("heading", "Heading"), ("header", "Page header"), ("footer", "Page footer"))
    ):
        strip.columnconfigure(col, weight=1)
        ttk.Label(strip, text=local(dialog, label)).grid(row=0, column=col, sticky="w")
        entry = ttk.Entry(strip, textvariable=bands[key], width=12)
        entry.grid(row=1, column=col, sticky="ew", padx=(0, 8))
        entry.bind("<Return>", refresh)
        entry.bind("<FocusOut>", refresh)
    switches = ttk.Frame(bar, padding=(5, 4))
    switches.grid(row=4, columnspan=2, sticky="ew")
    for i, (name, caption) in enumerate(
        (
            ("numbered", "Page numbers"),
            ("grid", "Grid lines"),
            ("stripe", "Shade alternate rows"),
            ("breaks", "New page per group"),
        )
    ):
        ttk.Checkbutton(
            switches, text=local(dialog, caption), variable=draft.flags[name], command=refresh
        ).grid(row=0, column=i, padx=(0, 8), sticky="w")

    def close() -> None:
        panel.destroy()
        dialog.grab_set()

    def apply() -> None:
        commit(*settings())
        close()

    footer = ttk.Frame(panel, padding=6)
    footer.grid(row=2, sticky="ew")
    ttk.Label(footer, text=local(dialog, "Sample of up to four movies"), wraplength=280).pack(
        side="left"
    )
    ttk.Button(footer, text=local(dialog, "Apply"), command=apply).pack(side="right", padx=6)
    ttk.Button(footer, text=local(dialog, "Cancel"), command=close).pack(side="right")
    if native:
        ttk.Button(
            footer, text=local(dialog, "Open in AMCReport…"), command=partial(native, panel)
        ).pack(side="right", padx=6)
    for box in boxes:
        box.bind("<<ComboboxSelected>>", refresh)
    panel.protocol("WM_DELETE_WINDOW", close)
    panel.bind("<Escape>", lambda event: close())
    make_modal(panel, focus=boxes[0])
    refresh()


def preview_pages(document: str, capacity: int) -> list[str]:
    """Split only the escaped markup produced by render_report. Keep groups and rows intact."""

    document = re.sub(r'<button onclick="window.print\(\)">.*?</button>', "", document, count=1)
    cards = "<main>" in document
    start, end = ("<main>", "</main>") if cards else ("</thead>", "</table>")
    prefix, _, body = document.partition(start)
    rows, _, suffix = body.partition(end)
    chunks = []
    current: list[str] = []
    used = 0
    for item in rows.split("</article>" if cards else "</tbody>"):
        if not item:
            continue
        description = "class='description'" in item
        size = (5 if cards else 1) + (2 if description else 0) + (8 if "<img " in item else 0)
        size += len(re.sub("<[^>]*>", "", item)) // 80
        if current and ("class='group-page'" in item or used + size > capacity):
            chunks.append("".join(current))
            current = []
            used = 0
        current.append(item + ("</article>" if cards else "</tbody>"))
        used += size
    chunks.append("".join(current))
    return [
        prefix
        + start
        + chunk
        + end
        + suffix.replace(
            "<span data-page-number>1</span>", f"<span data-page-number>{number}</span>"
        )
        for number, chunk in enumerate(chunks, 1)
    ]


def selected_sheets(pages: list[str], expression: str) -> list[str]:
    """FreeReport page lists select each sheet once, in report order."""
    ranges = []
    for item in expression.split(","):
        match = re.fullmatch(r"\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?", item)
        if not match:
            raise ValueError
        start = int(match[1])
        end = int(match[2] or match[1])
        if not 1 <= start <= end <= len(pages):
            raise ValueError
        ranges.append((start, end))
    result = []
    previous = 0
    for start, end in sorted(ranges):
        result.extend(pages[max(previous, start - 1) : end])
        previous = max(previous, end)
    return result


def printable_pages(pages: list[str]) -> str:
    """Combine the selected preview sheets, preserving their original numbering."""
    head, body = pages[0].split("<body ", 1)
    opening = "<body " + body.split(">", 1)[0] + ">"
    sheets = []
    for page in pages:
        content = page.partition(opening)[2].removesuffix("</body></html>")
        sheets.append('<section class="sheet">' + content + "</section>")
    return (
        head.replace("</head>", "<style>.sheet+.sheet{break-before:page}</style></head>")
        + opening
        + "".join(sheets)
        + "</body></html>"
    )


@dataclass(frozen=True)
class PreviewTools:
    templates: ReportTemplates
    load: Callable[[Path | None, tk.Toplevel], None]
    design: Callable[[tk.Toplevel, Callable[[], None]], None]


def page_viewer(
    dialog: tk.Toplevel,
    render: Callable[[], tuple[str, int, int, int]],
    export_rtf: Callable[[tk.Toplevel], None] | None = None,
    print_range: Callable[[tk.Toplevel, list[str]], None] | None = None,
    *,
    classic: PreviewTools | None = None,
) -> None:
    """Browse a fresh rendering of the selected movies without writing a file."""
    from tkinterweb import HtmlFrame

    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(dialog.title())
    panel.geometry(
        f"{min(1080, panel.winfo_screenwidth() - 60)}x{min(740, panel.winfo_screenheight() - 96)}"
    )
    pages: list[str] = []
    page = 0
    mode = "Full page"
    page_width = page_height = 1
    actions = ttk.Frame(panel, padding=6)
    actions.pack(fill="x")
    views = ttk.Frame(panel, padding=(6, 0, 6, 6))
    views.pack(fill="x")
    status = ttk.Label(panel, padding=6)
    status.pack(side="bottom", fill="x")
    workspace = ttk.Frame(panel)
    workspace.pack(fill="both", expand=True)
    area = ttk.Frame(workspace)
    area.pack(side="right", fill="both", expand=True)
    panes = [HtmlFrame(area, messages_enabled=False) for _ in range(2)]
    strip = actions if classic else views
    zoom = ttk.Combobox(
        strip, width=7, values=[f"{n}%" for n in (25, 50, 75, 100, 125, 150, 200, 300, 400)]
    )
    controls: list[ttk.Button] = []

    def resize(event: tk.Event | None = None) -> None:
        if not mode or area.winfo_width() < 10:
            return
        scale = area.winfo_width() / (page_width * (2 if mode == "Two pages" else 1))
        if mode != "Page width":
            scale = min(scale, area.winfo_height() / page_height)
        magnify(round(100 * scale), manual=False)

    def read_zoom() -> int:
        # AMC's ChangeZoom reads just the initial digits (StrToIntTrunc).
        match = re.match(r"[0-9]+", zoom.get().strip())
        if not match or len(match[0]) > 10:
            return 100
        value = int(match[0])
        return value if value <= 2147483647 else 100

    def magnify(value: int | None = None, *, manual: bool = True) -> None:
        nonlocal mode
        if manual:
            mode = ""
        if value is None:
            value = read_zoom()
        value = min(400, max(25, value))
        zoom.set(f"{value}%")
        for pane in panes:
            pane.configure(zoom=value / 100)

    def show(target: int, style: str = "") -> None:
        nonlocal page, mode
        if style:
            mode = style
            if style == "Two pages":
                panes[1].pack(side="left", expand=True, fill="both", padx=3)
            else:
                panes[1].pack_forget()
        page = min(len(pages) - 1, max(0, target))
        jump.configure(to=len(pages))
        jump.set(str(page + 1))
        panes[0].load_html(pages[page])
        second = panes[1].winfo_manager() and page + 1 < len(pages)
        if panes[1].winfo_manager():
            panes[1].load_html(pages[page + 1] if second else "<html></html>")
        for i, button in enumerate(controls):
            button.state(
                ["disabled" if (page == 0 if i < 2 else page == len(pages) - 1) else "!disabled"]
            )
        status.configure(
            text=f"{page + 1}"
            + (f"–{page + 2}" if second else "")
            + f" / {len(pages)}    {local(panel, 'Preview')}"
        )
        resize()

    def refresh() -> None:
        nonlocal pages, page_width, page_height
        try:
            document, width, height, capacity = render()
            pages = preview_pages(document, capacity)
            if print_range:
                for spin in (first, last):
                    spin.configure(to=len(pages))
                page_list.state(["!disabled"])
                page_list.delete(0, "end")
                select_all()
            page_width, page_height = round(width * 96 / 25.4), round(height * 96 / 25.4)
            show(page)
        except _SERVICE_ERRORS as exc:
            messagebox.showerror(panel.title(), local_error(panel, exc), parent=panel)
            if not pages:
                close()

    def close() -> None:
        panel.destroy()
        dialog.grab_set()

    def button(
        bar: ttk.Frame, label: str, command: Callable[[], None], key: str = ""
    ) -> ttk.Button:
        widget = ttk.Button(bar, text=local(panel, label), command=command, width=-4)
        widget.pack(side="left", padx=2)
        if key:
            panel.bind(key, lambda event: widget.invoke())
        return widget

    button(actions, "Refresh", refresh, "<F5>")
    if classic:

        def load(source: Path | None) -> None:
            assert classic is not None
            classic.load(source, panel)
            templates.select(classic.templates.current)
            refresh()

        templates = ReportTemplates(workspace, panel, classic.templates.folder, load)
        templates.configure(padding=0)
        templates.tree.column("#0", width=round(175 * panel.winfo_fpixels("1i") / 96) - 16)
        templates.pack(side="left", fill="y")
        templates.select(classic.templates.current)
        button(actions, "Load layout", partial(load, None), "<Control-o>")
        button(actions, "Report designer", partial(classic.design, panel, refresh), "<F4>")
        ttk.Separator(actions, orient="vertical")
        if print_range:
            button(actions, "Print…", lambda: save_range(print_now=True), "<Control-p>")
        ttk.Separator(actions, orient="vertical")
    controls.extend(
        [
            button(actions, "First", lambda: show(0), "<Control-Home>"),
            button(actions, "Previous", lambda: show(page - 1), "<Prior>"),
            button(actions, "Next", lambda: show(page + 1), "<Next>"),
            button(actions, "Last", lambda: show(len(pages) - 1), "<Control-End>"),
        ]
    )

    def go_to_page(event: tk.Event | None = None) -> str:
        try:
            target = int(jump.get()) - 1
        except ValueError:
            target = page
        show(target)
        return "break"

    def focus_page(event: tk.Event) -> str:
        jump.focus_set()
        jump.selection_range(0, "end")
        return "break"

    navigation = views if classic else actions
    ttk.Label(navigation, text=local(panel, "Go to page")).pack(side="left", padx=(8, 2))
    jump = ttk.Spinbox(navigation, from_=1, to=1, width=5, command=go_to_page)
    jump.pack(side="left", padx=(0, 6))
    jump.bind("<Return>", go_to_page)
    panel.bind("<Control-g>", focus_page)
    button(navigation, "Close", close, "<Escape>")

    def adjust(step: int) -> None:
        magnify(read_zoom() + step)

    def wheel_step(event: tk.Event) -> int:
        if event.num in (4, 5):
            return 1 if event.num == 4 else -1
        return (event.delta > 0) - (event.delta < 0)

    def zoom_wheel(event: tk.Event) -> str:
        if step := wheel_step(event):
            adjust(10 * step)
        return "break"

    def scroll_sheet(index: int, event: tk.Event) -> str | None:
        # Keep Shift+wheel for horizontal scrolling.
        if isinstance(event.state, int) and event.state & 0x0001:
            return None
        if step := wheel_step(event):
            panes[index].yview_scroll(-step, "pages")
        return "break"

    for wheel in ("MouseWheel", "Button-4", "Button-5"):
        panel.bind(f"<Control-{wheel}>", zoom_wheel)
        for index, pane in enumerate(panes):
            # Handle the wheel before the HTML widget scrolls by single lines.
            pane.html.bind(f"<Control-{wheel}>", zoom_wheel)
            pane.html.bind(f"<{wheel}>", partial(scroll_sheet, index))

    def fit(style: str) -> None:
        show(page, style)

    if classic:
        ttk.Separator(actions, orient="vertical")
    for label in ("Full page", "Two pages", "Page width"):
        button(strip, label, partial(fit, label))
    if classic:
        ttk.Separator(actions, orient="vertical")
    minus = button(strip, "−", partial(adjust, -10), "<Control-Next>")
    zoom.pack(side="left", padx=4)
    zoom.bind("<Return>", lambda event: magnify())
    zoom.bind("<<ComboboxSelected>>", lambda event: magnify())
    plus = button(strip, "+", partial(adjust, 10), "<Control-Prior>")
    if classic:
        from .gui_layout import _wrap_toolbar

        slots = [child for child in actions.winfo_children() if isinstance(child, tk.Widget)]
        for widget in slots:
            widget.pack_forget()
        slots.remove(zoom)
        slots.insert(slots.index(minus) + 1, zoom)
        plus.configure(width=2)
        minus.configure(width=2)
        _wrap_toolbar(actions, slots)
    menu = tk.Menu(panel, tearoff=False)
    menu.add_command(label=local(panel, "Refresh"), accelerator="F5", command=refresh)
    menu.add_separator()
    for label in ("Full page", "Two pages", "Page width"):
        menu.add_command(label=local(panel, label), command=partial(fit, label))
    menu.add_command(
        label=local(panel, "Zoom in"), accelerator="Ctrl+PgUp", command=partial(adjust, 10)
    )
    menu.add_command(
        label=local(panel, "Zoom out"), accelerator="Ctrl+PgDn", command=partial(adjust, -10)
    )
    menu.add_separator()
    menu.add_command(
        label=local(panel, "First page"), accelerator="Ctrl+Home", command=lambda: show(0)
    )
    menu.add_command(
        label=local(panel, "Last page"),
        accelerator="Ctrl+End",
        command=lambda: show(len(pages) - 1),
    )
    panel.bind("<Button-3>", partial(_popup, menu))
    panel.bind("<Shift-F10>", partial(_popup, menu))
    if export_rtf:
        button(views, "Export to RTF", partial(export_rtf, panel))
    if print_range:
        output = ttk.Frame(panel, padding=(6, 0, 6, 6))
        output.pack(before=workspace, fill="x")

        def boundary(label: str) -> ttk.Spinbox:
            ttk.Label(output, text=local(panel, label)).pack(side="left", padx=(0, 5))
            spin = ttk.Spinbox(output, from_=1, to=1, width=5)
            spin.pack(side="left", padx=(0, 9))
            return spin

        first = boundary("From page")
        last = boundary("To page")

        custom = tk.BooleanVar(panel)
        options = ttk.Frame(panel, padding=(6, 0, 6, 6))
        options.pack(before=workspace, fill="x")
        page_list = ttk.Entry(options, width=22)

        def set_mode() -> None:
            for spin in (first, last):
                spin.state(["disabled" if custom.get() else "!disabled"])
            page_list.state(["!disabled" if custom.get() else "disabled"])
            if custom.get():
                page_list.focus_set()
                page_list.selection_range(0, "end")

        def select_page() -> None:
            custom.set(False)
            set_mode()
            first.set(str(page + 1))
            last.set(str(page + 1))

        def select_all() -> None:
            custom.set(False)
            set_mode()
            first.set("1")
            last.set(str(len(pages)))

        ttk.Checkbutton(
            options, text=local(panel, "Page list"), variable=custom, command=set_mode
        ).pack(side="left")
        page_list.pack(side="left", padx=6)
        ttk.Label(options, text="1, 3-5, 8").pack(side="left", padx=(0, 12))
        button(options, "All pages", select_all)

        spool: TemporaryDirectory[str] | None = None

        def cleanup(event: tk.Event) -> None:
            if event.widget is panel and spool is not None:
                spool.cleanup()

        panel.bind("<Destroy>", cleanup, add="+")

        def save_range(*, print_now: bool = False) -> None:
            nonlocal spool
            try:
                if custom.get():
                    selected_pages = selected_sheets(pages, page_list.get())
                else:
                    begin, end = int(first.get()), int(last.get())
                    if not 1 <= begin <= end <= len(pages):
                        raise ValueError
                    selected_pages = pages[begin - 1 : end]
            except ValueError:
                (page_list if custom.get() else first).focus_set()
                status.configure(text=local(panel, "Choose a valid page range."))
                panel.bell()
                return
            if not print_now:
                print_range(panel, selected_pages)
                return
            try:
                if spool is None:
                    spool = TemporaryDirectory(prefix="amc-print-", ignore_cleanup_errors=True)
                document = printable_pages(selected_pages).replace(
                    "</body>",
                    "<script>window.addEventListener('load', () => window.print());</script></body>",
                )
                # A browser may still be loading the previous selection.
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=spool.name, suffix=".html", delete=False
                ) as stream:
                    stream.write(document)
                    target = Path(stream.name)
                if not webbrowser.open(target.as_uri()):
                    raise ValueError("Cannot open the print dialog. Use Save and Preview instead.")
            except (*_SERVICE_ERRORS, webbrowser.Error) as error:
                messagebox.showerror(panel.title(), local_error(panel, error), parent=panel)

        button(options, "Current page", select_page)
        if not classic:
            button(output, "Print…", partial(save_range, print_now=True), "<Control-p>")
        button(output, "Save and Preview", save_range)
    panes[0].pack(side="left", fill="both", expand=True, padx=3)
    area.bind("<Configure>", resize)
    panel.protocol("WM_DELETE_WINDOW", close)
    make_modal(panel)
    refresh()


def recover_fields(path: Path, fields: list[str]) -> list[str]:
    return recover_report(path, fields).columns
