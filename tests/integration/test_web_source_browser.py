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


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_script_files_selection_and_template_download(tmp_path):
    from zipfile import ZipFile

    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    original = tmp_path / "source.ifs"
    original.write_text("begin SetField(fieldComments,'More'); end.")
    with (
        web_server(service.path, scripts_dir=scripts) as (_, request),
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
        page.goto(base + "/manage/scripts")
        page.get_by_text("Open a local script", exact=True).click()
        page.locator("[name=open_script]").set_input_files(original)
        page.get_by_role("button", name="Upload and open").click()
        editor = page.locator(".script-source")
        assert editor.input_value() == original.read_text()
        editor.fill(
            "var i: integer; begin i:=AddExtra; SetExtraField(i,extraFieldTitle,'New'); SetField(fieldDirector,'A'); end."
        )
        page.locator("[name=copy_name]").fill("copy")
        page.locator("[value=save_as]").click()
        page.wait_for_url("**/edit?script=copy.ifs")
        assert (scripts / "source.ifs").read_text() == original.read_text()
        assert "AddExtra" in (scripts / "copy.ifs").read_text()
        page.goto(base + "/manage/scripts")
        assert page.get_by_text("copy.ifs", exact=True).first.is_visible()

        def toggle():
            for value in ("1", "0", "1"):
                page.locator(f"[data-script-check='{value}']").click()
                boxes = page.locator(".script-changes [type=checkbox]")
                assert boxes.count() >= 2
                assert boxes.evaluate_all(
                    "(boxes,on)=>boxes.every(box=>box.checked===on)", value == "1"
                )

        page.goto(base + "/manage/scripts/locks")
        toggle()
        page.goto(base + "/manage/scripts?script=copy.ifs&numbers=1")
        page.locator("[name=background]").uncheck()
        page.get_by_role("button", name="Preview script").click()
        toggle()
        page.goto(base + "/manage/template")
        page.locator("#template").fill("<b>$$ITEM_FORMATTEDTITLE</b>")
        with page.expect_download() as downloaded:
            page.locator("[value=archive]").click()
        with ZipFile(downloaded.value.path()) as archive:
            assert sorted(archive.namelist()) == ["1.html", "index.html"]
            assert b"<b>Heat</b>" in archive.read("index.html")
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_script_property_lists_keep_original_parameters(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    script = scripts / "options.ifs"
    script.write_bytes(
        b"(*\r\n[Infos]\r\nTitle=Test\r\n[Options]\r\nMode=1|1|1=One|2=Two\r\n[Parameters]\r\nApiKey=hidden-value|hidden-value|Key\r\n*)\r\nbegin end."
    )
    with (
        web_server(service.path, scripts_dir=scripts) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 390, "height": 800})
        page.set_default_timeout(6000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/scripts/properties?script=options.ifs")
        assert "hidden-value" not in page.content()
        form = page.locator(".script-properties")
        choices = form.locator(".script-choices").first
        choices.locator("select").select_option("2")

        def press(box, label):
            box.get_by_role("button", name=label, exact=True).click()

        press(choices, "Move up")
        press(choices, "Move down")
        press(choices, "Add value")
        press(choices, "Remove value")
        assert form.locator("[name=option_0_choices]").input_value() == "1=One\n2=Two"
        for kind in ("option", "parameter"):
            press(form, "New " + kind)
            name = form.locator(f"[name={kind}_1_name]")
            name.fill("Other" + kind)
            if kind == "option":
                form.locator("[name=option_1_choices]").fill("0=Yes")
            bar = name.locator("xpath=ancestor::fieldset").locator(".script-row-buttons")
            press(bar, "Move up")
            press(bar, "Move down")
            press(bar, "Move up")
            first = form.locator(f"[name={kind}_0_name]").locator("xpath=ancestor::fieldset")
            press(first.locator(".script-row-buttons"), "Remove")
            form.get_by_role("button", name="Restore").click()
        press(form, "Save properties")
        page.wait_for_load_state()
        data = script.read_bytes()
        assert data.index(b"Otherparameter=") < data.index(b"ApiKey=hidden-value")
        assert data.index(b"Otheroption=") < data.index(b"Mode=")
        assert data.endswith(b"begin end.")
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_template_files_and_save_as(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 390, "height": 800})
        page.set_default_timeout(6000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/manage/template")
        editor = page.locator("#template")
        text = "Café <b>$$ITEM_ORIGINALTITLE</b>"
        with page.expect_file_chooser() as picker:
            page.get_by_role("button", name="Open template").click()
        picker.value.set_files(
            {"name": "Film.tpl", "mimeType": "text/plain", "buffer": text.encode()}
        )
        page.wait_for_function("document.querySelector('#template').value.startsWith('Café')")
        with page.expect_download() as save:
            page.get_by_role("button", name="Download template").click()
        assert save.value.suggested_filename == "Film.tpl"
        assert save.value.path().read_text(encoding="utf-8") == text
        page.locator("button[value=save]").click()
        page.get_by_role("link", name="Film", exact=True).wait_for()
        editor.fill("Changed")
        page.once("dialog", lambda d: d.accept("Copy"))
        page.get_by_role("button", name="Save As", exact=True).click()
        page.get_by_role("link", name="Copy", exact=True).wait_for()
        page.get_by_role("link", name="Film", exact=True).click()
        assert editor.input_value() == text
        page.get_by_role("button", name="New template").click()
        assert not editor.input_value() and not page.locator("button[value=delete]").count()
        browser.close()
