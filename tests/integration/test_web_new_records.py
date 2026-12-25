"""Default pictures and flags of new movies, and file details, in the web app."""

from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.supplementary import supplementary_rows


def test_new_movies_start_with_the_default_picture_flag_and_color(tmp_path):
    folder = tmp_path / "catalog"
    folder.mkdir()
    (folder / "blank.png").write_bytes(b"picture")
    (tmp_path / "secret.png").write_bytes(b"picture")
    service = CatalogService(folder / "movies.json")
    service.add(Movie(title="One"))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def send(path, **values):
            if path == "/manage/defaults":
                values["revision"] = field(request(path, cookie=cookie)[2], "revision")
            return request(path, cookie=cookie, form={"csrf": csrf, **values})

        for bad in ("../secret.png", str(tmp_path / "secret.png"), "gone.png"):
            assert send("/manage/defaults", picture=bad)[0] == 422
            assert send("/manage/defaults", extra_picture=bad)[0] == 422
        assert send("/manage/defaults", color_tag="99")[0] == 422
        values = {"picture": "blank.png", "extra_picture": "blank.png", "color_tag": "4"}
        assert send("/manage/defaults", checked="1", **values)[0] == 303
        page = request("/manage/defaults", cookie=cookie)[2]
        assert b"value='blank.png'" in page and b"<option value='4' selected>" in page

        form = request("/edit/new", cookie=cookie)[2]
        assert b"<select name='color_tag'>" in form
        assert b"<option value='4' selected>Lime</option>" in form
        assert send("/edit/new", title="Two", color_tag="4")[0] == 303
        movie = load(service.path).get(2)
        assert (movie.picture, movie.checked, movie.color_tag) == ("blank.png", True, 4)

        assert b"value='blank.png'" in request("/edit/1/extras", cookie=cookie)[2]
        assert not supplementary_rows(load(service.path).get(1))

        # A default picture that is gone does not stop anybody from adding a movie.
        (folder / "blank.png").unlink()
        assert send("/edit/new", title="Three")[0] == 303
        assert load(service.path).get(3).picture == ""


def test_catalog_properties_show_the_file_without_its_folder(tmp_path):
    service = CatalogService(tmp_path / "movies & more.json")
    service.add(Movie(title="One"))
    with editor_server(service) as request:
        assert request("/manage/properties")[0] == 403
        cookie, _ = login(request)
        page = request("/manage/properties", cookie=cookie)[2].decode()
        size = f"{service.path.stat().st_size:,}"
        assert "<dd>movies &amp; more.json</dd>" in page and f"<dd>{size}</dd>" in page
        assert "<dt>Format</dt><dd>JSON</dd>" in page
        assert str(tmp_path) not in page
