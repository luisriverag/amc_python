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


def test_repair_links_review_and_apply(tmp_path):
    from test_access_table import sign_in, web_server

    catalog = tmp_path / "collection"
    catalog.mkdir()
    service = CatalogService(catalog / "movies.json")
    service.add_many(
        [
            Movie(title=name, picture=f"old/{name}.png")
            for name in ("Red", "Blue", "Two", "Broken", "Moved")
        ]
    )
    folder = tmp_path / "covers"
    nested = folder / "posters"
    nested.mkdir(parents=True)
    red = nested / "RED.png"
    red.write_bytes(_png("red"))
    (folder / "Blue.png").write_bytes(_png("blue"))
    (folder / "Broken.png").write_bytes(b"not an image")
    (nested / "two.png").write_bytes(_png("green"))
    (folder / "TWO.png").write_bytes(_png("red"))
    (catalog / "archive").mkdir()
    (catalog / "archive" / "Moved.png").write_bytes(_png("red"))
    path = "/manage/health"
    with web_server(service.path, picture_folders=(folder,)) as (_, request):
        cookie = sign_in(request)
        page = request(path, cookie=cookie)[2]
        csrf = field(page, "csrf")
        form = {
            "csrf": csrf,
            "catalog_revision": field(page, "catalog_revision"),
            "action": "preview_links",
        }
        assert b"Preview repairs" in page
        for bad in ("..", "/etc", r"C:\movie", r"\\share\posters"):
            assert request(path, cookie=cookie, form={**form, "repair_folder": bad})[0] == 422
        local = request(path, cookie=cookie, form=form)[2]
        assert b"link_5" in local
        status, _, page = request(path, cookie=cookie, form={**form, "repair_root": "1"})
        assert status == 200 and b"link_1" in page and b"link_2" in page
        assert b"link_3" not in page and b"link_4" not in page
        assert b"Ambiguous: 1" in page and b"Unreadable: 1" in page
        apply = {
            "csrf": csrf,
            "action": "apply_links",
            "preview": field(page, "preview"),
            "link_1": "1",
        }
        thumbnail = f"{path}?preview={apply['preview']}&thumbnail=1"
        assert request(thumbnail)[0] == 403
        assert request(thumbnail, cookie=sign_in(request))[0] == 404
        status, headers, image = request(thumbnail, cookie=cookie)
        assert status == 200 and image.startswith(b"\xff\xd8")
        assert headers["Cache-Control"] == "no-store"
        red.write_bytes(_png("black"))
        assert request(thumbnail, cookie=cookie)[0] == 422
        assert request(path, cookie=cookie, form=apply)[0] == 422
        assert load(service.path).get(1).picture == "old/Red.png"
        red.write_bytes(_png("red"))
        assert request(path, cookie=cookie, form=apply)[0] == 303
        assert request(path, cookie=cookie, form=apply)[0] == 422
        assert request("/poster/1", cookie=cookie)[2] == _png("red")
        assert (
            request(
                path,
                cookie=cookie,
                form={**apply, "preview": field(local, "preview"), "link_5": "1"},
            )[0]
            == 422
        )
    movies = load(service.path)
    assert movies.get(1).picture == str(red)
    assert movies.get(2).picture == "old/Blue.png"
