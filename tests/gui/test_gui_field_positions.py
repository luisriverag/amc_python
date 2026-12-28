"""Direct movement on movie fields, script links and preference shortcuts."""

from unittest.mock import patch

from test_gui_custom_fields import _add_field
from test_gui_display import _open_window, real_root
from test_preferences_pages import _page

from amc.gui_editor import MovieEditor
from amc.gui_preferences import PreferencesWindow
from amc.gui_scripts import ScriptManager
from amc.preferences import load_preferences

__all__ = ["real_root"]


def test_direct_positioning(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    _add_field(w, "Notes", "ftText")
    _add_field(w, "Shelf", "ftString")
    editor = MovieEditor(w, w.service.catalog.get(1), is_new=False)
    grid = editor.field_grid
    notes = grid.widgets["Notes"]
    notes.insert("1.0", "Draft")
    real_root.update()
    grid.free.invoke()
    real_root.update()
    x, y, width, height = grid.start_bounds["Notes"]
    assert width > 300
    label, grip = grid.handles["Notes"].winfo_children()
    for control, dx, dy in ((grip, -120, 20), (label, 25, 0)):
        control.event_generate("<ButtonPress-1>", rootx=200, rooty=200)
        control.event_generate("<B1-Motion>", rootx=200 + dx, rooty=200 + dy)
        control.event_generate("<ButtonRelease-1>", rootx=200 + dx, rooty=200 + dy)
    grid.finish(True)
    real_root.update()
    bounds = load_preferences(w.preferences_path).field_layouts[-1].fields[0].bounds
    assert bounds == (x + 25, y, width - 120, height + 20)
    assert notes.master.winfo_manager() == "place"
    assert notes.master.winfo_width() == width - 120
    assert editor.custom_readers["Notes"]() == "Draft"
    grid.begin()
    grid.change("Notes", 0, 20, False, grid.start_bounds["Notes"])
    grid.finish(False)
    assert grid.current.fields[0].bounds == bounds
    editor.dialog.geometry("420x620")
    real_root.update()
    assert notes.master.winfo_manager() == "grid"


def test_script_relative_link(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    for lookup in (False, True):
        manager = ScriptManager(w, lookup=lookup)
        manager.picture_choice.current(3)
        manager.choose_pictures()
        manager.relative_box.invoke()
        assert w._preferences.options.script_pictures == "pictures_folder"
        manager.relative_box.invoke()
        assert w._preferences.options.script_pictures == "link"
        manager.dialog.destroy()


def test_find_and_mask(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    with patch("amc.gui_preferences.choose_setting") as search:
        prefs.find()
        commands = dict(search.call_args.args[2])
        commands["Network and scripts · Show password"]()
    assert prefs.page_list.get("active") == "Network and scripts"
    page = _page(prefs, "Network and scripts")
    page.mode.set("manual")
    page.enable()
    page.password.set("sample")
    page.reveal_box.invoke()
    assert page.fields[-1].cget("show") == ""
    page.enable()
    assert page.fields[-1].cget("show") == "•"


def test_copied_sources_and_icons(real_root, tmp_path):
    from PIL import Image

    from amc.gui_pictures import PictureManager

    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    folder = tmp_path / "icons"
    folder.mkdir()
    Image.new("RGB", (24, 24), "red").save(folder / "add.png")
    _page(prefs, "Movie list").icon_folder.set(str(folder))
    prefs.accept()
    photo = w._toolbar_icons["Add"]
    assert tuple(w.tk.call(str(photo), "get", 1, 1)) == (255, 0, 0)
    manager = PictureManager(w)
    manager.action.set("Give copied pictures new names")
    manager.action_changed()
    assert manager.source_boxes["linked"].instate(("disabled",))
    assert manager.job()[1].sources == {"copied"}


def test_reset_layout_after_stretching_details(real_root, tmp_path):
    from amc.gui_commands import stretch_list
    from amc.gui_layout import pane_extent

    window = _open_window(real_root, tmp_path)
    window.layout.set("Details")
    window.apply_layout()
    window.stretched.set(True)
    stretch_list(window)
    assert len(window.catalog_panes.panes()) == 1
    window._reset_catalog_layout()
    real_root.update()
    assert not window.stretched.get()
    assert len(window.catalog_panes.panes()) == 2
    assert abs(window.catalog_panes.sashpos(0) - pane_extent(window) // 2) <= 1


def test_reorder_positioned_preset_and_cancel(real_root, tmp_path):
    from amc.gui_field_layout import ArrangeFields

    window = _open_window(real_root, tmp_path)
    _add_field(window, "Notes", "ftText")
    _add_field(window, "Shelf", "ftString")
    editor = MovieEditor(window, window.service.catalog.get(1), is_new=False)
    grid = editor.field_grid
    real_root.update()
    grid.begin()
    grid.finish(True)
    real_root.update()
    original = grid.current
    arrange = ArrangeFields(grid)
    arrange.name.set("Preset")
    arrange.save()
    arrange.load()
    assert grid.current.name == "Preset" and grid.floating
    arrange.move(1, "Notes")
    real_root.update()
    assert not grid.floating
    notes = grid.widgets["Notes"].master
    shelf = grid.widgets["Shelf"].master
    assert shelf.winfo_y() < notes.winfo_y()
    assert arrange.saved["preset"].fields == original.fields
    arrange.cancel()
    assert grid.floating and grid.current == original
