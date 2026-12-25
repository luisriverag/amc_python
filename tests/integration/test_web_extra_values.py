"""The web page with the extra values of a movie."""

from test_access_table import READER, sign_in, web_server

from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save


def _path(tmp_path):
    movies = [
        Movie(1, title="Rain", extras={"Tag <line>": "<b>Wet</b>", "Price": "3"}),
        Movie(2, title="Sun", extras={"Price": "4"}),
    ]
    save(Catalog(movies), tmp_path / "movies.json")
    return tmp_path / "movies.json"


def _field(page, name):
    return page.split(f"name='{name}' value='")[1].split("'")[0]


def test_editors_read_values_and_make_a_field(tmp_path):
    path = _path(tmp_path)
    with web_server(path) as (_state, request):
        cookie = sign_in(request)
        page = request("/edit/1", cookie=cookie)[2].decode()
        assert "/edit/1/extra-values" in page
        page = request("/edit/1/extra-values", cookie=cookie)[2].decode()
        assert "&lt;b&gt;Wet&lt;/b&gt;" in page and "<b>Wet" not in page
        form = {
            "csrf": _field(page, "csrf"),
            "revision": _field(page, "revision"),
            "name": "Price",
            "tag": "Price",
            "label": "Price",
            "type": "Date",
        }
        status, _, body = request("/edit/1/extra-values", form=form, cookie=cookie)
        assert status == 422 and b"does not fit" in body
        form["type"] = "nonsense"
        assert request("/edit/1/extra-values", form=form, cookie=cookie)[0] == 422
        form["type"] = "Integer"
        stale = {**form, "revision": "0" * 64}
        assert request("/edit/1/extra-values", form=stale, cookie=cookie)[0] == 422
        status, headers, _ = request("/edit/1/extra-values", form=form, cookie=cookie)
        assert status == 303 and headers["Location"] == "/edit/1/extra-values"
        fields = load(path).metadata["amc_xml"]["custom_fields"]
        assert [item["tag"] for item in fields] == ["Price"]
        page = request("/edit/1", cookie=cookie)[2].decode()
        assert "<legend>Custom fields</legend>" in page
        request("/manage/undo", form={"csrf": form["csrf"]}, cookie=cookie)
        assert load(path).get(2).extras == {"Price": "4"}


def test_only_editors_see_the_page_and_its_language_follows(tmp_path):
    with web_server(_path(tmp_path)) as (_state, request):
        assert request("/edit/1/extra-values")[0] in (303, 401, 403)
        reader = sign_in(request, READER)
        assert request("/edit/1/extra-values", cookie=reader)[0] in (303, 403)
        assert b"Tag &lt;line" not in request("/movie/1", cookie=reader)[2]
        editor = sign_in(request)
        page = request("/edit/1/extra-values", cookie=editor, Accept_Language="es")[2].decode()
        assert "Valores extra" in page and "Crear un campo personalizado" in page
        page = request("/edit/2/extra-values", cookie=editor)[2].decode()
        assert "Price" in page
