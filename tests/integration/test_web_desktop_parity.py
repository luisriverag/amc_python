"""Desktop workflows that must keep catalog ordering and preview ownership intact."""

from urllib.parse import urlencode

from test_web_editor import editor_server, field, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.custom_fields import with_custom_values
from amc.model import Movie


def test_reorder_catalog_priorities_and_find_options(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.locator(".catalog-filters > .catalog-more-filters > summary").first.click()
    page.locator("#sort-priorities summary").click()
    page.locator("select[name=sort]").select_option("year")
    page.locator("[name=sort2]").select_option("director")
    page.locator("[name=desc2]").check()
    page.get_by_label("Move up 2", exact=True).click()
    assert page.locator("select[name=sort]").input_value() == "director"
    assert page.locator("[name=desc]").is_checked()
    page.get_by_text("Add priority", exact=True).click()
    page.locator("[name=sort6]").select_option("title")
    page.locator("[name=desc6]").check()
    page.get_by_label("Remove 3", exact=True).click()
    assert page.locator("[name=sort5]").input_value() == "title"
    assert page.locator("[name=desc5]").is_checked()
    page.locator(".command-bar").get_by_text("Workspace", exact=True).click()
    page.get_by_label("Show grid lines").uncheck()
    page.get_by_label("Keep menus in view").uncheck()
    page.keyboard.press("Escape")
    page.reload()
    assert not page.locator(".grid-lines,.pinned-menu").count()
    page.goto(base + "/preferences")
    search = page.get_by_placeholder("Search preferences")
    search.fill("line breaks")
    assert page.locator(".preferences-nav a:visible").count() == 1
    page.locator("[name=breaks]").select_option("custom")
    page.locator("[name=break_text]").fill(" • ")
    search.press("Escape")
    assert page.locator(".preferences-nav a:visible").count() > 1
    assert not errors


def test_deep_sort_and_custom_fields(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Zulu"), Movie(title="Alpha")])
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    for number, value in [(1, "B"), (2, "A")]:
        service.replace(
            number,
            with_custom_values(
                service.catalog.get(number), service.catalog.metadata, {"Shelf": value}
            ),
        )
    with editor_server(service) as request:
        query = "sort=year&sort2=director&sort3=country&sort4=category&sort5=producer&sort6=custom%3AShelf"
        for order in ["sort=custom%3AShelf", query]:
            status, _, page = request("/?" + order)
            assert status == 200 and page.index(b"Alpha") < page.index(b"Zulu")
            details = request("/movie/2?" + order)[2]
            assert b"/movie/1?" in details and b"custom%3AShelf" in details
        page = request("/?" + query + "&desc6=1")[2]
        assert page.index(b"Zulu") < page.index(b"Alpha")
        assert request("/?sort6=custom%3ANope")[0] == 400


def test_cancel_review_and_custom_separator(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", comments="A\nB"))
    original = service.path.read_bytes()
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/import",
            cookie=cookie,
            form={"csrf": csrf},
            files={"catalog": ("movies.csv", b"OriginalTitle,Year\nOther,2000\n")},
        )[2]
        assert b"Cancel preview" in page
        form = {"csrf": csrf, "preview": field(page, "preview")}
        other, token = login(request)
        assert (
            request("/manage/apply", cookie=other, form={**form, "csrf": token, "cancel": "1"})[0]
            == 422
        )
        assert request("/manage/apply", cookie=cookie, form={**form, "cancel": "1"})[0] == 303
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 422
        assert service.path.read_bytes() == original

        def choose(text):
            return request(
                "/preferences?" + urlencode({"save": 1, "breaks": "custom", "break_text": text}),
                cookie=cookie,
            )

        assert choose("x" * 65)[0] == 422
        status, headers, _ = choose(" <x> ")
        assert status == 303
        cookie += "; " + headers["Set-Cookie"].split(";", 1)[0]
        status, _, data = request(
            "/manage/export",
            cookie=cookie,
            form={
                "csrf": csrf,
                "format": "html",
                "html_source": "$$ITEM_BEGIN$$ITEM_COMMENTS$$ITEM_END",
            },
        )
        assert status == 200 and b"A &lt;x&gt; B" in data
        assert b"A <x> B" not in data


def test_background_progress_and_cancel(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Unchanged"))
    (tmp_path / "edit.ifs").write_text("begin SetField(fieldTitle, 'Changed'); end.")
    with editor_server(service, scripts_dir=tmp_path) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form={"csrf": csrf, "scope": "All", "script": "edit.ifs", "background": "1"},
        )[2]
        assert b"<progress " in page and b"data-poll" in page
        form = {"csrf": csrf, "job": field(page, "job"), "cancel": "1"}
        assert (
            b"Preview cancelled."
            in request("/manage/scripts/progress", cookie=cookie, form=form)[2]
        )
        assert CatalogService(service.path).catalog.get(1).title == "Unchanged"


def test_sort_field_lists_keep_directions_and_cancel(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1280, "height": 810})
    page.set_default_timeout(6500)
    page.goto(base + "/?sort=year&desc=1")
    page.locator(".catalog-filters > .catalog-more-filters > summary").first.click()
    page.locator("#sort-priorities summary").click()
    trigger = page.locator("#sort-priorities .edit-sort-fields")
    trigger.click()
    dialog = page.locator(".sort-picker")
    page.set_viewport_size({"width": 390, "height": 810})
    assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth")
    available, chosen = dialog.locator("select").all()

    def press(name):
        dialog.get_by_role("button", name=name, exact=True).click()

    available.select_option("director")
    press("Add")
    press("Move up")
    assert chosen.input_value() == "director"
    press("Move down")
    assert chosen.locator("option").first.get_attribute("value") == "year"
    press("Remove")
    press("Remove all")
    press("Add all fields")
    assert chosen.locator("option").last.get_attribute("value") == "number"
    assert chosen.locator("option").count() > 6
    press("Cancel")
    page.set_viewport_size({"width": 1280, "height": 810})
    assert page.locator("select[name=sort]").input_value() == "year"
    trigger.click()
    available.select_option("director")
    press("Add")
    press("Move up")
    press("Apply")
    assert page.locator("select[name=sort]").input_value() == "director"
    assert page.locator("[name=sort2]").input_value() == "year"
    assert page.locator("[name=desc2]").is_checked()
    assert not page.locator("[name=desc]").is_checked()
