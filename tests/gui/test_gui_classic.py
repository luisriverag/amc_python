"""Classic layout overlays the normal profile, retaining commands and keyboard focus."""

from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _open_window, _press_key, _toplevels, real_root

from amc.desktop_options import DesktopOptions
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences

__all__ = ["real_root"]


def test_preset_preview_and_rollback(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    for action in ("Cancel", "Save"):
        w.view_menu.invoke("Classic AMC...")
        dialog = _toplevels(real_root)[0]
        next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton)).invoke()
        _buttons(dialog)[action].invoke()
        assert load_preferences(w.preferences_path).options.classic_amc == (action == "Save")
        assert not w.classic
    w.open_preferences("Movie list")
    dialog = _toplevels(real_root)[0]
    next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and "Classic AMC" in c.cget("text")
    ).invoke()
    _buttons(dialog)["Save"].invoke()
    assert not load_preferences(w.preferences_path).options.classic_amc


def test_classic_list_and_find(real_root, tmp_path):
    prefs = GuiPreferences(
        layout="Table",
        remember_views=True,
        options=DesktopOptions(classic_amc=True, classic_divider=350),
    )
    save_preferences(prefs, tmp_path / "prefs.json")
    w = _open_window(real_root, tmp_path)
    assert w.layout.get() == "Details"
    assert tuple(w.table["displaycolumns"]) == ("number", "title", "checked")
    assert abs(w.catalog_panes.sashpos(0) / w.catalog_panes.winfo_width() - 0.35) < 0.04
    assert w.find_bar.winfo_rooty() > w.table.winfo_rooty()
    w.service.add_many([Movie(title="Moon", checked=True)])
    w.refresh()
    w.search_text.set("Moon")
    w._find_result(1)
    real_root.update()
    assert len(w.table.get_children()) == 2
    assert w.selected().title == "Moon"
    assert w.classic_current.cget("text") == "#2"
    _press_key(real_root, w.search_entry, "<Escape>")
    assert real_root.focus_get() is w.table
    assert w.search_text.get() == "Moon"
    with patch.object(w.context_menu, "tk_popup") as popup:
        _press_key(real_root, w.table, "<Shift-F10>")
        popup.assert_called_once()
    w.view_menu.invoke("Stretch List")
    real_root.update()
    assert "director" in w.table["displaycolumns"]
    w.view_menu.invoke("Stretch List")
    real_root.update()
    assert "director" not in w.table["displaycolumns"]
    w._remember_view()
    w._save_preferences()
    saved = load_preferences(w.preferences_path)
    assert saved.layout == "Table"
    assert saved.catalog_views[0].classic
    assert not saved.options.side_by_side and not saved.options.inline_edit


def test_classic_overflow(real_root, tmp_path):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True), icon_theme="Text only"),
        tmp_path / "prefs.json",
    )
    w = _open_window(real_root, tmp_path)
    real_root.geometry("760x480")
    real_root.update()
    for control in (w.find_bar, w.find_options, w.status_row, w.table):
        assert control.winfo_ismapped()
        assert (
            control.winfo_rooty() + control.winfo_height()
            <= real_root.winfo_rooty() + real_root.winfo_height()
        )
    bar = w.classic_bar
    assert bar.more.winfo_ismapped() and bar.hidden
    bar.populate()
    for i, button in enumerate(bar.hidden):
        assert bar.menu.entrycget(i, "label") == button.cget("text")
        assert (bar.menu.entrycget(i, "state") == "disabled") == button.instate(["disabled"])
    w.icon_theme.set("Outline")
    w._change_icon_theme()
    real_root.update()
    add = w.action_buttons["Add"]
    assert add.winfo_ismapped()
    add.event_generate("<Enter>")
    assert w.status.cget("text") == "Add"
    add.event_generate("<Leave>")
    assert "Movies" in w.status.cget("text")
