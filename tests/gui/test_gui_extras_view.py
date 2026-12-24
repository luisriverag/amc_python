"""Thumbnails, groups, sorting and file links of the desktop Extras tab."""

import base64
from pathlib import Path
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _comboboxes,
    _png_bytes,
    _saved_extras,
    _toplevels,
    real_root,
)

from amc.catalog import Catalog
from amc.gui import CatalogWindow
from amc.gui_extra_view import ExtrasDisplay, change_extras_view, select_extra_group
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load, save
from amc.supplementary import paste_extras, supplementary_rows

__all__ = ["real_root"]


def _window(real_root, tmp_path: Path, records, movies: int = 1, **settings) -> CatalogWindow:
    items = [
        paste_extras(Movie(number, title=f"Movie {number}"), records, xml=False)
        for number in range(1, movies + 1)
    ]
    path = tmp_path / "movies.json"
    save(Catalog(items), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    real_root.geometry("1100x800")
    window.layout.set("Details")
    window.apply_layout()
    window.details_tabs.select(2)
    window.table.selection_set("1")
    real_root.update()
    if settings:
        change_extras_view(window, **settings)
    _settle(window)
    return window


def _settle(window: CatalogWindow) -> None:
    for _ in range(300):
        window.update()
        if not window.extra_tiles._jobs:
            return
        window.after(2)


def _center(window: CatalogWindow, item: str, y: int | None = None) -> dict[str, int]:
    tiles = window.extra_tiles
    cell = next(cell for cell in tiles.cells if cell.item == item)
    top = cell.y - int(tiles.canvas.canvasy(0))
    return {"x": cell.x + cell.width // 2, "y": top + (cell.height // 2 if y is None else y)}


def _click(window: CatalogWindow, place: dict[str, int], **options) -> None:
    window.extra_tiles.canvas.event_generate("<Button-1>", **place, **options)
    _settle(window)


CLIPS = [
    {"title": "Beta", "category": "Clip, Trailer", "tag": "10"},
    {"title": "Alpha", "category": "clip", "checked": True, "tag": "9"},
    {"title": "Gamma", "url": "notes/read me.txt"},
]


def test_thumbnails_select_check_and_remember_their_settings(real_root, tmp_path):
    stored = base64.b64encode(_png_bytes()).decode()
    records = [{**CLIPS[0], "picture_path": ".png", "picture_base64": stored}, *CLIPS[1:]]
    window = _window(real_root, tmp_path, records, thumbnails=True, size=100, info=True)
    tiles = window.extra_tiles
    assert tiles.frame.winfo_ismapped() and not window.extra_list.winfo_ismapped()
    assert [cell.item for cell in tiles.cells] == ["0", "1", "2"]
    assert tiles.photos[0] is not None and tiles.photos[1] is None

    _click(window, _center(window, "1"))
    assert window.selected_extras() == [1]
    assert "Alpha" in window.extra_details.get("1.0", "end")
    _click(window, _center(window, "2"), state=4)
    assert window.selected_extras() == [1, 2]
    _click(window, _center(window, "0"))
    _click(window, _center(window, "2"), state=1)
    assert window.selected_extras() == [0, 1, 2]

    # The check box changes one Extra and keeps the selection.
    _click(window, {**_center(window, "0", 100 + 18), "x": 12})
    assert [row.checked for row in supplementary_rows(load(window.path).get(1))] == [
        True,
        True,
        False,
    ]
    assert window.selected_extras() == [0, 1, 2]

    tiles.canvas.focus_force()
    window.update()
    tiles.canvas.event_generate("<Home>")
    tiles.canvas.event_generate("<Right>")
    _settle(window)
    assert window.selected_extras() == [1]
    tiles.canvas.event_generate("<space>")
    _settle(window)
    assert not supplementary_rows(load(window.path).get(1))[1].checked

    saved = load_preferences(tmp_path / "prefs.json").extras_view
    assert (saved.thumbnails, saved.size, saved.info) == (True, 100, True)
    change_extras_view(window, thumbnails=False)
    _settle(window)
    assert window.extra_list.winfo_ismapped() and window.selected_extras() == [1]


def test_hundreds_of_extras_load_only_visible_pictures(real_root, tmp_path):
    (tmp_path / "still.png").write_bytes(_png_bytes())
    records = [{"title": f"Still {n}", "picture_path": "still.png"} for n in range(600)]
    window = _window(real_root, tmp_path, records, thumbnails=True, size=64)
    tiles = window.extra_tiles
    assert len(tiles.cells) == 600
    first = set(tiles.photos)
    assert 0 in first and len(first) < 60
    tiles.canvas.yview_moveto(1)
    _settle(window)
    assert 599 in tiles.photos and len(tiles.photos) < 120 and 300 not in tiles.photos
    assert len(tiles.canvas.find_all()) < 600

    # Keys scroll the next tile into view.
    tiles.canvas.focus_force()
    window.update()
    tiles.canvas.event_generate("<Home>")
    _settle(window)
    assert window.selected_extras() == [0] and tiles.canvas.canvasy(0) <= 0
    tiles.canvas.event_generate("<End>")
    _settle(window)
    cell = tiles.cells[-1]
    bottom = tiles.canvas.canvasy(0) + tiles.canvas.winfo_height()
    assert window.selected_extras() == [599] and cell.y + cell.height <= bottom


@pytest.mark.parametrize("thumbnails", [False, True])
def test_groups_show_counts_and_select_a_whole_group(real_root, tmp_path, thumbnails):
    window = _window(real_root, tmp_path, CLIPS, thumbnails=thumbnails, group="category")
    tree = window.extra_list

    def headings():
        return [tree.set(item, "title") for item in tree.get_children()]

    assert headings() == ["No value (1)", "Clip (2)", "Trailer (1)"]
    tree.selection_set("1")
    window.update()
    select_extra_group(window)
    window.update()
    # Beta is in two groups. It counts once.
    assert window.selected_extras() == [0, 1]
    tree.selection_set("group-2")
    window.update()
    assert window.selected_extras() == []
    select_extra_group(window)
    window.update()
    assert window.selected_extras() == [0]

    # A closed group stays closed after a change.
    if thumbnails:
        _click(window, {**_center(window, "group-1"), "x": 8})
    else:
        tree.focus("group-1")
        tree.item("group-1", open=False)
        tree.event_generate("<<TreeviewClose>>")
    window.toggle_extras(True)
    _settle(window)
    assert not tree.item("group-1", "open")
    if thumbnails:
        assert [cell.item for cell in window.extra_tiles.cells] == [
            *("group-0", "2", "group-1", "group-2", "0@2"),
        ]
        _click(window, _center(window, "group-2"))
        assert window.selected_extras() == [0]

    change_extras_view(window, group_multi=False, empty_last=True, group_count=False)
    assert headings() == ["clip", "Clip, Trailer", "No value"]
    change_extras_view(window, group="checked")
    assert headings() == ["Checked", "Unchecked"]
    change_extras_view(window, group="")
    assert tree.get_children() == ("0", "1", "2")


def test_display_window_saves_every_setting(real_root, tmp_path):
    window = _window(real_root, tmp_path, CLIPS, group="category")
    ExtrasDisplay(window)
    dialog = _toplevels(real_root)[-1]
    assert dialog.title() == "Extras Display"
    from test_gui_display import _descendants, ttk

    boxes = [w for w in _descendants(dialog) if isinstance(w, ttk.Checkbutton)]
    before = window._preferences.extras_view
    for box in boxes:
        box.invoke()
    _comboboxes(dialog)[0].set(";")
    _buttons(dialog)["Apply"].invoke()
    after = load_preferences(tmp_path / "prefs.json").extras_view
    assert after == window._preferences.extras_view and after.separator == ";"
    changed = [n for n in before.__slots__ if getattr(before, n) != getattr(after, n)]
    assert len(changed) == len(boxes) + 1
    assert window.extra_list["displaycolumns"] == ("title", "category")


def test_sort_window_orders_several_movies_with_one_undo(real_root, tmp_path):
    window = _window(real_root, tmp_path, CLIPS, movies=3)
    window.table.selection_set("1", "2")
    window.update()

    def open_window():
        labels = {
            str(menu.entrycget(entry, "label")): (menu, entry)
            for menu, entry, _needs in window._extra_menu_needs
        }
        menu, entry = labels["Sort by Several Fields…"]
        menu.invoke(entry)
        dialog = _toplevels(real_root)[-1]
        return dialog, _comboboxes(dialog)

    dialog, boxes = open_window()
    boxes[0].set("Checked")
    boxes[1].set("Checked")
    with patch("amc.gui.messagebox.showerror") as error:
        _buttons(dialog)["Sort"].invoke()
    assert "once" in error.call_args.args[1]
    boxes[0].set("Tag")
    boxes[1].set("Title")
    assert boxes[3].cget("values")[0] == "This movie"
    boxes[3].set("Selected (2)")
    _buttons(dialog)["Sort"].invoke()
    window.update()
    assert not dialog.winfo_exists()
    assert [_saved_extras(window, n) for n in (1, 2, 3)] == [
        ["Beta", "Alpha", "Gamma"],
        ["Beta", "Alpha", "Gamma"],
        ["Beta", "Alpha", "Gamma"],
    ]

    dialog, boxes = open_window()
    assert [box.get() for box in boxes[:3]] == ["Tag", "Title", "None"]
    boxes[0].set("Title")
    boxes[1].set("None")
    boxes[3].set("Selected (2)")
    _buttons(dialog)["Sort"].invoke()
    window.update()
    assert "Sorted the Extras of 2" in window.status.cget("text")
    order = ["Alpha", "Beta", "Gamma"]
    assert _saved_extras(window, 1) == _saved_extras(window, 2) == order
    assert _saved_extras(window, 3) == ["Beta", "Alpha", "Gamma"]
    window.undo()
    assert _saved_extras(window, 1) == _saved_extras(window, 2) == ["Beta", "Alpha", "Gamma"]


def test_extra_file_links_browse_and_open_their_folder(real_root, tmp_path):
    window = _window(real_root, tmp_path, CLIPS)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "read me.txt").write_text("notes")
    window.extra_list.selection_set("2")
    window.update()
    with patch("amc.gui_extras.sys.platform", "linux"), patch("subprocess.Popen") as run:
        window.open_extra_folder()
    run.assert_called_once_with(["xdg-open", str(notes.resolve())])
    with patch("amc.gui_extras.sys.platform", "darwin"), patch("subprocess.Popen") as run:
        window.open_extra_folder()
    assert run.call_args.args[0][:2] == ["open", "-R"]

    window.edit_extra()
    dialog = _toplevels(real_root)[-1]
    clip = tmp_path / "clip.mkv"
    clip.write_bytes(b"")
    with patch("amc.gui.filedialog.askopenfilename", return_value=str(clip)) as ask:
        _buttons(dialog)["Choose File…"].invoke()
    assert ask.call_args.kwargs["initialdir"] == str(notes)
    with patch("amc.gui_extras.open_with_default") as opened:
        _buttons(dialog)["Open Folder"].invoke()
    opened.assert_called_once_with(tmp_path.resolve())
    _buttons(dialog)["Save"].invoke()
    window.update()
    assert supplementary_rows(load(window.path).get(1))[2].url == "clip.mkv"

    with patch("amc.gui.filedialog.askopenfilename", return_value="/elsewhere/file.txt"):
        window.choose_extra_file()
    link = supplementary_rows(load(window.path).get(1))[2].url
    assert Path(link).is_absolute() and link.endswith("file.txt")
    with patch("amc.gui.messagebox.showerror") as error, patch("subprocess.Popen") as run:
        window.open_extra_folder()
    error.assert_called_once()
    run.assert_not_called()
