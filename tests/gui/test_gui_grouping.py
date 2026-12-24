"""Group headings, group options, search text pickers and search addresses."""

import tkinter as tk
from dataclasses import replace
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _comboboxes,
    _descendants,
    _menu_labels,
    _open_window,
    _toplevels,
    real_root,  # noqa: F401
)

from amc.grouping import GroupOptions
from amc.gui_grouping import GroupOptionsDialog
from amc.gui_search_sites import SearchSitesDialog
from amc.model import Movie
from amc.preferences import load_preferences
from amc.search_sites import SearchSite


@pytest.fixture
def window(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    window.service.replace(1, replace(window.service.catalog.get(1), category="Horror, Sci-Fi"))
    window.service.add_many(
        [
            Movie(title="Blade Runner", year=1982, category="Sci-Fi"),
            Movie(title="Heat", year=1995, category="Crime"),
        ]
    )
    window.refresh()
    return window


def group(window, name, **options):
    window._set_group_options(GroupOptions(**options))
    window._set_group_name(name)
    window.refresh()
    window.update()


def shown(window):
    """Return the text of each visible heading and title, from top to bottom."""
    tree = window.table
    rows = []
    for item in ttk.Treeview.get_children(tree):
        rows.append(str(tree.set(item, "title")).lstrip("▾▸ "))
        if tree.item(item, "open"):
            rows += [tree.set(child, "title") for child in ttk.Treeview.get_children(tree, item)]
    return rows


def test_headings_do_not_count_as_movies(window):
    group(window, "Category")
    assert shown(window) == [
        *("Crime (1)", "Heat", "Horror (1)", "Alien"),
        *("Sci-Fi (2)", "Alien", "Blade Runner"),
    ]
    window.table.selection_set(*window.table.get_children())
    assert sorted(movie.number for movie in window.selected_movies()) == [1, 2, 3]
    window.open_movie_groups(False)
    assert shown(window) == ["Crime (1)", "Horror (1)", "Sci-Fi (2)"]
    window.refresh()
    assert shown(window) == ["Crime (1)", "Horror (1)", "Sci-Fi (2)"]
    window.table.see("2")
    window.update()
    assert "Blade Runner" in shown(window)


def test_choosing_one_group_shows_only_its_movies(window):
    group(window, "Year", format="10", rounding="down")
    assert list(window.group_picker["values"])[1:] == ["1970 (1)", "1980 (1)", "1990 (1)"]
    window.group_picker.current(2)
    window.group_picker.event_generate("<<ComboboxSelected>>")
    window.update()
    assert sorted(int(row) for row in window.table.get_children()) == [2]


def test_group_options_dialog_applies_and_remembers(window, tmp_path):
    dialog = GroupOptionsDialog(window)
    dialog.field.set(next(text for text, name in dialog.choices.items() if name == "Category"))
    dialog.format.set("First letter")
    dialog._update()
    assert dialog.rounding_buttons[0].instate(["disabled"])
    dialog.checks["by_count"].set(True)
    dialog.checks["hide_counts"].set(False)
    dialog.separator.set("ab")
    with patch("amc.gui_grouping.messagebox.showerror") as error:
        dialog.apply()
    error.assert_called_once()
    dialog.separator.set("|")
    dialog.apply()
    window.update()
    assert shown(window)[0] in {"C", "H", "S"}
    stored = load_preferences(tmp_path / "prefs.json").group_options
    assert stored == GroupOptions(format="letters1", separator="|", by_count=True, hide_counts=True)


def test_a_removed_custom_field_ends_the_grouping(window):
    window.service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    window.refresh()
    group(window, "custom:Shelf")
    assert shown(window)[0] == "(No value) (3)"
    window.service.undo()
    window.refresh()
    assert window._group_name() == "None"
    assert len(shown(window)) == 3


def test_advanced_search_inserts_fields_and_operators(window):
    window.open_advanced_search()
    dialog = _toplevels(window)[0]
    entry = next(item for item in _descendants(dialog) if type(item) is ttk.Entry)
    fields, operators = _comboboxes(dialog)

    def pick(box, start):
        index = next(i for i, text in enumerate(box["values"]) if text.startswith(start))
        box.current(index)
        box.event_generate("<<ComboboxSelected>>")
        window.update()

    pick(fields, "Year ")
    pick(operators, "Is greater than ")
    entry.insert("insert", "1980")
    assert " ".join(entry.get().split()) == "[Year] > 1980"
    _buttons(dialog)["Apply"].invoke()
    window.update()
    assert sorted(int(row) for row in window.table.get_children()) == [2, 3]


def test_web_search_menu_opens_the_filled_address(window):
    site = SearchSite("Own", "https://own.test/?q=%s")
    window._preferences = replace(window._preferences, search_sites=(site,))
    menu = tk.Menu(window, tearoff=False)
    window._fill_site_menu(menu)
    assert _menu_labels(menu) == ["Own", "---", "Edit Search Addresses..."]
    assert menu.entrycget(0, "state") == "disabled"
    window.table.selection_set("3")
    window.update()
    window._fill_site_menu(menu)
    with patch("amc.gui_search_sites.webbrowser.open", return_value=True) as opened:
        menu.invoke(0)
    opened.assert_called_once_with("https://own.test/?q=Heat")
    with (
        patch("amc.gui_search_sites.webbrowser.open", return_value=False),
        patch("amc.gui_search_sites.messagebox.showerror") as error,
    ):
        menu.invoke(0)
    error.assert_called_once()


def test_search_addresses_can_be_changed_and_ordered(window, tmp_path):
    window.table.selection_set("3")
    window.update()
    dialog = SearchSitesDialog(window)
    dialog.sites = [SearchSite("A", "https://a.test/"), SearchSite("B", "https://b.test/")]
    dialog.fill(0)
    window.update()
    dialog.address_entry.icursor("end")
    dialog.tag_list.set(next(text for text, tag in dialog.tags.items() if tag == "[Year]"))
    dialog.insert_tag(None)
    assert dialog.preview.cget("text").endswith("https://a.test/1995")
    dialog.move(1)
    window.update()
    dialog.add()
    window.update()
    dialog.name.set("C")
    dialog.address.set("file:///x")
    with patch("amc.gui_search_sites.messagebox.showerror") as error:
        dialog.save()
    error.assert_called_once()
    dialog.remove()
    dialog.save()
    saved = load_preferences(tmp_path / "prefs.json").search_sites
    assert sorted(site.name for site in saved) == ["A", "B"]
    assert saved[0].name == "B" and saved[1].address == "https://a.test/[Year]"
