"""Portable layouts, export page names and CSV mapping controls."""

from io import BytesIO
from zipfile import ZipFile

from PIL import Image
from test_web_editor import editor_server, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.model import Movie


def test_individual_movie_pages_and_designed_reports(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    Image.new("RGB", (64, 80), "navy").save(tmp_path / "cover.jpg")
    service.add(Movie(title="First", picture="cover.jpg", year=1981))
    service.add(Movie(title="Second"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        options = {
            "csrf": csrf,
            "format": "html",
            "scope": "Selected",
            "numbers": "1",
            "individual": "1",
            "individual_filename": "page-{number:03d}.html",
            "html_source": "$$ITEM_BEGIN<a href='$$ITEM_FILEINDIV'>Film</a>$$ITEM_END",
            "individual_source": "<h1>$$ITEM_FORMATTEDTITLE</h1>",
        }
        status, headers, data = request("/manage/export", cookie=cookie, form=options)
        assert status == 200 and headers["Content-Type"] == "application/zip"
        with ZipFile(BytesIO(data)) as archive:
            assert set(archive.namelist()) == {"catalog.html", "page-001.html"}
            assert b"page-001.html" in archive.read("catalog.html")
            assert b"<h1>First</h1>" in archive.read("page-001.html")
        for bad in ("../{number}.html", "{number.__class__}.html", "index.html"):
            assert (
                request(
                    "/manage/export", cookie=cookie, form={**options, "individual_filename": bad}
                )[0]
                == 422
            )
        report = "/print?heading=My%20%3Cfilms%3E&covers=1&omit_year=1"
        _, headers, html = request(report, cookie=cookie)
        assert "img-src 'self' blob: data:;" in headers["Content-Security-Policy"]
        assert "data:" not in request("/print", cookie=cookie)[1]["Content-Security-Policy"]
        assert b"My &lt;films&gt;" in html and b"1981" not in html
        assert b"data:image/jpeg;base64," in html
        rtf = request(report + "&format=rtf", cookie=cookie)[2]
        assert b"My <films>" in rtf and b"1981" not in rtf and rb"\pict\jpegblip ffd8" in rtf


def test_browser_saves_export_report_and_csv_maps(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(6000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    for path, field, value in (
        ("/manage/export", "individual_filename", "film-{number}.html"),
        ("/reports", "heading", "Reader list"),
    ):
        page.goto(base + path)
        page.locator(f"[name={field}]").fill(value)
        page.locator("[data-presets] [data-name]").fill("My settings")
        page.locator("[data-presets] [data-save]").click()
        page.reload()
        page.locator("[data-presets] [data-load]").click()
        assert page.locator(f"[name={field}]").input_value() == value
    with page.expect_download() as downloaded:
        page.locator("[data-presets] [data-download]").click()
    page.locator("[name=heading]").fill("")
    page.locator("[data-presets] [data-open]").set_input_files(downloaded.value.path())
    page.wait_for_function("document.querySelector('[name=heading]').value === 'Reader list'")
    page.goto(base + "/manage/import")
    source = {"name": "sample.csv", "mimeType": "text/csv", "buffer": b"Name,Year\nTest,2026\n"}
    page.locator("[name=catalog]").set_input_files(source)
    controls = page.locator("[data-map] input")
    controls.first.fill("title")
    controls.last.fill("")
    page.locator("[data-presets] [data-name]").fill("Map")
    page.locator("[data-presets] [data-save]").click()
    page.reload()
    page.locator("[name=catalog]").set_input_files(source)
    controls.first.wait_for()
    assert page.locator("[name=csv_columns]").input_value() == "Name=title\nYear="


def test_media_folder_suggestions_are_inside_configured_root(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    root = tmp_path / "media"
    root.mkdir()
    (root / "Clips & trailers").mkdir()
    (root / ".hidden").mkdir()
    (root / "outside").symlink_to(tmp_path, target_is_directory=True)
    with editor_server(service, media_root=root) as request:
        cookie, _ = login(request)
        page = request("/manage/media", cookie=cookie)[2]
        choices = page.split(b"<datalist id='media-folders'>")[1].split(b"</datalist>")[0]
        assert b"Clips &amp; trailers" in choices
        assert b"outside" not in choices and b".hidden" not in choices
