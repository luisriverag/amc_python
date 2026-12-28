"""Keys of the main window and the Shortcuts page, on a real display."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from amc import proxy
from amc.gui import CatalogWindow
from amc.gui_preferences import PreferencesWindow
from amc.gui_shortcuts import KeyQuestion, refuse_used_key
from amc.model import Movie
from amc.preferences import load_preferences
from amc.shortcuts import FIND_COMMAND, WINDOW_COMMANDS, key_text, standard_keys
from amc.workspace import bind_keys


@pytest.fixture
def window(tmp_path: Path):
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no Tk display available: {error}")
    root.geometry("900x600")
    result = CatalogWindow(root, tmp_path / "catalog.json", preferences_path=tmp_path / "p.json")
    result.service.add(Movie(title="Moon"))
    result.refresh()
    root.update()
    yield result
    root.destroy()
    proxy.configure(None)


def _press(window: CatalogWindow, widget: tk.Misc, sequence: str) -> None:
    widget.focus_force()
    widget.update()
    widget.event_generate(sequence)
    window.winfo_toplevel().update()


def _use(window: CatalogWindow, **keys: tuple[str, ...]) -> None:
    changed = tuple((name.replace("_", "/", 1).replace("_", " "), k) for name, k in keys.items())
    window._preferences = replace(window._preferences, keys=changed)
    bind_keys(window)


def _shown(window: CatalogWindow, command: str) -> str:
    menu, index = window._key_entries[command][0]
    return str(menu.entrycget(index, "accelerator"))


def test_every_command_with_a_standard_key_exists_and_shows_it(window: CatalogWindow):
    for command, keys in standard_keys().items():
        if command in WINDOW_COMMANDS:
            continue
        assert command in window._key_entries, command
        assert key_text(keys[0]) in _shown(window, command)


def test_a_new_key_replaces_the_old_one_in_the_window_and_the_menu(window: CatalogWindow):
    with patch.object(window, "_dialog") as dialog:
        _press(window, window.table, "<F9>")
        dialog.assert_not_called()
        _use(window, Edit_Add_Movie=("F9",))
        _press(window, window.table, "<Control-n>")
        dialog.assert_not_called()
        _press(window, window.table, "<F9>")
        dialog.assert_called_once()
        # A key also works from the search box, unless text fields need it.
        _press(window, window.search_entry, "<F9>")
        assert dialog.call_count == 2
    assert _shown(window, "Edit/Add Movie") == "F9"


def test_editing_keys_in_the_search_box_do_not_reach_the_movies(window: CatalogWindow):
    _use(window, Edit_Remove_Movie=("Delete", "Mod+K"))
    window.table.selection_set(window.table.get_children()[0])
    window.search_entry.insert(0, "Moon")
    window.search_entry.icursor(0)
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        for sequence in ("<Delete>", "<Control-k>", "<space>", "<Control-a>", "<Control-x>"):
            _press(window, window.search_entry, sequence)
    assert len(list(window.service.catalog)) == 1


def test_a_disabled_command_does_not_run(window: CatalogWindow):
    window.table.selection_remove(*window.table.selection())
    window.winfo_toplevel().update()
    with patch("amc.gui.messagebox.askyesno", return_value=True) as ask:
        _press(window, window.table, "<Delete>")
    ask.assert_not_called()
    assert len(list(window.service.catalog)) == 1


def test_a_quick_command_and_a_shortcut_do_not_share_a_key(window: CatalogWindow):
    window._preferences = replace(
        window._preferences, shortcuts=("Unused", "Unused", "Unused", "Unused", "Undo")
    )
    _use(window, File_Quit=("F9",))
    with patch("amc.gui_shortcuts.messagebox.showerror") as showerror:
        assert refuse_used_key(window, "F9", window)
        assert not refuse_used_key(window, "F10", window)
    showerror.assert_called_once()


def test_the_page_changes_and_restores_keys(window: CatalogWindow, tmp_path: Path):
    preferences = PreferencesWindow(window, "Shortcuts")
    editor = next(page.editor for page in preferences.pages if page.title == "Shortcuts")
    preferences.dialog.update()
    editor.wanted.set("add movie")
    assert editor.table.get_children() == ("Edit/Add Movie",)
    question = KeyQuestion(editor, "Edit/Add Movie", ())
    question.dialog.update()
    _press(window, question.field, "<Control-o>")
    assert question.key == "Mod+O"
    assert "Open Catalog" in question.message.cget("text")
    question.accept_button.invoke()
    assert editor.table.item("Edit/Add Movie", "values")[0] == key_text("Mod+O")
    preferences.save_button.invoke()

    stored = dict(load_preferences(tmp_path / "p.json").keys)
    assert stored == {"Edit/Add Movie": ("Mod+O",), "File/Open Catalog": ()}
    assert _shown(window, "File/Open Catalog") == ""

    preferences = PreferencesWindow(window, "Shortcuts")
    editor = next(page.editor for page in preferences.pages if page.title == "Shortcuts")
    editor.select(FIND_COMMAND)
    editor.clear()
    assert editor.note.cget("text")
    editor.reset()
    preferences.save_button.invoke()
    assert window._preferences.keys == ()
    assert _shown(window, "File/Open Catalog") == key_text("Mod+O")


def test_a_letter_alone_is_refused(window: CatalogWindow):
    preferences = PreferencesWindow(window, "Shortcuts")
    editor = next(page.editor for page in preferences.pages if page.title == "Shortcuts")
    question = KeyQuestion(editor, "Edit/Undo", ())
    question.dialog.update()
    _press(window, question.field, "<k>")
    assert question.key == ""
    assert question.accept_button.instate(["disabled"])
    question.close()
    preferences.dialog.destroy()


def test_lookup_shortcut_uses_the_selected_movie(window: CatalogWindow):
    window.table.selection_set("1")
    window.selection_changed()
    with patch.object(window, "run_catalog_script") as lookup:
        _press(window, window.table, "<Control-F6>")
        lookup.assert_called_once_with(lookup=True)
