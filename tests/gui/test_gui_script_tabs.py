"""AMC script tabs, watch editing and movie review."""

from unittest.mock import patch

from test_gui_display import _buttons, _press_key, _script_manager, real_root
from test_gui_script_debug import SCRIPT

from amc.gui_script_windows import ScriptEditor
from amc.gui_scripts import ScriptManager
from amc.model import Movie

__all__ = ["real_root"]


def test_switch_tabs_and_manage_watches(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    code = editor.code
    code.insert("1.0", "// temporary\n")
    code.mark_set("insert", "4.2")
    _press_key(real_root, code, "<Control-F5>")
    assert editor.watch_list.get(0, "end") == ("a",)
    editor.watch_entry.insert(0, "password")
    _buttons(editor.watch_bar)["Add watch"].invoke()
    assert manager.watches[path] == ["a"]
    editor.watch_entry.delete(0, "end")
    editor.watch_entry.insert(0, "result")
    _press_key(real_root, editor.watch_entry, "<Return>")
    assert manager.watches[path] == ["a", "result"]
    _press_key(real_root, editor.watch_list, "<Delete>")
    assert manager.watches[path] == ["a"]
    _press_key(real_root, code, "<Control-Tab>")
    assert editor.on_list() and editor.browser
    editor.browser.entry.insert(0, "sample")
    with patch("tkinter.messagebox.showinfo") as info:
        _press_key(real_root, editor.browser.entry, "<F1>")
        assert "Ctrl+Tab" in info.call_args.args[1]
    _press_key(real_root, editor.browser.entry, "<Control-Tab>")
    assert not editor.on_list()
    assert code.index("insert") == "4.2"
    assert code.get("1.0", "1.end") == "// temporary"
    code.edit_undo()
    assert code.get("1.0", "end-1c").encode() == SCRIPT
    _buttons(editor.watch_bar)["Clear list"].invoke()
    assert not manager.watches[path]


def test_review_movies_before_apply(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root,
        tmp_path,
        monkeypatch,
        {"sample.ifs": SCRIPT},
        [Movie(title="Moon"), Movie(title="Alien")],
    )
    dialog.destroy()
    manager = ScriptManager(window)
    manager.run_saved()
    choices = manager.choices
    assert choices is not None
    review = choices.review_menu
    review.invoke("Next")
    assert choices.table.selection() == ("1",)
    review.invoke("Skip and continue")
    assert choices.table.selection() == ("2",)
    review.invoke("Keep and continue")
    assert choices.table.selection() == ("3",)
    review.invoke("Previous")
    choices.check_all(False)
    review.invoke("Keep remaining movies")
    assert choices.checked[2] and choices.checked[3] and not choices.checked[1]
    assert window.service.catalog.get(2).comments != "Edited"
    manager.apply()
    assert window.service.catalog.get(1).comments != "Edited"
    assert (
        window.service.catalog.get(2).comments == window.service.catalog.get(3).comments == "Edited"
    )


def test_run_from_script_tab(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    editor.code.replace("3.8", "3.14", "Draft")
    _press_key(real_root, editor.code, "<Control-Tab>")
    with patch("tkinter.messagebox.showinfo") as info:
        _press_key(real_root, editor.browser.table, "<F9>")
        assert "Draft" in info.call_args.args[1]
    assert not editor.on_list() and editor.dialog.winfo_exists()
    assert path.read_bytes() == SCRIPT
    assert not manager.current_previews
