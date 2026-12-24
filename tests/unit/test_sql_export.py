import json
import sqlite3

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.cli import main
from amc.custom_fields import add_custom_field_definition, with_custom_values
from amc.model import Movie
from amc.sql_export import SqlLayout, sql_layout_from_text, write_sql

NASTY = "O'Brien\\'); DROP TABLE movies; --\r\nnext"
EXTRA = {"title": "Trailer", "description": "it's", "picture_path": "a.jpg", "checked": True}


def _catalog() -> Catalog:
    catalog = Catalog(
        [
            Movie(3, title="One", year=2000, rating=7.5, comments=NASTY, date="2024-01-02"),
            Movie(4, translated_title="Dos", checked=True, file_size=9_000_000_000),
        ]
    )
    catalog.replace(
        3,
        Movie(**{**catalog.get(3).to_dict(), "extras": {"native_supplementary_records": [EXTRA]}}),
    )
    return catalog


def _load(path, database=None):
    database = database or sqlite3.connect(":memory:")
    database.execute("PRAGMA foreign_keys = ON")
    database.executescript(path.read_bytes().decode())
    return database


def test_database_reads_back_the_catalog(tmp_path):
    path = tmp_path / "out.sql"
    write_sql(_catalog(), path, SqlLayout(escape_backslashes=False, drop=True))
    database = _load(path)
    query = "SELECT NUM, FORMATTEDTITLE, YEAR, RATING, COMMENTS, DATEADDED, CHECKED FROM movies"
    assert database.execute(query).fetchall() == [
        (3, "One", 2000, 7.5, NASTY, "2024-01-02", "False"),
        (4, "Dos", None, None, "", None, "True"),
    ]
    assert database.execute("SELECT FILESIZE FROM movies WHERE NUM=4").fetchone() == (
        9_000_000_000,
    )
    query = "SELECT NUM, MOVIENUM, TITLE, DESCRIPTION, PICTURENAME, CHECKED FROM extras"
    assert database.execute(query).fetchall() == [(1, 3, "Trailer", "it's", "a.jpg", "True")]
    # The drop statements let the same file load again.
    _load(path, database)
    assert database.execute("SELECT COUNT(*) FROM movies").fetchone() == (2,)


def test_update_statements_replace_values_and_extras(tmp_path):
    path, catalog = tmp_path / "out.sql", _catalog()
    write_sql(catalog, path, SqlLayout(escape_backslashes=False))
    database = _load(path)
    catalog.replace(3, Movie(3, title="Changed", year=1999))
    layout = SqlLayout(("number", "title"), create=False, update=True, escape_backslashes=False)
    write_sql(catalog, path, layout)
    _load(path, database)
    query = "SELECT FORMATTEDTITLE, YEAR FROM movies WHERE NUM=3"
    assert database.execute(query).fetchone() == ("Changed", 2000)
    assert database.execute("SELECT COUNT(*) FROM extras").fetchone() == (0,)


def test_mysql_escapes_backslashes_and_line_breaks_can_be_replaced(tmp_path):
    path = tmp_path / "out.sql"
    layout = SqlLayout(("comments",), extras=False, create=False, line_break="\\n")
    write_sql(_catalog(), path, layout)
    first = path.read_text().splitlines()[0]
    assert first == (
        "INSERT INTO movies (NUM, COMMENTS) VALUES "
        "(3, 'O''Brien\\\\''); DROP TABLE movies; --\\nnext');"
    )


def test_custom_field_columns_use_their_type(tmp_path):
    path, catalog = tmp_path / "out.sql", Catalog([Movie(1, title="One"), Movie(2, title="Two")])
    for tag, kind in (("Shelf", "ftString"), ("Copies", "ftInteger")):
        add_custom_field_definition(
            catalog, namespace="amc_xml", tag=tag, label=tag, field_type=kind
        )
    values = {"Shelf": "A1", "Copies": "2"}
    catalog.replace(1, with_custom_values(catalog.get(1), catalog.metadata, values))
    write_sql(catalog, path, sql_layout_from_text("custom:Shelf, custom:Copies"))
    assert "CF_SHELF TEXT, CF_COPIES INT" in path.read_text()
    query = "SELECT CF_SHELF, CF_COPIES FROM movies"
    assert _load(path).execute(query).fetchall() == [("A1", 2), ("", None)]


@pytest.mark.parametrize(
    "layout",
    [
        SqlLayout(("nope",)),
        SqlLayout(("title", "title")),
        SqlLayout(("number",), update=True),
        SqlLayout(movies_table="movies; DROP TABLE x"),
        SqlLayout(movies_table=""),
        SqlLayout(movies_table="Same", extras_table="same"),
        SqlLayout(line_break="\\"),
    ],
)
def test_bad_choices_leave_the_file_alone(tmp_path, layout):
    path = tmp_path / "out.sql"
    path.write_text("keep")
    with pytest.raises(ValueError):
        write_sql(_catalog(), path, layout)
    assert path.read_text() == "keep"


def test_command_line_and_service_options(tmp_path):
    source, path = tmp_path / "movies.json", tmp_path / "out.sql"
    service = CatalogService(source)
    service.add(Movie(title="One", checked=True))
    service.add(Movie(title="Two"))
    before = json.loads(source.read_text())
    command = ["-c", str(source), "export-sql", str(path), "--scope", "checked"]
    assert main([*command, "--fields", "title", "--table", "9films", "--no-extras"]) == 0
    text = path.read_text()
    assert "INSERT INTO _9films (NUM, FORMATTEDTITLE) VALUES (1, 'One');" in text
    assert "Two" not in text and "extras" not in text
    assert main([*command, "--table", "a b"]) != 0
    assert json.loads(source.read_text()) == before
    with pytest.raises(ValueError):
        service.export(path, format="csv", sql_layout=SqlLayout())
