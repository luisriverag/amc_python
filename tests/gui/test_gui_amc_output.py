"""AMC source, chart and legacy print controls."""

import tkinter as tk
from dataclasses import replace
from functools import reduce
from operator import xor
from struct import unpack, unpack_from
from tkinter import ttk
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root  # noqa:F401

from amc.charts import Words, render_wmf
from amc.gui_export_html import HtmlTemplateDialog
from amc.gui_report_layout import recover_fields
from amc.gui_statistics import StatisticsWindow, _copy_metafile
from amc.html_template import TemplateDraft


def test_template_source_controls(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    site = HtmlTemplateDialog(window, str(tmp_path / "index.html"))
    site.individual.set(True)
    extension = next(
        w
        for w in _descendants(site.dialog)
        if isinstance(w, ttk.Combobox) and ".htm" in w["values"]
    )
    extension.set(".htm")
    extension.event_generate("<<ComboboxSelected>>")
    assert site.pattern() == "{number}.htm"
    for tab in (True, False):
        site.set_draft(tab, TemplateDraft("  <p>$$ITEM_TITLE</p>", None))
        source = site.drafts[tab]
        assert source.tag_ranges("html_tag") and source.tag_ranges("amc_field")
        real_root.update()
        source.focus_force()
        source.mark_set("insert", "1.end")
        source.event_generate("<Return>")
        assert source.get("2.0", "2.end") == "  "
        source.event_generate("<BackSpace>")
        assert source.get("2.0", "2.end") == ""
        gutter = next(w for w in source.master.winfo_children() if isinstance(w, tk.Canvas))
        gutter.event_generate("<Button-1>", x=5, y=6)
        assert source.get("sel.first", "sel.last").startswith("  <p>")

    site.set_draft(False, TemplateDraft("<p>$$FILEPATH</p>", None))
    for disclose in (False, True):
        site.include_path.set(disclose)
        with patch("tkinterweb.HtmlFrame.load_html") as render:
            site.display(False)
            assert window.path.name in render.call_args.args[0]
            assert (str(window.path.resolve()) in render.call_args.args[0]) is disclose
        _buttons(_toplevels(site.dialog)[0])["Close"].invoke()


def test_metafile_export(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    view = StatisticsWindow(w)
    view.field_list.selection_clear(0, "end")
    view.field_list.selection_set(view.field_list.get(0, "end").index("Year"))
    view.changed()
    real_root.update()
    target = tmp_path / "stats.wmf"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.messagebox.showerror") as error,
    ):
        view.save()
        error.assert_not_called()
    with Image.open(target) as image:
        assert image.format == "WMF"
    raw = target.read_bytes()
    assert reduce(xor, unpack("<11H", raw[:22])) == 0
    assert unpack_from("<I", raw, 28)[0] * 2 == len(raw) - 22
    pos = 40
    codes = []
    while pos < len(raw):
        length, code = unpack_from("<IH", raw, pos)
        assert length >= 3
        codes.append(code)
        pos += length * 2
    assert pos == len(raw) and codes[-1] == 0 and 0x0521 in codes
    unicode = render_wmf(replace(view.drawing, words=(Words(10, 10, "猫"),)))
    assert b"\x43\x0f" in unicode
    with patch("ctypes.windll", create=True) as win:
        win.gdi32.SetWinMetaFileBits.return_value = 1234
        win.user32.SetClipboardData.return_value = 1234
        assert _copy_metafile(45, view.drawing)
        win.user32.SetClipboardData.assert_called_once_with(14, 1234)
        win.gdi32.DeleteEnhMetaFile.assert_not_called()
        win.user32.SetClipboardData.return_value = 0
        assert not _copy_metafile(45, view.drawing)
        win.gdi32.DeleteEnhMetaFile.assert_called_once_with(1234)


def test_report_recovery(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    frf = tmp_path / "sample.frf"
    frf.write_bytes(b"\x01" + "[FormattedTitle][Label:Year][Year][Bogus][2+2]".encode("utf-16-le"))
    selected = next(w for w in _descendants(dialog) if isinstance(w, tk.Listbox))
    original = selected.get(0, "end")
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(frf)),
        patch("tkinter.messagebox.askyesno", side_effect=[False, True]),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Load layout"].invoke()
        assert selected.get(0, "end") == original
        _buttons(dialog)["Load layout"].invoke()
        error.assert_not_called()
        assert selected.get(0, "end") == ("Title", "Year")
    frf.write_bytes(b"[unknown]")
    with pytest.raises(ValueError, match="No matching"):
        recover_fields(frf, ["title"])
    frf.write_bytes(b"[Year]" + bytes(4 * 1024 * 1024))
    with pytest.raises(ValueError, match="4 MiB"):
        recover_fields(frf, ["year"])


def test_viewer_rtf(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    real_root.update()
    viewer = _toplevels(dialog)[0]
    target = tmp_path / "report.rtf"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(viewer)["Export to RTF"].invoke()
        error.assert_not_called()
        assert target.read_bytes().startswith(b"{\\rtf")
        assert viewer.winfo_exists()
    _buttons(viewer)["Close"].invoke()


def test_properties_xml_draft(real_root, tmp_path):  # noqa:F811
    from test_gui_display import _labeled_widget

    from amc.storage import load

    w = _open_window(real_root, tmp_path)
    original = w.path.read_bytes()
    w.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    chooser = next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox))
    entry = _labeled_widget(dialog, "Owner")
    target = tmp_path / "draft.xml"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.messagebox.showinfo"),
        patch("tkinter.messagebox.showerror") as error,
    ):
        for codec, text in (
            ("windows-1251", "Кино"),
            ("shift_jis", "映画"),
            ("big5", "電影"),
            ("tis-620", "ไทย"),
        ):
            chooser.set(codec)
            entry.delete(0, "end")
            entry.insert(0, text)
            _buttons(dialog)["Export draft XML..."].invoke()
            error.assert_not_called()
            assert load(target).properties.owner == text
            assert w.path.read_bytes() == original and w.service.catalog.properties.owner != text
        chooser.set("shift_jis")
        entry.delete(0, "end")
        entry.insert(0, "¥")
        _buttons(dialog)["Export draft XML..."].invoke()
        error.assert_called_once()
        assert load(target).properties.owner == "ไทย"
    chooser.set("koi8-r")
    entry.delete(0, "end")
    _buttons(dialog)["Save"].invoke()
    w.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    assert next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox)).get() == "koi8-r"


def test_frf_layout_and_designer(real_root, tmp_path):  # noqa:F811
    from struct import pack

    from test_gui_display import _labeled_widget

    from amc.report_recovery import recover_report

    def string(data):
        return pack("<H", len(data)) + data + b"\0"

    def cell(x, width, tag, alignment, visible=1):
        return (
            b"\x00\x00"
            + string(b"Memo1")
            + pack("<4i", x, 50, width, 20)
            + bytes(22)
            + string(b"")
            + b"\x01\0"
            + string(tag)
            + b"\x01\0"
            + string(b"[Director]")
            + pack("<H", visible)
            + string(b"Georgia")
            + pack("<i6xH14x", 13, alignment)
            + string(b"")
        )

    path = tmp_path / "layout.frf"
    path.write_bytes(
        b"\x17"
        + bytes(4)
        + string(b"printer")
        + b"\xff"
        + pack("<i24xB12x", 11, 1)
        + cell(180, 40, b"[Year]", 1)
        + cell(20, 140, b"[FormattedTitle]", 2)
        + cell(230, 70, b"[Actors]", 0, 0)
        + b"\xfe"
    )
    recovered = recover_report(path, ["year", "title", "director", "actors"])
    assert recovered.columns == ["title", "year"]
    assert recovered.styles["year"].weight == 2 and recovered.styles["year"].alignment == "right"
    assert recovered.styles["title"].weight == 7 and recovered.styles["title"].alignment == "center"
    assert recovered.size == 13 and recovered.font == "serif"
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(path)),
        patch("tkinter.messagebox.askyesno", return_value=True),
    ):
        _buttons(dialog)["Load layout"].invoke()
    assert _labeled_widget(dialog, "Paper").get() == "A5"
    assert _labeled_widget(dialog, "Orientation").get() == "Landscape"
    assert _labeled_widget(dialog, "Font size").get() == "13"
    columns = next(c for c in _descendants(dialog) if isinstance(c, tk.Listbox))
    for action in ("Cancel", "Apply"):
        _buttons(dialog)["Report designer"].invoke()
        panel = _toplevels(dialog)[0]
        _buttons(panel)["Down"].invoke()
        _buttons(panel)[action].invoke()
        assert columns.get(0) == ("Title" if action == "Cancel" else "Year")


def test_export_workspace(real_root, tmp_path):  # noqa:F811
    from amc.model import Movie
    from amc.template_editor import TemplateEditor

    w = _open_window(real_root, tmp_path)
    editor = TemplateEditor(w, Movie(1, title="Film"))
    editor._show("<p>$$FILEPATH</p>", None)
    assert str(w.path.resolve()) not in editor.render()
    editor.include_path.set(True)
    assert str(w.path.resolve()) in editor.render()
    editor._show("Film", None)
    assert not editor.include_path.get()
    editor.close()
    site = HtmlTemplateDialog(w, str(tmp_path / "index.html"))
    site.set_draft(False, TemplateDraft("Movie $$ITEM_NUMBER"))
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "list.xml")):
        site.other_format("xml")
    options = next(t for t in _toplevels(real_root) if t.title() == "Export options")
    _buttons(options)["Cancel"].invoke()
    assert site.dialog.grab_current() == site.dialog
    assert site.text(False) == "Movie $$ITEM_NUMBER"
    for suffix in (".php", ".asp", ".shtml"):
        site.individual_filename.set("{number}" + suffix)
        assert site.pattern() == "{number}" + suffix
    with (
        patch("tkinter.messagebox.askyesno", side_effect=[False, True]),
        patch("tkinter.messagebox.showinfo"),
        patch("tkinter.messagebox.showerror") as error,
    ):
        site.export_tabs(False)
        assert not (tmp_path / "1.shtml").exists()
        site.export_tabs(False)
        error.assert_not_called()
        assert (tmp_path / "1.shtml").read_text() == "Movie 1"


def test_encoding_alias(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    chooser = next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox))
    chooser.set("bad-codec")
    with patch("tkinter.messagebox.showerror") as error:
        _buttons(dialog)["Save"].invoke()
        error.assert_called_once()
    chooser.set("UTF8")
    with patch("tkinter.filedialog.asksaveasfilename", return_value=""):
        _buttons(dialog)["Export saved XML..."].invoke()
    assert chooser.get() == "utf-8"
