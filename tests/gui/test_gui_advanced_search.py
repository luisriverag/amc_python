"""The Advanced Search window."""

from dataclasses import replace
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _comboboxes,
    _descendants,
    _open_window,
    real_root,  # noqa: F401
)

from amc.expression_help import EXAMPLES, FUNCTIONS, OPERATORS
from amc.gui_advanced_search import AdvancedSearchDialog
from amc.model import Movie


@pytest.fixture
def window(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    window.service.add_many([Movie(title="Heat", year=1995), Movie(title="Moon", year=2009)])
    window.refresh()
    return window


def pick(box, start):
    box.set(next(item for item in box["values"] if item.startswith(start)))
    box.event_generate("<<ComboboxSelected>>")
    box.update()


def test_lists_insert_text_at_the_cursor(window):
    search = AdvancedSearchDialog(window)
    fields, operators = _comboboxes(search.dialog)
    assert len(operators["values"]) == len(OPERATORS) + len(FUNCTIONS)
    pick(operators, "Length of text ")
    pick(fields, "Title ")
    search.entry.icursor("end")
    pick(operators, "Is greater than ")
    search.entry.insert("insert", "4")
    assert search.expression.get() == "length([Title]) > 4"
    assert search.message.get() == "The expression is correct."
    assert operators.get() == "Insert operator"
    assert search.example.get() == "Example: [Rating] > 7.5"
    search.apply()
    assert window.table.get_children() == ("1",)


def test_mistakes_show_while_typing(window):
    search = AdvancedSearchDialog(window)
    assert search.message.get() == "An empty expression shows every movie."
    search.expression.set("  [Year] > 5 and [Yaer] = 1")
    assert "Did you mean [Year]?" in search.message.get()
    _buttons(search.dialog)["Apply"].invoke()
    assert search.dialog.winfo_exists() and not window._advanced_search
    entry = search.entry
    chosen = entry.get()[entry.index("sel.first") : entry.index("sel.last")]
    assert chosen == "[Yaer]"
    search.dialog.destroy()


def test_an_example_can_be_inserted(window):
    search = AdvancedSearchDialog(window)
    table = next(item for item in _descendants(search.dialog) if isinstance(item, ttk.Treeview))
    assert len(table.get_children()) == len(EXAMPLES)
    table.selection_set("4")
    table.focus_force()
    window.update()
    table.event_generate("<Return>")
    window.update()
    assert search.expression.get() == EXAMPLES[4][0] == "not [HasPicture]"
    search.apply()
    assert window.table.get_children() == ("1", "2", "3")


def test_a_filter_follows_changes_of_the_catalog(window):
    search = AdvancedSearchDialog(window)
    search.expression.set("[Loaned] or [Favorite]")
    search.apply()
    assert window.table.get_children() == ()
    window.service.check_out(2, "Ann")
    window.refresh()
    assert window.table.get_children() == ("2",)


def test_a_filter_that_takes_too_long_stops(window):
    window.service.add(Movie(title="a" * 5_000))
    search = AdvancedSearchDialog(window)
    search.expression.set('[Title] <== "(a|aa)+$b"')
    with patch("tkinter.messagebox.showerror") as shown:
        search.apply()
    assert "takes too long" in shown.call_args.args[1]
    assert not window._advanced_search and len(window.table.get_children()) == 4


def test_texts_follow_the_language(window):
    window._preferences = replace(window._preferences, language="es")
    search = AdvancedSearchDialog(window)
    search.expression.set("[Title] = 'a'")
    assert "comillas dobles" in search.message.get()
    assert "(Carácter 11)" in search.message.get()
    operators = _comboboxes(search.dialog)[1]["values"]
    assert any(item.startswith("Es mayor que ") for item in operators)
    search.dialog.destroy()
