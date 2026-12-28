"""Portable report layouts shared with the web report designer."""

from __future__ import annotations

import json
import tkinter as tk
from collections.abc import Callable, Mapping
from pathlib import Path
from tkinter import messagebox, ttk

from .gui_common import _SERVICE_ERRORS, make_modal, translate_choices
from .library_tools import LABELS, REPORTS
from .preferences import PRINT_MARGINS, PRINT_PAPERS
from .report_design import ACCENTS, ALIGNMENTS, SLOTS, TYPEFACES, WIDTHS, ColumnStyle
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


def designer(
    dialog: tk.Toplevel,
    options: Mapping[str, str],
    render: Callable[[str, str], str],
    commit: Callable[[str, str], None],
) -> None:
    """Preview up to four movies with the same renderer used for the final file."""
    from tkinterweb import HtmlFrame

    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(local(dialog, "Report designer"))
    panel.geometry(
        f"{min(850, panel.winfo_screenwidth() - 48)}x{min(550, panel.winfo_screenheight() - 96)}"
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
    preview = HtmlFrame(panel, messages_enabled=False)
    preview.grid(row=1, sticky="nsew")

    def settings() -> tuple[str, str]:
        return tuple(LAYOUTS)[boxes[0].current()], tuple(ACCENTS)[boxes[1].current()]

    def refresh(event: tk.Event | None = None) -> None:
        try:
            preview.load_html(render(*settings()))
        except _SERVICE_ERRORS as error:
            messagebox.showerror(panel.title(), local_error(panel, error), parent=panel)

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


def scrollable_settings(dialog: tk.Toplevel) -> ttk.Frame:
    """Keep the output actions visible on small screens and at high scaling."""
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(0, weight=1)
    canvas = tk.Canvas(dialog, highlightthickness=0)
    canvas.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
    horizontal = ttk.Scrollbar(dialog, orient="horizontal", command=canvas.xview)
    canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    body = ttk.Frame(canvas)
    item = canvas.create_window(0, 0, anchor="nw", window=body)

    def resize(event: tk.Event) -> None:
        width, height = body.winfo_reqwidth(), body.winfo_reqheight()
        canvas.configure(
            width=min(width, dialog.winfo_screenwidth() - 96),
            height=min(height, dialog.winfo_screenheight() - 180),
        )
        canvas.itemconfigure(
            item, width=max(width, canvas.winfo_width()), height=max(height, canvas.winfo_height())
        )
        canvas.configure(scrollregion=canvas.bbox(item))
        if height > canvas.winfo_height():
            vertical.grid(row=0, column=1, sticky="ns")
        else:
            vertical.grid_remove()
        if width > canvas.winfo_width():
            horizontal.grid(row=1, column=0, sticky="ew")
        else:
            horizontal.grid_remove()

    def reveal(event: tk.Event) -> None:
        widget = event.widget
        if not str(widget).startswith(str(body) + "."):
            return
        for start, size, extent, total, offset, move in (
            (
                widget.winfo_rootx() - body.winfo_rootx(),
                widget.winfo_width(),
                canvas.winfo_width(),
                body.winfo_width(),
                canvas.canvasx(0),
                canvas.xview_moveto,
            ),
            (
                widget.winfo_rooty() - body.winfo_rooty(),
                widget.winfo_height(),
                canvas.winfo_height(),
                body.winfo_height(),
                canvas.canvasy(0),
                canvas.yview_moveto,
            ),
        ):
            if total > extent and (start < offset or start + size > offset + extent):
                move(max(0, start - (extent - size) // 2) / total)

    body.bind("<Configure>", resize)
    canvas.bind("<Configure>", resize)
    dialog.bind("<FocusIn>", reveal, add="+")
    return body
