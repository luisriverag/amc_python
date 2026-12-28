"""Check request-local rendering work without relying on machine speed."""

from amc import web, web_html
from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie


def test_catalog_computes_each_movie_revision_once_per_render(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "sample.json")
    service.catalog = Catalog([Movie(number=2, title="B"), Movie(number=1, title="A")])
    calls = []
    digest = web.movie_revision

    def counted(movie):
        calls.append(movie.number)
        return digest(movie)

    monkeypatch.setattr(web, "movie_revision", counted)
    page = web.render_catalog(service, csrf="editor")
    assert sorted(calls) == [1, 2]
    first = digest(service.catalog.get(1))
    assert f"data-drop-revision='{first}'" in page
    assert page.index("id='movie-1'") < page.index("id='movie-2'")
    assert [movie.number for movie in service.catalog] == [2, 1]

    service.catalog.get(1).title = "Changed"
    changed = web.render_catalog(service, csrf="editor", descending=True)
    assert sorted(calls) == [1, 1, 2, 2]
    assert changed.index("id='movie-2'") < changed.index("id='movie-1'")
    assert first not in changed
    assert digest(service.catalog.get(1)) in changed


def test_remove_all_translation_markers_without_touching_unicode():
    text = "🎬 é 清 \ufdcf\ufdd0\ufdd1\ufdd2\ufdd3\ufdd4"
    assert web_html.plain(text) == "🎬 é 清 \ufdcf\ufdd4"
    with web_html.marked():
        assert web_html.plain(web_html.raw(web_html.escape(text))) == web_html.plain(text)
