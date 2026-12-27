"""Mounted AMC layouts work without exposing local files or running template code."""

from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie
from amc.web_catalog_templates import catalog_templates, local_card


def test_catalog_template_supports_real_document_and_falls_back(tmp_path):
    service = CatalogService(tmp_path / "RPlex_Mov.amc")
    service.add(Movie(title="Fish & Chips", year=1990, comments="Full record"))
    service.add(Movie(title="Other"))
    folder = tmp_path / "Template"
    folder.mkdir()
    individual = folder / "Individual.HTM"
    individual.write_bytes(
        (
            "<HTML><HEAD><title>Hidden title</title><style>body{display:none}</style></HEAD>"
            "<body><script>bad()</script><H1 onclick='bad()'>Película: $$ITEM_FORMATTEDTITLE</H1>"
            "<img src='https://invalid.example/test.jpg'></body></HTML>"
        ).encode("cp1252")
    )
    full = folder / "full.html"
    full.write_text(
        "<table>$$ITEM_BEGIN<tr><td>Row $$ITEM_FORMATTEDTITLE</td></tr>$$ITEM_END</table>"
    )
    path = "/movie/1?movie_view=template"
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def get(url):
            status, _, body = request(url, cookie=cookie)
            assert status == 200
            return body.decode()

        for url in (path, "/?layout=HTML&preview=1"):
            body = get(url)
            assert "Película: Fish &amp; Chips" in body
            assert (
                "bad()" not in body and "invalid.example" not in body and "Hidden title" not in body
            )
        assert b"Pel" not in request(path)[2]
        assert "Full record" in get("/movie/1")
        assert "Individual.HTM" in get("/manage/template")
        assert "Película:" in get("/manage/template?file=Individual.HTM")
        individual.write_text("<b>$$ITEM_DIRECTOR</i>")
        assert "Row Fish &amp; Chips" in get(path)
        assert "Row Other" not in get(path)
        individual.write_text("<![invalid]>")
        assert "Row Fish &amp; Chips" in get(path)
        full.unlink()
        assert "More movie fields and Extras" not in get(path)
        assert "Full record" in get(path)
        form = {
            "csrf": csrf,
            "action": "save",
            "name": "Movie",
            "template": "<b>Saved $$ITEM_FORMATTEDTITLE</b>",
        }
        assert request("/manage/template", cookie=cookie, form=form)[0] == 200
        individual.write_text("Mounted $$ITEM_FORMATTEDTITLE")
        assert "Saved Fish &amp; Chips" in get(path)


def test_catalog_template_links_and_ambiguous_names(tmp_path):
    catalog = tmp_path / "movies.json"
    folder = tmp_path / "Template"
    folder.mkdir()
    private = tmp_path / "private.html"
    private.write_text("Secret $$ITEM_YEAR")
    (folder / "individual.html").symlink_to(private)
    assert not catalog_templates(catalog)
    (folder / "One.htm").write_text("First $$ITEM_YEAR")
    assert local_card(catalog) == "First $$ITEM_YEAR"
    (folder / "Two.html").write_text("Second $$ITEM_YEAR")
    assert not local_card(catalog)


def test_insert_export_tags(tmp_path):
    import shutil

    import pytest
    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Film"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/template")
        page.locator("[data-insert-into=template] summary").click()
        field = page.get_by_placeholder("Search template tags")
        editor = page.locator("#template")
        editor.fill("")
        result = ""
        for tag in ("fileindiv", "picturefilename", "picturefilename_np"):
            field.fill(tag)
            field.press("Enter")
            result += "$$ITEM_" + tag.upper()
            assert editor.input_value() == result
        browser.close()
