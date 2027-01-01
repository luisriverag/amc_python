"""Parity checks for keyboard, display and shared command settings."""

import shutil

import pytest
from test_access_table import EDITOR, png, web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.fixture
def workspace(tmp_path, request):
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "Collection.json")
    service.add_many(
        [Movie(title=f"Film {i}", category="Drama" if i % 2 else "Comedy") for i in range(1, 51)]
        + [Movie(title="Zorro", category="Drama")]
    )
    if getattr(request, "param", None) == "overlap":
        movie = service.catalog.get(1)
        movie.category = "Comedy, Drama"
        service.replace(1, movie)
    if getattr(request, "param", None) == "poster":
        movie = service.catalog.get(2)
        (tmp_path / "poster.png").write_bytes(png())
        movie.picture = "poster.png"
        service.replace(2, movie)
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1366, "height": 800})
        errors = []
        page.on("pageerror", errors.append)
        page.set_default_timeout(12000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        yield page, base
        browser.close()
        assert not errors


def test_poster_grid_and_tablet(workspace):
    page, base = workspace
    page.goto(base + "/?layout=Posters")
    page.locator("#movie-1").press("ArrowRight")
    assert page.locator("#movie-2:focus").count()
    page.keyboard.press("ArrowDown")
    columns = page.locator(".poster-grid").evaluate(
        "grid=>getComputedStyle(grid).gridTemplateColumns.split(' ').length"
    )
    assert page.locator(f"#movie-{2 + columns}:focus").count()
    page.keyboard.press("Shift+ArrowDown")
    assert page.locator("input[form=batch-selection]:checked").count() == columns + 1
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+2")
    page.set_viewport_size({"width": 390, "height": 800})
    assert page.locator(".poster-grid a#movie-1").bounding_box()["height"] >= 44
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 850, "height": 800})
    page.goto(base + "/")
    assert page.locator("tbody tr").first.bounding_box()["y"] < 650
    page.locator("#tools-toggle").click()
    assert page.locator("#catalog-tools").is_visible()


def test_group_disclosure_search_and_poster_pane(workspace):
    page, base = workspace
    page.goto(base + "/?group=Category")
    toggle = page.locator(".group-toggle").first
    toggle.press("ArrowLeft")
    assert not page.locator("#movie-2").is_visible()
    assert page.locator("#movie-1").is_visible()
    toggle.press("ArrowRight")
    assert page.locator("#movie-2").is_visible()
    page.goto(base + "/?layout=Poster")
    assert "No poster assigned" in page.locator("#catalog-preview").inner_text()
    page.locator("#movie-1").press("z")
    page.locator("#movie-51:focus").wait_for()
    page.keyboard.press("F3")
    page.locator("#movie-1:focus").wait_for()
    page.keyboard.press("Shift+F3")
    page.locator("#movie-51:focus").wait_for()
    page.locator("[name=q]").fill("Film")
    page.locator("[name=q]").press("Escape")
    page.wait_for_url("**#first-movie")
    assert page.locator("[name=q]").input_value() == ""


def test_localized_command_and_transfer(workspace, tmp_path):
    page, base = workspace
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.locator(".workspace-options").get_by_text("Customize commands").click()
    box = page.locator(".bindings")
    box.locator("input").fill("Toggle selection")
    box.get_by_text("Record shortcut").press("F8")
    box.get_by_text("+ Extras").click()
    page.set_extra_http_headers({"Accept-Language": "es"})
    page.goto(base + "/")
    assert page.locator("html").get_attribute("lang") == "es"
    page.locator("#movie-1").press("F8")
    assert page.locator("[name=select_1]").is_checked()
    page.locator(".binding-tools button").click()
    assert not page.locator("[name=select_1]").is_checked()
    page.set_extra_http_headers({"Accept-Language": "en"})
    page.evaluate("""localStorage.setItem('amc-workspace-v1', JSON.stringify({
        toolbar:['edit','select'],hidden:['previous']
    }))""")
    page.goto(base + "/preferences")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download settings").click()
    path = tmp_path / "settings.json"
    downloaded.value.save_as(path)
    page.evaluate("localStorage.removeItem('amc-ui-bindings')")
    page.evaluate("localStorage.removeItem('amc-workspace-v1')")
    page.locator(".transfer-panel input").set_input_files(path)
    page.get_by_role("button", name="Restore settings", exact=True).click()
    page.wait_for_url("**/preferences?restored=1")
    tools = page.evaluate("JSON.parse(localStorage.getItem('amc-workspace-v1'))")
    assert tools["toolbar"] == ["edit", "select"] and tools["hidden"] == ["previous"]
    page.goto(base + "/")
    page.locator("#movie-1").press("F8")
    assert page.locator("[name=select_1]").is_checked()


def test_group_scope_and_draft(workspace):
    page, base = workspace
    page.goto(base + "/?group=Category&layout=Details")
    toggle = page.locator(".group-toggle").first
    toggle.click()
    page.locator("#catalog-preview[data-number='1']").wait_for()
    assert page.locator(".active-movie").is_visible()
    page.locator("#invert-page").click()
    assert page.locator("tr[hidden] input:checked").count() == 0
    assert page.locator("input[form=batch-selection]:checked").count() == 26
    page.locator("#clear-selection").click()
    page.reload()
    assert toggle.get_attribute("aria-expanded") == "false"
    toggle.click()
    page.locator("#movie-2").focus()
    page.locator("[data-tool=dock]").click()
    draft = page.locator(".movie-dock [name=title]")
    draft.fill("Keep me")
    toggle.click()
    prompt = page.locator(".traversal-choice")
    prompt.get_by_text("Cancel").click()
    assert draft.input_value() == "Keep me" and page.locator("#movie-2").is_visible()
    draft.press("Escape")
    prompt.get_by_text("Discard").click()
    page.goto(base + "/?group=Category&group_closed=1")
    page.locator(".group-toggle").last.click()
    page.locator(".group-list ul a[href^='/movie/']").first.wait_for()
    page.get_by_role("button", name="Show more movies").click()
    page.locator(".group-list ul a[href^='/movie/51?']").wait_for()


def test_keyboard_edges_ranges_and_multiword_title(workspace):
    page, base = workspace
    page.goto(base + "/?size=25&layout=Details")
    page.locator("#movie-1").focus()
    page.keyboard.type("Film 2")
    assert page.locator("#movie-2:focus").count()
    assert page.locator("#batch-count").inner_text() == "0 selected"
    page.keyboard.press("Shift+ArrowDown")
    assert page.locator("#batch-count").inner_text() == "2 selected"
    page.keyboard.press("End")
    page.locator("#movie-51:focus").wait_for()
    page.keyboard.press("Home")
    page.locator("#movie-1:focus").wait_for()
    page.keyboard.type("Film 45")
    page.locator("#movie-45:focus").wait_for()
    assert page.locator("#batch-count").inner_text() == "2 selected"
    page.locator("#clear-selection").click()
    page.goto(base + "/?layout=Posters")
    page.locator("#movie-1").press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowLeft")
    assert page.locator("#batch-count").inner_text() == "2 selected"
    page.locator("#clear-selection").click()
    page.locator("#movie-12").press("Shift+ArrowRight")
    assert page.locator("#batch-count").inner_text() == "2 selected"
    assert page.locator("[name=select_12]").is_checked()
    assert page.locator("[name=select_13]").is_checked()


@pytest.mark.parametrize("workspace", ["overlap"], indirect=True)
def test_overlapping_categories_have_one_shared_selection(workspace):
    page, base = workspace
    page.goto(base + "/?group=Category&layout=Details")
    copy = page.locator("#movie-1-copy2")
    copy.press("Space")
    assert page.locator("#batch-count").inner_text() == "1 selected"
    assert page.locator("[name=select_1]").is_checked()
    assert page.locator("[data-copy-of=select_1]").is_checked()
    page.locator(".group-toggle").first.click()
    assert copy.is_visible()
    copy.press("Space")
    assert page.locator("#batch-count").inner_text() == "0 selected"
    page.locator("#select-page").check()
    assert page.locator("#batch-count").inner_text() == "26 selected"
    assert (
        page.locator("#batch-selection").evaluate(
            "form=>new FormData(form).getAll('select_1').length"
        )
        == 1
    )


def test_selection_follows_filter_across_view_changes(workspace):
    page, base = workspace
    page.goto(base + "/?size=25")
    page.locator("[name=select_2]").check()
    count = page.locator("#batch-count")
    for query in (
        "size=25&sort=title&desc=1&sort2=year",
        "widths=title:310&columns=number,title",
        "group=Category&group_closed=1",
        "layout=Posters",
    ):
        page.goto(base + "/?" + query)
        assert count.inner_text() == "1 selected"
    page.goto(base + "/?q=Film")
    assert count.inner_text() == "0 selected"
    page.goto(base + "/")
    assert page.locator("[name=select_2]").is_checked()


@pytest.mark.parametrize(
    "layout,forward,back", [("Table", "Down", "Up"), ("Posters", "Right", "Left")]
)
def test_keyboard_range_extends_and_shrinks_across_pages(workspace, layout, forward, back):
    page, base = workspace
    page.goto(base + "/?size=25&layout=" + layout)
    page.locator("[name=select_1]").check()
    page.locator("#movie-24").focus()
    count = page.locator("#batch-count")
    for number, key, total in (
        (25, forward, 3),
        (26, forward, 4),
        (27, forward, 5),
        (26, back, 4),
        (25, back, 3),
        (24, back, 2),
        (23, back, 3),
    ):
        page.keyboard.press("Shift+Arrow" + key)
        page.locator(f"#movie-{number}:focus").wait_for()
        assert count.inner_text() == f"{total} selected"
    assert page.locator("[name=select_1]").is_checked()
    assert not page.locator("[name=select_25]").is_checked()


def test_table_actions_do_not_cover_movie_links_or_editors(workspace):
    page, base = workspace
    page.set_extra_http_headers({"Accept-Language": "es"})
    page.goto(base + "/?columns=title,year,director")
    row = page.locator("tr[data-drop-number='1']")
    for width in (1280, 1050, 820, 390, 320):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert row.evaluate("""row => {
          const actions = row.querySelector(".row-actions").closest("td").getBoundingClientRect();
          return [...row.querySelectorAll(".edit-cell")].every(button => {
            const rect = button.getBoundingClientRect();
            const link = button.parentElement.querySelector("a")?.getBoundingClientRect();
            return rect.left >= actions.right - 1 && (!link || rect.left >= link.right - 1 ||
              rect.top >= link.bottom - 1 || rect.bottom <= link.top + 1);
          });
        }"""), width
    row.locator("[data-cell=director] .edit-cell").click()
    row.locator(".cell-form input").press("Escape")
    row.locator(".row-actions summary").click()
    assert row.locator(".row-actions[open]").count() == 1


def test_compact_header_and_cancel_movie_draft(workspace):
    page, base = workspace
    page.set_viewport_size({"width": 1200, "height": 780})
    page.goto(base + "/?q=Film")
    assert page.locator("header.catalog-header").bounding_box()["height"] < 65
    row = page.locator("#movie-1").locator("xpath=ancestor::tr")
    assert row.locator("td").first.bounding_box()["width"] < 150
    row.locator("a[href^='/edit/1?']").click()
    actions = page.locator(".editor-actions")
    assert actions.locator(".editor-identity").inner_text() == "Film 1"
    page.locator("[name=title]").fill("Keep this draft")
    page.once("dialog", lambda dialog: dialog.dismiss())
    actions.locator(".editor-cancel").click()
    assert page.locator("[name=title]").input_value() == "Keep this draft"
    page.once("dialog", lambda dialog: dialog.accept())
    actions.locator(".editor-cancel").click()
    page.wait_for_url("**#movie-1")
    assert page.locator("[name=q]").input_value() == "Film"
    assert page.locator("#movie-1").inner_text() == "Film 1"


@pytest.mark.parametrize("workspace", ["poster"], indirect=True)
def test_classic_workspace_round_trip(workspace):
    page, base = workspace
    page.goto(base + "/?q=Film&columns=year,title&widths=title:450&sort=title")
    page.locator("#movie-2").focus()
    page.get_by_role("button", name="Workspace", exact=True).click()
    options = page.locator(".workspace-options")
    options.locator("[data-setting=lines]").uncheck()
    options.get_by_role("button", name="Classic AMC").click()
    page.wait_for_selector(".catalog-split")
    assert not page.locator("#catalog-tools").is_visible()
    assert page.locator("colgroup").get_attribute("data-columns") == "poster,number,title"
    assert page.locator("#catalog-preview").get_attribute("data-number") == "2"
    panel = page.locator("#catalog-preview [data-section=general]")
    poster = panel.locator("img").bounding_box()
    fields = panel.locator("dl").bounding_box()
    assert poster["x"] + poster["width"] < fields["x"]
    assert fields["y"] + fields["height"] <= 800
    page.set_viewport_size({"width": 390, "height": 820})
    poster = panel.locator("img").bounding_box()
    assert poster["y"] + poster["height"] <= panel.locator("dl").bounding_box()["y"]
    page.set_viewport_size({"width": 1366, "height": 800})
    assert page.locator("#catalog-keyboard").get_attribute("data-double-click") == "dock"
    assert page.locator("[name=q]").input_value() == "Film"
    assert page.locator("[name=sort]").input_value() == "title"
    previous = page.evaluate("JSON.parse(localStorage['amc-workspace-v1']).beforeClassic")
    assert set(previous) == {"settings", "layout", "columns", "widths"}
    page.get_by_role("button", name="Workspace", exact=True).click()
    options.get_by_role("button", name="Restore previous workspace").click()
    page.wait_for_selector("colgroup[data-columns='year,title']", state="attached")
    assert page.locator("#catalog-tools").is_visible()
    assert not page.locator(".catalog-split").count()
    assert page.locator("[name=widths]").input_value() == "title:450"
    assert page.locator("[name=q]").input_value() == "Film"
    assert not page.locator(".catalog-workspace.grid-lines").count()


def test_classic_menu_depth_and_density(workspace):
    page, _ = workspace
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.locator(".workspace-options").get_by_role("button", name="Classic AMC").click()
    page.wait_for_selector(".classic-amc .catalog-split")
    menus = page.locator(".command-bar > details > summary")
    assert menus.all_text_contents() == ["File", "Movie", "Display", "Tools", "Help"]
    page.set_viewport_size({"width": 1024, "height": 780})
    first = page.locator("tbody tr").first.bounding_box()
    assert first["y"] < 360
    assert first["height"] < 65
    assert page.locator(".command-bar").bounding_box()["height"] < 60
    strip = page.locator(".movie-strip")
    strip.locator("[data-tool=remove]").click()
    assert page.locator(".movie-operation [name=confirm]").is_visible()
    page.keyboard.press("Escape")
    page.locator("#movie-1").press("Shift+F10")
    assert page.locator(".movie-popup button").all_text_contents()[:2] == [
        "Add movie",
        "Remove movie",
    ]
    page.keyboard.press("Escape")
    strip.locator("[data-tool=find]").click()
    assert page.locator(".catalog-search [name=q]:focus").count()
    page.keyboard.press("F10")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowDown")
    assert page.locator(".command-bar summary:focus").text_content() == "Sort by"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.locator(".command-bar summary:focus").text_content() == "Groups formatting"
    page.keyboard.press("ArrowRight")
    page.keyboard.press("End")
    rounding = page.locator(".command-bar summary", has_text="Kind of rounding")
    rounding.press("ArrowRight")
    assert page.locator(".command-bar button:focus").text_content() == "Round down"
    assert (
        page.locator(
            ".command-bar details details details button[aria-pressed=true]"
        ).text_content()
        == "Round to nearest"
    )
    page.keyboard.press("Escape")
    assert page.locator(".command-bar summary:focus").text_content() == "Kind of rounding"
    rounding.press("ArrowRight")
    page.keyboard.press("Enter")
    page.wait_for_url("**/*group_round=down*")
    assert page.locator("[name=group_round]").input_value() == "down"
    page.set_viewport_size({"width": 390, "height": 780})
    assert page.locator(".selection-panel").bounding_box()["height"] < 80
    assert not page.locator("#selection-tools").is_visible()
    page.locator(".selection-toggle").click()
    page.locator("#select-page").check()
    page.locator(".selection-toggle").click()
    assert page.locator("#batch-count").is_visible()


def test_touch_star_vintage_and_classic_selection(tmp_path):
    """Check that the chart scrolls inside its panel and the selection toggle takes one tap."""
    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "Stars.json")
    service.add_many(
        [Movie(title=f"Film {number}", year=2001, rating=number + 0.3) for number in range(1, 10)]
    )
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(
            viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True
        )
        page.set_default_timeout(10000)
        page.add_init_script("""localStorage.setItem("amc-ui-chart",
            JSON.stringify({by:"category",chart:"pie",every:true,legend:false}));""")
        page.goto(base + "/statistics", wait_until="networkidle")
        assert page.url == base + "/statistics"
        page.reload(wait_until="networkidle")
        assert page.url == base + "/statistics"
        assert page.locator("#statistics-chart svg").is_visible()
        assert page.locator("[name=by]").input_value() == "star_vintage"
        assert page.locator("[name=chart]").input_value() == "bars"
        assert not page.locator("main table:visible").count()
        assert not page.locator("form[action='/statistics']").is_visible()
        assert page.locator("svg .amc-mark").count() == 9
        page.locator(".chart-data summary").tap()
        assert "2001 · 8–8.9" in page.locator("body").inner_text()
        page.goto(base + "/statistics?by=category&chart=pie&scope=Selected&numbers=8")
        page.get_by_role("link", name="Star Vintage", exact=True).tap()
        page.wait_for_url("**by=star_vintage&chart=bars")
        assert page.locator("[name=numbers]").input_value() == "8"
        assert page.locator("[name=chart]").input_value() == "bars"
        assert "Star Vintage" in page.locator("svg title").first.text_content()
        assert "2001 · 8–8.9" in page.locator("svg .amc-mark title").text_content()
        assert not page.locator("main table:visible").count()
        assert "chart=bars" in page.locator("a[href^='/statistics.svg']").get_attribute("href")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert page.locator("a[href^='/statistics.csv']").count()
        page.get_by_role("link", name="Catalog statistics", exact=True).tap()
        page.wait_for_url("**by=category&chart=auto")
        assert page.locator("[name=numbers]").input_value() == "8"
        assert page.locator("[name=scope]").input_value() == "Selected"
        assert page.locator("[name=by]").is_visible()
        assert page.locator(".stat-summary").is_visible()
        assert page.get_by_role("heading", name="Rating distribution").is_visible()
        page.locator("[name=by]").select_option("year")
        page.locator("form[action='/statistics'] button").tap()
        page.wait_for_url("**by=year**")
        assert "Year" in page.locator("svg title").first.text_content()
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.get_by_role("button", name="Workspace", exact=True).tap()
        page.locator(".workspace-options").get_by_role("button", name="Classic AMC").tap()
        page.wait_for_selector(".classic-amc")
        page.locator(".selection-toggle").tap()
        assert page.locator("#selection-tools").is_visible()
        browser.close()


def test_classic_initials_and_local_submenu_wrap(workspace):
    page, _ = workspace
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.locator(".workspace-options").get_by_role("button", name="Classic AMC").click()
    page.wait_for_selector(".classic-amc .catalog-split")
    page.locator("#movie-1").press("F10")
    page.keyboard.press("d")
    assert page.locator(".command-bar summary:focus").inner_text() == "Sort by"
    page.keyboard.press("Enter")
    first = page.locator(".command-bar details details[open] > button").first
    last = page.locator(".command-bar details details[open] > button").last
    assert first.evaluate("b=>b===document.activeElement")
    page.keyboard.press("ArrowUp")
    assert last.evaluate("b=>b===document.activeElement")
    page.keyboard.press("ArrowDown")
    assert first.evaluate("b=>b===document.activeElement")
    page.keyboard.press("ArrowLeft")
    assert page.locator(".command-bar summary:focus").inner_text() == "Sort by"
    page.keyboard.press("Escape")
    assert page.locator(".command-bar summary:focus").inner_text() == "Display"
    page.keyboard.press("Escape")
    assert page.locator("#movie-1:focus").count()


def test_toolbar_context_menu_tracks_workspace_and_classic_choices(workspace):
    page, _ = workspace
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.locator(".workspace-options").get_by_role("button", name="Classic AMC").click()
    page.wait_for_selector(".classic-amc .catalog-split")
    page.evaluate("""localStorage.setItem('amc-ui-bindings',JSON.stringify({bars:{
        Extras:['extras:extras'],Movie:['Movie:Open movie'],Picture:['Picture:View Picture']
    }}))""")
    page.reload()
    toolbar = page.locator(".movie-strip")
    custom = page.locator(".binding-tools [role=toolbar]:visible")
    assert custom.count() == 3
    menu = page.locator(".toolbar-popup")
    picture = toolbar.locator("[data-tool=picture]")
    picture.click(button="right", force=True)
    assert menu.get_by_role("button").all_text_contents() == [
        "Preferences",
        "Show Movie Toolbar",
        "Show Picture Toolbar",
        "Show Extras Toolbar",
        "Show Status Bar",
    ]
    menu.get_by_text("Show Picture Toolbar").click()
    assert not picture.is_visible()
    assert custom.count() == 2
    page.locator(".binding-tools [data-extras] button").press("Shift+F10")
    menu.get_by_text("Show Extras Toolbar").click()
    assert custom.count() == 1
    main = toolbar.locator("[data-tool=next]")
    main.press("Shift+F10")
    assert menu.get_by_text("Show Picture Toolbar").get_attribute("aria-pressed") == "false"
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    assert not page.locator(".current-record").is_visible()
    main.click(button="right")
    menu.get_by_text("Show Movie Toolbar").click()
    assert not main.is_visible()
    assert not custom.count()
    page.reload()
    display = page.locator(".command-bar > details").nth(2)
    display.locator(":scope > summary").click()
    display.get_by_text("Workspace", exact=True).click()
    restore = display.get_by_text("Show Movie Toolbar")
    assert restore.get_attribute("aria-pressed") == "false"
    restore.click()
    assert main.is_visible()
    assert custom.count() == 1
    main.press("Shift+F10")
    page.keyboard.press("Escape")
    assert main.evaluate("e=>document.activeElement===e")
    page.get_by_role("button", name="Workspace", exact=True).click()
    options = page.locator(".workspace-options")
    assert options.get_by_label("Show Movie Toolbar").is_checked()
    assert not options.get_by_label("Show Status Bar").is_checked()
    assert not options.get_by_label("Show Picture Toolbar").is_checked()
    assert not options.get_by_label("Show Extras Toolbar").is_checked()
    page.keyboard.press("Escape")
    main.press("Shift+F10")
    menu.get_by_text("Preferences", exact=True).click()
    page.wait_for_url("**/preferences*")


def test_catalog_refresh_preserves_filter_active_movie_and_selection(workspace, tmp_path):
    page, base = workspace
    page.goto(base + "/?q=Film&sort=title")
    row = page.locator("#movie-2")
    row.press("Space")
    service = CatalogService(tmp_path / "Collection.json")
    service.add(Movie(title="Film 99"))
    with page.expect_navigation():
        row.press("F5")
    page.wait_for_selector("#movie-2:focus")
    assert page.locator("[name=q]").input_value() == "Film"
    assert page.locator("[name=sort]").input_value() == "title"
    assert page.locator("#movie-52").is_visible()
    assert row.locator("xpath=ancestor::tr").locator("input[form=batch-selection]").is_checked()
