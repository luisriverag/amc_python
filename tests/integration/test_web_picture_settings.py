"""Resizing and conversion of imported covers and Extra pictures."""

import base64
import io
from zipfile import ZipFile

import pytest
from PIL import Image
from test_web_editor import editor_server, field, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save


def png():
    stream = io.BytesIO()
    Image.new("RGBA", (80, 40), (255, 0, 0, 80)).save(stream, "PNG")
    return stream.getvalue()


def image_info(data):
    with Image.open(io.BytesIO(data)) as image:
        return image.format, image.size


def movie():
    encoded = base64.b64encode(png()).decode()
    return Movie(
        number=1,
        title="Movie",
        picture=".png",
        extras={
            "native_picture_base64": encoded,
            "native_supplementary_records": [
                {"title": "Actor", "picture": ".png", "picture_base64": encoded}
            ],
        },
    )


@pytest.mark.parametrize("storage", ["store", "pictures_folder"])
def test_catalog_picture_adjustments(tmp_path, storage):
    service = CatalogService(tmp_path / "movies.json")
    original = tmp_path / "in.json"
    save(Catalog([movie()]), original)
    incoming = original.read_bytes()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, _, page = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "pictures": storage, "extra_pictures": storage},
            files={"catalog": ("in.json", incoming)},
        )
        assert status == 200 and b"catalog-cover" in page and b"catalog-extra" in page
        values = {
            "csrf": csrf,
            "preview": field(page, "preview"),
            "cover_max_width": "22",
            "cover_jpeg": "1",
            "extra_max_height": "7",
        }
        for bad in ("0", "80000", "-1", "2.3"):
            assert (
                request("/manage/apply", cookie=cookie, form={**values, "extra_max_height": bad})[0]
                == 422
            )
            assert not (tmp_path / "movies_pics").exists()
        assert request("/manage/apply", cookie=cookie, form=values)[0] == 303
        assert image_info(request("/poster/1", cookie=cookie)[2]) == ("JPEG", (22, 11))
        assert image_info(request("/poster/1/extra/1", cookie=cookie)[2]) == ("PNG", (14, 7))
        assert original.read_bytes() == incoming


@pytest.mark.parametrize("storage", ["relative", "store"])
def test_media_extra_processing_and_link_safety(tmp_path, storage):
    films = tmp_path / "films"
    films.mkdir()
    (films / "Film.mkv").write_bytes(b"x")
    original = films / "Film.png"
    original.write_bytes(png())
    service = CatalogService(tmp_path / "movies.json")
    with editor_server(service, media_root=films) as request:
        cookie, csrf = login(request)
        status, _, page = request(
            "/manage/media",
            cookie=cookie,
            form={"csrf": csrf, "folder": ".", "pictures": storage, "pictures_as_extras": "1"},
        )
        assert status == 200
        assert (b"data-picture-fit='media-extra'" in page) == (storage == "store")
        assert b"data-picture-fit='media-cover'" not in page
        apply = {
            "csrf": csrf,
            "preview": field(page, "preview"),
            "extra_max_height": "5",
            "extra_jpeg": "1",
        }
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        expected = ("JPEG", (10, 5)) if storage == "store" else ("PNG", (80, 40))
        assert image_info(request("/poster/1/extra/1", cookie=cookie)[2]) == expected
        assert original.read_bytes() == png()


def test_only_new_script_images_are_converted(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(movie())
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "picture.ifs").write_bytes(b"begin ImportPicture('new.png'); end.")
    stream = io.BytesIO()
    Image.new("RGB", (40, 20), "navy").save(stream, "PNG")
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "script": "picture.ifs", "numbers": "1"}
        files = {"input_file_1": ("new.png", stream.getvalue())}
        page = request("/manage/scripts/preview", cookie=cookie, form=form, files=files)[2]
        assert b"data-picture-fit='script-cover'" in page
        assert b"data-picture-fit='script-extra'" not in page
        apply = {
            "csrf": csrf,
            "preview": field(page, "preview"),
            "choose": "1",
            "movie_1": "1",
            "change_1_0": "1",
            "cover_max_width": "10",
            "cover_jpeg": "1",
            "extra_jpeg": "1",
        }
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert image_info(request("/poster/1", cookie=cookie)[2]) == ("JPEG", (10, 5))
        assert request("/poster/1/extra/1", cookie=cookie)[2] == png()
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert request("/poster/1", cookie=cookie)[2] == png()


def test_extra_html_size_override_and_fallback(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(movie())
    before = service.path.read_bytes()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "format": "html",
            "html_pictures": "Movie and Extra pictures",
            "html_max_width": "20",
        }
        for value, expected in (("", (20, 10)), ("6", (12, 6))):
            status, _, body = request(
                "/manage/export", cookie=cookie, form={**form, "html_extra_max_height": value}
            )
            assert status == 200
            with ZipFile(io.BytesIO(body)) as archive:
                files = [name for name in archive.namelist() if name.startswith("pictures/")]
                assert len(files) == 2
                for name in files:
                    assert image_info(archive.read(name))[1] == (
                        expected if "extra" in name else (20, 10)
                    )
        for bad in ("0", "20001", "oops"):
            assert (
                request(
                    "/manage/export", cookie=cookie, form={**form, "html_extra_max_height": bad}
                )[0]
                == 422
            )
    assert service.path.read_bytes() == before


def test_browser_remembers_settings_per_kind(catalog_browser, tmp_path):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(10000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    original = tmp_path / "import.json"
    save(Catalog([movie()]), original)

    def preview():
        page.goto(base + "/manage/import")
        page.locator("[name=catalog]").set_input_files(original)
        page.locator("select[name=pictures]").select_option("store")
        page.locator("select[name=extra_pictures]").select_option("store")
        page.locator("form:has([name=catalog])").get_by_text("Preview import", exact=True).click()
        page.locator("[data-picture-settings]").wait_for()

    preview()
    page.locator("[data-picture-settings] summary").click()
    page.locator("[name=cover_max_width]").fill("18")
    page.locator("[name=extra_jpeg]").select_option("1")
    page.locator("[data-apply]").click()
    page.wait_for_url(base + "/")
    assert len(load(tmp_path / "movies.json")) == 2
    preview()
    assert page.locator("[name=cover_max_width]").is_visible()
    assert page.locator("[name=cover_max_width]").input_value() == "18"
    assert page.locator("[name=extra_max_width]").input_value() == ""
    assert page.locator("[name=extra_jpeg]").input_value() == "1"
    assert page.locator("[name=cover_jpeg]").input_value() == ""


def test_script_copies_its_new_extra_and_cover_at_distinct_sizes(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(movie())
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "pictures.ifs").write_bytes(
        b"var i: integer; begin ImportPicture('new.png'); i := AddExtra; "
        b"SetExtraField(i, extraFieldTitle, 'New'); ImportExtraPicture(i, 'new.png'); end."
    )
    stream = io.BytesIO()
    Image.new("RGB", (40, 20), "navy").save(stream, "PNG")
    with editor_server(service, scripts_dir=scripts) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "script": "pictures.ifs", "numbers": "1"},
            files={"input_file_1": ("new.png", stream.getvalue())},
        )[2]
        assert (
            b"data-picture-fit='script-cover'" in page
            and b"data-picture-fit='script-extra'" in page
        )
        apply = {
            "csrf": csrf,
            "preview": field(page, "preview"),
            "pictures": "pictures_folder",
            "cover_max_width": "10",
            "extra_max_height": "7",
            "extra_jpeg": "1",
        }
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert image_info(request("/poster/1", cookie=cookie)[2]) == ("PNG", (10, 5))
        assert request("/poster/1/extra/1", cookie=cookie)[2] == png()
        assert image_info(request("/poster/1/extra/2", cookie=cookie)[2]) == ("JPEG", (14, 7))


def test_catalog_import_preserves_original_beside_catalog(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    original = tmp_path / "shared.png"
    original.write_bytes(png())
    source = tmp_path / "source.json"
    save(Catalog([Movie(number=1, title="Movie", picture="shared.png")]), source)
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf, "pictures": "catalog_folder"},
            files={"catalog": ("source.json", source.read_bytes())},
        )[2]
        form = {"csrf": csrf, "preview": field(page, "preview"), "cover_max_width": "10"}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
        assert original.read_bytes() == png()
        assert load(service.path).get(1).picture != original.name
        assert image_info(request("/poster/1", cookie=cookie)[2]) == ("PNG", (10, 5))
