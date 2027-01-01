"""Classic layout overlays the normal profile, retaining commands and keyboard focus."""

from tkinter import ttk
from unittest.mock import patch

import pytest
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


@pytest.mark.parametrize("scale", [1, 1.25, 1.5])
def test_classic_toolbar_scaling(real_root, tmp_path, scale):
    real_root.tk.call("tk", "scaling", scale * 96 / 72)
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True), show_picture_toolbar=True),
        tmp_path / "prefs.json",
    )
    w = _open_window(real_root, tmp_path)
    real_root.maxsize(2000, 1200)
    bar = w.classic_bar
    names = [[button.cget("text") for button in group] for group in bar.groups()]
    assert names[0] == ["New Catalog", "Open", "Save", "Print Preview", "Export"]
    assert sum(map(len, names[:-1])) == 25
    assert names[-1] == [
        "Set Pictures",
        "Export Artwork",
        "Copy Picture",
        "Paste Picture",
        "Clear Pictures",
        "Undock Picture",
    ]
    assert bar.buttons["Export Artwork"].instate(["disabled"])
    for width in (1600, 760, 1024):
        real_root.geometry(f"{width}x768")
        real_root.update()
        visible = sorted(
            (button.winfo_x(), button.winfo_width())
            for button in (*bar.buttons.values(), *bar.arrows.values(), bar.more)
            if button.winfo_ismapped()
        )
        assert visible
        assert all(x + size <= right for (x, size), (right, _) in zip(visible, visible[1:]))
        assert visible[-1][0] + visible[-1][1] <= bar.frame.winfo_width()
        assert bool(bar.hidden) == bool(bar.more.winfo_ismapped())
        assert w.find_bar.winfo_ismapped() and w.status_row.winfo_ismapped()
        assert (
            w.status_row.winfo_rooty() + w.status_row.winfo_height()
            <= real_root.winfo_rooty() + real_root.winfo_height()
        )
    for label, menu in (
        ("Open", w.recent_catalog_menu),
        ("Get Information", w.classic_menus.lookup_menu),
    ):
        with patch.object(menu, "tk_popup") as popup:
            bar.arrows[label].invoke()
            popup.assert_called_once()
    bar.buttons["Grid"].invoke()
    assert w.layout.get() == "Table"
    bar.buttons["Thumbnails"].invoke()
    assert w.layout.get() == "Thumbnails"


def test_translated_split_buttons(real_root, tmp_path):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True), language="es"),
        tmp_path / "prefs.json",
    )
    w = _open_window(real_root, tmp_path)
    bar = w.classic_bar
    assert bar.buttons["Open"].cget("text") != "Open"
    assert bar.arrows["Open"].winfo_ismapped()
    assert (
        bar.arrows["Open"].winfo_x()
        == bar.buttons["Open"].winfo_x() + bar.buttons["Open"].winfo_width()
    )
    initial = w.extras_dock.visible.get()
    bar.buttons["Display extras"].invoke()
    assert w.extras_dock.visible.get() != initial


def test_classic_editor_field_coverage():
    from amc.gui_editor import _CLASSIC_FIELD_GROUPS, _EDIT_FIELD_GROUPS

    def keys(groups):
        return sorted(key for _, rows in groups for row in rows for key in row)

    assert keys(_CLASSIC_FIELD_GROUPS) == keys(_EDIT_FIELD_GROUPS)


def test_grid_and_thumbnail_stretch_are_independent(real_root, tmp_path):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True, classic_expand_grid=False)),
        tmp_path / "prefs.json",
    )
    w = _open_window(real_root, tmp_path)
    w.classic_bar.buttons["Grid"].invoke()
    real_root.update()
    assert not w.stretched.get() and w.details_tabs.winfo_ismapped()
    w.catalog_panes.sashpos(0, 320)
    real_root.update()
    position = w.catalog_panes.sashpos(0)
    w.classic_bar.buttons["Thumbnails"].invoke()
    real_root.update()
    assert w.stretched.get() and not w.details_tabs.winfo_ismapped()
    w.classic_bar.buttons["Grid"].invoke()
    real_root.update()
    assert abs(w.catalog_panes.sashpos(0) - position) < 5
    assert "disabled" in str(w.classic_bar.buttons["Save"].cget("image"))
