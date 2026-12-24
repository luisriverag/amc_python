import pytest

from amc.catalog import Catalog
from amc.model import Movie
from amc.sql_export import date_writer, sql_layout_from_text, write_sql


def test_dates_use_the_chosen_format(tmp_path):
    path = tmp_path / "out.sql"
    catalog = Catalog([Movie(title="A", date="2024-03-09"), Movie(title="B")])
    write_sql(catalog, path, sql_layout_from_text("date", date_format="dd/mm/yyyy"))
    text = path.read_text(encoding="utf-8")
    assert "'09/03/2024'" in text and "DATEADDED TEXT" in text and "NULL" in text
    write_sql(catalog, path, sql_layout_from_text("date"))
    standard = path.read_bytes()
    assert b"'2024-03-09'" in standard and b"DATEADDED DATE" in standard
    write_sql(catalog, path, sql_layout_from_text("date", date_format="yyyy-mm-dd"))
    assert path.read_bytes() == standard


def test_date_formats_are_checked():
    assert date_writer("d.m.yy 'at'")("2024-03-09") == "9.3.24 at"
    assert date_writer("dd/mm/yyyy")("2024") == "2024"
    for text in ("yyy", "hello", "dd'", "-" * 41):
        with pytest.raises(ValueError):
            date_writer(text)
