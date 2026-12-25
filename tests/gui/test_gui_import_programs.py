"""The import windows with files of other programs. All movies are invented."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import (
    _buttons,
    _descendants,
    _labeled_widget,
    _open_window,
    _toplevels,
    real_root,  # noqa: F401
)

from amc import connectors
from amc.catalog import Catalog
from amc.export_settings import find_setting
from amc.gui_import import ImportReview, ask_csv_reading
from amc.gui_jellyfin import JellyfinDialog
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load, save

NFO = "<movie><title>{}</title><year>2001</year><tagline>Look up</tagline></movie>"


@pytest.fixture
def window(real_root, tmp_path):  # noqa: F811
    return _open_window(real_root, tmp_path)


def opened(window, call, name):
    """Import one file and return the review window."""
    reviews = []
    original = ImportReview.__init__

    def keep(self, *args, **kwargs):
        reviews.append(self)
        original(self, *args, **kwargs)

    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(name)),
        patch.object(ImportReview, "__init__", keep),
    ):
        call()
    window.update()
    return reviews[0] if reviews else None


def accept(review):
    with patch("tkinter.messagebox.showinfo") as info:
        review.apply()
    info.assert_called_once()


def texts(dialog):
    return dialog.notes.get("1.0", "end-1c") if dialog.notes_group.winfo_ismapped() else ""


def test_review_shows_notes_and_reads_the_file_again(window, tmp_path):
    source = tmp_path / "movie.nfo"
    source.write_bytes(NFO.format("Βροχή").encode("cp1253"))
    review = opened(window, window.import_external, source)
    dialog = review.dialog
    assert dialog.winfo_width() <= 1024 and dialog.winfo_height() <= 768
    assert "do not fit the encoding" in texts(review) and "Tagline (1)" in texts(review)
    # The notes do not cover the choices below them.
    group = review.choices["pictures"][0].master
    bottom = review.notes_group.winfo_y() + review.notes_group.winfo_height()
    assert bottom <= group.winfo_y()

    review.encoding.set("Windows-1253 (Greek)")
    review.encoding.event_generate("<<ComboboxSelected>>")
    window.update()
    assert review.table.set("0", "title") == "Βροχή"
    assert "do not fit" not in texts(review)
    source.write_bytes(NFO.format("Ήλιος").encode("cp1253"))
    _buttons(dialog)["Reload"].invoke()
    assert review.table.set("0", "title") == "Ήλιος"
    source.write_bytes(b"<movie><title>")
    with patch("tkinter.messagebox.showerror") as error:
        _buttons(dialog)["Reload"].invoke()
    error.assert_called_once()
    assert review.table.set("0", "title") == "Ήλιος"
    before = len(window.service.catalog)
    accept(review)
    assert load(window.path).get(before + 1).title == "Ήλιος"
    window.undo()
    assert len(load(window.path)) == before


def test_review_matches_by_any_field(window, tmp_path):
    window.service.add(Movie(title="Rain", media_label="B-1"))
    source = tmp_path / "in.json"
    save(Catalog([Movie(9, title="Sun", media_label="b-1")]), source)
    review = opened(window, window.import_catalog, source)
    assert not texts(review)
    review.match.set("Media label")
    review.policy.set("Update existing movies only")
    assert review.match_key() == "media_label"
    assert str(review.table.set("0", "match")) == "2"
    accept(review)
    assert load(window.path).get(2).title == "Sun"


def test_csv_window_starts_with_what_the_file_looks_like(window, tmp_path):
    source = tmp_path / "liste.csv"
    source.write_bytes("Titel;Datum;Regal\nGrün;03/04/2020;A1\n".encode("cp1252"))

    def answer():
        [dialog] = _toplevels(window)
        assert dialog.winfo_height() <= 768
        assert _labeled_widget(dialog, "Separator").get() == "Semicolon"
        assert _labeled_widget(dialog, "Text encoding").get() == "Windows-1252"
        _labeled_widget(dialog, "Dates such as 03/04/2020").set("Month first")
        _buttons(dialog)["Continue"].invoke()

    window.after(100, answer)
    review = opened(window, window.import_catalog, source)
    assert review.table.set("0", "title") == "Grün" and "Regal (1)" in texts(review)
    [movie] = review.incoming
    assert movie.date == "2020-03-04"
    source.write_bytes("Titel;Datum;Regal\nBlau;03/04/2020;A1\n".encode("cp1252"))
    _buttons(review.dialog)["Reload"].invoke()
    assert review.table.set("0", "title") == "Blau"
    review.dialog.destroy()
    saved = load_preferences(window.preferences_path)
    assert dict(find_setting(saved.export_settings, "csv_import", "").values)["dates"] == "month"
    window.after(100, lambda: _buttons(_toplevels(window)[0])["Cancel"].invoke())
    assert ask_csv_reading(window, "x.csv") is None


def test_jellyfin_asks_once_and_never_saves_the_key(window, real_root):  # noqa: F811
    image = Path(window.path).with_name("p.png")
    Image.new("RGB", (4, 6)).save(image)
    dialog = JellyfinDialog(window)
    window.update()
    entries = [w for w in _descendants(dialog.dialog) if type(w) is ttk.Entry]
    assert len(entries) == 2 and str(dialog.token.cget("show")) == "*"
    dialog.server.insert(0, "http://media.example.org")
    dialog.token.insert(0, "secretkey1")
    with (
        patch("tkinter.messagebox.showerror") as error,
        patch.object(connectors, "HTTPSConnection") as sent,
    ):
        dialog.accept()
    error.assert_called_once()
    sent.assert_not_called()
    dialog.server.delete(0, "end")
    dialog.server.insert(0, "https://media.example.org")
    dialog.pictures.set(True)
    found = Catalog([Movie(title="Rain", extras={"Tagline": "Look up"})])
    shown = []
    with (
        patch.object(connectors, "jellyfin_movies", return_value=found) as read,
        patch.object(type(window), "_show_import_preview", lambda _self, item: shown.append(item)),
    ):
        dialog.accept()
        for _ in range(100):
            window.update()
            window.after(20)
            if shown:
                break
    assert read.call_args.args[:2] == ("https://media.example.org", "secretkey1")
    assert read.call_args.kwargs["pictures"] is True
    assert "Movie → Extra Values shows them" in "".join(map(str, shown[0].notes))
    assert "secretkey1" not in Path(window.preferences_path).read_text(encoding="utf-8")
    again = JellyfinDialog(window)
    assert again.server.get() == "https://media.example.org" and not again.token.get()
    with patch("tkinter.messagebox.askyesno", return_value=False) as ask:
        again.token.insert(0, "x")
        again.dialog.tk.call(again.dialog.protocol("WM_DELETE_WINDOW"))
    ask.assert_called_once()
    assert again.dialog.winfo_exists()
    again.dialog.destroy()
    assert not [item for item in _toplevels(real_root) if isinstance(item, tk.Toplevel)]
