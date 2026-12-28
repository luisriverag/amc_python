"""AMC script lookup and source editor workflows."""

import tkinter as tk
from unittest.mock import patch

from test_gui_display import _buttons, _script_manager, _toplevels, _treeviews, real_root
from test_gui_script_debug import SCRIPT

from amc.gui_script_windows import ScriptEditor
from amc.gui_scripts import ScriptManager

__all__ = ["real_root"]


def test_lookup_preferences_and_autorun(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    path = tmp_path / "Scripts" / "sample.ifs"
    window._set_options(run_last_script=True, last_script=str(path))
    with patch.object(ScriptManager, "preview_script") as preview:
        manager = ScriptManager(window)
        real_root.update()
        preview.assert_not_called()
        with patch("tkinter.messagebox.showinfo") as help_box:
            _buttons(manager.dialog)["Help"].invoke()
            help_box.assert_called_once()
        manager.protect_button.invoke()
        manager.show_results.set(False)
        manager.change_results()
        manager.cancel_or_close()
        lookup = ScriptManager(window, lookup=True)
        real_root.update()
        preview.assert_called_once_with(debug=False)
        assert lookup.selected_path() == path
        assert lookup.show_results.get() and lookup.allow_clear.get()
        lookup.cancel_or_close()
        manager = ScriptManager(window)
        assert not manager.show_results.get()
        assert not manager.allow_clear.get()


def test_debug_draft_and_keep_watch_names(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    path = tmp_path / "Scripts" / "sample.ifs"
    manager = ScriptManager(window)
    editor = ScriptEditor(manager, path)
    initial_close = editor.dialog.protocol("WM_DELETE_WINDOW")
    editor.code.replace("3.8", "3.14", "Draft")
    editor.code.mark_set("insert", "3.2")
    editor.watch()
    assert manager.watches[path] == ["a"]
    editor.browse()
    real_root.update()
    assert editor.on_list() and not _toplevels(editor.dialog)
    _buttons(editor.scripts)["Edit Script…"].invoke()
    real_root.update()
    assert not editor.on_list()
    assert "Draft" in editor.code.get("3.0", "3.end")
    editor.code.mark_set("insert", "5.0")
    values = []

    def pause(dialog, variable):
        assert dialog is editor.dialog
        assert editor.tabs.tab("current", "text") == "Debugger"
        assert editor.tabs.tab(editor.page, "state") == "disabled"
        table = _treeviews(editor.tabs.nametowidget(editor.tabs.select()))[0]
        values.append(table.set("a", "value"))
        _buttons(dialog)["Run  F9"].invoke()

    with patch.object(tk.Toplevel, "wait_variable", pause):
        editor.run(cursor=True)
        assert editor.dialog.protocol("WM_DELETE_WINDOW") == initial_close
        assert editor.tabs.select() == str(editor.review_page)
        assert "Draft" in editor.review_source
        assert path.read_bytes() == SCRIPT
        assert not manager.current_previews
        assert window.service.catalog.get(1).director == "Scott"
        editor.save(close=False)
        assert b"Draft" in path.read_bytes()
        assert editor.dialog.winfo_exists()
        editor.run(cursor=True)
    assert values == ["'Draft'", "'Draft'"]
    assert not manager.current_previews
    assert editor.tabs.tab("current", "text") == "Preview"
    assert window.service.catalog.get(1).director == "Scott"
    _buttons(editor.review_page)["Apply"].invoke()
    assert window.service.catalog.get(1).comments == "Draft"
    assert editor.dialog.winfo_exists() and editor.review_page is None
