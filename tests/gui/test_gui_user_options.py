"""Desktop category navigation, movie previews, sizing and automatic history."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from test_gui_custom_fields import _add_field
from test_gui_display import _open_window, real_root
from test_preferences_pages import _page

from amc.gui_editor import MovieEditor
from amc.gui_field_layout import ArrangeFields
from amc.gui_preferences import PreferencesWindow
from amc.preferences import load_preferences

__all__ = ["real_root"]


def test_new_display_options(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    prefs.jump(SimpleNamespace(char="L"))
    assert prefs.page_list.get("active") == "Loans"
    display = _page(prefs, "Movie list")
    display.icon_set.choose("Color")
    display.live.set(True)
    display.limit.set("4")
    display.expand.set(True)
    _page(prefs, "General").whole.set(True)
    prefs.accept()
    assert w.icon_theme.get() == "Color"
    assert load_preferences(tmp_path / "prefs.json").options.expand_thumbnails
    w.layout.set("Thumbnails")
    w.apply_layout()
    assert w.stretched.get()
    w.layout.set("Details")
    w.apply_layout()
    assert not w.stretched.get()
    movie = replace(w.service.catalog.get(1), rating=7.6, user_rating=6.9)
    editor = MovieEditor(w, movie, is_new=False)
    assert editor.values["rating"].get() == "7"
    assert editor.values["user_rating"].get() == "6"
    editor.values["title"].set("Draft")
    assert w.table.set("1", "title") == "Draft"
    editor.values["director"].set("Longer")
    assert w.table.set("1", "director") == "Lon…"
    assert editor.read_form().rating == 7.6
    editor.dialog.destroy()
    assert w.table.set("1", "title") == "Alien"


def test_append_history(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Loans")
    log = tmp_path / "history.tsv"
    page.enabled.set(True)
    page.path.set(str(log))
    prefs.accept()
    w.service.check_out(1, "Neo")
    w.service.check_in(1)
    assert log.read_bytes() == w.service.loan_history_tsv().encode()
    log.write_text("Wrong file")
    with patch("tkinter.messagebox.showwarning") as warn:
        w.service.check_out(1, "Joe")
        warn.assert_called_once()
    assert log.read_text() == "Wrong file"
    assert w.service.catalog.get(1).borrower == "Joe"


def test_field_key_sizing(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    _add_field(w, "Notes", "ftText")
    editor = MovieEditor(w, w.service.catalog.get(1), is_new=False)
    dialog = ArrangeFields(editor.field_grid)
    dialog.adjust(dialog.width, 1)
    dialog.adjust(dialog.height, 1)
    field = editor.field_grid.current.fields[0]
    assert (field.width, field.height) == (4, 4)
    dialog.cancel()
    assert not editor.field_grid.current.fields[0].width


def test_side_by_side_startup(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    display = _page(prefs, "Movie list")
    display.side_by_side.set(True)
    display.expand.set(False)
    prefs.accept()
    assert str(w.catalog_panes["orient"]) == "vertical"
    w.destroy()
    w = _open_window(real_root, tmp_path)
    assert str(w.catalog_panes["orient"]) == "horizontal"
    w.catalog_panes.sashpos(0, 300)
    w._resize_catalog_list(1)
    assert w.catalog_panes.sashpos(0) > 300
    pos = w.catalog_panes.sashpos(0)
    w.view_menu.invoke("Stretch List")
    real_root.update()
    assert len(w.catalog_panes.panes()) == 1
    w.view_menu.invoke("Stretch List")
    real_root.update()
    assert abs(w.catalog_panes.sashpos(0) - pos) < 3
    w.layout.set("Thumbnails")
    w.apply_layout()
    assert len(w.catalog_panes.panes()) == 2


def test_disc_label_preview(real_root, tmp_path):
    import tkinter as tk

    from test_gui_display import _buttons, _treeviews

    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    _page(prefs, "Drag and drop").volume_label.set(True)
    prefs.accept()
    w.table.selection_set("1")
    media = tmp_path / "1.mpg"
    media.write_bytes(b"123")

    def answer(dialog):
        (table,) = _treeviews(dialog)
        assert table.set("media_label", "new") == "DVD 1"
        _buttons(dialog)["Apply"].invoke()

    with (
        patch.object(tk.Toplevel, "wait_window", answer),
        patch("amc.gui_pictures._volume_label", return_value="DVD 1"),
    ):
        assert w._drop_picture(SimpleNamespace(widget=w, data=(str(media),))) == "copy"
    assert w.service.catalog.get(1).media_label == "DVD 1"
