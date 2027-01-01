"""Groups, check boxes and sizes of the movie thumbnails, and sorting by several fields."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import (
    _buttons,
    _comboboxes,
    _descendants,
    _png_bytes,
    _saved_extras,
    _toplevels,
    real_root,
)
from test_gui_extras_view import CLIPS, _settle
from test_gui_extras_view import _window as _extras_window

from amc.catalog import Catalog
from amc.gui import CatalogWindow
from amc.gui_extra_view import change_extras_view
from amc.gui_movie_table import Section
from amc.gui_thumbnails import thumbnail_pages, thumbnail_width
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load, save

__all__ = ["real_root"]


def _window(real_root, tmp_path: Path, movies, group: str = "", **options) -> CatalogWindow:
    path = tmp_path / "movies.json"
    save(Catalog(movies), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    real_root.geometry("1000x700")
    window._set_options(**options)
    window.layout.set("Thumbnails")
    window._layout_changed()
    if group:
        window.group_field_picker.set(group)
        window.group_field_picker.event_generate("<<ComboboxSelected>>")
    # Windows does not give the focus to a new window by itself when nobody is there.
    real_root.focus_force()
    real_root.update()
    return window


def _loaded(window: CatalogWindow) -> None:
    for _ in range(200):
        window.update()
        if not window._thumbnail_state.jobs:
            return
        window.after(2)


def _press(window: CatalogWindow, key: str) -> None:
    window.focus_get().event_generate(key)
    window.update()


def _focused(window: CatalogWindow) -> str:
    focus = window.focus_get()
    return next(key for key, item in window._thumbnail_state.targets.items() if item is focus)


GROUPED = [
    Movie(1, title="Alien", category="Horror", color_tag=1),
    Movie(2, title="Brazil", category="Comedy, Horror"),
    Movie(3, title="Casablanca", category="Drama"),
]


def test_pages_repeat_the_heading_and_leave_out_closed_groups():
    rows = [str(number) for number in range(1, 6)]
    assert thumbnail_pages([Section("", True, rows)], 2) == [["1", "2"], ["3", "4"], ["5"]]
    assert thumbnail_pages([Section("g", True, rows)], 3) == [
        ["g", "1", "2", "3"],
        ["g", "4", "5"],
    ]
    closed = [Section(f"g{number}", False, rows) for number in range(5)]
    assert thumbnail_pages(closed, 3, 2) == [["g0", "g1"], ["g2", "g3"], ["g4"]]
    assert thumbnail_pages([], 3) == [[]]
    # A heading does not stand alone at the end of a full page.
    pages = thumbnail_pages([Section("a", True, ["1", "2"]), Section("b", True, ["3"])], 2)
    assert pages == [["a", "1", "2"], ["b", "3"]]


def test_group_headings_open_and_close_with_the_mouse_and_the_keyboard(real_root, tmp_path):
    window = _window(real_root, tmp_path, GROUPED, "Category")
    state = window._thumbnail_state
    comedy, drama, horror = (
        entry for entry in state.entries if entry not in window._thumbnail_buttons
    )
    assert "Comedy (1)" in state.targets[comedy].cget("text")
    assert len(window._thumbnail_buttons) == 4
    state.targets[comedy].invoke()
    real_root.update()
    assert not window.table.is_open(comedy) and len(window._thumbnail_buttons) == 3
    real_root.focus_force()
    state.targets[comedy].focus_force()
    real_root.update()
    # The right arrow opens a closed group, then goes on to its first movie.
    _press(window, "<Right>")
    assert window.table.is_open(comedy) and _focused(window) == comedy
    _press(window, "<Right>")
    assert window.table.selection() == ("2",)
    _press(window, "<Right>")
    assert _focused(window) == drama
    _press(window, "<Left>")
    assert _focused(window) == drama and not window.table.is_open(drama)
    _press(window, "<Return>")
    assert window.table.is_open(drama)
    window.open_movie_groups(False)
    assert state.entries == [comedy, drama, horror] and not window._thumbnail_buttons
    window.open_movie_groups(True)
    assert len(window._thumbnail_buttons) == 4


def test_arrow_keys_select_and_cross_pages(real_root, tmp_path):
    movies = [Movie(number, title=f"Movie {number:03}") for number in range(1, 31)]
    window = _window(real_root, tmp_path, movies)
    window._reveal_movie_row("23")
    window.update()
    window._thumbnail_buttons["23"].focus_force()
    window.update()
    _press(window, "<Right>")
    _press(window, "<Shift-Left>")
    assert set(window.table.selection()) == {"23", "24"}
    _press(window, "<Right>")
    _press(window, "<Right>")
    assert window._thumbnail_page == 1 and window.table.selection() == ("25",)
    assert _focused(window) == "25"
    _press(window, "<Prior>")
    assert window._thumbnail_page == 0 and window.table.selection() == ("1",)
    columns = 1 + max(column for _, column in window._thumbnail_state.places.values())
    _press(window, "<Down>")
    assert window.table.selection() == (str(1 + columns),)


def test_check_boxes_titles_and_size_are_kept(real_root, tmp_path):
    (tmp_path / "poster.png").write_bytes(_png_bytes())
    movies = [Movie(1, title="Alien", picture="poster.png", color_tag=2), Movie(2, title="Brazil")]
    window = _window(real_root, tmp_path, movies)
    _loaded(window)
    window.thumbnail_boxes["thumbnail_checks"].set(True)
    window.thumbnail_boxes["thumbnail_titles"].set(False)
    boxes = [
        item for item in _descendants(window.thumbnail_view) if isinstance(item, ttk.Checkbutton)
    ]
    for box in boxes:  # Each box is turned over and back, so its command runs.
        box.invoke()
        box.invoke()
    _loaded(window)
    # Only a tile with a picture can do without its title.
    assert str(window._thumbnail_buttons["1"].cget("compound")) == "none"
    assert str(window._thumbnail_buttons["2"].cget("compound")) == "center"
    checks = [
        item for item in _descendants(window.thumbnail_tiles) if isinstance(item, tk.Checkbutton)
    ]
    assert len(checks) == 2
    checks[0].invoke()
    assert [movie.checked for movie in load(window.path)] == [True, False]
    window.undo()
    assert not load(window.path).get(1).checked
    window.thumbnail_scale.set(200)
    window.after(300)
    _loaded(window)
    options = load_preferences(tmp_path / "prefs.json").options
    assert (options.thumbnail_width, options.thumbnail_titles, options.thumbnail_checks) == (
        200,
        False,
        True,
    )
    assert thumbnail_width(window) == 200


def test_read_only_catalog_shows_check_boxes_that_do_nothing(real_root, tmp_path):
    window = _window(real_root, tmp_path, [Movie(1, title="Alien")], thumbnail_checks=True)
    with patch.object(type(window.service), "is_writable", False):
        window._render_thumbnails()
        check = next(
            item
            for item in _descendants(window.thumbnail_tiles)
            if isinstance(item, tk.Checkbutton)
        )
        check.invoke()
    assert not load(window.path).get(1).checked


def test_only_pictures_in_view_are_loaded(real_root, tmp_path):
    (tmp_path / "poster.png").write_bytes(_png_bytes())
    movies = [Movie(number, title=str(number), picture="poster.png") for number in range(1, 25)]
    window = _window(real_root, tmp_path, movies, thumbnail_width=240)
    _loaded(window)
    loaded = {row for row, _ in window._thumbnail_state.photos}
    assert "1" in loaded and "24" not in loaded
    window.thumbnail_canvas.yview_moveto(1)
    _loaded(window)
    assert "24" in {row for row, _ in window._thumbnail_state.photos}


def test_movies_can_be_sorted_by_more_than_three_fields(real_root, tmp_path):
    movies = [
        Movie(1, title="A", year=1990, country="FR", category="X", director="B"),
        Movie(2, title="B", year=1990, country="FR", category="X", director="A"),
        Movie(3, title="C", year=1980, country="US", category="X", director="C"),
    ]
    window = _window(real_root, tmp_path, movies)
    window.view_menu.invoke("Sort Movies...")
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Add a field"].invoke()
    boxes = _comboboxes(dialog)
    assert len(boxes) == 4
    for box, name in zip(boxes, ("Category", "Country", "Year", "Director"), strict=True):
        box.set(name)
    boxes[1].set("Category")
    with patch("amc.gui_sort.messagebox.showerror") as error:
        _buttons(dialog)["Apply"].invoke()
    assert "once" in error.call_args.args[1]
    boxes[1].set("Country")
    _buttons(dialog)["Apply"].invoke()
    assert window.table.get_children() == ("2", "1", "3")
    assert [movie.number for movie in load(window.path)] == [1, 2, 3]
    saved = load_preferences(tmp_path / "prefs.json")
    assert [name for name, _ in saved.movie_secondary_sort] == ["country", "year", "director"]

    window.view_menu.invoke("Sort Movies...")
    dialog = _toplevels(real_root)[0]
    assert [box.get() for box in _comboboxes(dialog)] == ["Category", "Country", "Year", "Director"]
    ups = [
        item
        for item in _descendants(dialog)
        if isinstance(item, ttk.Button) and item.cget("text") == "Move up"
    ]
    min(ups, key=lambda item: int(item.grid_info()["row"])).invoke()
    assert [box.get() for box in _comboboxes(dialog)][:2] == ["Country", "Category"]
    _buttons(dialog)["Add all fields"].invoke()
    assert len(_comboboxes(dialog)) > 20
    dialog.update()
    assert dialog.winfo_reqheight() < 600
    _buttons(dialog)["Remove all"].invoke()
    assert [box.get() for box in _comboboxes(dialog)][1:] == ["None", "None"]
    dialog.destroy()


def test_extras_can_be_sorted_on_the_screen_only(real_root, tmp_path):
    window = _extras_window(real_root, tmp_path, CLIPS)
    before = window.path.read_bytes()
    titles = _saved_extras(window, 1)
    window._extra_order_choice.set("title")
    window._extra_order_reverse.set(True)
    menu = next(
        window.extra_menu.nametowidget(window.extra_menu.entrycget(index, "menu"))
        for index in range((window.extra_menu.index("end") or 0) + 1)
        if window.extra_menu.type(index) == "cascade"
        and window.extra_menu.entrycget(index, "label") == "Show Extras Sorted By"
    )
    window._extra_order_reverse.set(False)
    menu.invoke("Descending")
    _settle(window)
    shown = [titles[int(row)] for row in window.extra_list.get_children()]
    assert shown == sorted(titles, reverse=True)
    assert window.path.read_bytes() == before
    window.extra_list.selection_set("1")
    window.update()
    assert str(window.move_extra_up.cget("state")) == "disabled"
    assert load_preferences(tmp_path / "prefs.json").extras_view.shown_order == (("title", True),)

    # The same window that saves an order can also change it on the screen only.
    window._extra_menu_needs[0][0].invoke("Sort by Several Fields…")
    dialog = _toplevels(real_root)[-1]
    assert _comboboxes(dialog)[0].get() == "Title"
    assert "keeps its order" in " ".join(
        str(item.cget("text")) for item in _descendants(dialog) if isinstance(item, ttk.Label)
    )
    _buttons(dialog)["Sort"].invoke()
    assert window.path.read_bytes() == before
    change_extras_view(window, shown_order=())
    assert window.extra_list.get_children() == ("0", "1", "2")


def test_checking_a_movie_shown_twice_keeps_its_tile(real_root, tmp_path):
    window = _window(real_root, tmp_path, GROUPED, "Category", thumbnail_checks=True)
    window._reveal_movie_row("2")
    window.update()
    copies = [row for row in window._thumbnail_buttons if row.partition(":")[0] == "2"]
    assert len(copies) == 2 and _focused(window) in copies
    window._set_checked_movies([window.service.catalog.get(2)], True)
    window.update()
    checks = window._thumbnail_state.checks
    assert [checks[row].get() for row in copies] == [True, True]
    assert load(window.path).get(2).checked


def test_right_click_thumbnail_checkbox_changes_only_the_color_tag(real_root, tmp_path):
    from dataclasses import replace

    window = _window(
        real_root, tmp_path, [Movie(1, title="Alien", checked=True)], thumbnail_checks=True
    )
    window._preferences = replace(window._preferences, tag_checkboxes=True, show_color_tags=False)
    window._render_thumbnails()
    real_root.update()

    def checkbox():
        return next(
            item
            for item in _descendants(window.thumbnail_tiles)
            if isinstance(item, tk.Checkbutton)
        )

    checkbox().event_generate("<ButtonPress-3>", x=5, y=5)
    real_root.update()
    movie = load(window.path).get(1)
    assert movie.color_tag == 1 and movie.checked
    assert checkbox().cget("selectcolor") == window.table.check_colors[1]
    with patch.object(type(window.service), "is_writable", False):
        checkbox().event_generate("<ButtonPress-3>", x=5, y=5)
    assert load(window.path).get(1) == movie
