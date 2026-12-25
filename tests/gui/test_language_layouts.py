"""Windows with long Spanish and French labels keep every control in view."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from tkinter import ttk

import pytest
from PIL import Image
from test_gui_display import _open_window, real_root  # noqa: F401

from amc import workspace
from amc.gui import CatalogWindow
from amc.gui_extra_values import ExtraValuesDialog
from amc.preferences import GuiPreferences, save_preferences
from amc.translations import local

SCREEN = (1024, 768)


def widgets(parent: tk.Misc) -> Iterator[tk.Misc]:
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def cut_off(dialog: tk.Misc) -> list[str]:
    """Name the controls that reach past the right edge of the part that shows them."""
    found = []
    kinds = (ttk.Button, ttk.Combobox, ttk.Entry, ttk.Checkbutton, ttk.Label)
    for item in widgets(dialog):
        if not isinstance(item, kinds) or not item.winfo_ismapped():
            continue
        parent, right = item.master, item.winfo_rootx() + item.winfo_width()
        while parent is not None:
            edge = parent.winfo_rootx() + parent.winfo_width()
            if right > edge:
                found.append(f"{item.winfo_class()} {item}: {right - edge} px")
                break
            if parent is dialog:
                break
            parent = parent.master
    return found


@pytest.fixture(params=["es", "fr"])
def window(
    request: pytest.FixtureRequest,
    real_root: tk.Tk,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> CatalogWindow:
    if real_root.winfo_screenwidth() < SCREEN[0] or real_root.winfo_screenheight() < SCREEN[1]:
        pytest.skip("needs a screen of 1024x768")
    real_root.tk.call("tk", "scaling", 1.5 * 96 / 72)
    monkeypatch.setattr(tk.Misc, "wait_window", lambda *_: None)
    # Windows use the space that a screen has, so a larger one must look like the small one.
    monkeypatch.setattr(tk.Misc, "winfo_screenwidth", lambda *_: SCREEN[0])
    monkeypatch.setattr(tk.Misc, "winfo_screenheight", lambda *_: SCREEN[1])
    path = tmp_path / "prefs.json"
    save_preferences(replace(GuiPreferences(), language=request.param), path)
    window = _open_window(real_root, tmp_path)
    window.table.selection_set(window.table.get_children()[0])
    real_root.update()
    return window


def opened(window: CatalogWindow) -> tk.Toplevel:
    root = window.winfo_toplevel()
    root.update()
    dialog = [item for item in widgets(root) if isinstance(item, tk.Toplevel)][-1]
    dialog.geometry("+0+0")
    root.update()
    assert dialog.winfo_width() <= SCREEN[0]
    return dialog


@pytest.mark.parametrize(
    "command",
    [
        "edit_new_record_defaults",
        "add",
        "assign_pictures",
        "import_media",
        "open_advanced_search",
        "_sort_movies_dialog",
        "extra_values",
    ],
)
def test_large_text_leaves_every_control_in_view(window: CatalogWindow, command: str) -> None:
    if command == "extra_values":
        ExtraValuesDialog(window)
    else:
        getattr(window, command)()
    dialog = opened(window)
    try:
        assert cut_off(dialog) == []
    finally:
        dialog.destroy()


def test_picture_window_shows_its_hint(window: CatalogWindow) -> None:
    window.show_picture("Café Meridian", Image.new("RGB", (40, 60)))
    dialog = opened(window)
    try:
        assert cut_off(dialog) == []
        labels = [item for item in widgets(dialog) if isinstance(item, ttk.Label)]
        assert all(item.winfo_width() >= item.winfo_reqwidth() for item in labels)
    finally:
        dialog.destroy()


def test_question_windows_and_summary_fields_use_the_language(window: CatalogWindow) -> None:
    language = window._preferences.language
    window.go_to_movie_number()
    dialog = opened(window)
    buttons = {item.cget("text") for item in widgets(dialog) if isinstance(item, tk.Button)}
    dialog.destroy()
    assert buttons == {"OK", "Annuler"} if language == "fr" else {"Aceptar", "Cancelar"}
    workspace.customize(window)
    dialog = opened(window)
    fields = next(item for item in widgets(dialog) if isinstance(item, tk.Listbox))
    assert ("Titre original" if language == "fr" else "Título original") in fields.get(0, "end")
    apply = local(window, "Apply")
    next(b for b in widgets(dialog) if "text" in b.keys() and b.cget("text") == apply).invoke()
    # The preferences file keeps the English names.
    assert set(window._preferences.detail_fields) <= set(workspace.DETAILS)


def test_thumbnails_and_wrong_expressions_use_the_language(window: CatalogWindow) -> None:
    french = window._preferences.language == "fr"
    window.layout.set("Thumbnails")
    window._layout_changed()
    window.winfo_toplevel().update()
    assert cut_off(window) == []
    texts = {item.cget("text") for item in widgets(window) if isinstance(item, ttk.Checkbutton)}
    assert ("Cases à cocher" if french else "Casillas") in texts
    window.open_advanced_search()
    dialog = opened(window)
    entry = next(item for item in widgets(dialog) if type(item) is ttk.Entry)
    entry.insert(0, "[Fields] = 1")
    dialog.update()
    messages = [item.cget("text") for item in widgets(dialog) if isinstance(item, ttk.Label)]
    dialog.destroy()
    start = "Champ de recherche inconnu" if french else "Campo de búsqueda desconocido"
    assert any(text.startswith(start) and "[Fields]" in text for text in messages)


def test_the_edit_menu_has_a_noun_and_the_button_a_verb(window: CatalogWindow) -> None:
    french = window._preferences.language == "fr"
    menu = window.menubar
    names = [menu.entrycget(index, "label") for index in range((menu.index("end") or 0) + 1)]
    assert ("Édition" if french else "Edición") in names
    buttons = {item.cget("text") for item in widgets(window) if isinstance(item, ttk.Button)}
    assert ("Modifier" if french else "Editar") in buttons
