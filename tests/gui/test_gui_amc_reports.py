"""Desktop AMC print navigation, dual list sorting and graphics."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root  # noqa:F401

from amc.model import Movie


def test_print_pages(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {number}") for number in range(100)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    with patch("tkinter.messagebox.showinfo") as help:
        _buttons(dialog)["Help"].invoke()
        help.assert_called_once()
    _buttons(dialog)["Preview"].invoke()
    real_root.update()
    panel = _toplevels(dialog)[0]
    buttons = _buttons(panel)
    assert buttons["First"].instate(["disabled"])
    buttons["Next"].invoke()
    assert not buttons["First"].instate(["disabled"])
    buttons["Previous"].invoke()
    assert buttons["First"].instate(["disabled"])
    buttons["Last"].invoke()
    assert buttons["Next"].instate(["disabled"])
    buttons["First"].invoke()
    for key in ("Two pages", "Full page", "Page width", "Refresh"):
        buttons[key].invoke()
        real_root.update()
    zoom = next(c for c in _descendants(panel) if isinstance(c, ttk.Combobox))
    zoom.set("110%")
    buttons["+"].invoke()
    assert zoom.get() == "120%"
    buttons["−"].invoke()
    assert zoom.get() == "110%"
    buttons["Close"].invoke()
    assert dialog.grab_current() == dialog


def test_pick_sort_fields(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.view_menu.invoke("Sort Movies...")
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Choose fields…"].invoke()
    panel = _toplevels(dialog)[0]
    left, right = [c for c in _descendants(panel) if isinstance(c, tk.Listbox)]
    year = left.get(0, "end").index("Year")
    left.selection_clear(0, "end")
    left.selection_set(year)
    buttons = _buttons(panel)
    for name in ("Add", "Descending", "Move up", "Move down", "Move up"):
        buttons[name].invoke()
    assert right.get(0) == "↓ Year"
    right.selection_clear(0, "end")
    right.selection_set(1)
    buttons["Remove"].invoke()
    assert right.size() == 1
    buttons["Apply"].invoke()
    _buttons(dialog)["Apply"].invoke()
    assert w.sort_field == "year" and w.sort_reverse


def test_pie_options(real_root, tmp_path):  # noqa:F811
    from amc.charts import hint_at
    from amc.gui_statistics import StatisticsWindow

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Arrival", year=2016))
    view = StatisticsWindow(w)
    view.field_list.selection_clear(0, "end")
    view.field_list.selection_set(view.field_list.get(0, "end").index("Year"))
    view.chart.set("Pie chart")
    view.changed()
    real_root.update()
    shape = next(s for s in view.drawing.shapes if s.angles)
    left, top, right, bottom = shape.box
    assert hint_at(view.drawing, right - 10, (top + bottom) / 2) == shape.hint
    _buttons(view.dialog)["Copy SVG"].invoke()
    assert "<path" in real_root.clipboard_get()
    for setting in ("Show labels", "Show legend"):
        next(
            c
            for c in _descendants(view.dialog)
            if isinstance(c, ttk.Checkbutton) and c.cget("text") == setting
        ).invoke()
    assert len(view.drawing.words) == 2
    assert not w._preferences.options.chart_labels and not w._preferences.options.chart_legend
    path = tmp_path / "chart.bmp"
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
        view.save()
    assert path.read_bytes().startswith(b"BM")


def test_export_display(real_root, tmp_path):  # noqa:F811
    from amc.gui_export_html import HtmlTemplateDialog
    from amc.html_template import TemplateDraft

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Arrival"))
    w.edit_html_template()
    editor = _toplevels(real_root)[0]
    with patch("tkinter.messagebox.showinfo") as help:
        _buttons(editor)["Help"].invoke()
        help.assert_called_once()
    editor.destroy()
    site = HtmlTemplateDialog(w, str(tmp_path / "out.html"))
    with patch("tkinter.messagebox.showinfo") as help:
        _buttons(site.dialog)["Help"].invoke()
        help.assert_called_once()
    for full in (True, False):
        site.set_draft(full, TemplateDraft("<b>$$ITEM_FORMATTEDTITLE</b>"))
        with patch("tkinterweb.HtmlFrame.load_html") as load:
            site.display(full)
            markup = load.call_args.args[0]
            assert "Alien" in markup and ("Arrival" in markup) == full
        _buttons(_toplevels(site.dialog)[0])["Close"].invoke()
    assert not (tmp_path / "out.html").exists()
