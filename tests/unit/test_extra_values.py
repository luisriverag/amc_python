"""Extra values without a field, and custom fields made of them."""

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.custom_fields import custom_field_definitions, editable_custom_fields
from amc.extra_values import (
    extra_values,
    suggested_tag,
    suggested_type,
    value_counts,
    value_to_field,
)
from amc.model import Movie
from amc.storage import load, save
from amc.xml_text import read_fragment


def _values(movie, metadata=None):
    return {item.name: item.value for item in extra_values(movie, metadata or {})}


def _fields(service, number):
    movie = service.catalog.get(number)
    return {
        item.tag: item.value for item in editable_custom_fields(movie, service.catalog.metadata)
    }


def test_values_without_a_field_are_found():
    movie = Movie(
        1,
        title="Rain",
        extras={
            "Tagline": "Wet",
            "Tags": ["a", "é"],
            "Empty": "",
            "native_movie_number": 4,
            "media_path": "/a.mkv",
            "xml_movie_sections": ["<CustomFields Shelf='3' Old='x'/>", "<Other a='1'/>"],
        },
    )
    assert _values(movie) == {
        "Tagline": "Wet",
        "Tags": '["a", "é"]',
        "media_path": "/a.mkv",
        "Shelf": "3",
        "Old": "x",
    }
    metadata = {"amc_xml": {"custom_fields": [{"tag": "Shelf", "field_type": "ftString"}]}}
    assert "Shelf" not in _values(movie, metadata)
    assert [item.name for item in extra_values(movie, {}) if not item.movable] == ["media_path"]
    assert value_counts([movie, Movie(2, title="b", extras={"Tagline": "c"})], {})["Tagline"] == 2


def test_tags_and_types_are_suggested():
    metadata = {"amc_xml": {"custom_fields": [{"tag": "Shelf", "field_type": "ftString"}]}}
    assert suggested_tag("Tag line!", {}) == "Tag_line"
    assert suggested_tag("3D", {}) == "_3D"
    assert suggested_tag("shelf", metadata) == "shelf_2"
    assert suggested_tag("OriginalTitle", {}) == "My_OriginalTitle"
    assert suggested_tag("é", {}) == "Value"

    def kind(*values):
        movies = [Movie(n, title="x", extras={"a": value}) for n, value in enumerate(values, 1)]
        return suggested_type("a", movies, {})

    assert kind("1", "20") == "Integer"
    assert kind("1", "020") == kind("a") == "String"
    assert kind(True, False) == "Boolean"
    assert kind("a\nb", "1") == "Text"


@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_one_value_of_every_movie_becomes_a_field_and_back(tmp_path, suffix):
    path = tmp_path / f"movies{suffix}"
    movies = [
        Movie(1, title="Rain", extras={"Price": "3,50", "Kept": "x"}),
        Movie(2, title="Sun", extras={"Price": "4"}),
        Movie(3, title="Wind"),
    ]
    save(Catalog(movies), tmp_path / "source.json")
    service = CatalogService(tmp_path / "source.json")
    count = service.extra_value_to_field("Price", tag="Cost", label="Cost", field_type="ftReal2")
    assert count == 2
    assert [_fields(service, n)["Cost"] for n in (1, 2, 3)] == ["3.50", "4.00", ""]
    assert _values(load(service.path).get(1), service.catalog.metadata) == {"Kept": "x"}
    service.undo()
    assert not custom_field_definitions(service.catalog.metadata)
    assert service.catalog.get(1).extras["Price"] == "3,50"
    service.redo()
    save(service.catalog, path)
    assert _fields(CatalogService(path), 1)["Cost"] == "3.50"


def test_an_xml_value_leaves_its_old_place():
    movie = Movie(1, title="Rain", extras={"xml_movie_sections": ["<CustomFields Old='x' b='1'/>"]})
    catalog = Catalog([movie], metadata={"amc_xml": {"custom_fields": []}})
    assert value_to_field(catalog, "Old", tag="New", label="New", field_type="ftString") == 1
    section = read_fragment(catalog.get(1).extras["xml_movie_sections"][0])
    assert dict(section.attrib) == {"b": "1", "New": "x"}


def test_different_values_with_one_name_are_shown_and_kept():
    sections = ["<CustomFields Shelf='two' b='1'/>", "<CustomFields Shelf='three'/>"]
    movie = Movie(1, title="Rain", extras={"Shelf": "one", "xml_movie_sections": sections})
    catalog = Catalog([movie])
    before = catalog.get(1).to_dict()
    shown = [item.value for item in extra_values(movie, {}) if item.name == "Shelf"]
    assert shown == ["one", "two", "three"]
    assert value_counts(catalog, {})["Shelf"] == 1
    with pytest.raises(ValueError, match="several different values"):
        value_to_field(catalog, "Shelf", tag="New", label="New", field_type="ftString")
    assert catalog.get(1).to_dict() == before
    assert not catalog.metadata

    same = Movie(1, title="Rain", extras={"Shelf": "two", "xml_movie_sections": sections[:1]})
    catalog = Catalog([same])
    assert value_to_field(catalog, "Shelf", tag="New", label="New", field_type="ftString") == 1
    assert "Shelf" not in str(catalog.get(1).extras)


def test_values_are_never_changed_or_lost():
    def convert(value, kind="ftInteger", tag="New", name="a"):
        catalog = Catalog([Movie(1, title="x", extras={"a": value, "media_parts": ["b"]})])
        return value_to_field(catalog, name, tag=tag, label="New", field_type=kind)

    for value, kind in (
        ("many", "ftInteger"),
        ("1.5", "ftInteger"),
        ("1.55", "ftReal1"),
        ("12 May", "ftDate"),
        ("perhaps", "ftBoolean"),
        ("no address", "ftUrl"),
    ):
        with pytest.raises(ValueError, match="does not fit"):
            convert(value, kind)
    with pytest.raises(ValueError, match="No movie"):
        convert("1", name="other")
    with pytest.raises(ValueError, match="media files"):
        convert("1", name="media_parts")
    with pytest.raises(ValueError, match="reserved"):
        convert("1", tag="OriginalTitle")
    with pytest.raises(ValueError, match="type"):
        convert("1", "ftVirtual")
    assert convert("1", tag="a") == 1
