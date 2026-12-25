"""Imports into and from a catalog that has permanent movie identities."""

from pathlib import Path

import pytest
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.field_definitions import plan_definitions, read_definitions
from amc.identity import KEY
from amc.import_pictures import ImportPictures
from amc.import_plan import ImportPlan
from amc.model import Movie
from amc.storage import load, save


def store(path: Path, titles: str, *, identities: bool = True, start: int = 1) -> Path:
    fields = {"native": {"custom_fields": [{"tag": "Shelf", "name": "Shelf"}]}}
    movies = [Movie(number=n, title=title) for n, title in enumerate(titles, start)]
    catalog = Catalog(movies, metadata=fields)
    if identities:
        catalog.enable_identities()
    save(catalog, path)
    return path


@pytest.mark.parametrize("pictures", ["", "store"])
@pytest.mark.parametrize("mode", ["renumber", "skip", "replace", "update", "update_add"])
def test_part_of_a_catalog_with_identities_can_be_imported(tmp_path, mode, pictures):
    service = CatalogService(store(tmp_path / "home.json", "ABC"))
    before = {movie.title: service.catalog.movie_id(movie.number) for movie in service.catalog}
    incoming = service.prepare_import(store(tmp_path / "other.json", "BCD", start=5))
    plan = ImportPlan(mode=mode, match="title_year", rows=frozenset({0, 2}))
    service.import_with_pictures(incoming, plan, ImportPictures(pictures))
    saved = load(service.path)
    titles = [movie.title for movie in saved]
    assert titles == list({"renumber": "ABCBD", "update": "ABC"}.get(mode, "ABCD"))
    # Movies keep their identity, and new ones get their own.
    assert all(saved.movie_id(n) == before["ABC"[n - 1]] for n in (1, 2, 3))
    assert len({saved.movie_id(movie.number) for movie in saved}) == len(saved)


def test_identities_still_need_a_catalog_that_has_them(tmp_path):
    service = CatalogService(store(tmp_path / "home.json", "A", identities=False))
    incoming = service.prepare_import(store(tmp_path / "other.json", "BC"))
    with pytest.raises(ValueError, match="Enable movie identities"):
        service.apply_import(incoming, ImportPlan(rows=frozenset({0})))


def test_field_definitions_can_be_imported_with_identities(tmp_path):
    path = store(tmp_path / "home.json", "ABC")
    other = tmp_path / "other.json"
    save(Catalog(metadata={"native": {"custom_fields": [{"tag": "Mood", "name": "Mood"}]}}), other)
    current = load(path)
    plan = plan_definitions(current, read_definitions(other), path)
    assert [row.tag for row in plan.changes] == ["Shelf", "Mood"]
    assert plan.catalog.metadata[KEY] == current.metadata[KEY]


def test_web_media_import_with_identities(tmp_path):
    service = CatalogService(store(tmp_path / "home.json", "ABC"))
    films = tmp_path / "films"
    films.mkdir()
    (films / "Heat.mkv").write_bytes(b"x")
    with editor_server(service, media_root=films) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "folder": ".", "extraction": "skip"}
        status, _, page = request("/manage/media", cookie=cookie, form=form)
        assert status == 200
        form = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
    saved = load(service.path)
    assert [movie.title for movie in saved] == ["A", "B", "C", "Heat"]
    assert saved.movie_id(4)
