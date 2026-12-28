"""Movie metadata drop review and independent picture preferences."""

import tkinter as tk
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from test_gui_display import _buttons, _open_window, _treeviews, real_root
from test_preferences_pages import _page

from amc.gui_picture_files import ask_storage
from amc.gui_preferences import PreferencesWindow
from amc.picture_tools import STORAGE
from amc.preferences import load_preferences
from amc.storage import load

__all__ = ["real_root"]


@pytest.mark.parametrize("kind", STORAGE)
def test_independent_storage_rules(real_root, tmp_path, kind):
    w = _open_window(real_root, tmp_path)
    dialog = PreferencesWindow(w)
    movies = _page(dialog, "Movies and pictures")
    movies.storage.choose(kind)
    movies.ask_storage.set(False)
    drops = _page(dialog, "Drag and drop")
    drops.storage.choose("relative")
    drops.ask.set(False)
    drops.parts.set(True)
    drops.clear.set(True)
    drops.tags.set(True)
    dialog.save_button.invoke()
    prefs = load_preferences(w.preferences_path)
    assert prefs.picture_storage == kind and prefs.extra_storage == "relative"
    assert prefs.drop_size_parts and prefs.drop_allow_clear and prefs.tag_checkboxes
    assert ask_storage(w, "", dropped=True) == kind
    assert ask_storage(w, "", extra=True) == "relative"


def test_media_drop_reviews_sizes_and_empty_fields(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, replace(w.service.catalog.get(1), resolution="800x600"))
    files = [tmp_path / "1.mpg", tmp_path / "2.mpg"]
    files[0].write_bytes(b"123")
    files[1].write_bytes(b"12345")
    w.table.selection_set("1")
    event = SimpleNamespace(widget=w, data=tuple(map(str, files)))

    def answer(dialog):
        (table,) = _treeviews(dialog)
        assert table.exists("resolution") == w._preferences.drop_allow_clear
        assert table.set("file_size", "new") == ("3+5" if w._preferences.drop_size_parts else "8")
        _buttons(dialog)["Apply"].invoke()

    with patch.object(tk.Toplevel, "wait_window", answer):
        assert w._drop_picture(event) == "copy"
        first = load(w.path).get(1)
        assert first.file_size == 8 and first.resolution == "800x600"
        w._preferences = replace(w._preferences, drop_size_parts=True, drop_allow_clear=True)
        assert w._drop_picture(event) == "copy"
        second = load(w.path).get(1)
        assert second.file_size is None and second.extras["native_file_size_text"] == "3+5"
        assert not second.resolution
        assert second.media_count == 2 and second.file_path == str(files[0])


def test_tagged_checkboxes_without_row_color(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    first = w.service.catalog.get(1)
    w.service.replace(1, replace(first, color_tag=2))
    w._preferences = replace(w._preferences, tag_checkboxes=True, show_color_tags=False)
    w.table.configure(displaycolumns=("checked", "title"))
    w.refresh()
    real_root.update()
    marker = w.table.markers[0]
    assert marker.winfo_ismapped() and marker.cget("background") == w.table.check_colors[2]
    marker.event_generate("<ButtonPress-1>", x=4, y=5)
    real_root.update()
    assert w.service.catalog.get(1).checked != first.checked


def test_media_parts_native_review_cancel_and_apply(real_root, tmp_path):
    from amc.application import CatalogService
    from amc.gui import CatalogWindow
    from amc.model import Movie

    path = tmp_path / "movies.amc"
    CatalogService(path).add(Movie(title="Alien"))
    w = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    w._preferences = replace(w._preferences, drop_size_parts=True)
    w.table.selection_set("1")
    files = [tmp_path / "part1.mpg", tmp_path / "part2.mpg"]
    for part in files:
        part.write_bytes(b"media")
    event = SimpleNamespace(widget=w, data=tuple(map(str, files)))
    before = path.read_bytes()
    with patch.object(tk.Toplevel, "wait_window", lambda d: _buttons(d)["Cancel"].invoke()):
        assert w._drop_picture(event) == "refuse_drop"
    assert path.read_bytes() == before

    def choose(dialog):
        (table,) = _treeviews(dialog)
        table.selection_set("file_path")
        table.focus_force()
        dialog.update()
        table.event_generate("<space>")
        _buttons(dialog)["Apply"].invoke()

    with (
        patch.object(tk.Toplevel, "wait_window", choose),
        patch("tkinter.messagebox.showerror") as error,
    ):
        assert w._drop_picture(event) == "copy", error.call_args
    movie = load(path).get(1)
    assert movie.file_path == ""
    assert movie.extras["native_file_size_text"] == "5+5"
