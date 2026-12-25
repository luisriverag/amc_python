import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.csv_export import CsvLayout, layout_from_text, write_csv
from amc.csv_format import CsvFormat, parse_quote, parse_separator
from amc.csv_sources import CELL_LIMIT
from amc.model import Movie
from amc.storage import load
from amc.supplementary import supplementary_rows


def _records(*rows: dict) -> dict:
    return {"native_supplementary_records": [{"picture_path": "", **row} for row in rows]}


def _catalog() -> Catalog:
    first = Movie(
        title="Büro | 'x' \"y\"",
        actors="One\nTwo",
        extras=_records(
            {
                "title": "Trailer; one",
                "description": "Line\nTwo",
                "checked": True,
                "tag": "clip",
                "url": "https://example.org/a",
                "created_by": "Me",
                "picture_path": "clip.png",
            },
            {"title": "", "description": "Second", "checked": False},
        ),
    )
    return Catalog([first, Movie(title="Plain")])


@pytest.mark.parametrize("separator", [",", ";", "\t", "|", "#", "é"])
@pytest.mark.parametrize("quote", ['"', "'", "`"])
def test_extras_and_quotes_survive_a_round_trip(tmp_path, separator, quote):
    path = tmp_path / "out.csv"
    catalog = _catalog()
    layout = layout_from_text(separator=separator, quote=quote, extras=True)
    write_csv(catalog, path, layout)
    read = load(path, csv_delimiter=separator, csv_format=CsvFormat(quote))
    for before, after in zip(catalog, read, strict=True):
        assert after.title == before.title and after.actors == before.actors
        assert supplementary_rows(after) == supplementary_rows(before)


def test_line_break_text_and_extra_separator_are_read_back(tmp_path):
    path = tmp_path / "out.csv"
    layout = layout_from_text(extras=True, extra_separator="<&>", line_break="<br>")
    write_csv(_catalog(), path, layout)
    text = path.read_text(encoding="utf-8-sig")
    assert "Trailer; one<&>" in text and "One<br>Two" in text and len(text.splitlines()) == 3
    first = load(path, csv_format=CsvFormat('"', "<&>", "<br>")).get(1)
    assert first.actors == "One\nTwo"
    assert [row.description for row in supplementary_rows(first)] == ["Line\nTwo", "Second"]


def test_files_that_could_not_be_read_back_are_refused(tmp_path):
    path = tmp_path / "out.csv"
    path.write_text("keep")
    split = Catalog([Movie(title="A", extras=_records({"title": "a<+>b"}, {"title": "c"}))])
    for catalog, layout in (
        (split, layout_from_text(extras=True)),
        (_catalog(), layout_from_text("actors", quote="None")),
        (_catalog(), CsvLayout(("title",), ",", quote=",")),
        (_catalog(), CsvLayout(("title",), quote_all=True, quote="")),
    ):
        with pytest.raises(ValueError):
            write_csv(catalog, path, layout)
    assert path.read_text() == "keep"


def test_no_quotes_write_plain_values(tmp_path):
    path = tmp_path / "out.csv"
    write_csv(Catalog([Movie(title='A "b"')]), path, layout_from_text("title", quote="none"))
    assert path.read_text(encoding="utf-8-sig").splitlines() == ["title", 'A "b"']
    assert load(path, csv_format=CsvFormat("")).get(1).title == 'A "b"'


def test_characters_are_checked():
    assert [parse_separator(text) for text in ("comma", "Tab", "[tab]", "\\t", "|", " ")] == [
        *(",", "\t", "\t", "\t", "|", " "),
    ]
    assert [parse_quote(text) for text in ("None", "", "'")] == ["", "", "'"]
    for text in ("", "||", "\n", "\x00"):
        with pytest.raises(ValueError):
            parse_separator(text)
    with pytest.raises(ValueError):
        parse_quote("''")


def test_the_standard_export_has_no_extras_columns(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(list(_catalog()))
    service.export(tmp_path / "a.csv", format="csv")
    service.export(tmp_path / "b.csv", format="csv", csv_layout=None)
    data = (tmp_path / "a.csv").read_bytes()
    assert data == (tmp_path / "b.csv").read_bytes() and b"ETitle" not in data


def test_a_broken_csv_file_gives_a_readable_error(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text('title\n"' + "x" * 200_000 + '"\n', encoding="utf-8")
    assert len(load(path).get(1).title) == 200_000
    path.write_text('title\n"' + "x" * (CELL_LIMIT + 1) + '"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid CSV file near line 2"):
        load(path)
