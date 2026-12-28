"""Portable report layouts shared with the web report designer."""

from __future__ import annotations

import json
import re
import tkinter as tk
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tkinter import messagebox, ttk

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


def page_viewer(
    dialog: tk.Toplevel,
    render: Callable[[], tuple[str, int, int, int]],
    export_rtf: Callable[[tk.Toplevel], None] | None = None,
    print_range: Callable[[tk.Toplevel, list[str]], None] | None = None,
) -> None:
    """Browse a fresh rendering of the selected movies without writing a file."""
    from tkinterweb import HtmlFrame

    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(local(dialog, "Print Preview"))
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
    area = ttk.Frame(panel)
    area.pack(fill="both", expand=True)
    panes = [HtmlFrame(area, messages_enabled=False) for _ in range(2)]
    zoom = ttk.Combobox(
        views, width=7, values=[f"{n}%" for n in (25, 50, 75, 100, 125, 150, 200, 300, 400)]
    )
    controls: list[ttk.Button] = []

    def resize(event: tk.Event | None = None) -> None:
        if not mode or area.winfo_width() < 10:
            return
        scale = area.winfo_width() / (page_width * (2 if mode == "Two pages" else 1))
        if mode != "Page width":
            scale = min(scale, area.winfo_height() / page_height)
        magnify(round(100 * scale), manual=False)

    def magnify(value: int = 0, *, manual: bool = True) -> None:
        nonlocal mode
        if manual:
            mode = ""
        if not value:
            try:
                value = int(zoom.get().strip().rstrip("%"))
            except ValueError:
                value = 100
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
                for spin, value in ((first, 1), (last, len(pages))):
                    spin.configure(to=len(pages))
                    spin.set(str(value))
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

    ttk.Label(actions, text=local(panel, "Go to page")).pack(side="left", padx=(8, 2))
    jump = ttk.Spinbox(actions, from_=1, to=1, width=5, command=go_to_page)
    jump.pack(side="left", padx=(0, 6))
    jump.bind("<Return>", go_to_page)
    panel.bind("<Control-g>", focus_page)
    button(actions, "Close", close, "<Escape>")

    def adjust(step: int) -> None:
        try:
            value = int(zoom.get().strip().rstrip("%"))
        except ValueError:
            value = 100
        magnify(max(25, value + step))

    def fit(style: str) -> None:
        show(page, style)

    for label in ("Full page", "Two pages", "Page width"):
        button(views, label, partial(fit, label))
    button(views, "−", partial(adjust, -10), "<Control-Next>")
    zoom.pack(side="left", padx=4)
    zoom.bind("<Return>", lambda event: magnify())
    zoom.bind("<<ComboboxSelected>>", lambda event: magnify())
    button(views, "+", partial(adjust, 10), "<Control-Prior>")
    if export_rtf:
        button(views, "Export to RTF", partial(export_rtf, panel))
    if print_range:
        output = ttk.Frame(panel, padding=(6, 0, 6, 6))
        output.pack(before=area, fill="x")

        def boundary(label: str) -> ttk.Spinbox:
            ttk.Label(output, text=local(panel, label)).pack(side="left", padx=(0, 5))
            spin = ttk.Spinbox(output, from_=1, to=1, width=5)
            spin.pack(side="left", padx=(0, 9))
            return spin

        first = boundary("From page")
        last = boundary("To page")

        def select_page() -> None:
            first.set(str(page + 1))
            last.set(str(page + 1))

        def save_range() -> None:
            try:
                begin, end = int(first.get()), int(last.get())
                if not 1 <= begin <= end <= len(pages):
                    raise ValueError
            except ValueError:
                first.focus_set()
                status.configure(text=local(panel, "Choose a valid page range."))
                panel.bell()
                return
            print_range(panel, pages[begin - 1 : end])

        button(output, "Current page", select_page)
        button(output, "Save and Preview", save_range, "<Control-p>")
    panes[0].pack(side="left", fill="both", expand=True, padx=3)
    area.bind("<Configure>", resize)
    panel.protocol("WM_DELETE_WINDOW", close)
    make_modal(panel)
    refresh()


def recover_fields(path: Path, fields: list[str]) -> list[str]:
    return recover_report(path, fields).columns
