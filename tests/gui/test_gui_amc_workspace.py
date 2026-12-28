"""AMC main window actions and the loan and number dialogs."""

from tkinter import ttk
from unittest.mock import patch

from test_gui_display import (  # noqa:F401
    _buttons,
    _descendants,
    _open_window,
    _toplevels,
    real_root,
)

from amc.gui_loan_manager import LoanManager
from amc.model import Movie


def test_stretch_picture_and_float(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Arrival"))
    w.refresh()
    w.table.selection_set("1")
    real_root.update()
    w._toolbar_controls["File"]["Stretch List"].invoke()
    real_root.update()
    assert len(w.catalog_panes.panes()) == 1
    w.view_menu.invoke("Stretch List")
    real_root.update()
    assert len(w.catalog_panes.panes()) == 2 and w.table.selection() == ("1",)
    w.picture_menu.invoke("Show Picture")
    assert not w.poster.winfo_manager()
    w._toolbar_controls["Picture"]["Undock Picture"].invoke()
    real_root.update()
    assert w.floating_picture.title() == "Alien"
    w.table.selection_set("2")
    real_root.update()
    assert w.floating_picture.title() == "Arrival"
    w.floating_picture.focus_force()
    real_root.update()
    w.floating_picture.event_generate("<Escape>")
    real_root.update()
    assert not w.undocked.get() and w.poster.winfo_ismapped()
    w.layout.set("Table")
    w.apply_layout()
    w.picture_menu.invoke("Show Picture")
    real_root.update()
    assert w.poster.winfo_ismapped() and not w.details_tabs.winfo_ismapped()


def test_save_and_toolbar_copy(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    real_root.update()
    toolbar = w._toolbar_controls["Movie"]
    toolbar["Copy Movies"].invoke()
    toolbar["Paste Movies"].invoke()
    assert len(w.service.catalog) == 2
    with patch.object(w.service, "save", wraps=w.service.save) as save:
        w.table.focus_force()
        real_root.update()
        w.table.event_generate("<Control-s>")
        real_root.update()
        save.assert_called_once()
    w.path.write_text("changed externally")
    with patch("tkinter.messagebox.showerror") as error:
        w._toolbar_controls["File"]["Save"].invoke()
        error.assert_called_once()
    assert w.path.read_text() == "changed externally"


def test_search_without_hiding(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="Moon"), Movie(title="Aliens")])
    w.results_only.set(False)
    w.search_text.set("Alien")
    assert len(w.table.get_children()) == 3
    w._reveal_movie_row("1")
    for step, expected in [(1, "3"), (1, "1"), (-1, "3")]:
        w._find_result(step)
        assert w.table.selection() == (expected,)
    w.results_only.set(True)
    w.refresh()
    assert w.table.get_children() == ("1", "3")


def test_loan_find_and_help(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="Moon"), Movie(title="Aliens")])
    manager = LoanManager(w)
    manager.find.set("Alien")
    manager.movies.selection_remove(*manager.movies.selection())
    _buttons(manager.dialog)["Find Next"].invoke()
    assert manager.movies.selection() == ("1",)
    manager.movies.focus_force()
    real_root.update()
    manager.movies.event_generate("<F3>")
    assert manager.movies.selection() == ("3",)
    manager.movies.event_generate("<Control-f>")
    real_root.update()
    assert manager.find_entry.selection_present()
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(manager.dialog)["Help"].invoke()
        info.assert_called_once()


def test_number_conflict_shift_and_free(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="Moon"), Movie(title="Aliens")])
    w.refresh()
    w._reveal_movie_row("1")

    def answer():
        dialog = _toplevels(real_root)[0]
        buttons = _buttons(dialog)
        field = next(c for c in _descendants(dialog) if isinstance(c, ttk.Spinbox))
        buttons["Find free number"].invoke()
        assert field.get() == "4"
        field.set("2")
        assert buttons["OK"].instate(["disabled"])
        next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Radiobutton) and c.cget("value") == "shift"
        ).invoke()
        buttons["OK"].invoke()

    def cancel():
        for dialog in _toplevels(real_root):
            dialog.destroy()

    timer = w.after(2000, cancel)
    w.after(60, answer)
    w.change_number()
    w.after_cancel(timer)
    assert [m.number for m in w.service.catalog] == [2, 3, 4]
    w.undo()
    assert [m.number for m in w.service.catalog] == [1, 2, 3]
    w._set_options(ask_number=True)

    def automatic():
        dialog = _toplevels(real_root)[0]
        next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton)).invoke()
        _buttons(dialog)["OK"].invoke()

    w.after(60, automatic)
    assert w._number_for_new_movie() == 4
    assert not w._preferences.options.ask_number


def test_field_paste_shortcut_and_html_copy(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Arrival"))
    w.refresh()
    w._reveal_movie_row("1")
    w.table.focus_force()
    real_root.update()
    w.table.event_generate("<Control-Shift-C>")
    w._reveal_movie_row("2")
    real_root.update()
    w.table.event_generate("<Control-Shift-V>")
    real_root.update()
    dialog = _toplevels(real_root)[0]
    assert "Apply Selected" in _buttons(dialog)
    assert len(w.service.catalog) == 2
    dialog.destroy()
    w.layout.set("HTML")
    w._layout_changed()
    with patch.object(w.html_view.html.selection_manager, "copy_selection") as copy:
        w.html_menu.invoke("Copy")
        copy.assert_called_once()


def test_number_collision_preview_and_reassign(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    window.service.add_many([Movie(title="Moon"), Movie(title="Aliens")])
    window.refresh()
    window._reveal_movie_row("1")
    previews = []

    def answer():
        dialog = _toplevels(real_root)[0]
        widgets = list(_descendants(dialog))
        field, other = (c for c in widgets if isinstance(c, ttk.Spinbox))
        ok = _buttons(dialog)["OK"]
        field.set("2")
        for policy in ("swap", "shift", "move"):
            next(
                c for c in widgets if isinstance(c, ttk.Radiobutton) and c.cget("value") == policy
            ).invoke()
            previews.append(
                " ".join(str(c.cget("text")) for c in widgets if isinstance(c, ttk.Label))
            )
        other.set("3")
        assert ok.instate(["disabled"])
        _buttons(dialog)["Find free number"].invoke()
        assert field.get() == "2" and other.get() == "4"
        other.set("8")
        ok.invoke()

    timer = window.after(2000, lambda: [d.destroy() for d in _toplevels(real_root)])
    window.after(50, answer)
    window.change_number()
    window.after_cancel(timer)
    assert "#2 → #1  Moon" in previews[0]
    assert "#3 → #4  Aliens" in previews[1]
    assert "#2 → #4  Moon" in previews[2]
    assert window.service.catalog.get(8).title == "Moon"
    window.undo()
    assert window.service.catalog.get(2).title == "Moon"


def test_shift_preview_multiple_pages(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title=f"Film {i}") for i in range(2, 15)])
    w.refresh()
    w._reveal_movie_row("1")
    seen = []

    def inspect():
        dialog = _toplevels(real_root)[0]
        widgets = list(_descendants(dialog))
        next(c for c in widgets if isinstance(c, ttk.Spinbox)).set("2")
        next(
            c for c in widgets if isinstance(c, ttk.Radiobutton) and c.cget("value") == "shift"
        ).invoke()
        _buttons(dialog)["Preview"].invoke()
        panel = dialog.grab_current()
        grid = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
        for button in ("Next", "Previous"):
            seen.append(grid.item(grid.get_children()[-1], "values")[:2])
            _buttons(panel)[button].invoke()
        _buttons(panel)["Close"].invoke()
        _buttons(dialog)["Cancel"].invoke()

    timer = w.after(4000, lambda: [d.destroy() for d in _toplevels(real_root)])
    w.after(100, inspect)
    w.change_number()
    w.after_cancel(timer)
    assert seen == [("11", "12"), ("14", "15")]
    assert w.service.catalog.get(14).title == "Film 14"
