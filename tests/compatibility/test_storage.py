"""Storage-layer tests: JSON/XML/CSV/HTML persistence, catalog merge/sort/
duplicate-detection logic, and the registered synthetic edge-case fixture
(see `tests/fixtures/edge-cases/manifest.json`)."""

import base64
import io
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image

from amc import Catalog, Movie
from amc.storage import (
    copy_catalog,
    load,
    load_csv,
    load_xml,
    save,
    save_csv,
    save_html,
    save_native,
    save_xml,
)


def test_duplicate_xml_custom_values_retain_definition_order_through_json(tmp_path: Path):
    xml = tmp_path / "source.xml"
    xml.write_text(
        "<AntMovieCatalog><Catalog><CustomFieldsProperties>"
        '<CustomField Tag="Review" Name="Short review" Type="ftString" />'
        '<CustomField Tag="Score" Name="Score" Type="ftInteger" />'
        '<CustomField Tag="Review" Name="Long review" Type="ftText" />'
        '</CustomFieldsProperties><Contents><Movie Number="1">'
        '<CustomFields Review="first" Score="8" /><CustomFields Review="second&#10;line" />'
        "</Movie></Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    migrated = tmp_path / "migrated.json"
    native = tmp_path / "target.amc"
    save(load_xml(xml), migrated)
    save_native(load(migrated), native)
    catalog = load(native)

    definitions = catalog.metadata["native"]["custom_fields"]
    assert [(field["tag"], field["field_type"]) for field in definitions] == [
        ("Review", "ftString"),
        ("Score", "ftInteger"),
        ("Review", "ftText"),
    ]
    assert catalog.get(1).extras["native_custom_values"] == [
        {"tag": "Review", "value": "first"},
        {"tag": "Score", "value": "8"},
        {"tag": "Review", "value": "second\nline"},
    ]

    target = tmp_path / "target.xml"
    target.write_bytes(b"existing XML")
    with pytest.raises(ValueError, match="duplicate XML custom field tag"):
        save_xml(catalog, target)
    assert target.read_bytes() == b"existing XML"


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ('<CustomFields Review="only one" />', "ambiguous XML custom field values"),
        ('<CustomFields Unknown="retained in XML" />', "undefined XML custom field"),
        ("<CustomFields><Extension /></CustomFields>", "unsupported nested XML custom fields"),
    ],
)
def test_xml_to_native_reports_unrepresentable_custom_values_without_replacing_target(
    tmp_path: Path, section: str, message: str
):
    source = tmp_path / "source.xml"
    source.write_text(
        "<AntMovieCatalog><Catalog><CustomFieldsProperties>"
        '<CustomField Tag="Review" Name="One" Type="ftString" />'
        '<CustomField Tag="Review" Name="Two" Type="ftString" />'
        f'</CustomFieldsProperties><Contents><Movie Number="1">{section}'
        "</Movie></Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    catalog = load_xml(source)
    xml_copy = tmp_path / "copy.xml"
    save_xml(catalog, xml_copy)
    assert load_xml(xml_copy).get(1).extras == catalog.get(1).extras
    native = tmp_path / "target.amc"
    native.write_bytes(b"existing catalog")
    with pytest.raises(ValueError, match=message):
        save_native(catalog, native)
    assert native.read_bytes() == b"existing catalog"


def test_catalog_numbers_search_and_json_roundtrip(tmp_path: Path):
    catalog = Catalog()
    catalog.add(Movie(title="Alien", director="Ridley Scott", year=1979))
    catalog.add(Movie(title="Aliens", director="James Cameron", year=1986))
    assert [movie.number for movie in catalog] == [1, 2]
    assert [movie.title for movie in catalog.search("cameron")] == ["Aliens"]
    target = tmp_path / "catalog.json"
    save(catalog, target)
    assert [movie.to_dict() for movie in load(target)] == [movie.to_dict() for movie in catalog]


def test_json_catalog_with_legacy_amc_extension_still_opens(tmp_path: Path):
    target = tmp_path / "legacy-working-catalog.amc"
    original = Catalog([Movie(number=1, title="Alien", year=1979)])
    save(original, target)

    restored = load(target)

    assert [movie.to_dict() for movie in restored] == [movie.to_dict() for movie in original]


def test_bom_prefixed_json_catalog_with_legacy_amc_extension_still_opens(
    tmp_path: Path,
):
    target = tmp_path / "legacy-working-catalog.amc"
    document = json.dumps({"format": "amc-python", "version": 1, "movies": [], "metadata": {}})
    target.write_bytes(b"\xef\xbb\xbf" + document.encode("utf-8"))

    assert len(load(target)) == 0


def test_bom_prefixed_json_catalog_opens(tmp_path: Path):
    target = tmp_path / "catalog.json"
    document = json.dumps({"format": "amc-python", "version": 1, "movies": [], "metadata": {}})
    target.write_bytes(b"\xef\xbb\xbf" + document.encode("utf-8"))

    assert len(load(target)) == 0


def test_import_ant_xml(tmp_path: Path):
    source = tmp_path / "catalog.xml"
    source.write_text(
        """<?xml version="1.0"?><AntMovieCatalog><Catalog><Contents>
      <Movie Number="42" Checked="True"><OriginalTitle>Amélie</OriginalTitle><Year>2001</Year>
      <Length>122 min</Length><Rating>8,3</Rating><CustomField>value</CustomField></Movie>
      </Contents></Catalog></AntMovieCatalog>""",
        encoding="utf-8",
    )
    movie = next(iter(load_xml(source)))
    assert (movie.number, movie.original_title, movie.year, movie.length, movie.rating) == (
        42,
        "Amélie",
        2001,
        122,
        8.3,
    )
    assert movie.checked and movie.extras == {"CustomField": "value"}


def test_import_realistic_attribute_based_ant_xml(tmp_path: Path):
    source = tmp_path / "attributes.xml"
    source.write_text(
        """<AntMovieCatalog><Catalog><Contents>
      <Movie Number="3" Checked="False" OriginalTitle="Brazil" Year="1985"
       Languages="English, French" VideoBitrate="1200" Framerate="23,976"
       UnknownAttribute="kept"><Description>Future imperfect.</Description></Movie>
      </Contents></Catalog></AntMovieCatalog>""",
        encoding="utf-8",
    )
    movie = next(iter(load_xml(source)))
    assert (movie.original_title, movie.year, movie.video_bitrate, movie.framerate) == (
        "Brazil",
        1985,
        1200,
        23.976,
    )
    assert movie.description == "Future imperfect."
    assert movie.extras == {"UnknownAttribute": "kept", "xml_framerate_text": "23,976"}


@pytest.mark.parametrize(("frame_text", "rate"), [("23,976", 23.976), ("24000/1001", None)])
def test_media_text_survives_xml_json_native_and_edited_numbers_win(
    tmp_path: Path, frame_text: str, rate: float | None
):
    source, json_path, native, target = (
        tmp_path / name for name in ("source.xml", "migrated.json", "copy.amc", "target.xml")
    )
    source.write_text(
        '<AntMovieCatalog><Catalog><Contents><Movie Number="1" OriginalTitle="Test" '
        f'Framerate="{frame_text}" Size="698+696" /></Contents></Catalog></AntMovieCatalog>',
        encoding="utf-8",
    )
    imported = load_xml(source)
    assert imported.get(1).framerate == rate
    save(imported, json_path)
    migrated = load(json_path)
    save_native(migrated, native)

    for catalog in (migrated, load(native)):
        save_xml(catalog, target)
        movie = ET.parse(target).find(".//Movie")
        assert movie is not None
        assert (movie.get("Framerate"), movie.get("Size")) == (frame_text, "698+696")

        catalog.get(1).framerate = 25.0
        catalog.get(1).file_size = 100
        save_xml(catalog, target)
        save_native(catalog, native)
        edited = ET.parse(target).find(".//Movie")
        assert edited is not None
        assert (edited.get("Framerate"), edited.get("Size")) == ("25.0", "100")
        rewritten = load(native).get(1)
        assert (rewritten.framerate, rewritten.file_size) == (25.0, 100)


def test_import_ant_xml_maps_disks_and_size_not_mediacount_and_filesize(tmp_path: Path):
    """`Disks` and `Size` are the real Ant Movie Catalog 4.2.2 XML attribute
    names (confirmed against a genuine upstream export and against
    `Movie Catalog/fields.pas`'s strTagFields table); `MediaCount` and
    `FileSize` never appear in any upstream-produced XML and were a
    previous naming bug in this reader/writer."""
    source = tmp_path / "catalog.xml"
    source.write_text(
        "<AntMovieCatalog><Catalog><Contents>"
        '<Movie Number="1" Checked="False" OriginalTitle="Brazil" '
        'Disks="2" Size="1835" /></Contents></Catalog></AntMovieCatalog>',
        encoding="utf-8",
    )
    movie = next(iter(load_xml(source)))
    assert (movie.media_count, movie.file_size) == (2, 1835)
    assert movie.extras == {}


def test_import_ant_xml_retains_multipart_size_text_without_data_loss(tmp_path: Path):
    """Ant Movie Catalog's Size field is free-form text, not a plain
    integer: a multi-part release is exported as "+"-joined sizes (e.g. a
    genuine "698+696" observed in a real catalog). Silently taking only the
    first number would discard the rest, so the exact original text is
    retained in extras instead when it isn't a plain integer."""
    source = tmp_path / "catalog.xml"
    source.write_text(
        "<AntMovieCatalog><Catalog><Contents>"
        '<Movie Number="1" OriginalTitle="Split Release" Size="698+696" />'
        "</Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    movie = next(iter(load_xml(source)))
    assert movie.file_size is None
    assert movie.extras == {"xml_file_size_text": "698+696"}

    target = tmp_path / "export.xml"
    save_xml(Catalog([movie]), target)
    reloaded = next(iter(load_xml(target)))
    assert reloaded.file_size is None
    assert reloaded.extras == {"xml_file_size_text": "698+696"}
    assert 'Size="698+696"' in target.read_text(encoding="utf-8")


def test_import_ant_xml_recovers_from_declared_encoding_mismatch(tmp_path: Path):
    """A genuine AMC 4.2.2 export was observed containing a raw multi-byte
    UTF-8 emoji inside a file declared as single-byte windows-1252 (a real
    upstream/Delphi encoding mismatch in the source data, not something
    this writer produces). Strict XML parsing correctly rejects that byte
    sequence; retry once, tolerantly, so the rest of an otherwise-valid
    catalog still loads instead of failing outright."""
    source = tmp_path / "mismatched.xml"
    document = (
        b'<?xml version="1.0" encoding="windows-1252"?>'
        b"<AntMovieCatalog><Catalog><Contents>"
        b'<Movie Number="1" OriginalTitle="Brazil"><Comments>'
        b"cat face: "
        + "🐱".encode("utf-8")
        + b"</Comments></Movie></Contents></Catalog></AntMovieCatalog>"
    )
    source.write_bytes(document)

    movie = next(iter(load_xml(source)))

    assert movie.original_title == "Brazil"
    assert "cat face:" in movie.comments


def test_xml_roundtrip_preserves_supported_and_custom_fields(tmp_path: Path):
    target = tmp_path / "export.xml"
    original = Movie(
        number=7,
        title="Moon",
        year=2009,
        checked=True,
        user_rating=8.5,
        color_tag=2,
        writer="Duncan Jones",
        composer="Clint Mansell",
        certification="R",
        file_path="Media/Moon.mkv",
        extras={"CustomField": "kept"},
    )
    save_xml(Catalog([original]), target)
    restored = next(iter(load_xml(target)))
    assert (restored.number, restored.title, restored.year, restored.checked) == (
        7,
        "Moon",
        2009,
        True,
    )
    assert (restored.writer, restored.composer, restored.certification) == (
        "Duncan Jones",
        "Clint Mansell",
        "R",
    )
    assert restored.file_path == "Media/Moon.mkv"
    assert (restored.user_rating, restored.color_tag) == (8.5, 2)
    assert restored.extras == {"CustomField": "kept"}


def test_sort_is_case_insensitive_and_empty_search_returns_all():
    catalog = Catalog([Movie(title="zulu"), Movie(title="Alpha"), Movie(title="beta")])
    catalog.sort()
    assert [movie.title for movie in catalog] == ["Alpha", "beta", "zulu"]
    assert catalog.search("  ") == list(catalog)


def test_descending_sort_keeps_missing_values_last():
    catalog = Catalog(
        [
            Movie(title="Unknown"),
            Movie(title="Older", year=1979),
            Movie(title="Newer", year=2009),
        ]
    )

    catalog.sort("year", reverse=True)

    assert [(movie.title, movie.year) for movie in catalog] == [
        ("Newer", 2009),
        ("Older", 1979),
        ("Unknown", None),
    ]


def test_csv_roundtrip_with_amc_headers_and_custom_fields(tmp_path: Path):
    source = tmp_path / "import.csv"
    source.write_text(
        "Number,OriginalTitle,Year,Rating,Checked,Inventory Code\n9,Brazil,1985,8.1,yes,A-42\n",
        encoding="utf-8",
    )
    movie = next(iter(load_csv(source)))
    assert (movie.number, movie.original_title, movie.year, movie.rating, movie.checked) == (
        9,
        "Brazil",
        1985,
        8.1,
        True,
    )
    assert movie.extras == {"Inventory Code": "A-42"}
    target = tmp_path / "export.csv"
    save_csv(Catalog([movie]), target)
    restored = next(iter(load(target)))
    assert restored.to_dict() == movie.to_dict()


def test_csv_load_rejects_duplicate_extras_header(tmp_path: Path):
    source = tmp_path / "import.csv"
    source.write_text("Title,Inventory Code,Inventory Code\nAlien,A-1,A-2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate CSV header 'Inventory Code'"):
        load_csv(source)


def test_csv_load_rejects_headers_colliding_on_the_same_known_field(tmp_path: Path):
    source = tmp_path / "import.csv"
    source.write_text("Title,title\nAlien,alien\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate CSV header 'title' collides with 'Title'"):
        load_csv(source)


def test_html_export_is_static_escaped_and_atomic(tmp_path: Path):
    target = tmp_path / "catalog.html"
    save_html(
        Catalog(
            [
                Movie(
                    number=1, title='<script>alert("x")</script>', year=1979, director="Scott & Co."
                ),
            ]
        ),
        target,
    )
    document = target.read_text(encoding="utf-8")
    assert "<!doctype html>" in document
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in document
    assert "Scott &amp; Co." in document
    assert '<script>alert("x")</script>' not in document


def test_html_export_supports_bounded_explicit_template(tmp_path: Path):
    template = tmp_path / "template.html"
    template.write_text("<main><h1>My movies</h1>{{MOVIES}}</main>", encoding="utf-8")
    target = tmp_path / "catalog.html"
    save_html(Catalog([Movie(title="Alien & Aliens")]), target, template=template)
    assert target.read_text(encoding="utf-8") == (
        '<main><h1>My movies</h1>      <tr><td class="number">1</td>'
        '<td class="title">Alien &amp; Aliens</td><td class="year"></td>'
        '<td class="director"></td></tr></main>'
    )

    previous = target.read_bytes()
    template.write_text("no marker", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one"):
        save_html(Catalog(), target, template=template)
    assert target.read_bytes() == previous


def test_html_export_supports_escaped_row_template(tmp_path: Path):
    row = tmp_path / "row.html"
    row.write_text(
        '<article data-number="{{NUMBER}}"><b>{{TITLE}}</b> '
        "<span>{{YEAR}}</span> <i>{{DIRECTOR}}</i></article>",
        encoding="utf-8",
    )
    target = tmp_path / "catalog.html"
    save_html(
        Catalog([Movie(title="A & B", year=2000, director="<Director>")]),
        target,
        row_template=row,
    )
    document = target.read_text(encoding="utf-8")
    assert (
        '<article data-number="1"><b>A &amp; B</b> <span>2000</span> '
        "<i>&lt;Director&gt;</i></article>" in document
    )
    row.write_text("{{UNSAFE}}", encoding="utf-8")
    previous = target.read_bytes()
    with pytest.raises(ValueError, match="unknown HTML row template marker"):
        save_html(Catalog(), target, row_template=row)
    assert target.read_bytes() == previous


def test_html_row_template_supports_every_modeled_scalar_field(tmp_path: Path):
    row = tmp_path / "row.html"
    row.write_text(
        "{{DISPLAY_TITLE}}|{{ORIGINAL_TITLE}}|{{RATING}}|{{CHECKED}}|{{DESCRIPTION}}",
        encoding="utf-8",
    )
    target = tmp_path / "catalog.html"
    save_html(
        Catalog(
            [
                Movie(
                    title="Display",
                    original_title="A & B",
                    rating=8.5,
                    checked=True,
                    description="<safe>",
                )
            ]
        ),
        target,
        row_template=row,
    )
    assert "Display|A &amp; B|8.5|true|&lt;safe&gt;" in target.read_text(encoding="utf-8")


def test_renumber_and_statistics():
    catalog = Catalog(
        [
            Movie(number=8, title="A", year=2000, length=100, rating=8, checked=True),
            Movie(number=20, title="B", year=2010, length=90, rating=6),
        ]
    )
    catalog.renumber()
    assert [movie.number for movie in catalog] == [1, 2]
    assert catalog.statistics() == {
        "movies": 2,
        "checked": 1,
        "total_length": 190,
        "average_rating": 7,
        "earliest_year": 2000,
        "latest_year": 2010,
    }


def test_duplicate_detection_normalizes_titles_and_uses_year():
    catalog = Catalog(
        [
            Movie(number=1, title=" Alien ", year=1979),
            Movie(number=2, translated_title="alien", year=1979),
            Movie(number=3, title="Alien", year=2000),
            Movie(number=4),
            Movie(number=5),
        ]
    )
    assert [[movie.number for movie in group] for group in catalog.duplicates()] == [[1, 2]]


def test_merge_resolves_duplicate_numbers():
    catalog = Catalog([Movie(number=1, title="Existing")])
    assert catalog.merge([Movie(number=1, title="Duplicate"), Movie(number=8, title="Free")]) == 2
    assert [(movie.number, movie.title) for movie in catalog] == [
        (1, "Existing"),
        (2, "Duplicate"),
        (8, "Free"),
    ]


def test_merge_movie_collision_policies_are_atomic():
    for policy, expected, count in (
        ("skip", [(1, "Existing"), (8, "Free")], 1),
        ("replace", [(1, "Replacement"), (8, "Free")], 2),
        ("renumber", [(1, "Existing"), (2, "Replacement"), (8, "Free")], 2),
    ):
        catalog = Catalog([Movie(number=1, title="Existing")])
        incoming = [Movie(number=1, title="Replacement"), Movie(number=8, title="Free")]
        assert catalog.merge(incoming, collision=policy) == count
        assert [(movie.number, movie.title) for movie in catalog] == expected
        assert incoming[0].number == 1

    catalog = Catalog([Movie(number=1, title="Existing")])
    with pytest.raises(ValueError, match="duplicate movie number: 1"):
        catalog.merge(
            [Movie(number=2, title="Would append"), Movie(number=1, title="Conflict")],
            collision="error",
        )
    assert [(movie.number, movie.title) for movie in catalog] == [(1, "Existing")]


def test_merge_metadata_keep_and_replace_policies():
    source = Catalog(metadata={"shared": "incoming", "new": 2})
    kept = Catalog(metadata={"shared": "existing", "old": 1})
    kept.merge(source, metadata="keep")
    assert kept.metadata == {"shared": "existing", "old": 1, "new": 2}

    replaced = Catalog(metadata={"shared": "existing", "old": 1})
    replaced.merge(source, metadata="replace")
    assert replaced.metadata == {"shared": "incoming", "old": 1, "new": 2}


def test_merge_metadata_namespace_preserves_complete_sources():
    destination = Catalog(metadata={"owner": "Destination"})
    destination.merge(
        Catalog(metadata={"owner": "First", "custom": {"a": 1}}),
        metadata="namespace",
    )
    destination.merge(Catalog(metadata={"owner": "Second"}), metadata="namespace")

    assert destination.metadata == {
        "owner": "Destination",
        "amc_python_merge_namespaces": {
            "import_1": {"owner": "First", "custom": {"a": 1}},
            "import_2": {"owner": "Second"},
        },
    }


def test_merge_metadata_namespace_rejects_reserved_key_shape_atomically():
    destination = Catalog(metadata={"amc_python_merge_namespaces": "reserved by user"})
    with pytest.raises(ValueError, match="must be an object"):
        destination.merge(Catalog(metadata={"owner": "Incoming"}), metadata="namespace")
    assert destination.metadata == {"amc_python_merge_namespaces": "reserved by user"}


def test_copy_catalog_validates_and_preserves_destination_on_failure(tmp_path: Path):
    source = tmp_path / "source.json"
    destination = tmp_path / "backup.json"
    save(Catalog([Movie(title="Alien")]), source)
    destination.write_bytes(b"existing backup")

    copy_catalog(source, destination)
    assert destination.read_bytes() == source.read_bytes()
    assert next(iter(load(destination))).title == "Alien"

    source.write_text("not json", encoding="utf-8")
    previous = destination.read_bytes()
    with pytest.raises(json.JSONDecodeError):
        copy_catalog(source, destination)
    assert destination.read_bytes() == previous
    assert not (tmp_path / ".backup.json.tmp").exists()


def test_copy_catalog_validates_the_copied_bytes(monkeypatch, tmp_path: Path):
    source = tmp_path / "source.json"
    destination = tmp_path / "backup.json"
    save(Catalog([Movie(title="Valid before copy")]), source)
    destination.write_bytes(b"existing backup")

    def corrupt_during_copy(incoming, outgoing):
        incoming.read()
        outgoing.write(b"not json")

    monkeypatch.setattr("amc.storage.shutil.copyfileobj", corrupt_during_copy)
    with pytest.raises(json.JSONDecodeError):
        copy_catalog(source, destination)
    assert destination.read_bytes() == b"existing backup"
    assert not (tmp_path / ".backup.json.tmp").exists()


def test_copy_catalog_rejects_same_path(tmp_path: Path):
    target = tmp_path / "catalog.json"
    save(Catalog(), target)
    with pytest.raises(ValueError, match="paths must differ"):
        copy_catalog(target, target)


def test_rejects_future_json_versions(tmp_path: Path):
    target = tmp_path / "future.json"
    target.write_text('{"format":"amc-python","version":99,"movies":[]}', encoding="utf-8")
    try:
        load(target)
    except ValueError as error:
        assert "unsupported catalog version" in str(error)
    else:
        raise AssertionError("future catalog version was accepted")


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ('{"format":null,"version":1,"movies":[]}', "unsupported catalog format"),
        ('{"format":"amc-python","version":true,"movies":[]}', "unsupported catalog version"),
        ('{"format":"amc-python","version":"1","movies":[]}', "unsupported catalog version"),
        ('{"format":"amc-python","version":1,"movies":[null]}', "invalid movie at index 0"),
        ('{"format":"amc-python","version":1,"movies":[{},42]}', "invalid movie at index 1"),
    ],
)
def test_json_envelope_and_rows_use_strict_schema(tmp_path: Path, document: str, message: str):
    target = tmp_path / "invalid.json"
    target.write_text(document, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load(target)


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ('{"movies":[],"movies":[]}', "duplicate JSON object member: 'movies'"),
        (
            '{"movies":[{"title":"first","title":"second"}]}',
            "duplicate JSON object member: 'title'",
        ),
        ('{"movies":[{"rating":NaN}]}', "invalid non-finite JSON number: NaN"),
        ('{"metadata":{"limit":Infinity},"movies":[]}', "invalid non-finite JSON number: Infinity"),
    ],
)
def test_json_parser_rejects_ambiguous_or_nonstandard_values(
    tmp_path: Path, document: str, message: str
):
    target = tmp_path / "invalid.json"
    target.write_text(document, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load(target)


def test_json_model_rejects_ambiguous_types():
    for data, message in (
        ({"number": True}, "number must be an integer"),
        ({"number": "1"}, "number must be an integer"),
        ({"rating": "8"}, "rating must be a finite number"),
        ({"extras": []}, "extras must be an object"),
    ):
        try:
            Movie.from_dict(data)
        except TypeError as error:
            assert message in str(error)
        else:
            raise AssertionError(f"invalid movie data accepted: {data}")


def test_direct_model_construction_uses_the_same_validation():
    invalid = (
        ({"title": None}, "title must be a string"),
        ({"year": "2001"}, "year must be an integer or null"),
        ({"checked": 1}, "checked must be a boolean"),
        ({"rating": math.nan}, "rating must be a finite number or null"),
        ({"framerate": math.inf}, "framerate must be a finite number or null"),
        ({"extras": []}, "movie extras must be an object"),
    )
    for values, message in invalid:
        try:
            Movie(**values)
        except TypeError as error:
            assert str(error) == message
        else:
            raise AssertionError(f"direct construction accepted invalid values: {values}")


def test_movie_copies_caller_owned_extras():
    extras = {"Inventory Code": "A-42"}
    movie = Movie(extras=extras)
    extras["Inventory Code"] = "changed"
    assert movie.extras == {"Inventory Code": "A-42"}


def test_movie_deep_copies_and_validates_extras():
    extras = {"nested": {"values": [1]}}
    movie = Movie(extras=extras)
    extras["nested"]["values"].append(2)
    assert movie.extras == {"nested": {"values": [1]}}

    with pytest.raises(TypeError, match="extras keys must be strings"):
        Movie(extras={1: "invalid"})
    with pytest.raises(TypeError, match="extras must be JSON-compatible"):
        Movie(extras={"invalid": math.nan})


def test_atomic_json_save_preserves_destination_on_serialization_error(tmp_path: Path):
    target = tmp_path / "catalog.json"
    target.write_text("previous contents", encoding="utf-8")
    movie = Movie(title="Unserializable")
    # Exercise the writer's atomic failure path even though construction rejects
    # this value by introducing it through the deliberately mutable extras API.
    movie.extras["bad"] = object()
    try:
        save(Catalog([movie]), target)
    except TypeError:
        pass
    else:
        raise AssertionError("unserializable value was accepted")
    assert target.read_text(encoding="utf-8") == "previous contents"
    assert not (tmp_path / ".catalog.json.tmp").exists()


def test_written_json_uses_documented_envelope(tmp_path: Path):
    target = tmp_path / "catalog.json"
    save(Catalog([Movie(title="Alien")]), target)
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["format"] == "amc-python"
    assert document["version"] == 1
    assert len(document["movies"]) == 1


def test_json_roundtrip_preserves_catalog_metadata(tmp_path: Path):
    target = tmp_path / "catalog.json"
    catalog = Catalog([Movie(title="Alien")], metadata={"owner": "Ripley", "nested": {"x": 1}})

    save(catalog, target)
    restored = load(target)

    assert restored.metadata == catalog.metadata
    assert next(iter(restored)).title == "Alien"


def test_xml_roundtrip_preserves_catalog_and_custom_field_metadata(tmp_path: Path):
    source = tmp_path / "metadata.xml"
    source.write_text(
        """<AntMovieCatalog Format="4.2"><Catalog>
      <Properties Owner="Antoine" Mail="a@example.test" Site="example.test" Description="Movies"/>
      <CustomFieldsProperties ColumnSettings="columns" GUIProperties="gui">
        <CustomField Tag="Inventory" Name="Inventory code" Type="List" MultiValues="True">
          <ListValue Text="A"/><ListValue Text="B"/>
        </CustomField>
      </CustomFieldsProperties>
      <Contents><Movie Number="1" OriginalTitle="Brazil" Inventory="A"/></Contents>
    </Catalog></AntMovieCatalog>""",
        encoding="utf-8",
    )

    catalog = load_xml(source)
    metadata = catalog.metadata["amc_xml"]
    assert (metadata["owner"], metadata["mail"], metadata["column_settings"]) == (
        "Antoine",
        "a@example.test",
        "columns",
    )
    assert metadata["custom_fields"][0]["list_values"] == ["A", "B"]

    target = tmp_path / "roundtrip.xml"
    save_xml(catalog, target)
    restored = load_xml(target)
    assert restored.metadata == catalog.metadata
    assert next(iter(restored)).extras["Inventory"] == "A"


@pytest.mark.parametrize("section_value", [None, "preferred"])
def test_xml_to_native_preserves_legacy_movie_custom_attribute(tmp_path: Path, section_value):
    xml, native = tmp_path / "source.xml", tmp_path / "target.amc"
    section = "" if section_value is None else f'<CustomFields Inventory="{section_value}" />'
    xml.write_text(
        "<AntMovieCatalog><Catalog><CustomFieldsProperties>"
        '<CustomField Tag="Inventory" Type="ftString" />'
        '</CustomFieldsProperties><Contents><Movie Number="1" Inventory="legacy">'
        f"{section}</Movie></Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    save_native(load_xml(xml), native)
    assert load(native).get(1).extras["native_custom_values"] == [
        {"tag": "Inventory", "value": section_value or "legacy"}
    ]


def test_xml_export_preserves_catalog_settings_without_custom_definitions(tmp_path: Path):
    original = tmp_path / "source.xml"
    original.write_text(
        "<AntMovieCatalog><Catalog><CustomFieldsProperties "
        'ColumnSettings="columns" GUIProperties="gui" OtherProperties="other" />'
        "</Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    catalog = load_xml(original)
    target = tmp_path / "copy.xml"
    save_xml(catalog, target)
    assert load_xml(target).metadata == catalog.metadata

    native = tmp_path / "copy.amc"
    save_native(catalog, native)
    save_xml(load(native), target)
    assert load_xml(target).metadata == {
        "amc_xml": {"column_settings": "columns", "gui_properties": "gui"}
    }


def test_genuine_xml_to_native_preserves_ordered_list_and_linked_extra(tmp_path: Path):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    source = load_xml(fixture / "expanded.xml")
    json_path = tmp_path / "catalog.json"
    save(source, json_path)
    target = tmp_path / "converted.amc"
    save_native(load(json_path), target)
    converted = load(target)
    expected = load(fixture / "expanded.amc")

    native = converted.metadata["native"]
    for key in ("owner", "description", "custom_fields", "column_settings", "gui_properties"):
        assert native[key] == expected.metadata["native"][key]
    assert [movie.extras["native_custom_values"] for movie in converted] == [
        movie.extras["native_custom_values"] for movie in expected
    ]
    movie = converted.get(1)
    expected_movie = expected.get(1)
    assert (fixture / movie.picture).read_bytes() == (fixture / expected_movie.picture).read_bytes()
    records = movie.extras["native_supplementary_records"]
    expected_records = expected_movie.extras["native_supplementary_records"]
    assert len(records) == len(expected_records) == 1
    record, expected_record = records[0], expected_records[0]
    assert {**record, "picture_path": expected_record["picture_path"]} == expected_record
    assert (fixture / record["picture_path"]).read_bytes() == (
        fixture / expected_record["picture_path"]
    ).read_bytes()


def test_genuine_custom_value_types_and_borrower_across_formats(tmp_path: Path):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-custom-values"
    native = load(fixture / "custom-values.amc")
    xml = load_xml(fixture / "custom-values.xml")
    expected_types = [
        ("Approved", "ftBoolean"),
        ("ReviewDate", "ftDate"),
        ("ReviewNotes", "ftText"),
    ]
    for catalog, namespace in ((native, "native"), (xml, "amc_xml")):
        definitions = catalog.metadata[namespace]["custom_fields"]
        assert [(field["tag"], field["field_type"]) for field in definitions] == expected_types
        assert [movie.borrower for movie in catalog] == ["Example Borrower", ""]

    native_output = tmp_path / "converted.amc"
    save_native(xml, native_output)
    converted = load(native_output)
    assert converted.get(1).borrower == "Example Borrower"
    assert converted.get(1).extras["Approved"] == "True"
    assert converted.get(1).extras["ReviewDate"] == "2021-05-06"
    # AMC writes a literal newline in the attribute, which must survive import.
    raw_xml = (fixture / "custom-values.xml").read_bytes().replace(b"\r\n", b"\n")
    assert b'ReviewNotes="First line\nSecond line"' in raw_xml
    assert native.get(1).extras["ReviewNotes"] == "First line\nSecond line"
    assert converted.get(1).extras["ReviewNotes"] == "First line\nSecond line"
    assert all(converted.get(2).extras[tag] == "" for tag, _ in expected_types)

    xml_output = tmp_path / "converted.xml"
    save_xml(native, xml_output, encoding="windows-1252")
    save_native(load_xml(xml_output), native_output)
    restored = load(native_output)
    assert [movie.borrower for movie in restored] == ["Example Borrower", ""]
    assert [movie.extras["native_custom_values"] for movie in restored] == [
        movie.extras["native_custom_values"] for movie in native
    ]


def test_genuine_remaining_custom_types_survive_both_conversion_directions(tmp_path: Path):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-remaining-types"
    native = load(fixture / "remaining-types.amc")
    xml = load_xml(fixture / "remaining-types.xml")
    expected = [
        ("SampleInteger", "ftInteger", "-7"),
        ("SampleReal", "ftReal", "12.375"),
        ("SampleString", "ftString", "Café & tea"),
        ("SampleUrl", "ftUrl", "https://example.test/film"),
    ]
    xml_target = tmp_path / "converted.xml"
    save_xml(native, xml_target, encoding="windows-1252")
    for catalog in (xml, load_xml(xml_target)):
        json_target = tmp_path / "working.json"
        save(catalog, json_target)
        native_target = tmp_path / "converted.amc"
        save_native(load(json_target), native_target)
        restored = load(native_target)
        assert restored.metadata == native.metadata
        definitions = restored.metadata["native"]["custom_fields"]
        assert [(d["tag"], d["field_type"]) for d in definitions] == [
            (tag, field_type) for tag, field_type, _ in expected
        ]
        assert restored.get(1).extras["native_custom_values"] == [
            {"tag": tag, "value": value} for tag, _, value in expected
        ]
        assert restored.get(2).extras["native_custom_values"] == [
            {"tag": tag, "value": ""} for tag, _, _ in expected
        ]


def test_genuine_native_to_xml_preserves_ordered_list_and_linked_extra(tmp_path: Path):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    source = load(fixture / "expanded.amc")
    json_path = tmp_path / "catalog.json"
    save(source, json_path)
    target = tmp_path / "converted.xml"
    save_xml(load(json_path), target, encoding="windows-1252")
    converted = load_xml(target)
    expected = load_xml(fixture / "expanded.xml")

    assert converted.metadata == expected.metadata
    assert converted.get(2).extras == expected.get(2).extras
    movie, expected_movie = converted.get(1), expected.get(1)
    assert (fixture / movie.picture).read_bytes() == (fixture / expected_movie.picture).read_bytes()
    # FormattedTitle is synthesised from original+translated using AMC's own formula.
    assert movie.title == expected_movie.title  # "Café original (Translated title)"
    assert converted.get(2).title == expected.get(2).title  # "Unset fields" (original only)
    native_target = tmp_path / "converted.amc"
    save_native(converted, native_target)
    assert load(native_target).get(1).extras == source.get(1).extras


@pytest.mark.parametrize(
    ("orig", "trans", "title", "expected_ft"),
    [
        ("The Matrix", "Matrix Reloaded", "", "The Matrix (Matrix Reloaded)"),
        ("The Matrix", "", "", "The Matrix"),
        ("", "Matrix Reloaded", "", "Matrix Reloaded"),
        ("", "", "", None),
        ("The Matrix", "Matrix Reloaded", "Explicit Title", "Explicit Title"),
    ],
)
def test_save_xml_synthesises_formatted_title_from_original_and_translated(
    tmp_path: Path, orig: str, trans: str, title: str, expected_ft: str | None
):
    """save_xml writes FormattedTitle using AMC's DLL-mode formula: both titles
    → "original (translated)", one title → whichever is non-empty, neither →
    attribute absent.  An explicit movie.title always takes precedence."""
    movie = Movie(number=1, original_title=orig, translated_title=trans, title=title)
    xml_path = tmp_path / "test.xml"
    save_xml(Catalog([movie]), xml_path)
    node = ET.parse(xml_path).find(".//Movie")
    assert node is not None
    assert node.get("FormattedTitle") == expected_ft


def test_genuine_sample_catalog_all_custom_field_types_round_trip_through_xml(tmp_path: Path):
    """All eight AMC custom-field types (Boolean, Date, Integer, List, Real,
    String, Text, URL) in the genuine 4.2.0 sample catalog must survive a
    native → XML → native conversion without data loss."""
    fixture = Path(__file__).parents[1] / "fixtures" / "native-sample-catalog"
    source = load(fixture / "Sample_4.2.0.amc")
    original_movie = source.get(1)
    expected_values = {
        tag: original_movie.extras[tag]
        for tag in original_movie.extras
        if tag.endswith("CustomField")
    }

    xml_path = tmp_path / "sample.xml"
    native_path = tmp_path / "sample.amc"
    save_xml(source, xml_path, encoding="windows-1252")
    save_native(load_xml(xml_path), native_path)
    restored_movie = load(native_path).get(1)

    for tag, expected in expected_values.items():
        assert restored_movie.extras.get(tag) == expected, (
            f"custom field {tag!r} lost through native→XML→native"
        )


def test_genuine_sample_catalog_all_custom_field_types_round_trip_through_json_xml(tmp_path: Path):
    """All eight AMC custom-field types survive a native → JSON → XML → native
    round-trip, exercising every interchange format in sequence."""
    fixture = Path(__file__).parents[1] / "fixtures" / "native-sample-catalog"
    source = load(fixture / "Sample_4.2.0.amc")
    original_movie = source.get(1)
    expected_values = {
        tag: original_movie.extras[tag]
        for tag in original_movie.extras
        if tag.endswith("CustomField")
    }

    json_path = tmp_path / "sample.json"
    xml_path = tmp_path / "sample.xml"
    native_path = tmp_path / "sample.amc"
    save(source, json_path)
    save_xml(load(json_path), xml_path, encoding="windows-1252")
    save_native(load_xml(xml_path), native_path)
    restored_movie = load(native_path).get(1)

    for tag, expected in expected_values.items():
        assert restored_movie.extras.get(tag) == expected, (
            f"custom field {tag!r} lost through native→JSON→XML→native"
        )


@pytest.mark.parametrize(
    ("poster_format", "poster_extension", "bonus_format", "bonus_extension"),
    [("PNG", "png", "JPEG", "jpg"), ("BMP", "bmp", "GIF", "gif")],
)
def test_native_to_xml_extracts_embedded_posters_and_supplementary_images(
    tmp_path: Path,
    poster_format: str,
    poster_extension: str,
    bonus_format: str,
    bonus_extension: str,
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"

    def encode_image(name: str, image_format: str) -> bytes:
        output = io.BytesIO()
        with Image.open(fixture / name) as image:
            image.convert("RGB").save(output, format=image_format)
        return output.getvalue()

    poster = encode_image("expanded_1.png", poster_format)
    bonus = encode_image("expanded_1_1.png", bonus_format)
    encoded_poster = base64.b64encode(poster).decode("ascii")
    catalog = Catalog(
        [
            Movie(
                number=1,
                picture="old.png",
                extras={
                    "native_picture_base64": encoded_poster,
                    "native_supplementary_records": [
                        {
                            "title": "Bonus",
                            "picture_base64": base64.b64encode(bonus).decode("ascii"),
                        }
                    ],
                },
            ),
            Movie(number=2, extras={"native_picture_base64": encoded_poster}),
        ],
        metadata={"native": {}},
    )
    native = tmp_path / "source.amc"
    save_native(catalog, native)
    destination = tmp_path / "catalog.xml"
    save_xml(load(native), destination)

    document = ET.parse(destination)
    first, second = document.findall(".//Movie")
    poster_path = first.attrib["Picture"]
    assert second.attrib["Picture"] == poster_path
    assert Path(poster_path).suffix == f".{poster_extension}"
    assert (tmp_path / poster_path).read_bytes() == poster
    extra = first.find("./Extras/Extra")
    assert extra is not None
    assert Path(extra.attrib["EPicture"]).suffix == f".{bonus_extension}"
    assert (tmp_path / extra.attrib["EPicture"]).read_bytes() == bonus
    assert len(list(tmp_path.glob("amc-image-*"))) == 2
    save_xml(load(native), destination)

    (tmp_path / poster_path).write_bytes(b"different file")
    original_xml = destination.read_bytes()
    with pytest.raises(ValueError, match="different bytes"):
        save_xml(load(native), destination)
    assert destination.read_bytes() == original_xml
    assert (tmp_path / poster_path).read_bytes() == b"different file"


def test_native_to_xml_rejects_unreadable_picture_before_replacing_destination(tmp_path: Path):
    catalog = Catalog([Movie(extras={"native_picture_base64": "AA=="})], metadata={"native": {}})
    destination = tmp_path / "catalog.xml"
    destination.write_text("original", encoding="utf-8")

    with pytest.raises(ValueError, match="picture is unreadable"):
        save_xml(catalog, destination)

    assert destination.read_text(encoding="utf-8") == "original"


def test_xml_export_rejects_structured_extra_instead_of_losing_it(tmp_path: Path):
    catalog = Catalog([Movie(title="Alien", extras={"native_records": [{"tag": "x"}]})])

    try:
        save_xml(catalog, tmp_path / "catalog.xml")
    except ValueError as error:
        assert "cannot be represented losslessly" in str(error)
    else:
        raise AssertionError("structured movie extra was flattened into XML")


def test_catalog_metadata_is_validated_and_deep_copied():
    metadata = {"owner": "Ripley", "nested": {"values": [1]}}
    catalog = Catalog(metadata=metadata)
    metadata["nested"]["values"].append(2)
    assert catalog.metadata == {"owner": "Ripley", "nested": {"values": [1]}}

    for invalid, message in (
        ([], "metadata must be an object"),
        ({1: "value"}, "keys must be strings"),
        ({"bad": object()}, "JSON-compatible"),
        ({"bad": math.nan}, "JSON-compatible"),
    ):
        try:
            Catalog(metadata=invalid)
        except TypeError as error:
            assert message in str(error)
        else:
            raise AssertionError(f"invalid metadata was accepted: {invalid!r}")


def test_catalog_merge_metadata_conflict_is_atomic():
    destination = Catalog([Movie(number=1, title="Existing")], metadata={"a": 1, "z": 1})
    source = Catalog([Movie(number=2, title="Incoming")], metadata={"b": 2, "z": 9})

    try:
        destination.merge(source)
    except ValueError as error:
        assert str(error) == "conflicting catalog metadata: z"
    else:
        raise AssertionError("conflicting metadata was merged")

    assert destination.metadata == {"a": 1, "z": 1}
    assert [movie.title for movie in destination] == ["Existing"]


EDGE_CASE_FIXTURES = Path(__file__).parent.parent / "fixtures" / "edge-cases"


def test_edge_case_fixture_native_and_xml_agree_on_synthetic_movies():
    """The registered synthetic fixture pair (tests/fixtures/edge-cases,
    origin: synthetic -- hand-authored, not upstream-generated) exercises,
    from a single shared catalog: the native format's lack of a stored
    title field, the undefined-CP-1252-byte (0x90) preservation path,
    minutes-denominated length, and multi-part XML Size text."""
    native_movies = list(load(EDGE_CASE_FIXTURES / "edge-cases.amc"))
    xml_movies = list(load_xml(EDGE_CASE_FIXTURES / "edge-cases.xml"))
    assert len(native_movies) == len(xml_movies) == 2

    first = native_movies[0]
    assert first.title == ""
    assert first.original_title == "Nebula Drift"
    assert first.length == 127
    assert "\x90" in first.description
    assert first.extras.get("xml_file_size_text") is None

    xml_first = xml_movies[0]
    assert xml_first.original_title == "Nebula Drift"
    assert "\x90" in xml_first.description
    assert xml_first.extras == {"xml_file_size_text": "698+696"}
    assert xml_first.file_size is None

    xml_second = xml_movies[1]
    assert xml_second.title == "Paper Lighthouse"
    assert xml_second.media_count == 1
    assert xml_second.file_size == 734003200


def test_amc_xml_preserves_movie_custom_fields_and_ordered_extras_through_json(tmp_path):
    from xml.etree import ElementTree as ET

    from amc.storage import load, load_xml, save, save_xml

    source = tmp_path / "source.xml"
    source.write_text(
        """<AntMovieCatalog><Catalog><Contents><Movie Number="1">
          <CustomFields ListCustomField="Amazing" TextCustomField="Café"/>
          <Extras><Extra ETitle="First"/><Extra ETitle="Second" EPicture="poster.jpg"/></Extras>
        </Movie></Contents></Catalog></AntMovieCatalog>""",
        encoding="utf-8",
    )
    work = tmp_path / "catalog.json"
    target = tmp_path / "roundtrip.xml"
    save(load_xml(source), work)
    save_xml(load(work), target, encoding="windows-1252")

    movie = ET.parse(target).find(".//Movie")
    assert movie is not None
    assert [child.tag for child in movie] == ["CustomFields", "Extras"]
    assert movie.find("CustomFields").attrib == {
        "ListCustomField": "Amazing",
        "TextCustomField": "Café",
    }
    assert [node.attrib for node in movie.findall("./Extras/Extra")] == [
        {"ETitle": "First"},
        {"ETitle": "Second", "EPicture": "poster.jpg"},
    ]


def test_large_synthetic_catalog_survives_full_interchange_pipeline(tmp_path: Path):
    """A 500-movie catalog must survive native → JSON → XML → native without
    data loss or budget violations, exercising every interchange format."""
    from amc import Catalog, Movie

    movies = [
        Movie(
            number=i,
            original_title=f"Title {i:03d}",
            translated_title=f"Titre {i:03d}" if i % 4 == 0 else "",
            year=1970 + (i % 55),
            category="Drama" if i % 2 == 0 else "Comedy",
            rating=round(1 + (i % 10) * 0.9, 1),
            checked=bool(i % 11 == 0),
        )
        for i in range(1, 501)
    ]
    catalog = Catalog(movies)

    native_path = tmp_path / "large.amc"
    json_path = tmp_path / "large.json"
    xml_path = tmp_path / "large.xml"
    native2_path = tmp_path / "large2.amc"

    save_native(catalog, native_path)
    save(load(native_path), json_path)
    save_xml(load(json_path), xml_path)
    save_native(load_xml(xml_path), native2_path)

    final = load(native2_path)
    assert len(list(final)) == 500
    assert final.get(1).original_title == "Title 001"
    assert final.get(500).original_title == "Title 500"
    assert final.get(1).year == 1971
    assert final.get(4).translated_title == "Titre 004"


def test_load_xml_rejects_oversized_file(tmp_path: Path):
    source = tmp_path / "catalog.xml"
    source.write_text(
        '<?xml version="1.0"?><AntMovieCatalog><Contents/></AntMovieCatalog>',
        encoding="utf-8",
    )
    size = source.stat().st_size
    with pytest.raises(ValueError, match="exceeds size limit"):
        load_xml(source, max_bytes=size - 1)
    catalog = load_xml(source, max_bytes=size)
    assert len(list(catalog)) == 0


def test_load_csv_rejects_oversized_file(tmp_path: Path):
    source = tmp_path / "catalog.csv"
    source.write_text("Title\nAlien\n", encoding="utf-8")
    size = source.stat().st_size
    with pytest.raises(ValueError, match="exceeds size limit"):
        load_csv(source, max_bytes=size - 1)
    catalog = load_csv(source, max_bytes=size)
    assert len(list(catalog)) == 1


def test_load_dispatches_max_bytes_to_xml(tmp_path: Path):
    source = tmp_path / "catalog.xml"
    source.write_text(
        '<?xml version="1.0"?><AntMovieCatalog><Contents/></AntMovieCatalog>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="exceeds size limit"):
        load(source, max_bytes=1)


def test_load_dispatches_max_bytes_to_csv(tmp_path: Path):
    source = tmp_path / "catalog.csv"
    source.write_text("Title\nAlien\n", encoding="utf-8")
    with pytest.raises(ValueError, match="exceeds size limit"):
        load(source, max_bytes=1)
