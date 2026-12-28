"""Desktop script editor commands and option value controls."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import (
    _buttons,
    _labeled_widget,
    _press_key,
    _script_manager,
    _toplevels,
    _treeviews,
    real_root,
)
from test_gui_script_debug import SCRIPT

from amc.dialog_keys import descendants

__all__ = ["real_root"]


def test_option_values(real_root, tmp_path, monkeypatch):
    header = b"(*\n[Infos]\nTitle=Test\n[Options]\nMode=1|1|1=One|2=Two\n*)\nbegin end."
    _, manager = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": header})
    _buttons(manager)["Properties…"].invoke()
    form = _toplevels(manager)[0]
    with patch("tkinter.messagebox.showinfo") as info:
        form.focus_force()
        real_root.update()
        _buttons(form)["Help  F1"].invoke()
        info.assert_called_once()
    next(c for c in descendants(form) if isinstance(c, ttk.Notebook)).select(1)
    options = _treeviews(form)[0]
    options.selection_set("0")
    _buttons(options.master)["Edit…"].invoke()
    entry = _toplevels(form)[0]
    with patch("tkinter.messagebox.showinfo") as info:
        _press_key(real_root, _labeled_widget(entry, "Name"), "<F1>")
        assert "numbered value" in info.call_args.args[1]
        assert info.call_args.kwargs["parent"] == entry
    values = _labeled_widget(entry, "Values")
    default = _labeled_widget(entry, "Default value")
    assert isinstance(default, ttk.Combobox)
    default.tk.call(default.cget("postcommand"))
    assert tuple(default["values"]) == ("1", "2")
    default.current(1)
    values.mark_set("insert", "1.0")
    buttons = _buttons(entry)
    buttons["Move Down"].invoke()
    assert values.get("1.0", "end-1c") == "2=Two\n1=One"
    buttons["Move Up"].invoke()
    buttons["Add"].invoke()
    values.insert("insert", "Added")
    assert values.get("1.0", "end-1c") == "1=One\n0=Added\n2=Two"
    values.mark_set("insert", "1.0")
    buttons["Remove"].invoke()
    buttons["OK"].invoke()
    _buttons(form)["Save Script"].invoke()
    assert b"Mode=2|2|0=Added|2=Two" in (tmp_path / "Scripts" / "sample.ifs").read_bytes()


def test_browser_to_editor(real_root, tmp_path, monkeypatch):
    _, manager = _script_manager(
        real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT, "other.ifs": b"begin end."}
    )
    _buttons(manager)["List…"].invoke()
    browser = _toplevels(manager)[0]
    table = _treeviews(browser)[0]
    table.selection_set("1")
    for _ in range(2):
        table.tk.call(table.heading("name", "command"))
    assert table.set(table.get_children()[0], "name") == "sample.ifs"
    next(c for c in descendants(browser) if isinstance(c, ttk.Checkbutton)).invoke()
    _buttons(browser)["Edit Script…"].invoke()
    editor = _toplevels(manager)[0]
    assert editor.title().endswith("sample.ifs")
    menu = editor.nametowidget(editor["menu"])
    with patch("tkinter.messagebox.showinfo") as info:
        menu.invoke("Help")
        info.assert_called_once()
    menu.invoke("Scripts")
    real_root.update()
    assert _toplevels(manager) == [editor]
    table = _treeviews(editor)[0]
    assert tuple(table["displaycolumns"]) == ("name",)
    assert table.set(table.selection()[0], "name") == "sample.ifs"


def test_editor_debug_commands(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    results = next(c for c in descendants(manager) if isinstance(c, tk.Text))
    show = next(
        c
        for c in descendants(manager)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Show results"
    )
    show.invoke()
    _buttons(manager)["Edit Script…"].invoke()
    editor = _toplevels(manager)[0]
    code = next(c for c in descendants(editor) if isinstance(c, tk.Text))
    code.mark_set("insert", "4.0")
    _press_key(real_root, code, "<F5>")
    code.mark_set("insert", "6.0")
    hits = []

    def pause(dialog, variable):
        assert dialog is editor
        tabs = next(c for c in descendants(dialog) if isinstance(c, ttk.Notebook))
        dialog = tabs.nametowidget(tabs.select())
        source = next(c for c in descendants(dialog) if isinstance(c, tk.Text))
        menu = next(c for c in source.winfo_children() if isinstance(c, tk.Menu))
        hits.append(source.index("insert"))
        if len(hits) == 1:
            source.tag_add("sel", "5.33", "5.34")
            name = next(c for c in descendants(dialog) if isinstance(c, ttk.Entry))
            name.insert(0, "a")
            source.tag_remove("sel", "1.0", "end")
            menu.invoke("Add watch")
            table = _treeviews(dialog)[0]
            assert table.set("a", "value") == "'Edited'"
            watch = next(c for c in table.winfo_children() if isinstance(c, tk.Menu))
            watch.invoke("Remove")
            assert not table.get_children()
            menu.invoke("Clear breakpoints")
        _buttons(dialog)["Run  F9"].invoke()

    with patch.object(tk.Toplevel, "wait_variable", pause):
        _press_key(real_root, code, "<F4>")
    assert hits == ["4.7", "6.7"]
    assert "Edited" not in results.get("1.0", "end")
    show.invoke()
    assert "Edited" in results.get("1.0", "end")
    assert window.service.catalog.get(1).director == "Scott"
    _buttons(manager)["Edit Script…"].invoke()
    editor = _toplevels(manager)[0]
    code = next(c for c in descendants(editor) if isinstance(c, tk.Text))
    code.insert("1.0", "{ draft }")
    _press_key(real_root, code, "<F9>")
    tabs = next(c for c in descendants(editor) if isinstance(c, ttk.Notebook))
    assert tabs.tab("current", "text") == "Unsaved preview"
    assert editor.winfo_exists()
