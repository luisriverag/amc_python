"""Desktop equivalents of the AMC preference pages and editor menus."""

import tkinter as tk
from unittest.mock import patch

from PIL import Image
from test_gui_custom_fields import _add_field
from test_gui_display import (
    _buttons,
    _descendants,
    _extras_window,
    _open_window,
    _png_bytes,
    _saved_extras,
    _toplevels,
    real_root,
)
from test_preferences_pages import _page

from amc.grouping import find_group_field, group_movies
from amc.gui_editor import MovieEditor
from amc.gui_extra_view import _choose_order, change_extras_view, update_view_menus
from amc.gui_extras import ExtraEditor
from amc.gui_field_layout import ArrangeFields
from amc.gui_grouping import GroupOptionsDialog
from amc.gui_preferences import PreferencesWindow
from amc.model import Movie
from amc.new_records import default_values
from amc.preferences import load_preferences
from amc.storage import load

__all__ = ["real_root"]


def test_display_controls(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    display = _page(prefs, "Movie list")
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(prefs.dialog)["Help"].invoke()
        info.assert_called_once()
    display.checked.set(False)
    display.stretch.set(True)
    display.thumbs.set(True)
    display.limit.set("4")
    _page(prefs, "Movies and pictures").fit.set(False)
    _page(prefs, "General").confirm_extra.set(False)
    prefs.accept()
    real_root.update()
    saved = load_preferences(w.preferences_path)
    assert saved.options.confirm_remove and not saved.options.confirm_remove_extra
    assert saved.options.stretch_columns and saved.options.stretch_thumbnails
    assert "checked" not in w.table["displaycolumns"]
    assert w.table.column("year", "stretch")
    assert w.table.set("1", "title") == "Alien"
    assert w.table.set("1", "director") == "Sco…"
    assert w.service.catalog.get(1).title == "Alien"
    w.show_picture("Test", Image.new("RGB", (900, 360)))
    real_root.update()
    dialog = _toplevels(real_root)[0]
    canvas = next(c for c in _descendants(dialog) if isinstance(c, tk.Canvas))
    assert canvas.bbox("all")[2] - canvas.bbox("all")[0] == 900
    dialog.focus_force()
    real_root.update()
    dialog.event_generate("<Key-0>")
    real_root.update()
    assert canvas.bbox("all")[2] - canvas.bbox("all")[0] <= 800


def test_defaults_from_preferences(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.set_new_record_defaults(
        dict(title="Film", comments="Text", extra_title="Trailer", extra_checked="1")
    )
    prefs = PreferencesWindow(w)
    movies = _page(prefs, "Movies and pictures")
    for extra in (True, False):
        _buttons(movies.frame)["New Extras" if extra else "New movies"].invoke()
        real_root.update()
        dialog = _toplevels(prefs.dialog)[0]
        buttons = _buttons(dialog)
        buttons["Clear Extra defaults" if extra else "Clear movie defaults"].invoke()
        buttons["Save"].invoke()
        real_root.update()
        assert prefs.dialog.grab_current() == prefs.dialog
        defaults = default_values(load(w.path).metadata)
        assert not defaults.get("extra_title") and not defaults.get("extra_checked")
        assert bool(defaults.get("title")) == extra
        assert bool(defaults.get("comments")) == extra


def test_extra_modal_paste(real_root, tmp_path):
    w = _extras_window(real_root, tmp_path)
    before = w.path.read_bytes()
    w._picture_clipboard = _png_bytes()
    editor = ExtraEditor(w, w.service.catalog.get(1), [0])
    _buttons(editor.dialog)["Paste Picture"].invoke()
    assert w.path.read_bytes() == before
    assert editor.fields["picture"].instate(("readonly",))
    editor.clear_picture()
    assert editor.pasted is None
    with patch("PIL.ImageGrab.grabclipboard", return_value=Image.new("RGB", (12, 9))):
        _buttons(editor.dialog)["Paste System Image"].invoke()
    editor.accept()
    assert load(w.path).get(1).extras["native_supplementary_records"][0]["picture_base64"]
    w.undo()
    assert not load(w.path).get(1).extras["native_supplementary_records"][0].get("picture_base64")


def test_display_only_extra_sort(real_root, tmp_path):
    w = _extras_window(real_root, tmp_path)
    change_extras_view(w, shown_order=(("title", False), ("category", False)))
    assert w.extra_list.get_children() == ("1", "0", "2")
    update_view_menus(w)
    w._extra_order_reverse.set(True)
    _choose_order(w)
    assert w.extra_list.get_children() == ("2", "0", "1")
    assert _saved_extras(w) == ["Beta", "Alpha", "Gamma"]
    assert load_preferences(w.preferences_path).extras_view.shown_order == (
        ("title", True),
        ("category", False),
    )


def test_group_list_rules(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    dialog = GroupOptionsDialog(w)
    for name in ("patch_values", "drop_numerals"):
        dialog.checks[name].set(True)
    dialog.apply()
    options = load_preferences(w.preferences_path).group_options
    assert options.patch_values and options.drop_numerals
    groups = group_movies(
        [Movie(number=1, actors="Actor (II), Name (III, Last")],
        {},
        find_group_field({}, "Actors"),
        options,
    )
    assert {g.key for g in groups} == {"Actor", "Name (III", "Last"}


def test_fit_all_fields(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    _add_field(w, "Notes", "ftText")
    editor = MovieEditor(w, w.service.catalog.get(1), is_new=False)
    grid = editor.field_grid
    dialog = ArrangeFields(grid)
    dialog.width.set("10")
    dialog.height.current(2)
    dialog.update()
    _buttons(dialog.dialog)["Fit all heights"].invoke()
    assert grid.current.fields[0].width == 10 and not grid.current.fields[0].height
    _buttons(dialog.dialog)["Fit all widths"].invoke()
    assert not grid.current.fields[0].width


def test_custom_poster_and_details_colors(real_root, tmp_path):
    from dataclasses import replace

    from amc.desktop_options import stored_options
    from amc.gui_commands import float_picture
    from amc.workspace import theme

    w = _open_window(real_root, tmp_path)
    w.undocked.set(True)
    float_picture(w)
    prefs = PreferencesWindow(w)
    for name, color in (("Movie list", "#132132"), ("Movies and pictures", "#fef0ce")):
        page = _page(prefs, name)
        with patch("tkinter.colorchooser.askcolor", return_value=((0, 0, 0), color)):
            _buttons(page.frame)["Custom…"].invoke()
    prefs.accept()
    real_root.update()
    saved = load_preferences(w.preferences_path)
    assert saved.options.details_background == "#132132"
    assert saved.options.picture_background == "#fef0ce"
    assert str(w.poster.cget("background")) == "#fef0ce"
    assert w.floating_label.cget("background") == "#fef0ce"
    assert w.floating_label.cget("foreground") == "#000000"
    w._preferences = replace(saved, desktop_theme="Dark")
    theme(w)
    assert w.details.cget("background") == "#132132"
    assert w.details.cget("foreground") == "#ffffff"
    w.show_picture("Test", Image.new("RGB", (9, 9)))
    real_root.update()
    viewer = next(d for d in _toplevels(real_root) if d.title() == "Test")
    assert (
        next(c for c in _descendants(viewer) if isinstance(c, tk.Canvas)).cget("background")
        == "#fef0ce"
    )
    viewer.destroy()
    prefs = PreferencesWindow(w)
    _page(prefs, "Movie list").details_background.choose("")
    _page(prefs, "Movies and pictures").background.choose("")
    prefs.accept()
    assert w.details.cget("background") == "#121b25"
    assert str(w.poster.cget("background")) != "#fef0ce"
    assert not stored_options({"details_background": "#x4z567"}).details_background


def test_hot_track_movie_and_loan_rows_preserves_selection(real_root, tmp_path):
    from amc.gui_loan_manager import LoanManager

    w = _open_window(real_root, tmp_path)

    def point(table, enabled):
        row = table.get_children()[0]
        before = table.selection(), table.focus(), table.item(row, "tags")
        x, y, _, height = table.bbox(row)
        table.event_generate("<Motion>", x=x + 5, y=y + height // 2)
        assert bool(table.tag_has("hot-track", row)) == enabled
        table.event_generate("<Leave>")
        assert (table.selection(), table.focus(), table.item(row, "tags")) == before

    point(w.table, False)
    prefs = PreferencesWindow(w)
    _page(prefs, "Movie list").hot_track.set(True)
    prefs.accept()
    real_root.update()
    assert load_preferences(w.preferences_path).options.hot_track
    w.table.tag_configure("existing", background="#123456")
    w.table.item("1", tags=("existing",))
    point(w.table, True)
    loans = LoanManager(w)
    real_root.update()
    point(loans.movies, True)
    loans.dialog.destroy()


def test_color_pick_on_checkbox_is_local_and_undoable(real_root, tmp_path):
    from dataclasses import replace

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(2, title="Aliens", color_tag=12))
    w._preferences = replace(w._preferences, tag_checkboxes=True)
    w.table.configure(displaycolumns=("checked", "title"))
    w.refresh()
    w.table.selection_set("1", "2")
    real_root.update()
    with patch.object(w.context_menu, "tk_popup") as popup:
        w.table.markers[0].event_generate("<ButtonPress-3>", x=5, y=5)
        real_root.update()
        assert not w.service.catalog.get(2).color_tag
        x, y, _, height = w.table.bbox("2", "checked")
        w.table.event_generate("<ButtonPress-3>", x=x + 5, y=y + height // 2)
        real_root.update()
        popup.assert_not_called()
        assert w.service.catalog.get(2).color_tag == 1
        assert not w.service.catalog.get(1).color_tag
        assert not w.service.catalog.get(2).checked
        assert set(w.table.selection()) == {"1", "2"}
        w.undo()
        w.undo()
        assert load(w.path).get(2).color_tag == 12
