"""AMC-style secondary panes share state with their existing workflows."""

from tkinter import ttk
from unittest.mock import patch

from test_gui_display import (
    _buttons,
    _descendants,
    _open_window,
    _script_manager,
    _toplevels,
    real_root,
)
from test_gui_script_debug import SCRIPT

from amc.gui_export import ExportDialog
from amc.gui_loan_manager import LoanManager
from amc.gui_pictures import PictureManager
from amc.gui_scripts import ScriptManager
from amc.gui_statistics import StatisticsWindow
from amc.model import Movie

__all__ = ["real_root"]


def test_script_library(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"one.ifs": SCRIPT, "two.ifs": SCRIPT}
    )
    dialog.destroy()
    manager = ScriptManager(window)
    manager.dialog.geometry("1020x660")
    real_root.update()
    assert manager.library.get(0, "end") == ("one.ifs", "two.ifs")
    manager.library.selection_clear(0, "end")
    manager.library.selection_set(1)
    manager.library.event_generate("<<ListboxSelect>>")
    assert manager.selected_path().name == "two.ifs"
    manager.set_running(True)
    assert str(manager.library.cget("state")) == "disabled"
    assert manager.progress.winfo_manager() == "grid"
    manager.set_running(False)
    manager.script_choice.current(0)
    manager.select_script()
    assert manager.library.curselection() == (0,)


def test_print_proof_keeps_settings(real_root, tmp_path):
    from tkinterweb import HtmlFrame

    window = _open_window(real_root, tmp_path)
    window.service.add_many([Movie(title=f"Film {i}") for i in range(80)])
    window.table.selection_set("1")
    window.print_preview()
    dialog = _toplevels(real_root)[0]
    toggle = next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Live preview"
    )
    with patch.object(HtmlFrame, "load_html") as load:
        toggle.invoke()
        real_root.update()
        assert "Alien" in load.call_args.args[0]
        _buttons(dialog)["Next"].invoke()
        assert "Alien" not in load.call_args.args[0]
        selected = next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Radiobutton) and c.cget("value") == "selected"
        )
        selected.invoke()
        real_root.update()
        assert "Alien" in load.call_args.args[0] and "Film 0" not in load.call_args.args[0]
        assert _buttons(dialog)["Next"].instate(["disabled"])
        assert window._preferences.print_scope == "all"
        toggle.invoke()
        real_root.update()
        assert _buttons(dialog)["Add"].winfo_ismapped()
        assert not _toplevels(dialog)


def test_chart_toolbar_keeps_scope(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    view = StatisticsWindow(window)
    view.scope.current(2)
    for index in (1, 0, 2):
        view.field_list.selection_clear(0, "end")
        view.field_list.selection_set(index)
        view.changed()
        real_root.update()
        assert view.scope.current() == 2
        assert bool(view.copy_picture.winfo_ismapped()) == bool(index)


def test_contextual_loans(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Moon"))
    window.service.check_out(1, "Sam")
    window.service.check_out(2, "Pat")
    manager = LoanManager(window)
    manager.movies.selection_set("1")
    manager.history_button.invoke()
    real_root.update()
    assert len(manager.history.get_children()) == 2
    manager.names.selection_set(next(key for key, name in manager._rows.items() if name == "Pat"))
    real_root.update()
    assert manager.movies.selection() == ("1",)
    assert manager.lent.get_children() == ("2",)
    assert [manager.history.set(row, "borrower") for row in manager.history.get_children()] == [
        "Pat"
    ]
    assert manager.lent.bind("<Shift-F10>")
    manager.history_button.invoke()
    assert manager.history is None


def test_transfer_routes(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.import_button.invoke()
    dialog = _toplevels(real_root)[0]
    with patch("tkinter.filedialog.askopenfilename", return_value=str(tmp_path / "data.csv")):
        _buttons(dialog)["Browse..."].invoke()
    assert any(
        c.cget("text") == "data.csv" for c in _descendants(dialog) if isinstance(c, ttk.Label)
    )
    _buttons(dialog)["Cancel"].invoke()
    path = tmp_path / "films.xml"
    path.write_text("unchanged")
    export = ExportDialog(window, str(path), "xml", destination_exists=True)
    assert export.route.source.cget("text") == window.path.name
    assert "already exists" in export.route.target.cget("text")
    _buttons(export.dialog)["Cancel"].invoke()
    assert path.read_text() == "unchanged"
    pictures = PictureManager(window)
    pictures.action.current(list(pictures.actions.values()).index("pictures_folder"))
    pictures.action_changed()
    assert pictures.route.target.cget("text").endswith("catalog_pics")
    pictures.cancel_button.invoke()
    assert not (tmp_path / "catalog_pics").exists()
