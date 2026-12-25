"""The color tag of the movie editor, and the default values of every movie field."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _toplevels, real_root

from amc.catalog import Catalog
from amc.gui import CatalogWindow
from amc.gui_color_tag import ColorTagButton
from amc.model import Movie
from amc.new_records import EXTRA_FIELDS, MORE_TEXT_FIELDS, NUMBER_FIELDS
from amc.storage import load, save

__all__ = ["real_root"]


def _window(real_root, tmp_path, *movies):
    path = tmp_path / "movies.json"
    save(Catalog(movies), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    real_root.update()
    return window


def _tag(dialog) -> ColorTagButton:
    return next(item for item in _descendants(dialog) if isinstance(item, ColorTagButton))


def test_the_editor_shows_and_sets_the_name_of_the_color(real_root, tmp_path):
    window = _window(real_root, tmp_path, Movie(1, title="Rain", color_tag=3))
    window.edit()
    dialog = _toplevels(real_root)[0]
    button = _tag(dialog)
    assert button.cget("text").strip() == "Yellow" and str(button.cget("image"))
    button.menu.invoke("Sky blue")
    assert button.cget("text").strip() == "Sky blue"
    _buttons(dialog)["Save"].invoke()
    assert load(window.path).get(1).color_tag == 7


def test_an_unknown_color_number_stays(real_root, tmp_path):
    window = _window(real_root, tmp_path, Movie(1, title="Rain", color_tag=40))
    window.edit()
    dialog = _toplevels(real_root)[0]
    assert _tag(dialog).cget("text") == "40"
    title = next(
        item for item in _descendants(dialog) if type(item) is ttk.Entry and item.get() == "Rain"
    )
    title.insert(tk.END, "y")
    _buttons(dialog)["Save"].invoke()
    movie = load(window.path).get(1)
    assert (movie.title, movie.color_tag) == ("Rainy", 40)


def test_choosing_no_tag_for_an_untagged_movie_changes_nothing(real_root, tmp_path):
    window = _window(real_root, tmp_path, Movie(1, title="Rain"))
    window.edit()
    dialog = _toplevels(real_root)[0]
    _tag(dialog).menu.invoke("No tag")
    assert _tag(dialog).value.get() == ""
    dialog.destroy()


def test_defaults_fill_titles_people_and_numbers(real_root, tmp_path):
    window = _window(real_root, tmp_path, Movie(1, title="Rain"))
    window.edit_new_record_defaults()
    dialog = _toplevels(real_root)[0]
    dialog.update()
    assert dialog.winfo_reqheight() < 700
    pages = next(item for item in _descendants(dialog) if isinstance(item, ttk.Notebook))
    more = pages.nametowidget(pages.tabs()[1])
    fields = {
        int(item.grid_info()["row"]) * 4 + int(item.grid_info()["column"]): item
        for item in more.winfo_children()
        if isinstance(item, ttk.Entry)
    }
    ordered = [fields[place] for place in sorted(fields)]
    names = [
        *MORE_TEXT_FIELDS,
        *(n for n in NUMBER_FIELDS if n not in ("media_count", "framerate")),
    ]
    for name, field in zip(names, ordered, strict=True):
        field.insert(0, "7" if name in NUMBER_FIELDS else f"my {name}")
    rating = ordered[names.index("rating")]
    rating.insert(tk.END, "7")
    with patch("amc.gui_fields.messagebox.showerror") as error:
        _buttons(dialog)["Save"].invoke()
    assert "10 or less" in error.call_args.args[1]
    rating.delete(1, tk.END)
    _buttons(dialog)["Save"].invoke()
    window.add()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Save"].invoke()
    movie = load(window.path).get(2)
    assert (movie.title, movie.director, movie.year) == ("my title", "my director", 7)
    assert (movie.rating, movie.actors, movie.file_size) == (7.0, "my actors", 7)


def test_extra_defaults_have_every_text_field():
    assert {"title", "url", "description"} <= set(EXTRA_FIELDS)
