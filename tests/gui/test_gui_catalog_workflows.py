"""Desktop catalog refresh, reviewed clipboard exchange and import controls."""

import sqlite3
from contextlib import closing
from tkinter import ttk
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root

from amc.catalog import Catalog
from amc.gui_database import DatabaseImport, parse_conditions
from amc.gui_import import ImportReview
from amc.gui_media_import import MediaImportDialog
from amc.gui_movie_table import Heading, MovieTable
from amc.model import Movie
from amc.review import paste_fields_window
from amc.supplementary import supplementary_rows

__all__ = ["real_root"]


def test_flat_refresh_preserves_rows(real_root):
    table = MovieTable(real_root, columns=("number", "title"))
    table.pack()
    rows = {str(i): ([str(i), f"Title {i}"], ()) for i in range(1, 201)}
    table.show_rows(rows, rows.__getitem__, stripes=True)
    table.selection_set("4")
    table.focus("4")
    table.item("2", values=("2", "Draft"))
    rows["3"][0][1] = "Saved"
    with (
        patch.object(table, "insert", wraps=table.insert) as insert,
        patch.object(table, "delete", wraps=table.delete) as delete,
    ):
        table.show_rows(reversed(rows), rows.__getitem__, stripes=True)
        insert.assert_not_called()
        delete.assert_not_called()
    assert table.get_children()[0] == "200"
    assert table.set("2", "title") == "Title 2"
    assert table.set("3", "title") == "Saved"
    assert table.selection() == ("4",) and table.focus() == "4"
    assert table.item("199", "tags") == ("stripe",)
    table.show_rows(["4", "2"], rows.__getitem__)
    assert table.get_children() == ("4", "2")
    table.show_rows(
        rows, rows.__getitem__, [Heading("a", "A", ["4", "2"]), Heading("b", "B", ["2"])]
    )
    table.show_rows(rows, rows.__getitem__)
    assert table.get_children() == tuple(rows)


def test_edit_query(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    path = tmp_path / "source.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("create table movies(title text)")
        db.execute("create table films(title text, year integer)")
    query = DatabaseImport(w, path)
    query.edit.invoke()
    panel = _toplevels(query.dialog)[-1]
    source, where, sort, direction, limit = (
        c for c in _descendants(panel) if isinstance(c, ttk.Entry)
    )
    source.set("films")
    source.event_generate("<<ComboboxSelected>>")
    sort.set("year")
    direction.current(1)
    limit.insert(0, "50001")
    with patch("tkinter.messagebox.showerror") as invalid:
        _buttons(panel)["Apply"].invoke()
        invalid.assert_called_once()
    assert not query.limit.get()
    limit.delete(0, "end")
    limit.insert(0, "12")
    where.insert(0, "title CONTAINS 'O''Brien' OR year >= 2000")
    _buttons(panel)["Apply"].invoke()
    assert query.options()["sqlite_limit"] == "12"
    assert query.options()["sqlite_direction"] == "desc"
    assert query.options()["sqlite_sort"] == "year"
    assert query.table.get() == "films"
    assert query.options()["sqlite_value_1"] == "O'Brien"
    assert query.options()["sqlite_match"] == "any"
    assert query.clauses["WHERE"].get() == 'instr("title", ?) > 0 OR "year" >= ?'
    query.dialog.destroy()


@pytest.mark.parametrize(
    "text",
    [
        "x=1; DROP TABLE movies",
        "unknown=3",
        "x=1 AND x=2 OR x=3",
        "x IS NULL OR",
        "x=1 AND x=2 AND x=3 AND x=4",
    ],
)
def test_query_rejects_unrepresentable_expressions(text):
    with pytest.raises(ValueError):
        parse_conditions(text, ["x"])


def test_review_saved_maps(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)

    def reload(columns):
        return Catalog([Movie(1, **{columns["Film"]: "Metropolis"})])

    review = ImportReview(w, Catalog([Movie(1, title="Metropolis")]), {"Film": "title"}, reload)
    saved = review.saved.make("Original")
    review.saved.store(saved, None)
    review.destination.set("Director")
    _buttons(review.dialog)["Assign field"].invoke()
    assert review.incoming.get(1).director == "Metropolis"
    review.saved.use(saved)
    assert review.incoming.get(1).title == "Metropolis"
    assert len(w.service.catalog) == 1


def test_independent_cover_and_extra(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    media = tmp_path / "Film.mkv"
    media.touch()
    Image.new("RGB", (8, 8), "blue").save(media.with_suffix(".jpg"))
    dialog = MediaImportDialog(w)
    dialog.files = [media]
    for name, key in (("pictures", "relative"), ("extra_mode", "store")):
        box, options = dialog.boxes[name]
        assert box.instate(["!disabled"])
        box.set(next(label for label, value in options.items() if value == key))
    dialog.accept()
    with patch("tkinter.messagebox.showinfo"):
        w._import_media_paths(dialog.request.paths, dialog.request.choices)
    movie = w.service.catalog.get(2)
    assert movie.picture == "Film.jpg"
    assert movie.extras["native_supplementary_records"][0]["picture_base64"]
    assert supplementary_rows(movie)[0].title == "Film"
    w.service.undo()
    assert len(w.service.catalog) == 1


def test_private_cover_and_opt_in_exchange(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Target"))
    w.service.replace(1, Movie(1, title="Source", picture="poster.jpg"))
    w.refresh()
    w.table.selection_set("1")
    with patch("amc.movie_clipboard.exchange") as exchange:
        w.copy_movies()
        exchange.assert_not_called()
        w._share_movie.set(True)
        w.copy_movies()
        exchange.assert_called_once_with(w, copy=True)
        w.table.selection_set("2")
        paste_fields_window(w)
        exchange.assert_called_with(w, copy=False)
    w._share_movie.set(False)
    paste_fields_window(w)
    panel = _toplevels(w)[-1]
    tree = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
    tree.selection_set(
        next(i for i in tree.get_children() if tree.item(i, "values")[1] == "picture")
    )
    with patch("tkinter.messagebox.askokcancel", return_value=True):
        _buttons(panel)["Apply Selected"].invoke()
    assert w.service.catalog.get(2).picture == "poster.jpg"
    assert w.service.catalog.get(2).title == "Target"
    w.service.undo()
    assert not w.service.catalog.get(2).picture


def test_reused_number_never_inherits_a_selection(real_root, tmp_path):
    from amc.application import CatalogService

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Moon"))
    w.service.enable_identities()
    w.refresh()
    w.table.selection_set("1", "2")
    w.table.focus("1")
    other = CatalogService(w.path)
    other.remove(1)
    other.renumber(1)
    w.reload_catalog()
    real_root.update()
    assert w.service.catalog.get(1).title == "Moon"
    assert not w.table.selection() and not w.table.focus()


def test_number_gap_navigation(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="B"), Movie(title="C")])
    w.refresh()
    w._reveal_movie_row("1")
    seen = []

    def navigate():
        dialog = _toplevels(real_root)[0]
        field = next(c for c in _descendants(dialog) if isinstance(c, ttk.Spinbox))
        field.focus_force()
        real_root.update()
        field.set("1")
        field.event_generate("<Control-Up>")
        seen.append(field.get())
        field.set("5")
        field.event_generate("<Control-Down>")
        seen.append(field.get())
        _buttons(dialog)["Cancel"].invoke()

    timer = w.after(3000, lambda: [d.destroy() for d in _toplevels(real_root)])
    w.after(100, navigate)
    w.change_number()
    w.after_cancel(timer)
    assert seen == ["4", "4"]


def test_reparse_csv_from_review(real_root, tmp_path):
    from amc.csv_format import STANDARD_CSV
    from amc.gui_import import CsvReading, CsvSource

    w = _open_window(real_root, tmp_path)
    path = tmp_path / "source.csv"
    path.write_text("title,year\nMoon,2009\n", encoding="utf-8")
    loader = CsvSource(w, str(path), CsvReading(",", "utf-8-sig", STANDARD_CSV))
    headers = {"title": "title", "year": "year"}
    review = ImportReview(w, loader(headers), headers, loader)
    button = _buttons(review.dialog)["Read again"]
    separator, encoding = [c for c in button.master.winfo_children() if isinstance(c, ttk.Combobox)]
    path.write_bytes("title;year\nCafé;2025\n".encode("cp1252"))
    separator.set(";")
    encoding.set("Windows-1252")
    button.invoke()
    assert list(review.incoming)[0].title == "Café"
    assert list(review.incoming)[0].year == 2025
    assert len(w.service.catalog) == 1
    _buttons(review.dialog)["CSV import"].invoke()
    notebook = next(
        c
        for c in review.dialog.winfo_children()
        if isinstance(c, ttk.Frame) and c is not review.body
    )
    tabs = next(c for c in notebook.winfo_children() if isinstance(c, ttk.Notebook))
    settings, grid = tabs.winfo_children()
    controls = [c for c in settings.winfo_children() if isinstance(c, ttk.Combobox)]
    controls[2].set("'")
    replacement = tmp_path / "replacement.csv"
    replacement.write_bytes("title;year\n'Café;noir';2024\n".encode("cp1252"))
    with patch("tkinter.filedialog.askopenfilename", return_value=str(replacement)):
        _buttons(notebook)["Browse"].invoke()
    tabs.select(grid)
    choices = [c for c in _descendants(grid) if isinstance(c, ttk.Combobox)]
    choices[1].current(0)
    _buttons(notebook)["Apply"].invoke()
    assert list(review.incoming)[0].title == "Café;noir"
    assert review.headers["year"] == ""
    button.invoke()
    assert list(review.incoming)[0].title == "Café;noir"
    separator.set("bad")
    with patch("tkinter.messagebox.showerror") as error:
        button.invoke()
        error.assert_called_once()
    assert list(review.incoming)[0].title == "Café;noir"


def test_query_editor_projection(real_root, tmp_path):
    import tkinter as tk

    w = _open_window(real_root, tmp_path)
    path = tmp_path / "source.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute('create table movies(title text, "release year" integer)')
    query = DatabaseImport(w, path)
    query.edit.invoke()
    panel = _toplevels(query.dialog)[-1]
    columns = next(c for c in _descendants(panel) if isinstance(c, tk.Listbox))
    columns.selection_clear(1)
    columns.activate(1)
    _buttons(panel)["Insert field"].invoke()
    where = next(c for c in _descendants(panel) if type(c) is ttk.Entry)
    assert where.get() == '"release year" '
    where.insert("end", ">= 1970")
    _buttons(panel)["Preview SQL"].invoke()
    assert any(
        'WHERE "release year" >= ?' in c.cget("text")
        for c in _descendants(panel)
        if isinstance(c, ttk.Label)
    )
    assert query.options()["sqlite_value_1"] == ""
    _buttons(panel)["Apply"].invoke()
    assert query.options()["sqlite_columns"] == "title"
    assert query.options()["sqlite_filter_1"] == "release year"
    assert query.options()["sqlite_value_1"] == "1970"


def test_import_wizard_routes(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    file_menu = real_root.nametowidget(w.menubar.entrycget(0, "menu"))
    with patch("tkinter.filedialog.askopenfilename", return_value="") as choose:
        file_menu.invoke("Import Catalog...")
        choose.assert_called_once()
    file_menu.invoke("Import wizard...")
    panel = _toplevels(real_root)[0]
    tree = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
    assert tree.get_children() == ("csv", "amc", "database", "dvd", "gcstar", "media", "nfo")
    with (
        patch("tkinter.filedialog.askopenfilename", return_value="") as choose,
        patch("amc.gui_transfer._review_file") as review,
    ):
        _buttons(panel)["Next"].invoke()
        review.assert_not_called()
        for source, suffix in (
            ("csv", "csv"),
            ("amc", "amc"),
            ("dvd", "xml"),
            ("gcstar", "gcs"),
            ("nfo", "nfo"),
        ):
            tree.selection_set(source)
            real_root.update()
            choose.return_value = str(tmp_path / f"movies.{suffix}")
            _buttons(panel)["Browse..."].invoke()
            assert "*." + suffix in choose.call_args.kwargs["filetypes"][0][1]
        tree.selection_set("csv")
        real_root.update()
        _buttons(panel)["Next"].invoke()
        review.assert_called_once_with(w, str(tmp_path / "movies.csv"))
    with (
        patch("amc.gui_database.DatabaseImport") as query,
        patch.object(w, "import_media") as media,
    ):
        for source in ("database", "media"):
            w.import_button.invoke()
            panel = _toplevels(real_root)[0]
            tree = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
            tree.selection_set(source)
            real_root.update()
            assert not _buttons(panel)["Browse..."].winfo_ismapped()
            _buttons(panel)["Next"].invoke()
        query.assert_called_once_with(w)
        media.assert_called_once_with()


def test_inline_database_clauses(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    path = tmp_path / "source.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("create table movies(title text)")
        db.execute("create table films(title text, year integer)")
    query = DatabaseImport(w, path)
    for action in ("Cancel", "Apply"):
        query.inline.invoke()
        real_root.update()
        assert not _toplevels(query.dialog)
        editor = next(c for c in query.dialog.winfo_children() if c != query.body)
        source, where, *_ = (c for c in _descendants(editor) if isinstance(c, ttk.Entry))
        source.set("films")
        source.event_generate("<<ComboboxSelected>>")
        where.insert(0, "title='X'; DROP TABLE films")
        with patch("tkinter.messagebox.showerror") as invalid:
            _buttons(editor)["Apply"].invoke()
            invalid.assert_called_once()
        assert query.table.get() == "movies"
        where.delete(0, "end")
        where.insert(0, "year >= 1980 AND title CONTAINS 'Alien'")
        _buttons(editor)["Preview SQL"].invoke()
        assert any(
            'FROM main."films" WHERE "year" >= ?' in label.cget("text")
            and "Alien" not in label.cget("text")
            for label in _descendants(editor)
            if isinstance(label, ttk.Label)
        )
        _buttons(editor)[action].invoke()
        assert query.table.get() == ("movies" if action == "Cancel" else "films")
    assert query.options()["sqlite_value_2"] == "Alien"
    assert query.clauses["WHERE"].get() == '"year" >= ? AND instr("title", ?) > 0'
    query.inline.invoke()
    editor = next(c for c in query.dialog.winfo_children() if c != query.body)
    source = next(c for c in _descendants(editor) if isinstance(c, ttk.Combobox))
    with (
        patch.object(query, "execute") as execute,
        patch("tkinter.messagebox.showerror") as invalid,
    ):
        source.set("films JOIN movies")
        _buttons(editor)["Run query"].invoke()
        invalid.assert_called_once()
        execute.assert_not_called()
        source.set("films")
        _buttons(editor)["Run query"].invoke()
        execute.assert_called_once_with()
        assert query.options()["sqlite_value_2"] == "Alien"
