"""Desktop query, row and picture import against disposable catalogs."""

import sqlite3
import time
from contextlib import closing
from unittest.mock import patch

from PIL import Image
from test_gui_display import _open_window, real_root  # noqa: F401

from amc.gui_database import DatabaseImport
from amc.gui_import import ImportReview
from amc.gui_media_import import MediaImportDialog
from amc.model import Movie
from amc.storage import load
from amc.supplementary import supplementary_rows


def test_query_review_reload_and_merge(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    path = tmp_path / "test.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE movies(number INTEGER, title TEXT, year INTEGER, source TEXT)")
        db.execute("CREATE TABLE other(title TEXT)")
        db.executemany(
            "INSERT INTO movies VALUES(?,?,?,?)",
            [(1, "Alien", 1979, "A"), (2, "The Apartment", 1960, "B"), (3, "Arrival", 2016, "C")],
        )
        db.commit()
    query = DatabaseImport(window, path)
    assert query.dialog.winfo_width() <= 1024
    query.table.set("other")
    query.set_table()
    assert query.columns.get(0, "end") == ("title",)
    query.table.set("movies")
    query.reload()
    query.columns.selection_clear(3)
    field, op, value = query.filters[0]
    field.set("year")
    op.set(">=")
    value.insert(0, "1979")
    assert query.clauses["FROM"].get() == 'main."movies"'
    assert query.clauses["WHERE"].get() == '"year" >= ?'
    query.sort.set("year")
    query.order.current(1)
    query.limit.insert(0, "2")
    reviews = []

    def capture(*args, **kwargs):
        review = ImportReview(*args, **kwargs)
        reviews.append(review)
        return review

    def execute():
        with (
            patch("amc.gui_database.ImportReview", side_effect=capture),
            patch("tkinter.messagebox.showerror") as error,
        ):
            before = len(reviews)
            query.run.invoke()
            stop = time.monotonic() + 5
            while len(reviews) == before and not error.called and time.monotonic() < stop:
                real_root.update()
                time.sleep(0.01)
            error.assert_not_called()
            return reviews[-1]

    review = execute()
    assert [movie.title for movie in review.incoming] == ["Arrival", "Alien"]
    assert "source" not in review.headers
    assert len(load(window.path)) == 1
    review.dialog.destroy()
    real_root.update()
    assert query.dialog.winfo_viewable()
    assert value.get() == "1979"
    review = execute()
    review.fit_columns()
    assert review.table.column("year", "width") >= 30
    review.sort_rows("year")
    review.check_rows("existing")
    assert review.checked == {1}
    review.filter_text.set("ARRIV")
    review.check_rows("text")
    assert review.checked == {0}
    with patch("tkinter.messagebox.showinfo"):
        review.apply()
    assert not query.dialog.winfo_exists()
    assert [m.title for m in load(window.path)] == ["Alien", "Arrival"]


def test_database_read_error_clears_the_previous_selection(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    path = tmp_path / "example.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE movies(title TEXT)")
    query = DatabaseImport(window, path)
    assert query.run.instate(["!disabled"])
    path.write_text("invalid")
    with patch("tkinter.messagebox.showerror") as error:
        query.reload()
        error.assert_called_once()
    assert query.run.instate(["disabled"])
    assert not query.columns.size()
    query.dialog.destroy()


def test_import_media_pictures_as_extras(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    dialog = MediaImportDialog(window)
    movie = tmp_path / "Metropolis.mkv"
    movie.write_bytes(b"")
    Image.new("RGB", (5, 5), "red").save(movie.with_suffix(".jpg"))
    dialog.files = [movie]
    assert dialog.extra_destination.instate(["!disabled"])
    box, texts = dialog.boxes["extra_mode"]
    box.set(next(name for name, key in texts.items() if key == "relative"))
    box.event_generate("<<ComboboxSelected>>")
    dialog.extra_destination.invoke()
    dialog.accept()
    request = dialog.request
    assert request.choices.pictures_as_extras
    with patch("tkinter.messagebox.showinfo"):
        window._import_media_paths(request.paths, request.choices)
    added = load(window.path).get(2)
    assert not added.picture
    assert supplementary_rows(added)[0].picture == "Metropolis.jpg"
    again = MediaImportDialog(window)
    assert again.flags["pictures_as_extras"].get()
    again.dialog.destroy()


def test_properties_export_encoding_and_keep_original(real_root, tmp_path):  # noqa: F811
    from test_gui_display import _buttons, _descendants, _toplevels

    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Café"))
    original = window.path.read_bytes()
    window.edit_catalog_properties()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Catalog Properties")
    chooser = next(item for item in _descendants(dialog) if item.winfo_class() == "TCombobox")
    for encoding in ("utf-8", "utf-16", "cp1252"):
        chooser.set(encoding)
        path = tmp_path / (encoding + ".xml")
        with (
            patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)),
            patch("tkinter.messagebox.showinfo"),
            patch("tkinter.messagebox.showerror") as error,
        ):
            _buttons(dialog)["Export saved XML..."].invoke()
            error.assert_not_called()
        assert "Café" in path.read_bytes().decode(encoding)
        assert load(path).get(2).title == "Café"
        assert window.path.read_bytes() == original
    dialog.destroy()


def test_database_uses_approved_postgres_alias(real_root, tmp_path, monkeypatch):  # noqa: F811
    import json

    from amc import web_postgres

    source = {
        "host": "example.invalid",
        "database": "private_database",
        "table": "private_table",
        "user": "private_user",
        "columns": ["title", "year"],
    }
    monkeypatch.setenv("AMC_WEB_POSTGRES_SOURCES", json.dumps({"Library": source}))
    window = _open_window(real_root, tmp_path)
    query = DatabaseImport(window)
    query.source.set("postgres:Library")
    query.reload()
    assert query.table.get() == "Library"
    assert query.columns.get(0, "end") == ("title", "year")
    with (
        patch.object(web_postgres, "table_csv", return_value=b"title,year\nMoon,2009\n") as fetch,
        patch.object(query, "review") as review,
    ):
        query.run.invoke()
        stop = time.monotonic() + 5
        while not review.called and time.monotonic() < stop:
            real_root.update()
            time.sleep(0.01)
        assert fetch.call_args.args[0] == "postgres:Library"
        assert fetch.call_args.args[1]["sqlite_columns"] == "title\nyear"
        review.assert_called_once_with(b"title,year\nMoon,2009\n")
    query.dialog.destroy()


def test_access_query(real_root, tmp_path):  # noqa:F811
    from test_gui_display import _buttons, _labeled_widget, _toplevels

    from amc.gui_database import parse_conditions

    window = _open_window(real_root, tmp_path)
    source = tmp_path / "Movies.mdb"
    path = tmp_path / "converted.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE "Movie List" ("Movie Title" TEXT,year TEXT)')
        db.executemany(
            'INSERT INTO "Movie List" VALUES (?,?)',
            [("Alien", "1979"), ("Arrival", "2016"), ("Moon", "2009")],
        )
        db.commit()
    with patch(
        "amc.gui_database.access_import.snapshot", return_value=path.read_bytes()
    ) as snapshot:
        query = DatabaseImport(window, source)
        end = time.monotonic() + 5
        while not query.tables and time.monotonic() < end:
            real_root.update()
            time.sleep(0.01)
        assert query.table.get() == "Movie List"
        assert snapshot.call_args.args[0] == source
    query.edit.invoke()
    panel = _toplevels(query.dialog)[0]
    _labeled_widget(panel, "FROM").set("[Movie List]")
    where = _labeled_widget(panel, "WHERE")
    _labeled_widget(panel, "Numeric column").set("year")
    where.insert(0, "[Movie Title] LIKE '*Al*' AND [year] >= 1970")
    _buttons(panel)["Apply"].invoke()
    assert query.options()["sqlite_value_1"] == "Al"
    assert query.options()["numeric_column"] == "year"
    assert (
        query.clauses["WHERE"].get()
        == 'instr("Movie Title", ?) > 0 AND "year" COLLATE AMC_DECIMAL >= ?'
    )
    with patch.object(query, "review") as review:
        query.run.invoke()
        end = time.monotonic() + 5
        while not review.called and time.monotonic() < end:
            real_root.update()
            time.sleep(0.01)
        assert b"Alien,1979" in review.call_args.args[0]
    query.clear_filters()
    assert "numeric_column" not in query.options()
    query.edit.invoke()
    panel = _toplevels(query.dialog)[0]
    _labeled_widget(panel, "WHERE").insert(0, """[Movie Title] NOT IN ("Alien","Moon")""")
    _buttons(panel)["Apply"].invoke()
    assert query.clauses["WHERE"].get() == '"Movie Title" <> ? AND "Movie Title" <> ?'
    with patch.object(query, "review") as review:
        query.run.invoke()
        end = time.monotonic() + 5
        while not review.called and time.monotonic() < end:
            real_root.update()
            time.sleep(0.01)
        exported = review.call_args.args[0]
        assert b"Arrival,2016" in exported and b"Alien" not in exported and b"Moon" not in exported
    for expression in ("[year] = 1 OR 1 = 1", "[year] LIKE '*?*'", "[year] LIKE '*1*2*'"):
        try:
            parse_conditions(expression, ["year"])
        except ValueError:
            pass
        else:
            raise AssertionError(expression)


def test_saved_query_source_and_range(real_root, tmp_path):  # noqa:F811
    import pytest
    from test_gui_display import _buttons, _labeled_widget, _toplevels

    from amc import web_sqlite
    from amc.gui_database import parse_conditions
    from amc.preferences import load_preferences

    window = _open_window(real_root, tmp_path)
    path = tmp_path / "source.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE movies(title TEXT)")
        db.execute("CREATE TABLE [Film List] (title TEXT, [Release Year] INTEGER)")
        db.executemany("INSERT INTO [Film List] VALUES(?, ?)", [("Alien", 1979), ("Aliens", 1986)])
        db.commit()
    query = DatabaseImport(window, path)
    query.edit.invoke()
    panel = _toplevels(query.dialog)[0]
    _labeled_widget(panel, "FROM").set("main.[film list] AS films")
    _labeled_widget(panel, "WHERE").insert(
        0, "FILMS.[release year] BETWEEN 1970 AND 1980 AND [films].title LIKE '*Ali*'"
    )
    _buttons(panel)["Apply"].invoke()
    assert query.table.get() == "Film List"
    assert (
        query.clauses["WHERE"].get()
        == '"Release Year" >= ? AND "Release Year" <= ? AND instr("title", ?) > 0'
    )
    query.columns.selection_clear(1)
    query.sort.set("title")
    query.order.current(1)
    query.limit.insert(0, "5")
    options = query.options()
    result = web_sqlite.table_csv(query.data, "Film List", options)
    assert b"Alien" in result and b"Aliens" not in result
    with patch("tkinter.messagebox.askyesno", return_value=False) as prompt:
        query.save.invoke()
        assert prompt.call_args.kwargs["default"] == "no"
        assert not window._preferences.database_query
        prompt.return_value = True
        query.save.invoke()
    query.dialog.destroy()
    window._preferences = load_preferences(window.preferences_path)
    assert str(path) not in str(window._preferences.database_query)
    with patch.object(DatabaseImport, "execute") as run:
        restored = DatabaseImport(window, path)
        assert restored.options() == options
        restored.dialog.destroy()
        run.assert_not_called()
    alternate = tmp_path / "other.sqlite"
    alternate.write_bytes(path.read_bytes())
    other = DatabaseImport(window, alternate)
    assert other.table.get() == "movies" and not other.clauses["WHERE"].get()
    other.dialog.destroy()
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP TABLE [Film List]")
    stale = DatabaseImport(window, path)
    assert stale.table.get() == "movies" and "no longer" in stale.notice.cget("text")
    with (
        patch("amc.gui_database.save_preferences", side_effect=OSError("read only")),
        patch("tkinter.messagebox.showerror") as warning,
    ):
        stale.forget.invoke()
        warning.assert_called_once()
        assert window._preferences.database_query
    stale.forget.invoke()
    assert not load_preferences(window.preferences_path).database_query
    for where in (
        "wrong.title='A'",
        "title BETWEEN 1 AND 3 OR title=1",
        "title=1 AND title=2 AND title BETWEEN 1 AND 3",
    ):
        with pytest.raises(ValueError):
            parse_conditions(where, ["title"], "films")


def test_access_where_designer():
    import pytest

    from amc.gui_database import parse_conditions

    assert parse_conditions(
        '(((f.title IN ("A, B","He said ""Hi"""))) OR (f.title = \'C\'))', ["title"], "f"
    ) == (True, [("title", "eq", "A, B"), ("title", "eq", 'He said "Hi"'), ("title", "eq", "C")])
    assert parse_conditions(
        "([Release Date] BETWEEN #1/2/2003# AND #2003-12-31#)", ["Release Date"]
    ) == (False, [("Release Date", "ge", "2003-01-02"), ("Release Date", "le", "2003-12-31")])
    assert parse_conditions("([year] NOT BETWEEN 1970 AND 1980) OR year IS NULL", ["year"]) == (
        True,
        [("year", "lt", "1970"), ("year", "gt", "1980"), ("year", "null", "")],
    )
    assert parse_conditions(
        """t.x NOT IN ("A, B",'O''Brien') AND t.x IS NOT NULL""", ["x"], "t"
    ) == (False, [("x", "ne", "A, B"), ("x", "ne", "O'Brien"), ("x", "not_null", "")])
    for where in (
        "x NOT IN (1,2) OR x=3",
        "x NOT BETWEEN 1 AND 3 AND x=2",
        "x NOT IN (1,2,3,4)",
        "(x IN (1,2) AND x=3)",
        "x IN (1,2,3,4)",
        "x IN (SELECT x FROM y)",
        "(x=1",
        "x=1)",
        "x = #2/29/2025#",
        "(x=1 AND x=2) OR x=3",
        "x=1 OR x IN (2,3,4)",
    ):
        with pytest.raises(ValueError):
            parse_conditions(where, ["x"])
