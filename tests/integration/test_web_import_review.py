"""Review sorting changes the display only. Selections use original row numbers."""

from test_web_editor import editor_server, field, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.storage import load

CSV = b"OriginalTitle,Year\r\nZulu,2004\r\nAlpha,2009\r\nAlpha,2001\r\n"


def test_revised_import_rechecks_selection_and_retires_first_preview(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    with editor_server(service) as request:
        cookie, csrf = login(request)
        path = "/manage/import"
        status, _, page = request(
            path,
            cookie=cookie,
            form={"csrf": csrf, "rows": "1,3"},
            files={"catalog": ("movies.csv", CSV)},
        )
        assert status == 200 and b"name='row_3' value='1' disabled checked" in page
        first = {"csrf": csrf, "preview": field(page, "preview")}
        assert request(path, cookie=cookie, form={**first, "revise": "1"})[0] == 422
        status, _, revised = request(
            path,
            cookie=cookie,
            form={**first, "revise": "1", "row_2": "1", "mode": "replace"},
        )
        assert status == 200 and b"1 of 3 incoming movies" in revised
        assert request("/manage/apply", cookie=cookie, form=first)[0] == 422
        final = {"csrf": csrf, "preview": field(revised, "preview")}
        assert request("/manage/apply", cookie=cookie, form=final)[0] == 303
        assert [movie.year for movie in load(service.path)] == [2009]


def test_import_columns_sort_fit_and_keep_original_rows(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(4000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/manage/import")
    page.locator("[name=catalog]").set_input_files(
        {"name": "movies.csv", "mimeType": "text/csv", "buffer": CSV}
    )
    page.locator("[name=rows]").fill("1,3")
    page.locator("form:has([name=catalog])").get_by_text("Preview import", exact=True).click()
    table = page.locator("#import-review")
    rows = table.locator("tbody tr")

    def order():
        return rows.evaluate_all("list => list.map(row => row.dataset.source)")

    table.locator("th button").nth(1).click()
    assert order() == ["2", "3", "1"]
    rows.first.locator("input").check()
    year = table.locator("th button").nth(2)
    year.click()
    assert order() == ["3", "1", "2"]
    year.press("Enter")
    assert order() == ["2", "1", "3"]
    page.locator("[data-size]").click()
    assert table.evaluate("t => t.classList.contains('fit')")
    page.locator("[data-reset]").click()
    assert order() == ["1", "2", "3"]
    assert table.locator("[name=row_2]").is_checked()
    assert not table.evaluate("t => t.classList.contains('fit')")
    page.locator("[name=revise]").click()
    assert page.get_by_text("3 of 3 incoming movies", exact=False).is_visible()


def test_large_import_shows_selection_beyond_first_preview_window():
    from amc.catalog import Catalog
    from amc.import_plan import ImportPlan
    from amc.model import Movie
    from amc.web_import_review import row_options, table

    incoming = Catalog(Movie(number=n, title=f"Title {n}") for n in range(1, 503))
    assert row_options({}, incoming) is None
    plan = ImportPlan("renumber", "number", frozenset({501}))
    page = table(incoming, "csrf", "token", plan)
    assert "Title 502" in page and "Title 1" not in page
    assert "name='revise'" not in page
