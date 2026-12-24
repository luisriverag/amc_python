"""Export, import and clear custom field definitions."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from amc.catalog import Catalog
from amc.custom_fields import (
    add_custom_field_definition,
    custom_field_definitions,
    editable_custom_fields,
    update_custom_field_definition,
    with_custom_values,
)
from amc.field_definitions import (
    export_definitions,
    plan_clear,
    plan_definitions,
    read_definitions,
)
from amc.model import Movie
from amc.schema_review import DEFAULTS
from amc.storage import load, save, save_xml

FIXTURES = Path(__file__).parents[1] / "fixtures"
SAMPLE = FIXTURES / "native-sample-catalog" / "Sample_4.2.0.amc"
NAMESPACES = ("native", "amc_xml")


def build(namespace, *fields, **values):
    """Return a catalog with (tag, type, options) fields and one movie."""
    catalog = Catalog()
    for tag, kind, options in fields:
        add_custom_field_definition(
            catalog, namespace=namespace, tag=tag, label=tag, field_type=kind
        )
        field = custom_field_definitions(catalog.metadata)[-1]
        update_custom_field_definition(
            catalog.metadata,
            field,
            label=tag,
            choices=("a", "b") if kind == "ftList" else None,
            options=replace(field.options, **options),
        )
    catalog.add(with_custom_values(Movie(title="One"), catalog.metadata, values))
    return catalog


def described(catalog):
    return [
        (item.tag, item.label, item.kind, item.choices or (), item.options)
        for item in custom_field_definitions(catalog.metadata)
    ]


def values_of(catalog, number=1):
    fields = editable_custom_fields(catalog.get(number), catalog.metadata)
    return {item.tag: item.value for item in fields}


def test_exported_definitions_have_the_original_layout(tmp_path):
    catalog = load(SAMPLE)
    target = tmp_path / "CustomFields.xml"
    assert export_definitions(catalog, target) == len(custom_field_definitions(catalog.metadata))
    data = target.read_bytes()
    assert b"windows-1252" in data[:80]
    root = ET.fromstring(data)
    assert root.tag == "AntMovieCatalog" and root.find("Catalog/Contents") is None
    fields = root.findall("Catalog/CustomFieldsProperties/CustomField")
    listed = next(item for item in fields if item.get("Tag") == "ListCustomField")
    assert listed.get("Type") == "ftList" and listed.get("ListAutoAdd") == "True"
    assert listed.findall("ListValue")
    # The file holds no personal data from the catalog.
    assert "Owner" not in root.find("Catalog/Properties").attrib
    assert described(read_definitions(target)) == described(catalog)
    assert described(read_definitions(SAMPLE)) == described(catalog)


@pytest.mark.parametrize("namespace", NAMESPACES)
def test_definition_import_replaces_adds_and_keeps(namespace, tmp_path):
    current = build(
        namespace,
        ("Shelf", "ftString", {}),
        ("Kept", "ftString", {"extension": "kg"}),
        ("Score", "ftString", {}),
        Shelf="A1",
        Kept="k",
        Score="7,5",
    )
    incoming = build(
        "amc_xml",
        ("shelf", "ftInteger", {"media_info": "Length"}),
        ("Score", "ftReal2", {}),
        ("New", "ftList", {"list_sort": True, "multi_values": True}),
    )
    before = described(current), current.get(1).to_dict()
    path = tmp_path / "work.json"
    plan = plan_definitions(current, incoming, path)
    assert before == (described(current), current.get(1).to_dict())
    rows = {change.tag: change for change in plan.changes}
    assert {tag: row.action for tag, row in rows.items()} == {
        "Shelf": "Change",
        "Kept": "Keep",
        "Score": "Change",
        "New": "Add",
    }
    assert rows["Shelf"].lost == plan.lost == 1 and rows["Shelf"].examples == ("Movie 1: A1",)
    assert rows["Score"].converted == 1 and rows["Kept"].values == 1
    save(plan.catalog, path)
    result = load(path)
    assert values_of(result) == {"Shelf": "", "Kept": "k", "Score": "7.50", "New": ""}
    fields = {item.tag: item for item in custom_field_definitions(result.metadata)}
    assert fields["New"].choices == ("a", "b") and fields["New"].options.multi_values
    assert fields["Shelf"].options.media_info == "Length"
    again = plan_definitions(result, incoming, path)
    assert not again.changed and not again.lost


def test_definition_import_into_a_catalog_without_fields(tmp_path):
    source = load(SAMPLE)
    for name, namespace in (("a.amc", "native"), ("a.json", "amc_xml")):
        catalog = Catalog([Movie(title="One")])
        plan = plan_definitions(catalog, source, tmp_path / name)
        assert {change.action for change in plan.changes} == {"Add"}
        assert described(plan.catalog) == described(source)
        assert set(plan.catalog.metadata) == {namespace}
        save(plan.catalog, tmp_path / name)
        assert {f[0] for f in described(load(tmp_path / name))} == {f[0] for f in described(source)}


def test_definition_import_renames_reserved_tags_and_refuses_unclear_data(tmp_path):
    incoming = Catalog(
        metadata={"amc_xml": {"custom_fields": [{"tag": "Director", "field_type": "ftOdd"}]}}
    )
    plan = plan_definitions(Catalog(), incoming, tmp_path / "a.json")
    assert [(f[0], f[2]) for f in described(plan.catalog)] == [("__Director", "ftString")]
    path = tmp_path / "a.json"
    for definitions in (
        [{"tag": "bad tag"}],
        [{"tag": "Same"}, {"tag": "same"}],
    ):
        broken = Catalog(metadata={"amc_xml": {"custom_fields": definitions}})
        with pytest.raises(ValueError):
            plan_definitions(Catalog(), broken, path)
    hidden = Catalog([Movie(title="One", extras={"Shelf": "x"})])
    with pytest.raises(ValueError, match="already stores data"):
        plan_definitions(hidden, build("amc_xml", ("Shelf", "ftString", {})), path)
    misaligned = build("native", ("Shelf", "ftString", {}), Shelf="x")
    misaligned.get(1).extras["native_custom_values"][0]["tag"] = "Other"
    with pytest.raises(ValueError, match="misaligned"):
        plan_definitions(misaligned, incoming, path)


def test_definition_files_are_checked(tmp_path):
    with pytest.raises(ValueError, match="no custom fields"):
        export_definitions(Catalog(), tmp_path / "a.xml")
    catalog = build("native", ("Shelf", "ftString", {}))
    with pytest.raises(ValueError, match="xml"):
        export_definitions(catalog, tmp_path / "a.csv")
    save_xml(Catalog([Movie(title="One")]), tmp_path / "plain.xml")
    with pytest.raises(ValueError, match="no custom field definitions"):
        read_definitions(tmp_path / "plain.xml")
    with pytest.raises(ValueError, match="Choose"):
        read_definitions(tmp_path / "plain.csv")
    # Names outside the original's code page need UTF-8.
    [field] = custom_field_definitions(catalog.metadata)
    update_custom_field_definition(catalog.metadata, field, label="棚", choices=None)
    export_definitions(catalog, tmp_path / "wide.xml")
    assert described(read_definitions(tmp_path / "wide.xml"))[0][1] == "棚"


@pytest.mark.parametrize("namespace", NAMESPACES)
def test_clear_removes_definitions_values_defaults_and_locks(namespace):
    catalog = build(namespace, ("Shelf", "ftString", {}), ("Row", "ftList", {}), Shelf="A1")
    catalog.metadata[DEFAULTS] = {namespace: {"Shelf": "x"}}
    catalog.metadata["script_field_locks"] = ["title", "custom_fields.Shelf"]
    catalog.get(1).extras["media_path"] = "/m.mkv"
    plan = plan_clear(catalog)
    assert [(c.action, c.tag, c.lost) for c in plan.changes] == [
        ("Remove", "Shelf", 1),
        ("Remove", "Row", 0),
    ]
    assert plan.lost == 1 and values_of(catalog)["Shelf"] == "A1"
    assert not custom_field_definitions(plan.catalog.metadata)
    assert plan.catalog.get(1).extras == {"media_path": "/m.mkv"}
    assert plan.catalog.metadata["script_field_locks"] == ["title"]
    assert DEFAULTS not in plan.catalog.metadata
    with pytest.raises(ValueError):
        plan_clear(plan.catalog)


@pytest.mark.parametrize("target", ["new.amc", "new.json"])
@pytest.mark.parametrize("source", ["old.amc", "old.xml", "old.json", "fields.xml"])
def test_new_catalogs_copy_every_custom_field_option(tmp_path, source, target):
    from amc.application import CatalogService
    from amc.field_options import FieldOptions
    from amc.new_catalogs import with_fields_of
    from amc.storage import save, save_native, save_xml

    wanted = FieldOptions(
        multi_values=True,
        multi_value_separator="/",
        remove_parentheses=True,
        media_info="NameExt",
        extension="cm",
        default_value="a/b",
        excluded_in_scripts=True,
        list_sort=True,
    )
    path = tmp_path / source
    service = CatalogService(tmp_path / "start.json")
    service.add_custom_field_definition(
        namespace="amc_xml" if source == "old.xml" else "native",
        tag="Own",
        label="Own",
        field_type="ftList",
    )
    first = custom_field_definitions(service.catalog.metadata)[0]
    service.edit_custom_field_definition(first, label="Own", choices=("x", "é"), options=wanted)
    if source == "fields.xml":
        export_definitions(service.catalog, path)
    else:
        {".amc": save_native, ".json": save, ".xml": save_xml}[path.suffix](service.catalog, path)
    new = CatalogService(tmp_path / target)
    new.catalog = with_fields_of(path, new.path)
    new.save()
    stored = custom_field_definitions(load(new.path).metadata)
    assert [(item.tag, item.kind, item.choices) for item in stored] == [
        ("Own", "ftList", ("x", "é"))
    ]
    assert stored[0].options == wanted
