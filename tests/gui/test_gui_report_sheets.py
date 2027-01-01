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


def test_available_templates(real_root, tmp_path):
    from dataclasses import replace

    from amc.folders import FolderRule
    from amc.gui_report_layout import ReportTemplates

    w = _open_window(real_root, tmp_path)
    folder = tmp_path / "AMC Templates"
    folder.mkdir()
    (folder / "Year.frf").write_bytes(b"[Year]")
    (folder / "actors.FRF").write_bytes(b"[Actors]")
    (folder / "html.html").write_bytes(b"[Director]")
    (folder / "sub.frf").mkdir()
    w._preferences = replace(
        w._preferences,
        folders=w._preferences.folders.with_rule("templates", FolderRule("fixed", str(folder))),
    )
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    panel = next(c for c in _descendants(dialog) if isinstance(c, ReportTemplates))
    tree = panel.tree
    columns = next(c for c in _descendants(dialog) if isinstance(c, tk.Listbox))
    assert [tree.item(i, "text") for i in tree.get_children()] == ["actors", "Year"]
    extra = tmp_path / "Other.frf"
    extra.write_bytes(b"[FormattedTitle]")
    menu = next(c for c in _descendants(tree) if isinstance(c, tk.Menu))
    assert menu.entrycget(1, "label") == "Load layout"
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(extra)),
        patch("tkinter.messagebox.askyesno", return_value=True),
    ):
        menu.invoke(1)
        _buttons(dialog)["Load layout"].invoke()
        real_root.update()
        assert len(tree.get_children()) == 3 and tree.selection() == (panel.files[extra],)
        assert columns.get(0) == "Title"
        tree.selection_set(tree.get_children()[0])
        real_root.update()
        assert columns.get(0) == "Actors"
        assert "actors.FRF" in dialog.title()
        (folder / "actors.FRF").write_bytes(b"[Director]")
        menu.invoke(0)
        real_root.update()
        assert columns.get(0) == "Director"
    with patch("tkinter.messagebox.askyesno", return_value=False):
        tree.selection_set(tree.get_children()[-1])
        real_root.update()
        assert columns.get(0) == "Director" and tree.selection() == (tree.get_children()[0],)
    with patch("tkinter.messagebox.showerror") as error:
        (folder / "Year.frf").write_bytes(b"[unknown]")
        tree.selection_set(tree.get_children()[-1])
        real_root.update()
        error.assert_called_once()
        assert tree.selection() == (tree.get_children()[0],)


def test_native_report_handoff(real_root, tmp_path):
    from amc.gui_report_layout import ReportTemplates, native_designer

    w = _open_window(real_root, tmp_path)
    folder = tmp_path / "Templates"
    folder.mkdir()
    report = folder / "Popular.FRF"
    report.write_bytes(b"[Year]")
    program = tmp_path / "AMC Tools" / "AMCreport.EXE"
    program.parent.mkdir()
    program.touch()
    help_file = program.parent / "Languages" / "English.chm"
    help_file.parent.mkdir()
    help_file.touch()
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    panel = next(c for c in _descendants(dialog) if isinstance(c, ReportTemplates))

    def launch():
        native_designer(dialog, panel, w.path, w.preferences_path, ["Cinema", "Shelf"])

    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(program)) as picker,
        patch("tkinter.messagebox.askyesno", return_value=False) as confirm,
        patch("tkinter.messagebox.showerror") as error,
        patch("amc.gui_report_layout.subprocess.Popen") as start,
    ):
        panel.select(report)
        launch()
        start.assert_not_called()
        assert str(report.resolve()) in confirm.call_args.args[1]
        confirm.return_value = True
        launch()
        start.assert_called_once_with(
            [
                str(program.resolve()),
                str(report.resolve()),
                str(help_file.resolve()),
                str((tmp_path / "AMCReport.ini").resolve()),
                "*Cinema",
                "*Shelf",
            ],
            cwd=program.parent.resolve(),
        )
        assert report.read_bytes() == b"[Year]"
        panel.select(None)
        launch()
        assert start.call_args.args[0][1] == str(folder.resolve())
        error.assert_not_called()
        start.reset_mock()
        wrong = tmp_path / "other.exe"
        wrong.touch()
        picker.return_value = str(wrong)
        launch()
        error.assert_called_once()
        picker.return_value = str(program)
        alias = tmp_path / "alias.frf"
        alias.hardlink_to(w.path)
        panel.select(alias)
        launch()
        assert error.call_count == 2
        start.assert_not_called()


def test_preview_context_menu(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {number}") for number in range(75)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    viewer = _toplevels(dialog)[0]
    menu = next(c for c in viewer.winfo_children() if isinstance(c, tk.Menu))
    menu.invoke("Last page")
    assert _buttons(viewer)["Last"].instate(["disabled"])
    menu.invoke("First page")
    assert _buttons(viewer)["First"].instate(["disabled"])
    zoom = next(c for c in _descendants(viewer) if isinstance(c, ttk.Combobox))
    zoom.set("100%")
    menu.invoke("Zoom in")
    assert zoom.get() == "110%"
    menu.invoke("Zoom out")
    assert zoom.get() == "100%"
    zoom.set("145.5 %")
    menu.invoke("Zoom in")
    assert zoom.get() == "155%"
    menu.invoke("Two pages")
    from tkinterweb import HtmlFrame

    panes = [child for child in _descendants(viewer) if isinstance(child, HtmlFrame)]
    real_root.update()
    with patch.object(panes[1], "yview_scroll") as scroll:
        panes[1].html.event_generate("<MouseWheel>", delta=-120)
        scroll.assert_called_once_with(1, "pages")
        scroll.reset_mock()
        zoom.set("100%")
        panes[1].html.event_generate("<Control-MouseWheel>", delta=120)
        scroll.assert_not_called()
        assert zoom.get() == "110%"
    menu.invoke("Refresh")
    assert viewer.winfo_exists()


def test_print_selected_without_save(real_root, tmp_path):
    from pathlib import Path
    from urllib.parse import urlparse
    from urllib.request import url2pathname

    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {number}") for number in range(75)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    panel = _toplevels(dialog)[0]
    _buttons(panel)["Current page"].invoke()
    with (
        patch("webbrowser.open", return_value=True) as browser,
        patch("tkinter.filedialog.asksaveasfilename") as pick,
    ):
        _buttons(panel)["Print…"].invoke()
        pick.assert_not_called()
        path = Path(url2pathname(urlparse(browser.call_args.args[0]).path))
        document = path.read_text(encoding="utf-8")
        assert "window.print()" in document and document.count('<section class="sheet">') == 1
        assert "Film 74<" not in document
        _buttons(panel)["All pages"].invoke()
        _buttons(panel)["Print…"].invoke()
        second = Path(url2pathname(urlparse(browser.call_args.args[0]).path))
        assert "Film 74<" in second.read_text(encoding="utf-8")
        assert path.read_text(encoding="utf-8") == document
    _buttons(panel)["Close"].invoke()
    assert not path.exists() and not second.exists()


def test_designer_paper_and_native_mode(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    with patch("amc.gui_print.sys") as system:
        system.platform = "win32"
        w.print_preview()
        dialog = _toplevels(real_root)[0]
        for action in ("Cancel", "Apply"):
            _buttons(dialog)["Report designer"].invoke()
            editor = _toplevels(dialog)[0]
            options = [c for c in _descendants(editor) if isinstance(c, ttk.Combobox)]
            next(c for c in options if c.get() == "A4").set("A5")
            next(c for c in options if c.get() == "14").set("20")
            next(c for c in options if c.get() == "Portrait").set("Landscape")
            _buttons(editor)[action].invoke()
            assert _labeled_widget(dialog, "Paper").get() == ("A5" if action == "Apply" else "A4")
        assert _labeled_widget(dialog, "Margin (mm)").get() == "20"
        assert _labeled_widget(dialog, "Orientation").get() == "Landscape"
        switch = next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Checkbutton) and "AMCReport" in c.cget("text")
        )
        switch.invoke()
        program = tmp_path / "AMCReport.exe"
        with patch("amc.gui_report_layout.native_designer", return_value=program) as native:
            _buttons(dialog)["Report designer"].invoke()
            assert native.call_args.args[-1] is None
            _buttons(dialog)["Report designer"].invoke()
            assert native.call_args.args[-1] == program
            assert not _toplevels(dialog)


def test_remember_scope_sort_and_wheel(real_root, tmp_path):
    from amc.preferences import load_preferences

    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    buttons = [c for c in _descendants(dialog) if isinstance(c, ttk.Radiobutton)]
    next(c for c in buttons if c.cget("value") == "visible").invoke()
    _labeled_widget(dialog, "Sort by").set("Year")
    next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Descending"
    ).invoke()
    _buttons(dialog)["Preview"].invoke()
    viewer = _toplevels(dialog)[0]
    real_root.update()
    zoom = next(c for c in _descendants(viewer) if isinstance(c, ttk.Combobox))
    zoom.set("100%")
    viewer.event_generate("<Control-MouseWheel>", delta=120)
    assert zoom.get() == "110%"
    viewer.event_generate("<Control-MouseWheel>", delta=-120)
    assert zoom.get() == "100%"
    _buttons(viewer)["Close"].invoke()
    dialog.destroy()
    w._preferences = load_preferences(w.preferences_path)
    assert w._preferences.print_scope == "visible"
    assert w._preferences.print_order == "year:desc"
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    assert _labeled_widget(dialog, "Sort by").get() == "Year"
    assert next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Radiobutton) and c.cget("value") == "visible"
    ).instate(["selected"])


def test_page_list(real_root, tmp_path):
    from amc.gui_report_layout import selected_sheets

    sheets = ["one", "two", "three", "four", "five"]
    assert selected_sheets(sheets, "5, 1 - 2, 1, 2-3") == ["one", "two", "three", "five"]
    for invalid in ("", "1,", "0", "1-6", "5-3", "2--4", "1, 4x"):
        with pytest.raises(ValueError):
            selected_sheets(sheets, invalid)

    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {number}") for number in range(120)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    viewer = _toplevels(dialog)[0]
    widgets = list(_descendants(viewer))
    switch = next(
        c for c in widgets if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Page list"
    )
    entry = next(c for c in widgets if type(c) is ttk.Entry)
    bounds = [c for c in widgets if isinstance(c, ttk.Spinbox)][-2:]
    total = bounds[-1].get()
    assert int(total) > 2
    switch.invoke()
    assert all(c.instate(["disabled"]) for c in bounds)
    entry.insert(0, "0,1")
    target = tmp_path / "pages.html"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)) as pick,
        patch("webbrowser.open"),
    ):
        _buttons(viewer)["Save and Preview"].invoke()
        pick.assert_not_called()
        entry.delete(0, "end")
        entry.insert(0, f"{total}, 1, 1")
        _buttons(viewer)["Save and Preview"].invoke()
        document = target.read_text(encoding="utf-8")
        assert document.count('<section class="sheet">') == 2
        assert document.index("Film 0<") < document.index("Film 119<")
    _buttons(viewer)["Current page"].invoke()
    assert entry.instate(["disabled"])
    assert [c.get() for c in bounds] == ["1", "1"]
    _buttons(viewer)["All pages"].invoke()
    assert [c.get() for c in bounds] == ["1", total]
