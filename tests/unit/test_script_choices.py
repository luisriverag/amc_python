"""Leaving out changes of a script preview keeps the catalog values."""

import base64

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.script_choices import keep_choices, keep_previews, script_choices
from amc.script_runtime import ScriptSession, preview_catalog_script
from amc.storage import load, save
from amc.supplementary import paste_extras

XML_FIELDS = (
    "<CustomFieldsProperties><CustomField Tag='shelf' Type='ftString'/>"
    "<CustomField Tag='box' Type='ftString'/></CustomFieldsProperties>"
)


@pytest.fixture
def staged(tmp_path):
    """Return a movie, its catalog metadata and a preview with every kind of change."""
    metadata = {"amc_xml": {"properties_xml": XML_FIELDS}}
    movie = paste_extras(Movie(1, title="One", director="Before"), [{"title": "Old"}], xml=False)
    script = tmp_path / "all.ifs"
    script.write_text(
        "begin SetField(fieldDirector, 'After'); SetField(fieldYear, '1999'); "
        "SetField(fieldNumber, '7'); SetExtraField(0, extraFieldTitle, 'New'); end.",
        encoding="utf-8",
    )
    return movie, metadata, preview_catalog_script(script, movie, metadata=metadata)


def test_every_subset_keeps_what_was_not_chosen(staged):
    movie, metadata, preview = staged
    choices = script_choices(preview)
    names = [choice.label for choice in choices]
    extra = "Extra 1 “Old”: Title"
    assert sorted(names) == ["Director", extra, "Number", "Year"]
    before, after = movie.to_dict(), preview.movie.to_dict()
    for mask in range(1, 1 << len(choices)):
        chosen = {index for index in range(len(choices)) if mask >> index & 1}
        result = keep_choices(movie, preview, chosen, metadata)
        assert result is not None
        kept = {names[index] for index in chosen}
        values = result.movie.to_dict()
        for key in before:
            name = extra if key == "extras" else key.title()
            source = after if name in kept else before
            assert values[key] == source[key], (key, kept)
        assert result.number == (7 if "Number" in kept else None)
        assert len(result.changes) == len(chosen)
    assert keep_choices(movie, preview, (), metadata) is None
    with pytest.raises(ValueError, match="not in the preview"):
        keep_choices(movie, preview, {len(choices)}, metadata)


def test_removed_picture_is_one_choice_and_shows_no_raw_data(tmp_path):
    data = base64.b64encode(b"x" * 4000).decode()
    movie = Movie(1, title="One", picture="a.png", extras={"native_picture_base64": data})
    script = tmp_path / "picture.ifs"
    script.write_text("begin RemovePicture; SetField(fieldYear, '1999'); end.", encoding="utf-8")
    preview = preview_catalog_script(script, movie)
    choices = script_choices(preview)
    (picture,) = [choice for choice in choices if choice.label == "Picture"]
    assert len(picture.fields) == 2 and "a.png" in picture.before
    assert "Stored picture, 3 KB" in picture.before and data[:50] not in picture.before
    result = keep_choices(movie, preview, {1 - choices.index(picture)}, {})
    assert result is not None and result.movie.year == 1999
    assert (result.movie.picture, result.movie.extras) == (movie.picture, movie.extras)
    result = keep_choices(movie, preview, {choices.index(picture)}, {})
    assert result is not None and result.movie.year is None
    assert not result.movie.picture and "native_picture_base64" not in result.movie.extras


def test_custom_fields_are_kept_one_by_one(tmp_path):
    from amc.custom_fields import editable_custom_fields

    path = tmp_path / "movies.xml"
    path.write_text(
        "<AntMovieCatalog Format='42'><Catalog><Properties/>" + XML_FIELDS + "<Contents>"
        "<Movie Number='1' OriginalTitle='One'><CustomFields shelf='A' box='B'/></Movie>"
        "</Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    catalog = load(path)
    script = tmp_path / "custom.ifs"
    script.write_text(
        "begin SetCustomField('shelf', 'C'); SetCustomField('box', 'D'); end.", encoding="utf-8"
    )
    movie = catalog.get(1)
    preview = preview_catalog_script(script, movie, metadata=catalog.metadata)
    labels = [choice.label for choice in script_choices(preview)]
    assert sorted(labels) == ["box", "shelf"]
    result = keep_choices(movie, preview, {labels.index("box")}, catalog.metadata)
    assert result is not None
    values = {f.tag: f.value for f in editable_custom_fields(result.movie, catalog.metadata)}
    assert values == {"shelf": "A", "box": "D"}


def test_locks_renumbering_and_undo_with_choices(tmp_path):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(1, title="One"), Movie(2, title="Two"), Movie(3, title="Three")]), path)
    service = CatalogService(path)
    script = tmp_path / "swap.ifs"
    script.write_text(
        "var seen: integer; begin seen := seen + 1; SetField(fieldNumber, IntToStr(4 - seen)); "
        "SetField(fieldDirector, 'New'); end.",
        encoding="utf-8",
    )
    session = ScriptSession()
    previews = [
        preview_catalog_script(script, service.catalog.get(n), session=session) for n in (1, 2, 3)
    ]
    labels = [choice.label for choice in script_choices(previews[0])]
    number, director = labels.index("Number"), labels.index("Director")

    def apply(chosen):
        kept = keep_previews(service.catalog.get, previews, chosen, service.catalog.metadata)
        service.apply_script_movies(
            [p.movie for p in kept], numbers=ScriptSession.new_numbers(kept)
        )

    before = path.read_bytes()
    with pytest.raises(ValueError, match="at least one"):
        apply({})
    # Movie 3 stays, so its number is not free.
    with pytest.raises(ValueError, match="same number"):
        apply({1: {number}})
    assert path.read_bytes() == before
    apply({1: {number, director}, 3: {number}})
    assert [(m.number, m.title, m.director) for m in load(path)] == [
        (3, "One", "New"),
        (2, "Two", ""),
        (1, "Three", ""),
    ]
    service.undo()
    assert [(m.number, m.title, m.director) for m in load(path)] == [
        (1, "One", ""),
        (2, "Two", ""),
        (3, "Three", ""),
    ]
    service.set_script_locks(["director"])
    with pytest.raises(ValueError, match="locked field"):
        apply({2: {director}})
    # Without the locked field, the rest of the same preview can be saved.
    apply({1: {number}, 3: {number}})
    assert [m.title for m in load(path)] == ["One", "Two", "Three"]
    assert load(path).get(3).title == "One"
