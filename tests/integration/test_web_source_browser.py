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
