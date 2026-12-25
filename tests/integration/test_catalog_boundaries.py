"""Cross-adapter failures must preserve the working catalog and previous exports."""

import io
from datetime import date, timedelta

import pytest
from PIL import Image

from amc import application
from amc.application import CatalogService
from amc.catalog import Catalog
from amc.identity import activity
from amc.model import Movie
from amc.storage import load, save_xml


@pytest.fixture
def copies(tmp_path):
    service = CatalogService(tmp_path / "library.json")
    service.add_many([Movie(title="Moon", year=2009), Movie(title="Moon", year=2009)])
    return service


def test_empty_batches_and_bad_selections_do_not_create_history(copies):
    s = CatalogService(copies.path)
    before = s.path.read_bytes()
    for operation in (s.remove_many, s.check_in_many, s.clear_picture_many, s.set_picture_many):
        assert operation([]) == []
    assert (
        s.check_out_many([], "Test")
        == s.set_checked_many([], True)
        == s.upload_pictures({}, embed=True)
        == []
    )
    for operation in (
        lambda: s.record_activity([], "view"),
        lambda: s.record_activity([1], "view", (date.today() + timedelta(days=1)).isoformat()),
        lambda: s.record_activity([1], "unknown"),
        lambda: s.remove_many([True]),
        lambda: s.check_in_many(["1"]),
        lambda: s.set_checked_many([1], 1),
        lambda: s.set_checked_many([True], True),
        lambda: s.set_checked_many([1, 1], True),
        lambda: s.check_out_many([1], "Test", include_media_label=1),
        lambda: s.check_out_many([1], "Test", include_native_number=1),
        lambda: s.set_script_locks(["unknown"]),
        lambda: s.history_changes(5),
        s.undo,
    ):
        with pytest.raises((TypeError, ValueError)):
            operation()
    assert s.path.read_bytes() == before
    s.check_out(1, "Test")
    s.record_activity([1], "due", "2026-01-01")
    s.record_activity([1], "due", "")
    assert "due" not in activity(load(s.path).metadata, 1)
    s.set_script_locks(["title"])
    s.set_script_locks([])
    assert "script_field_locks" not in load(s.path).metadata


def test_dismiss_duplicate_is_distinct_from_merging_a_loan(copies):
    service = copies
    service.check_out(2, "Reader")
    (group,) = service.duplicate_review_groups()
    key = service.duplicate_group_key(group)
    before = service.path.read_bytes()
    for token, number in [("obsolete", 1), (key, 9), (key, 1)]:
        with pytest.raises(ValueError):
            service.review_duplicate_group(token, keep=number)
        assert service.path.read_bytes() == before
    service.review_duplicate_group(key, keep=1, dismiss=True)
    reopened = CatalogService(service.path)
    assert not reopened.duplicate_review_groups()
    assert len(reopened.catalog) == 2 and reopened.catalog.get(2).borrower == "Reader"
    service.undo()
    assert len(service.duplicate_review_groups()) == 1


def test_picture_validation_is_atomic(copies, tmp_path, monkeypatch):
    s = copies
    before = s.path.read_bytes()

    def data(color, fmt="PNG"):
        stream = io.BytesIO()
        Image.new("RGB", (10, 10), color).save(stream, format=fmt)
        return stream.getvalue()

    red, blue = data("red"), data("blue")
    picture = tmp_path / "poster.png"
    picture.write_bytes(red)
    for kwargs in [{"max_bytes": -1}, {"max_pixels": 0}, {"crop": ("1", 0, 2, 2)}]:
        with pytest.raises((ValueError, TypeError)):
            s.set_picture_many({1: picture}, embed=True, **kwargs)
    with pytest.raises(ValueError):
        s.export_picture(1, tmp_path / "copy.png")
    with pytest.raises(ValueError, match="crop mode"):
        s.upload_pictures({1: red}, embed=True, crops={2: (0, 0, 1, 1)})
    with pytest.raises(ValueError, match="unsupported"):
        s.upload_pictures({1: data("red", "TIFF")}, embed=False)
    monkeypatch.setattr(application, "_MAX_PICTURE_BYTES", max(len(red), len(blue)))
    for uploads in [{1: red + b"extra" * 50}, {1: red, 2: blue}, {1: red, 2: red}]:
        with pytest.raises(ValueError, match="byte limit"):
            s.upload_pictures(uploads, embed=True)
    assert s.path.read_bytes() == before and not (tmp_path / "copy.png").exists()


def test_incompatible_export_options_preserve_existing_target(copies, tmp_path):
    destination = tmp_path / "target.amc"
    destination.write_bytes(b"keep")
    for options in [
        dict(template="example"),
        dict(csv_amc_compatible=True),
        dict(xml_encoding="cp1252"),
    ]:
        with pytest.raises(ValueError):
            copies.export(destination, format="amc", **options)
    with pytest.raises(ValueError):
        copies.preview_export(format="html")
    assert destination.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "extra",
    [
        {"native_picture_base64": 42},
        {"native_picture_base64": "!!!"},
        {"native_picture_base64": "YWJj"},
        {"native_custom_values": 1},
        {"native_custom_values": [1]},
        {"native_custom_values": [{"tag": "invalid name", "value": "1"}]},
        {"native_custom_values": [{"tag": "Test", "value": 2}]},
        {"native_supplementary_records": 1},
        {"native_supplementary_records": [1]},
        {"xml_movie_sections": 1},
        {"xml_movie_sections": ["<bad"]},
        {"xml_movie_sections": ["<Unknown/>"]},
    ],
)
def test_bad_native_payload_preserves_existing_xml(tmp_path, extra):
    target = tmp_path / "previous.xml"
    target.write_bytes(b"original")
    catalog = Catalog([Movie(number=1, title="Example", extras=extra)], metadata={"native": {}})
    with pytest.raises((TypeError, ValueError)):
        save_xml(catalog, target)
    assert target.read_bytes() == b"original" and list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.json", '{"movies":1}'),
        ("b.json", '{"movies":[],"metadata":true}'),
        ("a.csv", "Number,Title\n1,ok,extra\n"),
        ("b.csv", "Number,Title\n-1,invalid\n"),
    ],
)
def test_invalid_catalog_structure_is_rejected(tmp_path, name, content):
    source = tmp_path / name
    source.write_text(content)
    with pytest.raises(ValueError):
        load(source)


def test_csv_duplicate_numbers_get_distinct_working_rows(tmp_path):
    source = tmp_path / "copies.csv"
    source.write_text("Number,Title\n3,First\n3,Second\n")
    assert [(m.number, m.title) for m in load(source)] == [(3, "First"), (4, "Second")]


@pytest.mark.parametrize(
    "extra",
    [
        {"native_picture_base64": 42},
        {"native_picture_base64": "!!!"},
        {"native_supplementary_records": False},
        {"native_supplementary_records": [1]},
        {"native_user_rating": "bad"},
        {"native_movie_number": "bad"},
        {"native_movie_number": 2**31},
        {"native_supplementary_records": [{"title": 2}]},
    ],
)
def test_native_rejects_bad_retained_values_without_replacing_target(tmp_path, extra):
    from amc.storage import save_native

    path = tmp_path / "previous.amc"
    path.write_bytes(b"untouched")
    with pytest.raises((TypeError, ValueError)):
        save_native(Catalog([Movie(number=1, title="Test", extras=extra)]), path)
    assert path.read_bytes() == b"untouched"


@pytest.mark.parametrize(
    "metadata",
    [
        {"amc_xml": {"custom_fields": 1}},
        {"amc_xml": {"custom_fields": [1]}},
        *[
            {"native": {"custom_fields": [{"tag": "Test", "multi_value_separator": sep}]}}
            for sep in (1, "::", "漢")
        ],
    ],
)
def test_native_conversion_rejects_incompatible_field_settings(tmp_path, metadata):
    from amc.storage import save_native

    path = tmp_path / "new.amc"
    with pytest.raises((ValueError, TypeError)):
        save_native(Catalog(metadata=metadata), path)
    assert not path.exists()


@pytest.mark.parametrize("day", ["bad-date", "1899-12-30"])
def test_native_rejects_unrepresentable_date_before_publish(tmp_path, day):
    from amc.storage import save_native

    path = tmp_path / "new.amc"
    with pytest.raises(ValueError):
        save_native(Catalog([Movie(number=1, title="Test", date_watched=day)]), path)
    assert not path.exists()


def test_web_render_invalid_layout_and_poster_inputs(copies, monkeypatch):
    from amc import web

    for options in [
        dict(page=0),
        dict(columns=("title", "title")),
        dict(columns=("director",)),
        dict(columns=("title", "bad")),
        dict(secondary_sort=[("wrong", False)]),
        dict(group="Unknown"),
        dict(widths="title:99,title:100"),
    ]:
        with pytest.raises(ValueError):
            web.render_catalog(copies, **options)
    with pytest.raises(ValueError):
        web.render_loan_history(copies, page=0)
    for payload, error in [("!!!", FileNotFoundError), ("YWJj", ValueError)]:
        with pytest.raises(error):
            web.poster_response(
                copies, Movie(title="Bad", extras={"native_picture_base64": payload})
            )
    monkeypatch.setattr(web, "MAX_POSTER_BYTES", 2)
    with pytest.raises(ValueError, match="size limit"):
        web.poster_response(copies, Movie(title="Limit", extras={"native_picture_base64": "YWJj"}))


def test_three_way_review_never_syncs_unmatched_or_changed_inputs(copies, tmp_path):
    from amc.sync import SyncReview

    base = tmp_path / "base.json"
    other = tmp_path / "other.json"
    for path in (base, other):
        path.write_bytes(copies.path.read_bytes())
    with pytest.raises(ValueError, match="distinct"):
        SyncReview(copies, copies.path, base)
    with pytest.raises(ValueError, match="persistent"):
        SyncReview(copies, other, base)
    for service in [copies, CatalogService(base), CatalogService(other)]:
        service.enable_identities()
    with pytest.raises(ValueError, match="shared IDs"):
        SyncReview(copies, other, base)
    for path in (base, other):
        path.write_bytes(copies.path.read_bytes())
    copies.remove(2)
    right = CatalogService(other)
    right.add(Movie(title="Another"))
    plan = SyncReview(copies, other, base)
    assert {row.status for row in plan.rows} == {"Deleted locally", "New in incoming"}
    original = copies.path.read_bytes()
    for choices in [{}, {0: "Incoming"}, {1: "Local"}]:
        with pytest.raises(ValueError):
            plan.apply(choices)
    right.add(Movie(title="Later"))
    with pytest.raises(ValueError, match="changed"):
        plan.apply({0: "Delete"})
    assert copies.path.read_bytes() == original and len(load(other)) == 4
