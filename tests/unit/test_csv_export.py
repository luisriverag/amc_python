import csv

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.csv_export import CsvLayout, csv_columns, layout_from_text, write_csv
from amc.custom_fields import add_custom_field_definition, with_custom_values
from amc.model import Movie


def _catalog() -> Catalog:
    catalog = Catalog([Movie(1, title="One; two", comments="a\r\nb\nc"), Movie(2, title="Three")])
    add_custom_field_definition(
        catalog, namespace="amc_xml", tag="Shelf", label="Shelf place", field_type="ftString"
    )
    first = with_custom_values(catalog.get(1), catalog.metadata, {"Shelf": "A1"})
    catalog.replace(1, first)
    return catalog


def test_columns_order_separator_quotes_and_line_breaks(tmp_path):
    catalog, path = _catalog(), tmp_path / "out.csv"
    assert csv_columns(catalog)["custom:Shelf"] == "Shelf place"
    layout = layout_from_text(
        "Title, custom:Shelf,comments", separator="Semicolon", quote_all=True, line_break="|"
    )
    write_csv(catalog, path, layout)
    assert path.read_text(encoding="utf-8-sig").splitlines() == [
        '"title";"Shelf";"comments"',
        '"One; two";"A1";"a|b|c"',
        '"Three";"";""',
    ]
    write_csv(catalog, path, CsvLayout(("number", "comments"), titles=False))
    with path.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.reader(stream)) == [["1", "a\r\nb\nc"], ["2", ""]]


def test_unknown_and_repeated_columns_leave_the_file_alone(tmp_path):
    path = tmp_path / "out.csv"
    path.write_text("keep")
    for text in ("title,nope", "title,Title", "custom:Nope"):
        with pytest.raises(ValueError):
            write_csv(_catalog(), path, layout_from_text(text))
    with pytest.raises(ValueError):
        layout_from_text("title", separator="||")
    assert path.read_text() == "keep"


def test_service_checks_layout_use_and_previews_it(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", country="Spain"))
    layout = CsvLayout(("number", "title"), ";")
    report = service.preview_export(format="csv", csv_layout=layout)
    assert "Omitted country: 1" in report
    with pytest.raises(ValueError):
        service.preview_export(format="csv", csv_layout=CsvLayout(("title",)))
    for options in ({"format": "xml"}, {"format": "csv", "csv_amc_compatible": True}):
        with pytest.raises(ValueError):
            service.export(tmp_path / "x", csv_layout=layout, **options)
