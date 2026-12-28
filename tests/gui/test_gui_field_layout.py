"""Desktop custom-field arrangement and movie link tools."""

import sys
from unittest.mock import patch

from test_gui_custom_fields import _add_field
from test_gui_display import _buttons, _open_window, real_root

from amc.gui_editor import MovieEditor
from amc.gui_field_layout import ArrangeFields
from amc.preferences import load_preferences
from amc.storage import load

__all__ = ["real_root"]


def test_movie_link_browse_and_open_folder(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    editor = MovieEditor(window, window.service.catalog.get(1), is_new=False)
    buttons = _buttons(editor.dialog)
    media = tmp_path / "Clip.mkv"
    media.touch()
    with patch("amc.gui_extras.filedialog.askopenfilename", return_value=str(media)):
        buttons["Choose Linked File…"].invoke()
    assert editor.values["url"].get() == media.name and not load(window.path).get(1).url
    with (
        patch("amc.gui_extras.open_with_default") as opened,
        patch("amc.gui_extras.subprocess.Popen") as mac,
    ):
        buttons["Open Folder"].invoke()
    if sys.platform == "darwin":
        mac.assert_called_once_with(["open", "-R", str(media)])
    else:
        opened.assert_called_once_with(media.parent)
    editor.values["url"].set("https://example.org")
    with patch("amc.gui_extras.messagebox.showerror") as invalid:
        buttons["Open Folder"].invoke()
    invalid.assert_called_once()
    editor.values["url"].set(media.name)
    buttons["Save"].invoke()
    assert load(window.path).get(1).url == media.name


def test_arrange_custom_fields_preserves_draft_and_named_layout(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window, "Shelf", "ftString")
    _add_field(window, "Notes", "ftText")
    _add_field(window, "Tag", "ftString")
    movie = window.service.catalog.get(1)
    before = window.path.read_bytes()
    editor = MovieEditor(window, movie, is_new=False)
    grid = editor.field_grid
    notes = grid.widgets["Notes"]
    notes.insert("1.0", "one\ntwo\nthree\nfour")
    dialog = ArrangeFields(grid)
    dialog.move(1)
    dialog.columns.set("2")
    dialog.width.set("10")
    dialog.new.set(True)
    dialog.update()
    dialog.list.selection_set("Notes")
    dialog.select()
    dialog.full.set(True)
    dialog.height.current(0)
    dialog.update()
    real_root.update()
    assert grid.first() == notes
    assert notes.master.grid_info()["columnspan"] == 2
    assert int(notes["height"]) == 4
    assert grid.widgets["Shelf"]["width"] == 10
    assert grid.widgets["Tag"].master.grid_info()["column"] == 1
    dialog.name.set("Collection")
    dialog.save()
    _buttons(dialog.dialog)["Reset layout"].invoke()
    assert grid.first() == grid.widgets["Shelf"]
    dialog.load()
    dialog.apply()
    assert window.path.read_bytes() == before
    assert editor.custom_readers["Notes"]() == "one\ntwo\nthree\nfour"
    editor.dialog.destroy()
    window._preferences = load_preferences(window.preferences_path)
    editor = MovieEditor(window, movie, is_new=False)
    grid = editor.field_grid
    assert grid.first() == grid.widgets["Notes"]
    dialog = ArrangeFields(grid)
    dialog.move(1)
    dialog.cancel()
    assert grid.first() == grid.widgets["Notes"]
    editor.dialog.geometry("440x620")
    real_root.update()
    assert grid.columns == 1
    dialog = ArrangeFields(grid)
    dialog.name.set("Collection")
    with patch("amc.gui_field_layout.messagebox.askyesno", return_value=True):
        dialog.delete()
    _buttons(dialog.dialog)["Reset layout"].invoke()
    dialog.apply()
    assert not load_preferences(window.preferences_path).field_layouts
    assert window.path.read_bytes() == before
    editor.dialog.destroy()


def test_compare_movie_draft_before_reloading(real_root, tmp_path):
    from dataclasses import replace

    from test_gui_display import _labeled_entry, _toplevels, _treeviews

    from amc.application import CatalogService
    from amc.custom_fields import editable_custom_fields

    window = _open_window(real_root, tmp_path)
    _add_field(window, "Shelf", "ftString")
    editor = MovieEditor(window, window.service.catalog.get(1), is_new=False)
    editor.values["title"].set("My Alien")
    editor.values["director"].set("My director")
    editor.custom_writers["Shelf"]("Home")
    other = CatalogService(window.path)
    other.replace(1, replace(other.catalog.get(1), title="Other Alien", director="Latest"))
    editor.accept()
    [dialog] = _toplevels(editor.dialog)
    [table] = _treeviews(dialog)
    assert table.item("title", "values") == ("Title", "Other Alien", "My Alien")
    table.selection_set(("title", "custom:Shelf"))
    real_root.update()
    _buttons(dialog)["Review selected edits"].invoke()
    assert load(window.path).get(1).title == "Other Alien"
    [review] = _toplevels(real_root)
    assert _labeled_entry(review, "Title").get() == "My Alien"
    assert _labeled_entry(review, "Director").get() == "Latest"
    _buttons(review)["Save"].invoke()
    saved = load(window.path)
    assert saved.get(1).title == "My Alien" and saved.get(1).director == "Latest"
    assert editable_custom_fields(saved.get(1), saved.metadata)[0].value == "Home"


def test_reload_refuses_a_second_concurrent_edit(real_root, tmp_path):
    from dataclasses import replace

    from test_gui_display import _toplevels, _treeviews

    from amc.application import CatalogService

    window = _open_window(real_root, tmp_path)
    editor = MovieEditor(window, window.service.catalog.get(1), is_new=False)
    editor.values["title"].set("Private draft")
    other = CatalogService(window.path)
    other.replace(1, replace(other.catalog.get(1), title="First change"))
    editor.accept()
    [dialog] = _toplevels(editor.dialog)
    [table] = _treeviews(dialog)
    table.selection_set("title")
    real_root.update()
    other.replace(1, replace(other.catalog.get(1), title="Changed again"))
    with patch("amc.gui_editor.messagebox.showerror") as error:
        _buttons(dialog)["Review selected edits"].invoke()
    error.assert_called_once()
    assert window.service.catalog.get(1).title == "Alien"
    assert editor.values["title"].get() == "Private draft"
    assert load(window.path).get(1).title == "Changed again"


def test_multiline_return_and_keyboard_navigation_protect_drafts(real_root, tmp_path):
    from amc.model import Movie

    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Zeta"))
    window.refresh()
    editor = MovieEditor(window, window.service.catalog.get(1), is_new=False)
    notes = editor.multiline_widgets["comments"]
    notes.focus_force()
    real_root.update()
    notes.insert("1.0", "Line")
    notes.event_generate("<Return>")
    real_root.update()
    assert notes.get("1.0", "end-1c") == "Line\n"
    with patch("amc.gui_editor.messagebox.askyesnocancel", return_value=None) as prompt:
        notes.event_generate("<Control-Next>")
        real_root.update()
    prompt.assert_called_once()
    assert notes.get("1.0", "end-1c") == "Line\n"
    assert not load(window.path).get(1).comments
