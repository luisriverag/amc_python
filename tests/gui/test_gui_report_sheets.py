"""Report page selection, staged formatting and original FreeReport settings."""

import tkinter as tk
from struct import pack
from tkinter import ttk
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import (
    _buttons,
    _descendants,
    _labeled_widget,
    _open_window,
    _press_key,
    _toplevels,
    real_root,
)

from amc.gui_report_layout import preview_pages, printable_pages
from amc.library_tools import render_report
from amc.model import Movie
from amc.report_design import ReportStyle
from amc.report_recovery import recover_report

__all__ = ["real_root"]


@pytest.mark.parametrize("layout", ["table", "cards"])
def test_printable_pages(layout):
    movies = [Movie(number=n, title=f"Film <{n}>") for n in range(1, 5)]
    pages = preview_pages(render_report(movies, layout=layout, style=ReportStyle(numbered=True)), 1)
    document = printable_pages(pages[1:3])
    assert document.count("<!doctype html>") == 1
    assert document.count('<section class="sheet">') == 2
    for n in (2, 3):
        assert f"<span data-page-number>{n}</span>" in document
        assert f"Film &lt;{n}&gt;" in document
    assert "Film &lt;1&gt;" not in document and "Film &lt;4&gt;" not in document
    assert ".sheet+.sheet{break-before:page}" in document
    assert document.count("</body>") == 1


def test_print_selection(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {number}") for number in range(80)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    viewer = _toplevels(dialog)[0]
    buttons = _buttons(viewer)
    buttons["Next"].invoke()
    buttons["Current page"].invoke()
    bounds = [field for field in _descendants(viewer) if isinstance(field, ttk.Spinbox)]
    assert [field.get() for field in bounds] == ["2", "2", "2"]
    target = tmp_path / "selection.html"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("webbrowser.open") as browser,
    ):
        bounds[-1].set("0")
        buttons["Save and Preview"].invoke()
        browser.assert_not_called()
        bounds[-1].set("2")
        buttons["Save and Preview"].invoke()
        browser.assert_called_once_with(target.resolve().as_uri())
        document = target.read_text(encoding="utf-8")
        assert document.count('<section class="sheet">') == 1
        assert "Film 0<" not in document and "Film 79<" not in document
        assert viewer.winfo_exists()


def test_designer_formats(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    for action in ("Cancel", "Apply"):
        _buttons(dialog)["Report designer"].invoke()
        panel = _toplevels(dialog)[0]
        boxes = [c for c in _descendants(panel) if isinstance(c, ttk.Combobox)]
        next(c for c in boxes if c.get() == "Arial").set("Georgia")
        next(c for c in boxes if c.get() == "11").set("16")
        next(c for c in boxes if not c.get()).set("Year")
        for button in _descendants(panel):
            if isinstance(button, ttk.Checkbutton):
                button.invoke()
        column = next(c for c in panel.winfo_children() if isinstance(c, ttk.Panedwindow))
        source = next(c for c in _descendants(column) if isinstance(c, ttk.Combobox))
        for name in ("Year", "Title"):
            source.set(name)
            _buttons(panel)["Add"].invoke()
        chosen = next(c for c in _descendants(panel) if isinstance(c, tk.Listbox))
        _press_key(real_root, chosen, "<Control-Up>")
        assert chosen.get(0) == "Title"
        _buttons(panel)[action].invoke()
        saved = action == "Apply"
        assert _labeled_widget(dialog, "Group by").get() == ("Year" if saved else "")
        assert _labeled_widget(dialog, "Font size").get() == ("16" if saved else "11")
        assert _labeled_widget(dialog, "Typeface").get() == ("Georgia" if saved else "Arial")
        for c in _descendants(dialog):
            if isinstance(c, ttk.Checkbutton) and c.cget("text") in (
                "Page numbers",
                "Grid lines",
                "Shade alternate rows",
                "New page per group",
            ):
                assert c.instate(["selected"]) == saved


def test_original_margin_and_picture(real_root, tmp_path):
    def string(data):
        return pack("<H", len(data)) + data + b"\0"

    def record(kind, text):
        return (
            bytes([kind, 0])
            + string(b"View")
            + pack("<4iHH18x", 10, 10, 140, 20, 0, 0)
            + string(b"")
            + b"\x01\0"
            + string(text)
            + bytes(3)
            + pack("<H", 1)
        )

    page = (
        b"\x17" + bytes(4) + string(b"Printer") + b"\xff" + pack("<i8x4iB12x", 9, 36, 36, 36, 36, 0)
    )
    font = string(b"Arial") + pack("<i6xH14x", 10, 0) + string(b"")
    picture = page + record(1, b"[Picture]")
    embedded = record(0, b"[Year]") + font
    path = tmp_path / "movie.frf"
    path.write_bytes(
        picture
        + pack("<Bi", 1, len(picture) + 5 + len(embedded))
        + embedded
        + record(0, b"[Label:Director] [Description]")
        + font
        + b"\xfe"
    )
    malformed = tmp_path / "truncated.frf"
    malformed.write_bytes(picture + pack("<Bi", 1, 50000) + embedded)
    with pytest.raises(ValueError, match="No matching fields"):
        recover_report(malformed, ["year"])
    recovery = recover_report(path, ["year", "director", "description"])
    assert recovery.margin == 10 and recovery.pictures
    assert recovery.columns == ["description"]
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(path)),
        patch("tkinter.messagebox.askyesno", return_value=True) as confirm,
    ):
        _buttons(dialog)["Load layout"].invoke()
        assert "Extra pictures" in confirm.call_args.args[1]
    assert _labeled_widget(dialog, "Template").get() == "Details"
    assert _labeled_widget(dialog, "Margin (mm)").get() == "10"
    Image.new("RGB", (5, 5), "red").save(tmp_path / "cover.png")
    html = render_report(
        [Movie(number=1, title="Film", picture="cover.png", description="Sample")],
        template="Details",
        columns=("description",),
        catalog_path=w.path,
    )
    assert "data:image/png;base64" in html and html.count("Sample") == 1
