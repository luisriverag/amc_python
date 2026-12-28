"""Desktop importer, script editor, progress and catalog property workflows."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from test_gui_display import (
    _buttons,
    _descendants,
    _labeled_widget,
    _open_window,
    _script_manager,
    _toplevels,
    real_root,
)

from amc.catalog import Catalog
from amc.gui_import import ImportReview
from amc.model import Movie

__all__ = ["real_root"]


def test_existing_movie_commands_preserve_unmatched(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    review = ImportReview(
        window,
        Catalog(
            [Movie(1, title="Alien", year=1979), Movie(2, title="New"), Movie(3, title="Other")]
        ),
        {},
        None,
    )
    review.set_checked({2})
    review.sort_rows("title")
    review.row_menu.invoke(0)
    assert review.checked == {0, 2}
    review.row_menu.invoke(1)
    assert review.checked == {2}


def test_manual_csv_assignment_and_header_skip(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    source = tmp_path / "mapping.csv"
    source.write_text("Title,Year,Director\nNew film,2025,Example\n")

    def csv_options():
        dialog = next(d for d in _toplevels(real_root) if d.title() == "CSV import")
        button = next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Assign fields by heading"
        )
        button.invoke()
        _buttons(dialog)["Continue"].invoke()

    window.after(50, csv_options)
    with patch("tkinter.filedialog.askopenfilename", return_value=str(source)):
        window.import_catalog()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Review catalog import")
    assert _buttons(dialog)["Import"].instate(["disabled"])

    def choose():
        d = next(c for c in _toplevels(real_root) if c.title() == "CSV Columns")
        _buttons(d)["Assign fields by heading"].invoke()
        field = _labeled_widget(d, "Director")
        field.focus_force()
        d.update()
        field.event_generate("<Delete>")
        _buttons(d)["Apply"].invoke()

    window.after(50, choose)
    _buttons(dialog)["Columns..."].invoke()
    with patch("tkinter.messagebox.showinfo"):
        _buttons(dialog)["Import"].invoke()
    movie = window.service.catalog.get(2)
    assert movie.title == "New film" and movie.year == 2025 and movie.director == ""


def test_source_gutter_and_save_in_place(real_root, tmp_path, monkeypatch):
    script = b"begin\n SetField(fieldTitle, 'A'); // note\nend."
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": script})
    _buttons(manager)["Edit Script…"].invoke()
    real_root.update()
    editor = next(d for d in _toplevels(real_root) if d.title().startswith("Edit Script"))
    code = next(c for c in _descendants(editor) if isinstance(c, tk.Text))
    gutter = next(c for c in _descendants(editor) if isinstance(c, tk.Canvas))
    assert len(gutter.find_all()) == 3
    assert all(code.tag_ranges(t) for t in ("keyword", "literal", "comment"))
    gutter.event_generate("<Button-1>", x=5, y=code.dlineinfo("2.0")[1] + 1)
    assert code.get("sel.first", "sel.last").endswith("note")
    code.tag_remove("sel", "1.0", "end")
    code.insert("1.0", "// revised\n")
    code.focus_force()
    real_root.update()
    code.event_generate("<Control-s>")
    real_root.update()
    assert editor.winfo_exists()
    path = tmp_path / "Scripts" / "sample.ifs"
    assert path.read_bytes() == b"// revised\n" + script
    assert path.with_suffix(".ifs.bak").read_bytes() == script
    _buttons(editor)["Cancel"].invoke()


def test_media_progress_escape_before_commit(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)

    def inspect(path, **kwargs):
        progress = next(d for d in _toplevels(real_root) if d.title() == "Import media")
        bar = next(c for c in _descendants(progress) if isinstance(c, ttk.Progressbar))
        if path.name == "b.mkv":
            assert bar["value"] == 1 and bar["maximum"] == 2
            progress.focus_force()
            progress.event_generate("<Escape>")
        return Movie(title=path.stem)

    with (
        patch("amc.gui_transfer.movie_from_media", side_effect=inspect),
        patch.object(window.service, "import_media") as apply,
    ):
        window._import_media_paths([tmp_path / "a.mkv", tmp_path / "b.mkv"])
    apply.assert_not_called()
    assert len(window.service.catalog) == 1


def test_property_contacts(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.edit_catalog_properties()
    dialog = _toplevels(real_root)[0]
    _labeled_widget(dialog, "Website").insert(0, "https://example.test")
    _labeled_widget(dialog, "Email").insert(0, "owner+movies@example.test")
    with (
        patch("webbrowser.open", return_value=True) as launch,
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Write email"].invoke()
        launch.assert_called_once_with("mailto:owner+movies@example.test")
        _buttons(dialog)["Open website"].invoke()
        launch.assert_called_with("https://example.test")
        _labeled_widget(dialog, "Website").insert(0, "file:")
        _buttons(dialog)["Open website"].invoke()
        error.assert_called_once()
        assert launch.call_count == 2
