"""Text and files that must not damage a catalog or stop the program."""

import io
import json
import time
from dataclasses import replace

import pytest
from PIL import Image

from amc.catalog import Catalog
from amc.collection_stats import count_by, find_field
from amc.custom_fields import (
    add_custom_field_definition,
    shown_custom_fields,
    with_custom_values,
)
from amc.entry_file import EntryFile
from amc.extras_view import ExtrasView, _split_values
from amc.filename_rules import FilenameRule, clean_filename
from amc.folders import FolderSettings
from amc.media import merge_media_parts
from amc.model import Movie
from amc.omdb import fetch_poster
from amc.picture_tools import PictureJob, _Files
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.storage import _original_field_order, load, save, save_xml
from amc.supplementary import new_supplementary_row, supplementary_rows


def test_xml_export_with_control_characters_can_be_read_again(tmp_path):
    path = tmp_path / "a.xml"
    movie = Movie(number=1, title="One\x0btwo", comments="a\x01b\nc", extras={"Note": "x\x1fy"})
    save_xml(Catalog([movie]), path)
    read = load(path).get(1)
    assert (read.title, read.comments, read.extras["Note"]) == ("One two", "a b\nc", "x y")


def test_xml_written_by_earlier_versions_with_control_characters_opens(tmp_path):
    path = tmp_path / "a.xml"
    save_xml(Catalog([Movie(number=1, title="One#two")]), path)
    path.write_bytes(path.read_bytes().replace(b"#", b"\x0b"))
    assert load(path).get(1).title == "One two"


def test_xml_export_keeps_csv_columns_whose_heading_is_no_element_name(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("Title,My Column,My/Column,2nd,Extras\nA,b,c,d,e\n", encoding="utf-8")
    catalog = load(path)
    assert catalog.get(1).extras["My Column"] == "b"
    save_xml(catalog, tmp_path / "a.xml")
    extras = load(tmp_path / "a.xml").get(1).extras
    assert extras == {"My_Column": "b", "My_Column_2": "c", "_2nd": "d", "Extras_2": "e"}


def test_control_characters_do_not_hide_extras_or_custom_values():
    metadata = {"amc_xml": {}}
    catalog = Catalog(metadata=metadata)
    for tag in ("Shelf", "Box"):
        add_custom_field_definition(
            catalog, namespace="amc_xml", tag=tag, label=tag, field_type="ftString"
        )
    movie = with_custom_values(Movie(number=1, title="A"), catalog.metadata, {"Box": "7"})
    movie = with_custom_values(movie, catalog.metadata, {"Shelf": "a\x0bb"})
    fields = shown_custom_fields(movie, catalog.metadata)
    assert {field.tag: field.value for field in fields} == {"Shelf": "a b", "Box": "7"}
    for title in ("One", "Two\x01"):
        movie = new_supplementary_row(movie, xml=True).update(movie, title, "", None)
    assert [row.title for row in supplementary_rows(movie)] == ["One", "Two "]
    # A catalog that an earlier version saved shows its Extras again.
    damaged = replace(
        movie, extras={"xml_movie_sections": ['<Extras><Extra ETitle="a\x0b"/></Extras>']}
    )
    assert [row.title for row in supplementary_rows(damaged)] == ["a "]


def test_stored_sections_cannot_declare_entities():
    from amc.xml_text import read_fragment

    text = '<!DOCTYPE Extras [<!ENTITY a "x">]><Extras><Extra ETitle="&a;"/></Extras>'
    with pytest.raises(SyntaxError):
        read_fragment(text)
    assert supplementary_rows(Movie(extras={"xml_movie_sections": [text]})) == []


def test_deeply_nested_json_gives_a_readable_error(tmp_path):
    path = tmp_path / "a.json"
    path.write_text("[" * 100_000, encoding="utf-8")
    with pytest.raises(ValueError, match="nested too deeply"):
        load(path)


def test_field_order_of_tags_that_amc_cannot_have_stays():
    def catalog(*tags):
        return Catalog(metadata={"native": {"custom_fields": [{"tag": tag} for tag in tags]}})

    assert _original_field_order(catalog("Zone", "Été")) is None
    assert _original_field_order(catalog("Zone", "Shelf")) == ["Shelf", "Zone"]


def test_csv_import_keeps_a_url_without_a_scheme(tmp_path):
    catalog = Catalog(metadata={"native": {}})
    add_custom_field_definition(
        catalog, namespace="native", tag="Web", label="Web", field_type="ftUrl"
    )
    path = tmp_path / "a.csv"
    path.write_text("Title,custom:Web\nA,www.example.com\nB,\n", encoding="utf-8")
    movies = list(load(path, csv_metadata=catalog.metadata))
    values = [shown_custom_fields(movie, catalog.metadata)[0].value for movie in movies]
    assert values == ["www.example.com", ""]


@pytest.mark.parametrize("pattern", ["(a|aa)+$", "((a{999}){999}){999}"])
def test_entered_expressions_have_limits(tmp_path, pattern):
    started = time.monotonic()
    with pytest.raises(ValueError, match="too long|too high"):
        clean_filename("a" * 90 + "b", [FilenameRule(pattern, "", True)])
    with pytest.raises(ValueError, match="too long|too high"):
        merge_media_parts([(tmp_path / ("a" * 90 + "b.avi"), Movie())], disk_tag_pattern=pattern)
    assert time.monotonic() - started < 20


def test_many_parentheses_in_an_extra_category_are_quick():
    text = "x (a (b)) y, " + "(" * 60_000 + ")" * 60_000
    started = time.monotonic()
    assert _split_values(text, ExtrasView(strip_parentheses=True)) == ["x y", ""]
    assert _split_values("a (", ExtrasView(strip_parentheses=True)) == ["a ("]
    assert time.monotonic() - started < 5


def test_statistics_do_not_write_a_million_zeros():
    metadata = {"native": {"custom_fields": [{"tag": "R", "name": "R", "field_type": "ftReal"}]}}
    values = [
        {"native_custom_values": [{"tag": "R", "value": text}]} for text in ("1e-999999", "2")
    ]
    movies = [Movie(number=n, extras=extras) for n, extras in enumerate(values, 1)]
    field = find_field(metadata, "custom:R")
    rows = count_by(movies, metadata, field, group=False).rows
    assert [(row.label, row.count) for row in rows] == [("2", 1), ("No value", 1)]


def _png(color):
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), color).save(stream, "PNG")
    return stream.getvalue()


def test_a_picture_job_keeps_a_file_that_another_program_adds(tmp_path):
    catalog = tmp_path / "movies.json"
    save(Catalog([Movie(number=1, title="A")]), catalog)
    files = _Files(catalog, PictureJob("folder"))
    files.write("first", ".png", _png("red"), pictures=False)
    other = tmp_path / "second.png"
    other.write_bytes(b"made by another program")
    assert files.write("second", ".png", _png("blue"), pictures=False) == "second_2.png"
    files.discard()
    assert other.read_bytes() == b"made by another program"
    assert not (tmp_path / "second_2.png").exists() and not (tmp_path / "first.png").exists()


def test_damaged_preferences_do_not_stop_the_start(tmp_path):
    path = tmp_path / "gui-preferences.json"
    save_preferences(GuiPreferences(player="/usr/bin/player"), path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["folders"] = {"rules": {"import": {"mode": []}}}
    path.write_text(json.dumps(document), encoding="utf-8")
    loaded = load_preferences(path)
    assert loaded.player == "/usr/bin/player"
    assert loaded.folders.rule("import") == FolderSettings().rule("import")
    path.write_text("[" * 100_000, encoding="utf-8")
    assert load_preferences(path) == GuiPreferences()
    with pytest.raises(ValueError):
        EntryFile(path).check()


def test_saving_keeps_a_copy_of_preferences_that_could_not_be_read(tmp_path):
    path, copy = tmp_path / "gui-preferences.json", tmp_path / "gui-preferences.damaged.json"
    save_preferences(GuiPreferences(player="first"), path)
    save_preferences(GuiPreferences(player="second"), path)
    assert not copy.exists()
    cut = path.read_bytes()[:-40]
    path.write_bytes(cut)
    save_preferences(load_preferences(path), path)
    save_preferences(GuiPreferences(), path)
    assert copy.read_bytes() == cut and load_preferences(path) == GuiPreferences()


def test_preferences_can_hold_a_path_that_is_not_utf8(tmp_path):
    path = tmp_path / "gui-preferences.json"
    name = b"/films/\xe9t\xe9.json".decode("utf-8", "surrogateescape")
    save_preferences(GuiPreferences(last_catalog=name, player="é"), path)
    loaded = load_preferences(path)
    assert (loaded.last_catalog, loaded.player) == (name, "é")


def test_a_poster_address_cannot_name_a_local_file(tmp_path):
    path = tmp_path / "secret.txt"
    path.write_text("secret", encoding="utf-8")
    with pytest.raises(ValueError, match="http"):
        fetch_poster(path.as_uri())
