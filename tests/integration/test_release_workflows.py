from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.custom_fields import custom_field_definitions, editable_custom_fields
from amc.identity import activity
from amc.model import Movie
from amc.presentation import group_movies
from amc.schema_review import plan_field_change


@pytest.mark.parametrize(
    ("extension", "namespace"), [(".json", "native"), (".json", "amc_xml"), (".amc", "native")]
)
def test_schema_review(tmp_path, extension, namespace):
    service = CatalogService(tmp_path / ("movies" + extension))
    service.add(Movie(number=1, title="First"))
    for name in ("Code", "Detail"):
        service.add_custom_field_definition(
            namespace=namespace, tag=name, label=name, field_type="ftString"
        )

    def plan(**changes):
        source = service.catalog
        return plan_field_change(source, custom_field_definitions(source.metadata)[0], **changes)

    initial = plan(tag="Code", kind="ftString", position=1, fill="42")
    assert initial.filled == 1
    service.replace_catalog(initial.catalog)
    with pytest.raises(ValueError, match="Movie 1"):
        plan(tag="Code", kind="ftBoolean", position=2)
    with pytest.raises(ValueError, match="already exists"):
        plan(tag="Detail", kind="ftString", position=2)
    changed = plan(tag="IDCode", kind="ftInteger", position=2)
    assert changed.populated == 1
    assert custom_field_definitions(service.catalog.metadata)[0].tag == "Code"
    service.replace_catalog(changed.catalog)

    def values():
        catalog = CatalogService(service.path).catalog
        return [(f.tag, f.value) for f in editable_custom_fields(catalog.get(1), catalog.metadata)]

    assert values() == [("Detail", ""), ("IDCode", "42")]
    backup = service.path.parent / ".amc-backups" / service.path.name / ("before-batch" + extension)
    assert custom_field_definitions(CatalogService(backup).catalog.metadata)[0].tag == "Code"
    removed = plan_field_change(
        service.catalog,
        custom_field_definitions(service.catalog.metadata)[1],
        tag="IDCode",
        kind="ftInteger",
        position=2,
        remove=True,
    )
    service.replace_catalog(removed.catalog)
    assert values() == [("Detail", "")]
    service.undo()
    assert values() == [("Detail", ""), ("IDCode", "42")]


@pytest.mark.parametrize("extension", [".json", ".amc"])
def test_script_source_history(tmp_path, extension):
    service = CatalogService(tmp_path / ("movies" + extension))
    service.add(Movie(number=1, title="First"))
    service.enable_identities()
    service.apply_script_movies(
        [replace(service.catalog.get(1), director="A")],
        script_name="Test.ifs",
        source_hash="a" * 64,
    )

    def sources(number):
        return activity(CatalogService(service.path).catalog.metadata, number)["script_sources"]

    assert set(sources(1)) == {"director"}
    service.renumber(5)
    assert sources(5)["director"]["script"] == "Test.ifs"
    service.replace(5, replace(service.catalog.get(5), director="B"))
    assert sources(5)["director"]["edited"]
    service.undo()
    assert "edited" not in sources(5)["director"]


def test_grouping_separators():
    movie = Movie(number=1, actors="Doe, Jane; Sam; Sam", category="A;B,C;")
    assert group_movies([movie], "Actors") == {"Doe, Jane": [movie], "Sam": [movie]}
    assert list(group_movies([movie], "Category")) == ["A", "B", "C"]
