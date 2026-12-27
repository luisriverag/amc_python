"""Background scans keep focus, remain cancellable and collect the result only once."""

from threading import Event

import pytest
from test_web_table_browser import catalog_browser as catalog_browser

from amc import web_health


@pytest.mark.parametrize("interrupt", [False, True])
def test_live_scan_progress(catalog_browser, monkeypatch, interrupt):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    advance, finish = Event(), Event()
    current = "<b>" + "LongTitle" * 50 + "</b>"

    def inspect(catalog, pictures, progress):
        progress(0, 4, "First")
        assert advance.wait(25)
        progress(3, 4, current)
        assert finish.wait(25)
        return web_health.Report()

    monkeypatch.setattr(web_health, "inspect", inspect)
    try:
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/preferences")
        page.get_by_label("Job notifications").select_option("tab")
        page.goto(base + "/manage")
        page.get_by_role("button", name="Check catalog health in background").click()
        box = page.get_by_label("Refresh automatically")
        box.focus()
        assert box.is_checked()
        assert page.locator("#processed").get_attribute("role") == "status"
        page.evaluate("window.originalDocument = document")
        if interrupt:
            page.context.set_offline(True)
        advance.set()
        if interrupt:
            page.get_by_text("Automatic refresh stopped.", exact=False).wait_for()
            assert not box.is_checked()
            page.context.set_offline(False)
            page.get_by_role("button", name="Cancel preview").click()
            page.wait_for_url(base + "/manage")
        else:
            page.locator(".job-percent", has_text="75%").wait_for()
            assert page.evaluate("window.originalDocument === document")
            assert box.evaluate("e => e === document.activeElement")
            assert page.locator("progress").get_attribute("value") == "3"
            assert page.locator(".job-status bdi").inner_text() == current
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            finish.set()
            page.get_by_text("No issues found. The catalog looks healthy.").wait_for()
            banner = page.locator(".job-alert")
            assert "Job update available" in banner.inner_text()
            assert current not in banner.inner_text()
            banner.get_by_role("button").click()
            assert not banner.count()
        assert not errors
    finally:
        advance.set()
        finish.set()
        page.close()


def test_script_live_progress_reconnect_prompt_and_cancel(tmp_path, monkeypatch):
    import shutil

    from test_access_table import web_server

    from amc import web
    from amc.application import CatalogService
    from amc.model import Movie

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    before = service.path.read_bytes()
    (tmp_path / "ask.ifs").write_text(
        "var answer: string; begin Input('Title','Value',answer); SetField(fieldComments,answer); end.",
        encoding="utf-8",
    )
    release = Event()
    ask = web.ScriptJob.ask

    def pause(self, *args, **kwargs):
        assert release.wait(30)
        return ask(self, *args, **kwargs)

    monkeypatch.setattr(web.ScriptJob, "ask", pause)
    with (
        web_server(service.path, scripts_dir=tmp_path) as (state, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def preview():
            page.goto(base + "/manage/scripts?script=ask.ifs&numbers=1&scope=Selected")
            page.locator("input[name=background]").check()
            page.get_by_text("Preview script", exact=True).click()

        try:
            page.goto(base + "/login")
            page.locator("[name=secret]").fill("test-editor-secret")
            page.locator("[name=secret]").press("Enter")
            page.wait_for_url(base + "/")
            preview()
            box = page.get_by_label("Refresh automatically")
            box.focus()
            page.evaluate("window.originalDocument = document")
            with page.expect_response(
                lambda r: (
                    r.url.endswith("/scripts/progress")
                    and "status_only=1" in (r.request.post_data or "")
                )
            ) as status:
                pass
            assert status.value.ok
            assert page.evaluate("window.originalDocument === document")
            assert box.evaluate("e => e === document.activeElement")
            page.context.set_offline(True)
            page.get_by_text("Automatic refresh stopped.", exact=False).wait_for()
            page.context.set_offline(False)
            release.set()
            box.check()
            page.locator("[name=answer]").fill("My answer")
            assert not page.locator("form[data-poll]").count()
            page.get_by_role("button", name="Answer", exact=True).click()
            page.locator(".script-preview", has_text="My answer").wait_for()
            assert not state.jobs
            release.clear()
            preview()
            page.get_by_role("button", name="Cancel preview").click()
            page.get_by_text("Preview cancelled.").wait_for()
            assert not state.jobs
            assert not errors
            assert service.path.read_bytes() == before
        finally:
            release.set()
            browser.close()
