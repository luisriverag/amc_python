"""The Extra Values window, and the values in the movie editor."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _toplevels, real_root

from amc.catalog import Catalog
from amc.custom_fields import editable_custom_fields
from amc.gui import CatalogWindow
from amc.model import Movie
from amc.storage import load, save

__all__ = ["real_root"]


def _window(real_root, tmp_path):
    movies = [
        Movie(1, title="Rain", extras={"Tagline": "Wet\nand cold", "Price": "3"}),
        Movie(2, title="Sun", extras={"Price": "4"}),
        Movie(3, title="Wind"),
    ]
    path = tmp_path / "movies.json"
    save(Catalog(movies), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    real_root.update()
    return window


def _open(window):
    menu = window.menubar.nametowidget(window.menubar.entrycget("Movie", "menu"))
    menu.invoke("Extra Values...")
    return _toplevels(window.master)[0]


def test_values_can_be_read_copied_and_made_a_field(real_root, tmp_path):
    window = _window(real_root, tmp_path)
    dialog = _open(window)
    table = next(item for item in _descendants(dialog) if isinstance(item, ttk.Treeview))
    text = next(item for item in _descendants(dialog) if isinstance(item, tk.Text))
    assert [table.set(row, "name") for row in table.get_children()] == ["Tagline", "Price"]
    assert text.get("1.0", "end-1c") == "Wet\nand cold"
    _buttons(dialog)["Copy Value"].invoke()
    assert dialog.clipboard_get() == "Wet\nand cold"
    table.selection_set("1")
    dialog.update()
    assert table.set("1", "movies") in ("2", 2)
    _buttons(dialog)["Make a Custom Field…"].invoke()
    form = next(item for item in dialog.winfo_children() if isinstance(item, tk.Toplevel))
    kind = next(item for item in _descendants(form) if isinstance(item, ttk.Combobox))
    tag = next(
        item for item in _descendants(form) if type(item) is ttk.Entry and item.get() == "Price"
    )
    assert kind.get() == "Integer"
    kind.set("Date")
    with patch("amc.gui_extra_values.messagebox.showerror") as error:
        _buttons(form)["Add"].invoke()
    assert "does not fit" in error.call_args.args[1] and form.winfo_exists()
    kind.set("Integer")
    assert tag.winfo_exists()
    _buttons(form)["Add"].invoke()
    assert not form.winfo_exists()
    assert [table.set(row, "name") for row in table.get_children()] == ["Tagline"]
    dialog.destroy()
    catalog = load(window.path)
    fields = [editable_custom_fields(movie, catalog.metadata)[0].value for movie in catalog]
    assert fields == ["3", "4", ""]
    window.undo()
    assert load(window.path).get(1).extras["Price"] == "3"


def test_a_movie_without_values_says_so(real_root, tmp_path):
    window = _window(real_root, tmp_path)
    window.table.selection_set("3")
    window.update()
    dialog = _open(window)
    text = next(item for item in _descendants(dialog) if isinstance(item, tk.Text))
    assert "no extra values" in text.get("1.0", tk.END)
    assert _buttons(dialog)["Make a Custom Field…"].instate(["disabled"])
    dialog.destroy()


def test_the_movie_editor_shows_the_values(real_root, tmp_path):
    window = _window(real_root, tmp_path)
    window.edit()
    dialog = _toplevels(real_root)[0]
    shown = [
        item.get("1.0", tk.END)
        for item in _descendants(dialog)
        if isinstance(item, tk.Text) and str(item.cget("state")) == "disabled"
    ]
    assert any("Tagline: Wet" in text and "Price: 3" in text for text in shown)
    dialog.destroy()
