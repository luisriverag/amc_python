"""Seeded random catalogs must survive every file format without a change."""

import base64
import io
import random

import pytest
from PIL import Image

from amc.catalog import Catalog
from amc.csv_export import CsvLayout, csv_columns, write_csv
from amc.custom_fields import (
    add_custom_field_definition,
    custom_field_definitions,
    editable_custom_fields,
    shown_custom_fields,
    with_custom_values,
)
from amc.model import Movie
from amc.storage import load, save, save_native, save_working_catalog, save_xml
from amc.supplementary import supplementary_rows

TAGS = ("Shelf", "shelf_2", "a_b", "a1", "ab", "A", "_x", "Zz", "Box9", "Box10", "Box_1", "B")
KINDS = {
    "ftString": None,
    "ftText": None,
    "ftList": None,
    "ftUrl": None,
    "ftVirtual": None,
    "ftBoolean": "True",
    "ftInteger": "12",
    "ftReal": "1.500",
    "ftReal1": "2.5",
    "ftDate": "2020-01-02",
}
PIECES = [*"aBéß€\n\r\t ,;\"'<>&=\\1|", "\r\n", "<+>", "]]>"]


def _picture():
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode()


PICTURE = _picture()


def _text(source):
    return "".join(source.choice(PIECES) for _ in range(source.randrange(7)))


def _record(source):
    path = source.choice(("", ".png", "pics/ä.png"))
    record = {
        "title": _text(source),
        "description": _text(source),
        "comments": _text(source),
        "picture_path": path,
        "checked": source.random() < 0.5,
    }
    return {**record, "picture_base64": PICTURE} if path == ".png" else record


def _catalog(source, namespace):
    catalog = Catalog(metadata={namespace: {}})
    for tag in source.sample(TAGS, source.randrange(6)):
        kind = source.choice(tuple(KINDS))
        add_custom_field_definition(
            catalog, namespace=namespace, tag=tag, label=f"Label {tag}", field_type=kind
        )
    for number in range(1, source.randrange(2, 5)):
        extras = {"native_movie_number": number} if namespace == "native" else {}
        if source.random() < 0.7:
            extras["native_supplementary_records"] = [
                _record(source) for _ in range(source.randrange(1, 3))
            ]
        movie = Movie(
            number=number,
            original_title=f"T{number}{_text(source)}",
            director=_text(source),
            comments=_text(source),
            extras=extras,
        )
        values = {
            field.tag: KINDS[field.kind] or _text(source)
            for field in editable_custom_fields(movie, catalog.metadata)
            if source.random() < 0.7
        }
        catalog.add(with_custom_values(movie, catalog.metadata, values), renumber=False)
    return catalog


def _content(catalog):
    return [
        (
            movie.number,
            movie.original_title,
            movie.director,
            movie.comments,
            {f.tag: f.value for f in shown_custom_fields(movie, catalog.metadata) if f.value},
            [(r.title, r.description, r.comments, r.checked) for r in supplementary_rows(movie)],
        )
        for movie in catalog
    ]


def _fields(catalog):
    return [(d.tag, d.label, d.kind) for d in custom_field_definitions(catalog.metadata)]


@pytest.mark.parametrize("namespace", ["native", "amc_xml"])
def test_random_catalogs_survive_every_format(tmp_path, namespace):
    for seed in range(60):
        source = random.Random(seed)
        catalog = _catalog(source, namespace)
        content = _content(catalog)

        path = tmp_path / "a.json"
        save(catalog, path)
        assert _content(load(path)) == content, seed

        # A working AMC file cannot hold XML custom fields. The program says so.
        if namespace == "native":
            path = tmp_path / "a.amc"
            path.unlink(missing_ok=True)
            assert _content(save_working_catalog(catalog, path)) == content, seed
            first = path.read_bytes()
            assert _fields(load(path)) == _fields(catalog), seed
            save_working_catalog(load(path), path)
            assert path.read_bytes() == first, seed

        path = tmp_path / "export.amc"
        save_native(catalog, path)
        assert _content(load(path)) == content, seed

        path = tmp_path / "a.xml"
        save_xml(catalog, path)
        assert _content(load(path)) == content, seed
        save_xml(load(path), tmp_path / "b.xml")
        assert _content(load(tmp_path / "b.xml")) == content, seed

        path = tmp_path / "a.csv"
        layout = CsvLayout(tuple(csv_columns(catalog)), quote_all=source.random() < 0.5)
        write_csv(catalog, path, layout)
        read = load(path, csv_format=layout.reading, csv_metadata=catalog.metadata)
        plain = [
            [str(part).replace("\\r\\n", "\\n").replace("\\r", "\\n") for part in row[:5]]
            for row in _content(Catalog(read, metadata=catalog.metadata))
        ]
        assert plain == [
            [str(part).replace("\\r\\n", "\\n").replace("\\r", "\\n") for part in row[:5]]
            for row in content
        ], seed
