"""Desktop preferences in a browser and inline help for everyday tasks."""

from test_web_editor import editor_server, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.model import Movie
from amc.web_templates import revision


def test_template_choice_and_after_add(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One", comments="A\nB"))
    folder = tmp_path / "Template"
    folder.mkdir()
    card = folder / "alternate.html"
    card.write_text("<h2>Alternate $$ITEM_FORMATTEDTITLE</h2>")
    (folder / "individual.html").write_text("<p>Standard $$ITEM_FORMATTEDTITLE</p>")
    (folder / "full.html").write_text("$$ITEM_BEGIN$$ITEM_COMMENTS$$ITEM_END")
    with editor_server(service, scripts_dir=tmp_path) as request:
        editor, csrf = login(request)
        assert b"alternate.html" not in request("/preferences")[2]
        assert b"Template/alternate.html" in request("/preferences", cookie=editor)[2]
        assert request("/preferences?save=1&card=../bad")[0] == 422
        choice = revision("file:alternate.html")
        status, headers, _ = request(
            f"/preferences?save=1&card={choice}&after_add=recent&breaks=space", cookie=editor
        )
        assert status == 303
        cookie = editor + "; " + headers["Set-Cookie"].split(";", 1)[0]
        for path in (
            "/?layout=HTML",
            "/movie/1?movie_view=template",
            "/movie/1?layout=HTML&panel=1",
        ):
            assert b"Alternate One" in request(path, cookie=cookie)[2]
        card.unlink()
        assert b"Standard One" in request("/movie/1?movie_view=template", cookie=cookie)[2]
        output = tmp_path / "site"
        status, _, _ = request(
            "/manage/html-export",
            cookie=cookie,
            form={"csrf": csrf, "template_folder": str(folder), "output_folder": str(output)},
        )
        assert status == 200 and "A B" in (output / "index.html").read_text()
        status, headers, _ = request(
            "/edit/new", cookie=cookie, form={"csrf": csrf, "title": "New"}
        )
        assert (
            status == 303
            and headers["Location"] == "/manage/scripts?numbers=2&scope=Selected&open=recent"
        )


def test_context_help(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    (tmp_path / "test.ifs").write_text("begin end.")
    with editor_server(service, scripts_dir=tmp_path) as request:
        cookie, _ = login(request)
        for path in (
            "/",
            "/reports",
            "/loans",
            "/manage/import",
            "/manage/export",
            "/manage/template",
            "/manage/scripts",
            "/manage/scripts/properties?script=test.ifs",
        ):
            status, _, page = request(path, cookie=cookie)
            assert status == 200 and b"class='page-help'" in page, path
        assert b"THIRD_PARTY_NOTICES.md" in request("/about")[2]


def test_personal_navigation(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(4000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    page.locator(".preferences-nav a", has_text="Keyboard shortcuts").click()
    page.get_by_label("Previous / Next").select_option("jk")
    page.get_by_label("Checkbox color").fill("#bb0011")
    page.get_by_label("Ask for the number").check()
    page.get_by_label("Confirm undo").check()
    page.get_by_text("Save preferences", exact=True).click()
    page.wait_for_url(base + "/")
    page.locator("#catalog-keyboard").press("j")
    assert page.locator("#movie-1:focus").count()
    page.goto(base + "/edit/new")
    assert page.locator("[name=number]:focus").count()
    page.goto(base + "/preferences")
    assert page.get_by_label("Checkbox color").input_value() == "#bb0011"
    assert page.get_by_label("Confirm undo").is_checked()
    page.locator("form a[href='/']", has_text="Cancel").click()
    page.wait_for_url(base + "/")


def test_remember_html_export_template(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        status, _, _ = request(
            "/manage/template",
            cookie=cookie,
            form={
                "csrf": csrf,
                "action": "save",
                "name": "My layout",
                "template": "$$ITEM_BEGIN$$ITEM_FORMATTEDTITLE$$ITEM_END",
            },
        )
        assert status == 200
        form = {"csrf": csrf, "saved_template": "My layout", "format": "html", "remember": "1"}
        status, headers, data = request("/manage/export", cookie=cookie, form=form)
        assert status == 200 and b"One" in data
        remembered = cookie + "; " + headers["Set-Cookie"].split(";", 1)[0]
        assert b"value='My layout' selected" in request("/manage/export", cookie=remembered)[2]
        form["format"] = "csv"
        assert request("/manage/export", cookie=remembered, form=form)[0] == 200


def test_media_file_details(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page()
    page.set_default_timeout(4000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/edit/new")
    panel = page.locator(".media-info")
    panel.locator("summary").click()
    panel.get_by_label("Open when adding a movie").check()
    page.reload()
    panel.get_by_label("Add part sizes to comments").check()
    picker = panel.locator("input[type=file]")
    files = [
        {"name": "Film.2001.mp4", "mimeType": "video/mp4", "buffer": b"abc"},
        {"name": "Part.mp4", "mimeType": "video/mp4", "buffer": b"de"},
    ]
    picker.set_input_files(files)
    panel.locator("button").click()
    assert page.locator("[name=file_size]").input_value() == "5"
    assert page.locator("[name=comments]").input_value() == "3+2 B"
    assert page.locator("[name=year]").input_value() == "2001"
    panel.locator("summary").click()
    panel.get_by_label("Replace existing values").check()
    panel.get_by_label("Clear year if missing").check()
    picker.set_input_files(files[1])
    panel.locator("button").click()
    assert page.locator("[name=year]").input_value() == ""
    assert page.locator("[name=title]").input_value() == "Part"


def test_recent_catalog_links_and_one_shot_preview(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "AMC_WEB_CATALOG_URLS",
        "http://library:6910 https://other.example/ javascript:bad http://user:pass@bad http://bad:90000",
    )
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One"))
    (tmp_path / "test.ifs").write_text("begin SetField(fieldComments, 'Example'); end.")
    with editor_server(service, scripts_dir=tmp_path) as request:
        editor, csrf = login(request)
        assert b"library:6910" not in request("/")[2]
        page = request("/", cookie=editor)[2]
        assert b"http://library:6910" in page and b"https://other.example/" in page
        assert (
            b"javascript:bad" not in page and b"user:pass" not in page and b"bad:90000" not in page
        )
        status, headers, _ = request("/preferences?save=1&after_add=preview", cookie=editor)
        cookie = editor + "; " + headers["Set-Cookie"].split(";", 1)[0]
        form = {"csrf": csrf, "script": "test.ifs", "numbers": "1"}
        assert request("/manage/scripts/preview", cookie=cookie, form=form)[0] == 200
        status, headers, _ = request(
            "/edit/new", cookie=cookie, form={"csrf": csrf, "title": "Two"}
        )
        assert status == 303
        url = headers["Location"]
        assert b"data-auto-preview" in request(url, cookie=cookie)[2]
        assert b"data-auto-preview" not in request(url, cookie=cookie)[2]


def test_shared_navigation(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.set_default_timeout(5000)
    page.goto(base + "/login")
    assert not page.locator("#catalog-menu").count()
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    links = page.locator("#catalog-menu > a")
    expected = links.all_text_contents()
    assert expected[4:7] == ["Preferences", "Bugs", "Help"]
    for path in (
        "/movie/1?q=example",
        "/edit/1",
        "/manage",
        "/statistics",
        "/loan-history",
        "/preferences",
        "/bugs",
        "/help",
    ):
        page.goto(base + path)
        assert page.locator("h1").count() == 1
        assert links.all_text_contents() == expected
        assert page.locator("#catalog-menu").is_visible()
        if path in ("/statistics", "/loan-history", "/preferences", "/bugs", "/help"):
            assert page.locator("#catalog-menu [aria-current=page]").count() == 1
        if path.startswith("/movie"):
            assert "q=example" in page.locator(".app-name a").get_attribute("href")
    page.set_viewport_size({"width": 360, "height": 740})
    page.locator("#menu-toggle").click()
    page.locator(".account-menu summary").click()
    assert page.get_by_text("Sign out", exact=True).is_visible()
    page.keyboard.press("Escape")
    assert not page.get_by_text("Sign out", exact=True).is_visible()
    page.keyboard.press("Escape")
    assert page.locator("#menu-toggle:focus").count()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.context.clear_cookies()
    page.goto(base + "/statistics")
    assert page.locator("#catalog-menu a[href='/edit/new']").count() == 0


def test_theme_and_refresh_preferences(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_context(
        viewport={"width": 360, "height": 780}, color_scheme="light"
    ).new_page()
    page.set_default_timeout(4000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    other = page.context.new_page()
    other.goto(base + "/")
    page.goto(base + "/preferences")
    assert page.get_by_role("button", name="Dark", exact=True).bounding_box()["y"] < 650
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    search = page.get_by_placeholder("Search preferences")
    search.fill("dark")
    assert page.locator(".preferences-nav a:visible").all_text_contents() == ["Theme"]
    page.get_by_role("button", name="Dark", exact=True).click()
    other.wait_for_selector("html[data-theme=dark]")
    assert other.locator(".theme-setting select").input_value() == "Dark"
    page.reload()
    assert page.locator(".theme-options [aria-pressed=true]").inner_text() == "Dark"
    page.get_by_role("button", name="Automatic", exact=True).click()
    page.wait_for_selector("html[data-theme=light]")
    page.emulate_media(color_scheme="dark")
    page.wait_for_selector("html[data-theme=dark]")
    page.get_by_label("Refresh background jobs automatically").uncheck()
    page.get_by_label("Refresh the Bugs log").check()
    page.goto(base + "/bugs")
    page.get_by_label("Refresh automatically").uncheck()
    page.goto(base + "/preferences")
    assert not page.get_by_label("Refresh the Bugs log").is_checked()
    assert not page.get_by_label("Refresh background jobs automatically").is_checked()
    page.get_by_role("button", name="Light", exact=True).click()
    page.get_by_label("Refresh the Bugs log").check()
    page.locator("button[name=save][value=reset]").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    assert page.locator(".theme-options [aria-pressed=true]").inner_text() == "Automatic"
    assert not page.get_by_label("Refresh the Bugs log").is_checked()
    assert page.get_by_label("Refresh background jobs automatically").is_checked()
    page.context.close()


def test_preferences_actions_follow_the_available_width(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1280, "height": 720}, locale="fr")
    page.goto(base + "/preferences")
    actions = page.locator(".preference-actions")
    save = actions.locator("[name=save][value='1']")
    for width in (1280, 390, 950):
        page.set_viewport_size({"width": width, "height": 720})
        if width >= 950:
            page.locator(".preference-index .preference-actions").wait_for()
            page.evaluate("window.scrollTo(0,document.documentElement.scrollHeight/2)")
            assert actions.bounding_box()["y"] + actions.bounding_box()["height"] <= 720
            assert (
                actions.bounding_box()["x"] + actions.bounding_box()["width"]
                <= page.locator(
                    "form[action='/preferences']>fieldset:visible"
                ).first.bounding_box()["x"]
            )
        else:
            page.locator("form>.preference-actions").wait_for()
            assert (
                actions.bounding_box()["y"]
                >= page.locator("form[action='/preferences']>fieldset:visible").last.bounding_box()[
                    "y"
                ]
            )
        assert save.count() == 1 and page.evaluate(
            "document.documentElement.scrollWidth <= innerWidth"
        )
    page.close()


def test_preference_category_keys_and_help(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.set_default_timeout(7000)
    page.goto(base + "/preferences")
    search = page.locator(".preference-index input[type=search]")
    links = page.locator(".preferences-nav a")
    search.press("ArrowDown")
    assert links.first.evaluate("el=>el===document.activeElement")
    page.keyboard.press("End")
    assert links.last.evaluate("el=>el===document.activeElement")
    page.keyboard.press("ArrowDown")
    assert links.first.evaluate("el=>el===document.activeElement")
    captions = [title for title in links.all_inner_texts()[1:] if title.startswith("T")]
    assert len(captions) >= 2
    for caption in captions:
        page.keyboard.press("t")
        assert page.locator(".preferences-nav a:focus").inner_text().startswith(caption)
    search.fill("Alternating row colors")
    search.press("Enter")
    assert page.locator(".preferences-nav a:focus").inner_text() == "Movies"
    page.keyboard.press("Enter")
    page.locator("input[name=show_limit]").fill("5")
    page.keyboard.press("F1")
    assert page.locator("details.page-help[open] summary:focus").count() == 1
    assert page.locator("input[name=show_limit]").input_value() == "5"
    page.locator(".preference-actions a[href='/']").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    assert page.locator("input[name=show_limit]").input_value() == "200"


def test_grid_limit_and_movie_tag_checkboxes(catalog_browser, tmp_path):
    browser, base = catalog_browser
    service = CatalogService(tmp_path / "movies.json")
    service.add(
        Movie(
            title="Long title",
            original_title="Original film",
            translated_title="Translated film",
            director="Long director",
            color_tag=1,
        )
    )
    before = service.path.read_bytes()
    page = browser.new_page(viewport={"width": 1280, "height": 830})
    page.set_default_timeout(7000)
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/preferences")
    page.locator("[name=show_limit]").fill("4")
    page.locator("[name=show_colors]").uncheck()
    page.locator("[name=show_tag_checks]").check()
    page.locator(".preference-actions button[value='1']").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/?columns=number,title,original_title,translated_title,director")
    row = page.locator("tr.check-tag-1")
    assert row.locator("a[id^=movie-]").inner_text() == "Long title"
    assert row.locator("[data-cell=original_title]").inner_text().splitlines()[0] == "Original film"
    assert (
        row.locator("[data-cell=translated_title]").inner_text().splitlines()[0]
        == "Translated film"
    )
    director = row.locator("[data-cell=director]")
    assert (
        director.inner_text().splitlines()[0] == "Lon…"
        and director.get_attribute("data-value") == "Long director"
    )
    assert not row.evaluate("el=>el.classList.contains('tag-1')")
    assert (
        row.locator("[name=select_2]").evaluate("el=>getComputedStyle(el).accentColor")
        == "rgb(237, 28, 36)"
    )
    page.goto(base + "/?layout=Posters")
    assert (
        page.locator("article.check-tag-1 [name=select_2]").evaluate(
            "el=>getComputedStyle(el).accentColor"
        )
        == "rgb(237, 28, 36)"
    )
    assert service.path.read_bytes() == before
