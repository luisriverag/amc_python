"""Desktop script selection, source transfer and interactive preview debugging."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _script_manager, _toplevels, _treeviews, real_root

from amc.dialog_keys import descendants
from amc.storage import load

__all__ = ["real_root"]

SCRIPT = b"""var a: string;
begin
  a := 'Edited';
  SetField(fieldDirector, '');
  SetField(fieldComments, a);
  SetField(fieldYear, '2003');
end."""


def test_debug_breakpoint_watch_cursor_and_protected_fields(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    tracker = []

    def pause(dialog, variable):
        buttons = _buttons(dialog)
        code = next(c for c in descendants(dialog) if isinstance(c, tk.Text))
        name = next(c for c in descendants(dialog) if isinstance(c, ttk.Entry))
        (table,) = _treeviews(dialog)
        tracker.append(code.index("insert"))
        if len(tracker) == 1:
            name.insert(0, "secret")
            buttons["Add watch"].invoke()
            assert not table.get_children() and not table.winfo_manager()
            name.delete(0, "end")
            name.insert(0, "a")
            buttons["Add watch"].invoke()
            code.mark_set("insert", "4.0")
            buttons["Breakpoint  F5"].invoke()
            buttons["Run  F9"].invoke()
        elif len(tracker) == 2:
            assert table.winfo_manager() == "grid"
            assert table.set("a", "value") == "'Edited'"
            buttons["Evaluate"].invoke()
            buttons["Clear breakpoints"].invoke()
            buttons["Step over  F8"].invoke()
        elif len(tracker) == 3:
            buttons["Remove"].invoke()
            assert not table.get_children() and not table.winfo_manager()
            buttons["Add watch"].invoke()
            buttons["Clear list"].invoke()
            assert not table.get_children() and not table.winfo_manager()
            code.mark_set("insert", "6.0")
            buttons["Run to cursor  F4"].invoke()
        else:
            buttons["Run  F9"].invoke()
        assert variable.get()

    next(
        c
        for c in descendants(manager)
        if isinstance(c, ttk.Checkbutton) and "Allow clearing fields" in c.cget("text")
    ).invoke()
    with patch.object(tk.Toplevel, "wait_variable", pause):
        _buttons(manager)["Debugger"].invoke()
    assert tracker == ["3.7", "4.7", "5.7", "6.7"]
    assert window.service.catalog.get(1).comments != "Edited"
    assert manager.grab_current() == manager
    _buttons(manager)["Apply"].invoke()
    movie = load(window.service.path).get(1)
    assert movie.comments == "Edited" and movie.director == "Scott" and movie.year == 2003


def test_debug_stop_discards_batch(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})

    def pause(dialog, variable):
        _buttons(dialog)["Stop  Ctrl+F2"].invoke()

    with patch.object(tk.Toplevel, "wait_variable", pause):
        _buttons(manager)["Debugger"].invoke()
    assert _buttons(manager)["Apply"].instate(["disabled"])
    assert window.service.catalog.get(1).director == "Scott"
    assert manager.grab_current() == manager
    assert "cancelled" in next(c for c in descendants(manager) if isinstance(c, tk.Text)).get(
        "1.0", "end"
    )


def test_script_list_and_whole_source_clipboard(real_root, tmp_path, monkeypatch):
    _, manager = _script_manager(
        real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT, "other.ifs": b"begin end."}
    )
    _buttons(manager)["List…"].invoke()
    browser = _toplevels(manager)[0]
    (table,) = _treeviews(browser)
    assert len(table.get_children()) == 2
    next(c for c in descendants(browser) if isinstance(c, ttk.Checkbutton)).invoke()
    assert tuple(table.cget("displaycolumns")) == ("name",)
    next(c for c in descendants(browser) if isinstance(c, ttk.Entry)).insert(0, "sample")
    assert len(table.get_children()) == 1
    _buttons(browser)["Open"].invoke()
    _buttons(manager)["Edit Script…"].invoke()
    editor = _toplevels(manager)[0]
    code = next(c for c in descendants(editor) if isinstance(c, tk.Text))
    _buttons(editor)["Copy script"].invoke()
    assert code.clipboard_get() == SCRIPT.decode()
    code.clipboard_clear()
    code.clipboard_append("begin end.")
    with patch("tkinter.messagebox.askyesno", return_value=True):
        _buttons(editor)["Paste script"].invoke()
    assert code.get("1.0", "end-1c") == "begin end."
    code.edit_undo()
    assert code.get("1.0", "end-1c") == SCRIPT.decode()
    assert (tmp_path / "Scripts" / "sample.ifs").read_bytes() == SCRIPT
