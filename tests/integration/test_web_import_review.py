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
    page.locator("[data-mark=none]").click()
    assert not table.locator("input:checked").count()
    page.locator("[data-row-filter]").fill("Alpha")
    page.locator("[data-mark=visible]").click()
    assert table.locator("input:checked").count() == 2
    page.locator("[data-mark=hide]").click()
    page.locator("[data-row-filter]").fill("")
    page.locator("[data-mark=existing]").click()
    assert table.locator("[name=row_1]").is_checked()
    page.locator("[data-mark=exclude]").click()
    assert not table.locator("input:checked").count()
    page.locator("[data-mark=all]").click()
    page.locator("[name=revise]").click()
    assert page.get_by_text("3 of 3 incoming movies", exact=False).is_visible()


def test_large_import_shows_selection_beyond_first_preview_window():
    from amc.catalog import Catalog
    from amc.import_plan import ImportPlan
    from amc.model import Movie
    from amc.web_import_review import row_options, table

    incoming = Catalog(Movie(number=n, title=f"Title {n}") for n in range(1, 503))
    assert row_options({}, incoming) == {}
    assert row_options({"mode": "replace"}, incoming) is None
    plan = ImportPlan("renumber", "number", frozenset({501}))
    page = table(incoming, "csrf", "token", plan)
    assert "Title 502" in page and "Title 1" not in page
    assert "name='revise'" not in page


def test_query_uploaded_movies_reload_and_keep_both(tmp_path):
    from amc.model import Movie

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    upload = {"catalog": ("movies.csv", CSV)}
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def preview(**options):
            return request(
                "/manage/import", cookie=cookie, form={"csrf": csrf, **options}, files=upload
            )

        for bad in (
            {"query_from": "http://invalid"},
            {"query_where": "SELECT * FROM movies"},
            {"query_where": "[Year] > 3000"},
            {"mode": "replace", "query_from": "existing"},
        ):
            assert preview(**bad)[0] == 422
        status, _, page = preview(query_from="new", query_where="[Year] > 2003")
        assert status == 200 and b"1 of 3" in page
        assert b"name='row_2' value='1' disabled checked" in page
        assert b"name='query_where' value='[Year] &gt; 2003'" in page
        old = field(page, "reload_preview")
        upload["catalog"] = ("updated.csv", CSV.replace(b"Zulu", b"Revised"))
        status, _, page = preview(query_from="existing", reload_preview=old, collision="renumber")
        assert status == 200 and b"Revised" in page and b"1 of 3" in page
        assert (
            request("/manage/apply", cookie=cookie, form={"csrf": csrf, "preview": old})[0] == 422
        )
        assert (
            request(
                "/manage/apply",
                cookie=cookie,
                form={"csrf": csrf, "preview": field(page, "preview")},
            )[0]
            == 303
        )
        assert [m.display_title() for m in load(service.path)] == ["Original", "Revised"]


def test_catalog_add_all_fields_and_remove_all(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(4000)
    page.goto(base + "/?sort=year&sort2=director&desc2=1")
    page.locator(".catalog-filters summary").filter(has_text="More filters").first.click()
    page.locator(".catalog-filters summary").filter(has_text="Sort by Several Fields").first.click()
    page.locator("[name=sort_all]").check()
    page.locator(".catalog-filters").get_by_text("Apply filters", exact=True).first.click()
    page.wait_for_url("**/*sort_all=1*")
    assert page.locator("[name=sort_all]").is_checked()
    page.locator("#clear-sort").evaluate("e => e.click()")
    assert not page.locator("[name=sort_all]").is_checked()
    assert page.locator(".catalog-filters [name=sort]").input_value() == "number"
    assert page.locator("[name=sort2]").input_value() == ""
    assert not page.locator("[name=desc2]").is_checked()


def test_reload_media_discards_old_preview_and_reads_again(tmp_path):
    from amc.model import Movie

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    (tmp_path / "First.mkv").touch()
    with editor_server(service, media_root=tmp_path) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "folder": ".", "extraction": "skip"}
        status, _, first = request("/manage/media", cookie=cookie, form=form)
        assert status == 200 and b"First" in first
        (tmp_path / "Second.mkv").touch()
        form["reload_preview"] = field(first, "reload_preview")
        status, _, second = request("/manage/media", cookie=cookie, form=form)
        assert status == 200 and b"Second" in second and b"First" in second
        stale = {"csrf": csrf, "preview": field(first, "preview")}
        assert request("/manage/apply", cookie=cookie, form=stale)[0] == 422
        assert len(load(service.path)) == 1


def test_add_all_fields_uses_tie_breaks_without_changing_catalog(tmp_path):
    from amc.model import Movie
    from amc.web import render_catalog

    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Same", year=2020, director="Zulu"))
    service.add(Movie(title="Same", year=2020, director="Alpha"))
    page = render_catalog(service, sort="title", sort_all=True)
    table = page.split("<tbody>", 1)[1]
    assert table.index("/movie/2?") < table.index("/movie/1?")
    assert "sort_all=1" in table
    assert [movie.number for movie in load(service.path)] == [1, 2]


def test_paged_import_retains_source_choices(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(12000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/manage/import")
    csv = "OriginalTitle,Year\n" + "".join(f"Film {n},2000\n" for n in range(1, 1006))
    page.locator("[name=catalog]").set_input_files(
        {"name": "movies.csv", "mimeType": "text/csv", "buffer": csv.encode()}
    )
    page.locator("form:has([name=catalog])").get_by_text("Preview import", exact=True).click()
    table = page.locator("#import-review")
    page.locator("[data-mark=none]").click()
    table.locator("tr[data-source='1'] input").check()
    page.locator("[data-pages] input").fill("11")
    page.locator("[data-pages] [data-go]").click()
    table.locator("tr[data-source='1005'] input").check()
    page.locator("[data-row-filter]").fill("Film 1005")
    assert table.locator("tbody tr").count() == 1
    page.locator("[data-row-filter]").fill("")
    table.locator("th button").first.click()
    assert table.locator("tr[data-source='1005'] input").is_checked()
    page.locator("[name=revise]").click()
    assert page.get_by_text("2 of 1005 incoming movies", exact=False).is_visible()
