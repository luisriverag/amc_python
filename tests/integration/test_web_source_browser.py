"""Real textarea behavior under the live script and template colors."""

import shutil

import pytest
from test_access_table import web_server

from amc.application import CatalogService
from amc.model import Movie


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_live_script_and_template_editing(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "sample.ifs"
    script.write_text("begin end.", encoding="utf-8")
    with (
        web_server(service.path, scripts_dir=scripts) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(4000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/scripts/edit?script=sample.ifs")
        editor = page.locator(".source-box textarea")
        paint = page.locator(".source-paint")
        assert paint.locator(".source-keyword").all_inner_texts() == ["begin", "end"]
        assert editor.evaluate("e=>getComputedStyle(e).color") == "rgba(0, 0, 0, 0)"
        source = (
            "begin\n(* many\nlines *)\n"
            + "// comment\n" * 70
            + "SetField(fieldComments, 'It''s "
            + "x" * 150
            + "');\nend."
        )
        editor.fill(source)
        assert paint.text_content() == source
        assert paint.locator(".source-comment").first.text_content() == "(* many\nlines *)"
        assert paint.locator(".source-string").count() == 1
        editor.press("Control+End")
        editor.press("ArrowUp")
        editor.press("End")
        page.wait_for_function("""() => {
            const e=document.querySelector(".source-box textarea");
            const v=document.querySelector(".source-paint");
            return e.scrollLeft>0 && e.scrollTop>0 && e.scrollLeft===v.scrollLeft && e.scrollTop===v.scrollTop;
        }""")
        editor.fill(source + "\n")
        editor.press("Control+End")
        page.wait_for_function("""() => {
            const e=document.querySelector(".source-box textarea");
            return e.scrollTop>0 && [".source-lines",".source-paint"].every(
              selector=>document.querySelector(selector).scrollTop===e.scrollTop);
        }""")
        source += "\n"
        toggle = page.get_by_label("Syntax colors")
        toggle.uncheck()
        assert editor.evaluate("e=>getComputedStyle(e).color") != "rgba(0, 0, 0, 0)"
        assert editor.input_value() == source
        toggle.check()
        editor.fill("begin SetField(fieldComments, 'Text'); end.")
        page.get_by_role("button", name="Validate and save").click()
        assert "SetField" in script.read_text(encoding="utf-8")
        page.goto(base + "/manage/template")
        template = "<b>$$ITEM_ORIGINALTITLE</b>\n<img src=x onerror=alert()>"
        editor.fill(template)
        assert paint.text_content() == template and not paint.locator("img").count()
        assert paint.locator(".source-string").text_content() == "$$ITEM_ORIGINALTITLE"
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        editor.fill("")
        tags = page.locator("[data-insert-into=template]")
        tags.locator("summary").click()
        tags.locator("button").first.click()
        assert editor.input_value() and paint.text_content() == editor.input_value()
        editor.press("End")
        editor.press("x")
        assert paint.text_content().endswith("x")
        editor.press("Control+z")
        assert paint.text_content() == editor.input_value() and not paint.text_content().endswith(
            "x"
        )
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_script_clipboard_cursor_and_debug_controls(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "sample.ifs"
    source = "var x: string;\nbegin\n x := 'abc';\n ShowMessage(x);\nend."
    script.write_text(source)
    with (
        web_server(service.path, scripts_dir=scripts) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
        page.set_default_timeout(4000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/scripts/edit?script=sample.ifs")
        editor = page.locator("textarea.script-source")
        page.locator(".script-copy").click()
        page.wait_for_function(
            "async text => (await navigator.clipboard.readText())===text", arg=source
        )
        editor.fill("")
        page.locator(".script-paste").click()
        page.wait_for_function(
            "text=>document.querySelector('.script-source').value===text", arg=source
        )
        editor.press("Control+End")
        editor.press("ArrowUp")
        page.locator(".cursor-run").click()
        assert page.locator("[name=cursor]").input_value() == "4"
        page.locator(".script-details summary").click()
        assert page.locator(".script-details a").first.is_visible()
        page.locator(".script-details summary").click()
        assert page.locator("select[name=script]").is_visible()
        page.locator("[name=breakpoints]").fill("2,3")
        page.locator("[data-clear=breakpoints]").click()
        assert page.locator("[name=breakpoints]").input_value() == ""
        page.locator(".watch-name").fill("x")
        page.locator(".watch-add").click()
        assert page.locator("[name=watches]").input_value() == "x"
        page.locator("form[action='/manage/scripts/preview'] [name=numbers]").fill("1")
        page.get_by_role("button", name="Preview script").click()
        for _ in range(10):
            if page.locator("[data-remove-watch]").count():
                break
            page.get_by_role("button", name="Check progress").click()
        assert "x = abc" in page.locator(".debug-settings").inner_text()
        page.locator("[data-remove-watch]").click()
        assert page.locator("[name=watches]").input_value() == ""
        page.locator("[name=watches]").fill("x,y")
        page.locator("[data-clear=watches]").click()
        assert page.locator("[name=watches]").input_value() == ""
        page.get_by_role("button", name="Cancel preview").click()
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_after_add_starts_only_a_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("AMC_WEB_CATALOG_URLS", "http://first:6910 http://other:6910")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    (scripts / "sample.ifs").write_text(
        "begin SetField(fieldComments, 'Draft'); end.", encoding="utf-8"
    )
    with (
        web_server(service.path, scripts_dir=scripts) as (state, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.locator(".catalog-servers summary").click()
        link = page.locator(".catalog-servers a").last
        link.evaluate("a => a.addEventListener('click', e => e.preventDefault())")
        link.click()
        page.reload()
        assert page.locator(".catalog-servers a").first.text_content() == "other:6910"
        page.goto(base + "/preferences")
        page.locator("[name=after_add]").select_option("preview")
        page.locator("[name=save][value='1']").click()
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/scripts?script=sample.ifs&numbers=1&scope=Selected")
        page.locator("input[name=background]").uncheck()
        page.get_by_text("Preview script", exact=True).click()
        page.wait_for_url("**/manage/scripts/preview")
        page.goto(base + "/edit/new")
        page.locator("[name=title]").fill("Second")
        with page.expect_response(lambda r: r.url.endswith("/manage/scripts/preview")) as response:
            page.locator("[name=title]").press("Control+s")
        assert response.value.status == 200
        assert state.service.catalog.get(2).comments == ""
        browser.close()
