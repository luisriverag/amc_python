"""Options of custom fields: storage, values, defaults, lists and virtual fields."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.collection_stats import count_by, find_field
from amc.custom_fields import (
    add_custom_field_definition,
    custom_field_definitions,
    editable_custom_fields,
    list_choices,
    shown_custom_fields,
    update_custom_field_definition,
    with_custom_values,
)
from amc.field_options import (
    FieldOptions,
    add_part,
    checked_default,
    checked_options,
    convert_value,
    read_options,
    split_parts,
)
from amc.grouping import GroupOptions, group_movies
from amc.model import Movie
from amc.schema_review import DEFAULTS, current_default, new_movie, plan_field_change
from amc.storage import load, save, save_native, save_working_catalog, save_xml

FIXTURES = Path(__file__).parents[1] / "fixtures"
SAMPLE = FIXTURES / "native-sample-catalog" / "Sample_4.2.0.amc"


def catalog_with(namespace="native", kind="ftList", choices=(), values=(), **options):
    """Return a catalog with one field *Own* and a movie for each value."""
    catalog = Catalog()
    add_custom_field_definition(
        catalog, namespace=namespace, tag="Own", label="Own", field_type=kind
    )
    [field] = custom_field_definitions(catalog.metadata)
    update_custom_field_definition(
        catalog.metadata,
        field,
        label="Own",
        choices=tuple(choices) if kind == "ftList" else None,
        options=replace(field.options, **options),
    )
    movies = [
        with_custom_values(Movie(number=n, title=str(n)), catalog.metadata, {"Own": value})
        for n, value in enumerate(values, 1)
    ]
    return Catalog(movies, metadata=catalog.metadata)


@pytest.mark.parametrize(
    ("kind", "text", "stored"),
    [
        ("ftInteger", "12.6", "13"),
        ("ftInteger", "x", None),
        ("ftReal", "2,1", "2.100"),
        ("ftReal1", "2.25", "2.3"),
        ("ftReal2", "-0.001", "0.00"),
        ("ftReal2", "NaN", None),
        ("ftReal", "9" * 30, None),
        ("ftBoolean", "yes", "True"),
        ("ftBoolean", "False", ""),
        ("ftBoolean", "maybe", None),
        ("ftDate", "2024-02-29", "2024-02-29"),
        ("ftDate", "2023-02-29", None),
        ("ftDate", " ", ""),
        ("ftString", " a ", " a "),
    ],
)
def test_custom_values_get_the_format_of_their_type(kind, text, stored):
    assert convert_value(text, kind) == stored


def test_custom_defaults_are_checked():
    assert checked_default("today", "ftDate") == "Today"
    assert checked_default("1,5", "ftReal2") == "1.50"
    for text, kind in (("soon", "ftDate"), ("maybe", "ftBoolean"), ("x", "ftInteger")):
        with pytest.raises(ValueError):
            checked_default(text, kind)
    with pytest.raises(ValueError):
        checked_default("x" * 5000, "ftString")


@pytest.mark.parametrize("name", ["custom-values", "expanded", "remaining-types"])
@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_custom_field_options_survive_unrelated_saves(tmp_path, name, extension):
    folder = FIXTURES / f"amc-4.2.3-{name}"
    source = next(folder.glob(f"*.{extension}"))
    original = load(source)
    copy = tmp_path / f"copy.{extension}"
    (save_native if extension == "amc" else save_xml)(original, copy)
    key = "native" if extension == "amc" else "amc_xml"
    assert load(copy).metadata[key]["custom_fields"] == original.metadata[key]["custom_fields"]
    # The options are the same in both file types.
    other = load(next(folder.glob("*.xml" if extension == "amc" else "*.amc")))
    assert {
        item.tag.casefold(): (item.kind, item.options)
        for item in custom_field_definitions(original.metadata)
    } == {
        item.tag.casefold(): (item.kind, item.options)
        for item in custom_field_definitions(other.metadata)
    }


def test_sample_catalog_options_are_read_and_edited_in_place(tmp_path):
    original = load(SAMPLE)
    fields = {item.tag: item for item in custom_field_definitions(original.metadata)}
    assert fields["ListCustomField"].options.list_auto_add
    assert fields["RealCustomField"].kind == "ftReal2"
    assert fields["RealCustomField"].options.extension == "$"
    path = tmp_path / "work.amc"
    save_working_catalog(original, path)
    service = CatalogService(path)
    field = next(
        item
        for item in custom_field_definitions(service.catalog.metadata)
        if item.tag == "ListCustomField"
    )
    changes = {"multi_values": True, "multi_value_separator": "|", "media_info": "VideoCodec"}
    service.edit_custom_field_definition(
        field, label=field.label, choices=field.choices, options=replace(field.options, **changes)
    )
    old, new = (
        catalog.metadata["native"]["custom_fields"][field.index]
        for catalog in (original, load(path))
    )
    assert new == {**old, **changes}
    assert [movie.to_dict() for movie in load(path)] == [movie.to_dict() for movie in original]
    exported = tmp_path / "export.xml"
    save_xml(load(path), exported)
    text = exported.read_text(encoding="utf-8")
    assert 'MultiValuesSep="|"' in text and 'MediaInfo="VideoCodec"' in text


def test_xml_options_leave_out_default_values():
    catalog = catalog_with("amc_xml", list_sort=True, multi_values=True)
    [entry] = catalog.metadata["amc_xml"]["custom_fields"]
    assert entry["list_sort"] == entry["multi_values"] == "True"
    assert not {"multi_value_separator", "list_auto_add", "media_info"} & entry.keys()
    [field] = custom_field_definitions(catalog.metadata)
    options = replace(field.options, list_sort=False, multi_value_separator=";")
    update_custom_field_definition(
        catalog.metadata, field, label="Own", choices=(), options=options
    )
    assert "list_sort" not in entry and entry["multi_value_separator"] == ";"
    # Earlier versions kept some XML names in another form.
    assert read_options({"multi_values_sep": "/", "multi_values_rm_p": "True"}) == FieldOptions(
        multi_value_separator="/", remove_parentheses=True
    )


def test_custom_options_that_do_not_fit_are_refused_or_reset():
    old = FieldOptions(multi_values=True, list_sort=True, media_info="Length")
    assert checked_options(old, old, "ftInteger") == FieldOptions(media_info="Length")
    assert checked_options(old, old, "ftVirtual").media_info == ""
    for change in (
        {"multi_value_separator": "ab"},
        {"multi_value_separator": "("},
        {"multi_value_separator": "\u2028"},
        {"media_info": "Nothing"},
        {"extension": "x" * 200},
    ):
        with pytest.raises(ValueError):
            checked_options(replace(old, **change), old, "ftList")


def test_native_files_use_the_order_that_the_original_expects(tmp_path):
    catalog = Catalog()
    for tag in ("Zeta", "alpha", "Mid"):
        add_custom_field_definition(
            catalog, namespace="native", tag=tag, label=tag, field_type="ftString"
        )
    values = {"Zeta": "z", "alpha": "a", "Mid": "m"}
    catalog.add(with_custom_values(Movie(title="One"), catalog.metadata, values))
    working, exported = tmp_path / "work.amc", tmp_path / "export.amc"
    save_working_catalog(catalog, working)
    reopened = load(working)
    assert [f.tag for f in custom_field_definitions(reopened.metadata)] == list(values)
    assert {f.tag: f.value for f in editable_custom_fields(reopened.get(1), reopened.metadata)} == (
        values
    )
    save_native(catalog, exported)
    native = load(exported)
    fields = editable_custom_fields(native.get(1), native.metadata)
    assert [(f.tag, f.value) for f in fields] == [("alpha", "a"), ("Mid", "m"), ("Zeta", "z")]


def test_custom_multi_values_split_like_the_original():
    assert split_parts("a (x, y), b,, c", ",") == ["a (x, y)", "b", "c"]
    assert split_parts("a (x, b", ",") == ["a (x", "b"]
    assert split_parts("Rocky (II, Alien (a, b)", ",", True) == ["Rocky (II", "Alien (a, b)"]
    options = FieldOptions(multi_values=True, multi_value_separator="/")
    assert add_part("One/Two", " three ", options) == "One/Two/three"
    assert add_part("One/Two", "TWO", options) == "One/Two"
    with pytest.raises(ValueError):
        add_part("One", "a/b", options)


@pytest.mark.parametrize(
    ("options", "value", "expected"),
    [
        ({"multi_values": True}, "Ann (x, y), Bob (II)", {"Ann (x, y)", "Bob (II)"}),
        ({"multi_values": True, "remove_parentheses": True}, "Ann (x), Bob (II)", {"Ann", "Bob"}),
        (
            {"multi_values": True, "patch_values": True},
            "Bob (II, Al (x, y)",
            {"Bob (II", "Al (x, y)"},
        ),
        ({}, "Ann, Bob", {"Ann, Bob"}),
    ],
)
def test_custom_field_options_drive_groups_and_statistics(options, value, expected):
    catalog = catalog_with(kind="ftString", values=[value], **options)
    field = find_field(catalog.metadata, "custom:Own")
    assert {row.label for row in count_by(catalog, catalog.metadata, field).rows} == expected
    groups = group_movies(catalog, catalog.metadata, field, GroupOptions())
    assert {group.name() for group in groups} == expected


@pytest.mark.parametrize("namespace", ["native", "amc_xml"])
def test_custom_list_suggestions_and_learning(tmp_path, namespace):
    catalog = catalog_with(
        namespace, choices=["b", "A"], values=["new; b"], multi_values=True,
        multi_value_separator=";", list_auto_add=True, list_sort=True,
    )  # fmt: skip
    path = tmp_path / "work.json"
    save(catalog, path)
    service = CatalogService(path)
    [field] = editable_custom_fields(service.catalog.get(1), service.catalog.metadata)
    assert list_choices([field], service.catalog, service.catalog.metadata)["Own"] == ["A", "b"]
    movie = with_custom_values(
        service.catalog.get(1), service.catalog.metadata, {"Own": "new; B; c"}
    )
    service.replace(1, movie, learn=True)
    [field] = editable_custom_fields(service.catalog.get(1), service.catalog.metadata)
    assert field.choices == ("A", "b", "c", "new")
    service.undo()
    [field] = editable_custom_fields(service.catalog.get(1), service.catalog.metadata)
    assert field.choices == ("b", "A") and field.value == "new; b"
    used = catalog_with(namespace, choices=["b"], values=["y", "x"], list_use_catalog_values=True)
    [field] = editable_custom_fields(used.get(1), used.metadata)
    assert list_choices([field], used, used.metadata)["Own"] == ["y", "x"]


def test_custom_defaults_are_stored_with_the_definition():
    catalog = catalog_with(kind="ftDate", default_value="today")
    [entry] = catalog.metadata["native"]["custom_fields"]
    assert entry["default_value"] == "Today"
    [field] = editable_custom_fields(new_movie(catalog.metadata), catalog.metadata)
    assert field.value == date.today().isoformat()
    # A default from an earlier version still works, and moves on the next change.
    catalog = catalog_with(kind="ftString")
    catalog.metadata[DEFAULTS] = {"native": {"Own": "old"}}
    [field] = custom_field_definitions(catalog.metadata)
    assert current_default(catalog.metadata, field) == "old"
    result = plan_field_change(catalog, field, tag="Own2", kind="ftText", position=1).catalog
    assert DEFAULTS not in result.metadata
    [field] = custom_field_definitions(result.metadata)
    assert (field.tag, field.options.default_value) == ("Own2", "old")


def test_virtual_field_shows_a_template_and_loses_stored_values():
    catalog = catalog_with(kind="ftString", values=["shelf 3"])
    add_custom_field_definition(
        catalog, namespace="native", tag="Both", label="Both", field_type="ftVirtual"
    )
    field = custom_field_definitions(catalog.metadata)[1]
    template = "[OriginalTitle] [own] [Nothing] [Both] [Year]"
    update_custom_field_definition(
        catalog.metadata,
        field,
        label="Both",
        choices=None,
        options=replace(field.options, default_value=template),
    )
    movie = replace(catalog.get(1), original_title="T", year=1999)
    shown = {item.tag: item.value for item in shown_custom_fields(movie, catalog.metadata)}
    assert shown["Both"] == "T shelf 3 [Nothing] [Both] 1999"
    assert "Both" not in {f.tag for f in editable_custom_fields(movie, catalog.metadata)}
    field = custom_field_definitions(catalog.metadata)[0]
    plan = plan_field_change(catalog, field, tag="Own", kind="ftVirtual", position=1)
    assert plan.lost == plan.populated == 1
    assert catalog.get(1).extras["Own"] == "shelf 3"


@pytest.mark.parametrize("excluded", [False, True])
def test_scripts_cannot_change_an_excluded_custom_field(tmp_path, excluded):
    from amc.script_runtime import preview_catalog_script

    catalog = catalog_with(kind="ftString", values=["a"], excluded_in_scripts=excluded)
    script = tmp_path / "own.ifs"
    script.write_text("begin SetCustomField('Own', 'b'); end.", encoding="utf-8")
    proposal = preview_catalog_script(script, catalog.get(1), metadata=catalog.metadata)
    assert [change.field for change in proposal.changes] == (
        [] if excluded else ["custom_fields.Own"]
    )
    path = tmp_path / "work.json"
    save(catalog, path)
    service = CatalogService(path)
    movie = with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Own": "b"})
    if excluded:
        with pytest.raises(ValueError, match="locked"):
            service.apply_script_movies([movie])
    else:
        service.apply_script_movies([movie])


def test_custom_columns_in_saved_maps():
    from amc.export_settings import make_map

    assert make_map("a", {"Place": "custom:Shelf"}).columns == (("Place", "custom:Shelf"),)
    for target in ("custom:", "custom:a b", "nothing"):
        with pytest.raises(ValueError):
            make_map("a", {"Place": target})
