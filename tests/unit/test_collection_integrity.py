"""Preserve original data across malformed or ambiguous catalog operations."""

from copy import deepcopy
from datetime import datetime

import pytest

from amc import custom_fields as fields
from amc import loans
from amc.catalog import Catalog
from amc.maintenance import clean_values, merge_preview
from amc.model import Movie
from amc.schema_review import DEFAULTS, field_defaults, plan_field_change


def test_invalid_loan_events_cannot_change_history():
    catalog = Catalog()
    movie = Movie(number=1, title="Test")
    for timestamp in [datetime(2020, 1, 1), "bad"]:
        with pytest.raises((ValueError, TypeError)):
            loans.append_event(catalog, movie, borrower="Test", action="out", timestamp=timestamp)
    assert not loans.history(catalog)
    event = loans.append_event(catalog, movie, borrower="Test", action="out")
    with pytest.raises(TypeError):
        loans.LoanEvent.from_dict([])
    for change in [
        {"timestamp": None},
        {"movie_number": True},
        {"movie_number": -1},
        {"media_label": 2},
        {"borrower": ""},
    ]:
        with pytest.raises((ValueError, TypeError)):
            loans.LoanEvent.from_dict({**event.to_dict(), **change})
    for action in (loans.add_borrower, loans.remove_borrower):
        for name in (1, " "):
            with pytest.raises((ValueError, TypeError)):
                action(catalog, name)
    with pytest.raises(TypeError):
        loans.legacy_history_tsv(catalog, catalog_name=1)
    assert loans.history(catalog) == [event]


def test_batch_cleanup_previews_and_limits():
    movies = [Movie(number=1, director="a test"), Movie(number=2, director="a film")]

    def apply(mode, *args):
        return [m.director for m in clean_values(movies, ["director"], mode, *args)]

    assert apply("Title case") == ["A Test", "A Film"]
    assert apply("Copy from first") == ["a test"]
    assert apply("Replace", "a ", "the ") == ["the test", "the film"]
    with pytest.raises(ValueError):
        clean_values(movies, [], "Trim spaces")
    with pytest.raises(ValueError):
        merge_preview(movies, 3, {})
    for values in [
        ("Unknown",),
        ("Replace",),
        ("Regular expression", "a", r"\2"),
        ("Replace", "a", "b" * 2000001),
        ("Regular expression", "a", "b" * 2000001),
    ]:
        with pytest.raises(ValueError):
            apply(*values)
    assert [m.director for m in movies] == ["a test", "a film"]


@pytest.mark.parametrize(
    ("kind", "bad", "good"),
    [
        ("ftReal", "NaN", "2,1"),
        ("ftDate", "2025-02-29", "2024-02-29"),
        ("ftUrl", "invalid", "https://example.org"),
    ],
)
def test_custom_field_validation_allows_unchanged_legacy_values(kind, bad, good):
    field = fields.CustomField("Tag", "Label", kind, "legacy")
    assert field.validate("legacy") == "legacy" and field.validate(good) == good
    with pytest.raises(ValueError):
        field.validate(bad)


@pytest.mark.parametrize(
    ("kind", "values"),
    [
        ("ftDate", ["2025-01-03", "2024-03-01", "bad"]),
        ("ftInteger", ["12", "2", "NaN"]),
        ("ftString", ["Zoo", "apple", "zzzzz"]),
    ],
)
def test_sort_custom_values_handles_missing_and_invalid_records(kind, values):
    metadata = {"native": {"custom_fields": [{"tag": "Key", "field_type": kind}]}}
    movies = [
        Movie(number=n, title=str(n), extras={"native_custom_values": [{"tag": "Key", "value": v}]})
        for n, v in enumerate([*values, ""], 1)
    ]
    assert [m.number for m in fields.sort_custom_values(movies, metadata, "Key")] == [2, 1, 3, 4]


def test_add_definition_validates_entire_catalog_before_extending_rows():
    values = [{"tag": "Key", "value": "First"}]
    movies = [
        Movie(number=i, title=str(i), extras={"native_custom_values": deepcopy(row)})
        for i, row in enumerate([values, [{"tag": "Other", "value": "Second"}]], 1)
    ]
    catalog = Catalog(
        movies, metadata={"native": {"custom_fields": [{"tag": "Key", "field_type": "ftString"}]}}
    )
    options = dict(namespace="native", tag="Shelf", label="Shelf", field_type="ftString")
    for change in [{"namespace": "other"}, {"label": ""}, {"field_type": "unknown"}, {}]:
        with pytest.raises(ValueError):
            fields.add_custom_field_definition(catalog, **{**options, **change})
        assert catalog.get(1).extras["native_custom_values"] == values
    for malformed in [[], {"custom_fields": 1}, {"custom_fields": [{}, None]}]:
        with pytest.raises((TypeError, ValueError)):
            fields.add_custom_field_definition(Catalog(metadata={"native": malformed}), **options)


def test_schema_review_guards_changes_and_moves_script_locks():
    metadata = {
        "amc_xml": {"custom_fields": [{"tag": "Key", "type": "ftString"}]},
        "script_field_locks": ["title", "custom_fields.Key"],
    }
    catalog = Catalog([Movie(number=1, title="Example")], metadata=metadata)
    (field,) = fields.custom_field_definitions(metadata)
    options = dict(tag="Shelf", kind="ftList", position=1)
    with pytest.raises(ValueError):
        plan_field_change(Catalog(), field, **options)
    for change in [
        {"position": 2},
        {"kind": "unknown"},
        {"kind": "ftBoolean", "default": "invalid"},
    ]:
        with pytest.raises(ValueError):
            plan_field_change(catalog, field, **{**options, **change})
    plan = plan_field_change(catalog, field, **options)
    assert plan.catalog.metadata["script_field_locks"] == ["title", "custom_fields.Shelf"]
    assert catalog.metadata["script_field_locks"] == ["title", "custom_fields.Key"]
    definition = plan.catalog.metadata["amc_xml"]["custom_fields"][0]
    assert definition["type"] == "ftList" and definition["list_values"] == []
    with pytest.raises(ValueError):
        fields.update_custom_field_definition(
            plan.catalog.metadata, field, label="Test", choices=None
        )
    for name, choices in [("", None), ("Key", ("x",))]:
        with pytest.raises(ValueError):
            fields.update_custom_field_definition(metadata, field, label=name, choices=choices)
    for defaults in [[], {"native": {"Tag": 1}}]:
        with pytest.raises(ValueError):
            field_defaults({DEFAULTS: defaults}, "native")
    catalog.metadata["script_field_locks"] = "incorrect"
    with pytest.raises(ValueError, match="locks"):
        plan_field_change(catalog, field, **options)


@pytest.mark.parametrize(
    ("definitions", "extras", "error"),
    [
        ([{"tag": "Key", "type": "ftString"}, None, {}], {}, "incomplete"),
        ([{"tag": "Key", "type": "other"}], {}, "safely"),
        ([{"tag": "DateWatched", "type": "ftString"}], {}, "Reserved"),
        (
            [{"tag": "Key", "type": "ftString"}],
            {"native_custom_values": [{"tag": "Wrong"}]},
            "misaligned",
        ),
        (
            [{"tag": "Key", "type": "ftString"}],
            {"native_custom_values": [{"tag": "Key", "value": "1"}], "Key": "2"},
            "conflicting",
        ),
        ([{"tag": "Key", "type": "ftString"}], {"Key": 1}, "unsupported"),
    ],
)
def test_unsafe_definition_change_does_not_modify_source(definitions, extras, error):
    catalog = Catalog(
        [Movie(number=1, title="Test", extras=deepcopy(extras))],
        metadata={"native": {"custom_fields": definitions}},
    )
    field = fields.custom_field_definitions(catalog.metadata)[0]
    with pytest.raises(ValueError, match=error):
        plan_field_change(catalog, field, tag=field.tag, kind="ftString", position=1)
    assert catalog.get(1).extras == extras


def test_xml_ambiguous_values_cannot_be_edited():
    metadata = {
        "amc_xml": {
            "custom_fields": [
                {"tag": "A", "type": "ftList", "list_values": ["a"]},
                {"tag": "Virtual", "type": "ftVirtual"},
            ]
        }
    }
    movie = Movie(
        number=1,
        title="Example",
        extras={"xml_movie_sections": ["<bad", '<CustomFields A="a"/>', '<CustomFields A="b"/>']},
    )
    assert not fields.editable_custom_fields(movie, metadata)
    catalog = Catalog([movie], metadata=metadata)
    field = fields.custom_field_definitions(metadata)[0]
    for default, error in (("x", "listed"), ("a", "ambiguous")):
        with pytest.raises(ValueError, match=error):
            plan_field_change(catalog, field, tag="A", kind="ftList", position=1, default=default)
