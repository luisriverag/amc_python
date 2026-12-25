from datetime import date

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.new_records import apply_extra_defaults, defaults_from_form
from amc.schema_review import new_movie
from amc.supplementary import new_supplementary_row


@pytest.mark.parametrize("extension", ["amc", "json"])
def test_defaults_are_stored_undone_and_applied_to_new_records(tmp_path, extension):
    service = CatalogService(tmp_path / f"movies.{extension}")
    form = {
        "category": " Drama ",
        "media_count": "2",
        "framerate": "25",
        "date_today": "1",
        "checked": "1",
        "extra_tag": "clip",
        "extra_checked": "1",
        "csrf": "ignored",
    }
    service.set_new_record_defaults(form)
    service.reload()
    metadata = service.catalog.metadata
    movie = new_movie(metadata)
    assert (movie.category, movie.media_count, movie.framerate) == ("Drama", 2, 25.0)
    assert movie.checked and movie.date == date.today().isoformat()
    row = apply_extra_defaults(new_supplementary_row(movie, xml=False), metadata)
    assert row.tag == "clip" and row.checked and row.category == ""

    # Imports and other batch additions keep their own values.
    assert service.add_many([Movie(title="Imported")])[0].category == ""
    service.set_new_record_defaults({})
    assert new_movie(service.catalog.metadata) == Movie()
    service.undo()
    assert new_movie(service.catalog.metadata).category == "Drama"


@pytest.mark.parametrize(
    "form",
    [{"media_count": "x"}, {"framerate": "nan"}, {"media_count": "-1"}, {"comments": "x" * 5000}],
)
def test_invalid_defaults_are_refused(form):
    with pytest.raises(ValueError):
        defaults_from_form(form)


def test_damaged_defaults_are_reported():
    with pytest.raises(ValueError):
        new_movie({"amc_python_new_records": []})


def test_default_pictures_and_the_color_tag_are_used(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    (tmp_path / "blank.png").write_bytes(b"picture")
    form = {"picture": "blank.png", "extra_picture": "blank.png", "color_tag": "3"}
    service.set_new_record_defaults(form)
    service.reload()
    metadata = service.catalog.metadata
    movie = new_movie(metadata, service.path)
    assert (movie.picture, movie.color_tag) == ("blank.png", 3)
    row = new_supplementary_row(movie, xml=False)
    assert apply_extra_defaults(row, metadata, service.path).picture == "blank.png"
    # A picture that is gone is left out.
    (tmp_path / "blank.png").unlink()
    assert new_movie(metadata, service.path) == Movie(color_tag=3)
    assert apply_extra_defaults(row, metadata, service.path).picture == ""


@pytest.mark.parametrize("tag", ["13", "red", "-1", "9" * 5000])
def test_an_unknown_default_color_tag_is_refused(tag):
    with pytest.raises(ValueError, match="color tags"):
        defaults_from_form({"color_tag": tag})
