"""Desktop review sizing, SQL inspection and folder scans."""

import sqlite3
import tkinter as tk
from contextlib import closing
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root

from amc.catalog import Catalog
from amc.gui_database import DatabaseImport
from amc.gui_import import ImportReview
from amc.gui_media_import import MediaImportDialog
from amc.model import Movie
from amc.preferences import load_preferences

__all__ = ["real_root"]


def test_reload_auto_width_and_help(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    incoming = Catalog([Movie(1, title="Same")])
    review = ImportReview(
        w,
        incoming,
        {"Title": "title"},
        lambda _: Catalog([Movie(1, title="A very long title " * 7)]),
    )
    review.dialog.focus_force()
    real_root.update()
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(review.dialog)["Help"].invoke()
        info.assert_called_once()
    review.row_menu.invoke("Skip incoming duplicates")
    assert review.mode() == "skip"
    review.row_menu.invoke("Keep both (renumber incoming)")
    assert review.mode() == "renumber"
    auto = next(
        c
        for c in _descendants(review.dialog)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Auto size columns"
    )
    auto.invoke()
    narrow = review.table.column("title", "width")
    review.dialog.event_generate("<F5>")
    assert review.table.column("title", "width") > narrow
    review._remember_choices()
    review.dialog.destroy()
    w._preferences = load_preferences(w.preferences_path)
    again = ImportReview(w, incoming, {}, None)
    assert again.fit_on_reload.get()


def test_query_sql_preview(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    path = tmp_path / "test.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE movies(title TEXT,year INTEGER)")
    query = DatabaseImport(w, path)
    field, op, value = query.filters[0]
    field.set("title")
    value.insert(0, "Private value")
    query.sql.invoke()
    panel = _toplevels(query.dialog)[0]
    text = next(c for c in _descendants(panel) if isinstance(c, tk.Text))
    statement = text.get("1.0", "end")
    assert 'FROM main."movies" WHERE "title"' in statement and "?" in statement
    assert "Private value" not in statement and text.cget("state") == "disabled"
    _buttons(panel)["Close"].invoke()
    _buttons(query.dialog)["Clear filters"].invoke()
    assert field.get() == value.get() == ""
    assert query.columns.curselection() == (0, 1)


def test_media_reload_and_extra_mode(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    folder = tmp_path / "media"
    folder.mkdir()
    (folder / "A.mkv").touch()
    dialog = MediaImportDialog(w)
    dialog.folder.set(str(folder))
    for key, choice in (("pictures", "relative"), ("extra_mode", "store")):
        box, texts = dialog.boxes[key]
        box.set(next(name for name, v in texts.items() if v == choice))
        box.event_generate("<<ComboboxSelected>>")
        if key == "pictures":
            dialog.extra_destination.invoke()
    assert dialog.check().pictures == "store"
    _buttons(dialog.dialog)["Reload  F5"].invoke()
    panel = _toplevels(dialog.dialog)[0]
    listing = next(c for c in _descendants(panel) if isinstance(c, tk.Listbox))
    assert listing.size() == 1
    (folder / "B.mkv").touch()
    _buttons(panel)["Reload"].invoke()
    assert listing.size() == 2
    listing.selection_clear(0)
    _buttons(panel)["Import"].invoke()
    assert [p.name for p in dialog.request.paths] == ["B.mkv"]
    assert dialog.request.choices.pictures_as_extras and dialog.request.choices.pictures == "store"
    again = MediaImportDialog(w)
    assert again.check().pictures == "store"
    again.extra_destination.invoke()
    assert again.check().pictures == "relative"


def test_properties_remember_export(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    encoding = next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox))
    encoding.set("utf-16")
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "test.xml")),
        patch("tkinter.messagebox.showinfo"),
    ):
        _buttons(dialog)["Export saved XML..."].invoke()
    assert (tmp_path / "test.xml").read_text(encoding="utf-16")
    dialog.destroy()
    w._preferences = load_preferences(w.preferences_path)
    w.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    assert next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox)).get() == "utf-16"


def test_inline_assignment_and_duplicate_policy(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)

    def reload(headers):
        return Catalog([Movie(1, **{headers["Name"]: "Alien"})])

    review = ImportReview(w, Catalog([Movie(1, title="Alien")]), {"Name": "title"}, reload)
    assert review.allow_duplicates.get()
    review.duplicates.invoke()
    assert review.mode() == "skip"
    review.row_menu.invoke("Keep both (renumber incoming)")
    assert review.allow_duplicates.get()
    review.destination.set("Director")
    _buttons(review.dialog)["Assign field"].invoke()
    assert review.incoming.get(1).director == "Alien"
    assert review.headers == {"Name": "director"}
