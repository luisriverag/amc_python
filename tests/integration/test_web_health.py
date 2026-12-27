import pytest
from test_web_editor import _png, editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.mark.parametrize("action", ["link", "upload", "clear"])
def test_health_repairs_broken_link(tmp_path, action):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", picture="missing.png"))
    image = _png("red")
    (tmp_path / "poster.png").write_bytes(image)
    path = "/manage/health"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, _, page = request(path, cookie=cookie)
        assert status == 200 and b"missing.png" in page and b"multipart/form-data" in page
        form = {
            "csrf": csrf,
            "catalog_revision": field(page, "catalog_revision"),
            "repair_number": "1",
        }
        files = None
        if action == "link":
            form["new_picture"] = "poster.png"
        elif action == "upload":
            files = {"picture": ("poster.png", image)}
        else:
            form["clear_picture"] = "1"
        status, headers, _ = request(path, cookie=cookie, form=form, files=files)
        assert status == 303 and headers["Location"] == path
        assert b"No issues found" in request(path, cookie=cookie)[2]
        if action != "clear":
            assert request("/poster/1", cookie=cookie)[2] == image
        assert request(path, cookie=cookie, form=form, files=files)[0] == 422
    movie = load(service.path).get(1)
    if action == "upload":
        assert movie.extras["native_picture_base64"]
    else:
        assert movie.picture == ("poster.png" if action == "link" else "")


def test_health_rejects_unusable_replacements(tmp_path):
    service = CatalogService(tmp_path / "catalog" / "movies.json")
    service.path.parent.mkdir(exist_ok=True)
    service.add(Movie(title="Original", picture="missing.png"))
    (tmp_path / "outside.png").write_bytes(_png("red"))
    (service.path.parent / "invalid.png").write_bytes(b"invalid")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        for link in ("../outside.png", "invalid.png", "absent.png"):
            form = {"csrf": csrf, "repair_number": "1", "new_picture": link}
            assert request("/manage/health", cookie=cookie, form=form)[0] == 422
    assert load(service.path).get(1).picture == "missing.png"
