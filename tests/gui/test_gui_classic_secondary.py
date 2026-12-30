"""Secondary windows in the Classic AMC profile."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root
from test_gui_script_debug import SCRIPT

from amc.desktop_options import DesktopOptions
from amc.gui_loan_manager import LoanManager
from amc.gui_preferences import PreferencesWindow
from amc.gui_script_windows import ScriptEditor
from amc.gui_scripts import ScriptManager
from amc.gui_statistics import StatisticsWindow
from amc.preferences import GuiPreferences, save_preferences

__all__ = ["real_root"]


def classic(root, folder):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True)), folder / "prefs.json"
    )
    return _open_window(root, folder)


def test_categories_and_extras(real_root, tmp_path):
    w = classic(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    real_root.update()
    assert prefs.page_list.winfo_width() == round(172 * prefs.dialog.winfo_fpixels("1i") / 96)
    assert prefs.category.winfo_x() == prefs.page_list.winfo_width() + 1
    prefs.step(1)
    assert prefs.category.cget("text") == prefs.page_list.get(1)
    prefs.dialog.destroy()
    assert w._extra_tool_needs[0][0].cget("text") == "URL"
    assert w._extra_tool_needs[0][0].instate(["disabled"])
    assert w._extra_tool_needs[4][0].instate(["disabled"])
    if not w.extra_list.winfo_ismapped():
        w.details_tabs.select(2)
        real_root.update()
    assert w.extras_toolbar.winfo_ismapped()
    assert w.extras_toolbar.winfo_rooty() < w.extra_list.winfo_rooty()
    assert w.extras_toolbar.winfo_height() < w.extra_list.winfo_height()


def test_loans_and_chart_options(real_root, tmp_path):
    w = classic(real_root, tmp_path)
    loans = LoanManager(w)
    real_root.update()
    assert loans.add_button.winfo_x() < loans.delete_button.winfo_x()
    assert loans.in_button.instate(["disabled"])
    choices = next(widget for widget in _descendants(loans.toolbar) if isinstance(widget, tk.Menu))
    before = loans.options()
    choices.invoke(0)
    assert loans.options()["include_native_number"] != before["include_native_number"]
    loans.dialog.destroy()
    stats = StatisticsWindow(w)
    assert str(stats.chart_options.entrycget(0, "state")) == "disabled"
    stats.field_list.selection_clear(0, "end")
    stats.field_list.selection_set(stats.field_list.get(0, "end").index("Year"))
    stats.changed()
    legend = stats.legend.get()
    stats.chart_options.invoke(0)
    assert stats.legend.get() != legend
    assert str(stats.chart_options.entrycget(2, "state")) == "disabled"
    assert str(stats.chart_options.entrycget(3, "state")) == "normal"


def test_editor_tools(real_root, tmp_path, monkeypatch):
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", tmp_path / "bundled")
    w = classic(real_root, tmp_path)
    path = tmp_path / "Scripts" / "sample.ifs"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(SCRIPT)
    manager = ScriptManager(w)
    editor = ScriptEditor(manager, path)
    tools = _buttons(editor.toolbar)
    assert tools["Stop  Ctrl+F2"].instate(["disabled"])
    assert tools["Evaluate"].instate(["disabled"])
    tools["Breakpoint  F5"].invoke()
    assert editor.stops
    tools["Clear breakpoints"].invoke()
    assert not editor.stops
    editor.dialog.destroy()
    paused = []

    def pause(dialog, variable):
        stop = _buttons(dialog)["Stop  Ctrl+F2"]
        paused.append(
            stop.instate(["!disabled"]) and _buttons(stop.master)["Evaluate"].instate(["!disabled"])
        )
        stop.invoke()

    with patch.object(tk.Toplevel, "wait_variable", pause):
        _buttons(manager.dialog)["Debugger"].invoke()
    assert paused == [True]


def test_preview_slots_and_template_rail(real_root, tmp_path):
    w = classic(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    real_root.update()
    viewer = _toplevels(dialog)[0]
    buttons = _buttons(viewer)
    toolbar = buttons["Refresh"].master
    assert len(toolbar.winfo_children()) == 18
    assert len([c for c in toolbar.winfo_children() if isinstance(c, ttk.Separator)]) == 4
    tree = next(c for c in _descendants(viewer) if isinstance(c, ttk.Treeview))
    assert tree.winfo_ismapped()
    assert tree.winfo_rootx() - viewer.winfo_rootx() < 10
    with patch("tkinter.filedialog.askopenfilename", return_value="") as choose:
        buttons["Load layout"].invoke()
        assert choose.call_args.kwargs["parent"] is viewer
    buttons["Report designer"].invoke()
    designer = _toplevels(viewer)[0]
    _buttons(designer)["Apply"].invoke()
    assert viewer.grab_current() is viewer
    buttons["Close"].invoke()
    assert dialog.grab_current() is dialog
