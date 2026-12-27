"""Access and redaction checks for the browser's diagnostics page."""

import re

import pytest
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie


@pytest.fixture
def service(tmp_path):
    catalog = CatalogService(tmp_path / "personal-library.json")
    catalog.add(
        Movie(
            title="Confidential film",
            comments="Private review",
            borrower="Secret borrower",
            picture=str(tmp_path / "sensitive-folder" / "missing-cover.jpg"),
        )
    )
    return catalog


@pytest.mark.parametrize("private", [False, True])
def test_bugs_page_for_visitors_and_readers(service, private):
    with editor_server(service, private=private) as request:
        cookie = ""
        if private:
            status, headers, _ = request("/bugs")
            assert status == 303 and headers["Location"] == "/login"
            status, headers, _ = request("/login", form={"secret": "reader-key"})
            assert status == 303
            cookie = headers["Set-Cookie"].split(";", 1)[0]
        home = request("/", cookie=cookie)[2]
        menu = re.search(rb"<nav[^>]*id='catalog-menu'[^>]*>(.*?)</nav>", home, re.S)[1]
        assert (
            menu.index(b">Preferences</a>")
            < menu.index(b"href='/bugs'>Bugs</a>")
            < menu.index(b">Help</a>")
        )
        assert request("/poster/1", cookie=cookie)[0] == 404
        status, _, page = request("/bugs", cookie=cookie)
        assert status == 200 and b"Bugs" in page and b"Sign in as an editor" in page
        assert b"Recent requests" not in page and b"Download log" not in page
        assert b"/poster/{number}" not in page and b"/bugs?download=1" not in page
        status, _, body = request("/bugs?download=1", cookie=cookie)
        assert status == 403 and b"/poster/{number}" not in body


def test_editor_log_shows_routes_without_private_request_data(service):
    before = service.path.read_bytes()
    with editor_server(service, private=True) as request:
        cookie, csrf = login(request)
        assert request("/movie/1", cookie=cookie)[0] == 200
        assert request("/poster/1?q=private-search", cookie=cookie)[0] == 404
        request("/unrecognized-private-path", cookie=cookie)
        request("/login", form={"secret": "sensitive-form-value"})
        request("/api/v1/movies", token="sensitive-bearer-value")
        status, _, page = request("/bugs", cookie=cookie)
        assert status == 200 and b"Recent requests" in page
        assert b"/poster/{number}" in page and b"404" in page
        assert b"/bugs?download=1" in page and b"Download log" in page
        assert b"Server checks" in page and b"GET /movie/{number}" in page
        status, _, errors = request("/bugs?errors=1", cookie=cookie)
        assert status == 200 and b"GET /poster/{number}" in errors
        assert b"GET /movie/{number}" not in errors
        status, headers, log = request("/bugs?download=1", cookie=cookie)
        assert status == 200 and headers["Content-Type"].startswith("text/plain")
        assert "attachment" in headers["Content-Disposition"]
        assert any(b"404" in row and b"/poster/{number}" in row for row in log.splitlines())
        for value in (
            "test-editor-secret",
            cookie.partition("=")[2],
            csrf,
            "sensitive-form-value",
            "sensitive-bearer-value",
            "private-search",
            "unrecognized-private-path",
            "/poster/1",
            str(service.path.parent),
            service.path.name,
            "sensitive-folder",
            "missing-cover.jpg",
            "Confidential film",
            "Private review",
            "Secret borrower",
        ):
            assert value.encode() not in log
        assert request("/logout", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert request("/bugs?download=1", cookie=cookie)[0] in (303, 403)
    assert service.path.read_bytes() == before


def test_request_log_evicts_oldest_hits_and_filters_only_retained_errors():
    from time import monotonic

    from amc.web_bugs import RequestLog

    log = RequestLog()
    assert log.snapshot() == ""
    log.record("GET", "/poster/1", 404, monotonic())
    log.record("GET", "/movie/1", 403, monotonic())
    for _ in range(248):
        log.record("GET", "/preferences", 200, monotonic())
    assert len(log.snapshot().splitlines()) == 250
    assert len(log.snapshot(errors=True).splitlines()) == 2

    # Viewing diagnostics does not evict records or count as a new request.
    full = log.snapshot()
    log.record("GET", "/bugs?errors=1", 200, monotonic())
    assert log.snapshot() == full

    log.record("GET", "/reports", 200, monotonic())
    retained = log.snapshot().splitlines()
    assert len(retained) == 250
    assert "GET /reports" in retained[0] and "GET /movie/{number}" in retained[-1]
    assert "GET /poster/{number}" not in log.snapshot()
    assert log.snapshot(errors=True) == retained[-1]

    log.record("GET", "/help", 200, monotonic())
    assert len(log.snapshot().splitlines()) == 250
    assert log.snapshot(errors=True) == ""


def test_legacy_catalog_explains_missing_edit_controls(tmp_path):
    import shutil
    from pathlib import Path

    source = Path(__file__).parents[1] / "fixtures/native-empty-one-movie/one-movie-4.1.amc"
    target = tmp_path / "legacy.amc"
    shutil.copyfile(source, target)
    service = CatalogService(target)
    with editor_server(service) as request:
        _, headers, _ = request("/login", form={"secret": "test-editor-secret"})
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        home = request("/", cookie=cookie)[2]
        assert b"Read-only" in home and b"Add movie" not in home
        status, _, page = request("/bugs", cookie=cookie)
        assert status == 200 and b".AMC 4.1" in page and b"AMC 4.2 or JSON" in page
        assert request("/manage", cookie=cookie)[0] == 403
    assert target.read_bytes() == source.read_bytes()


def test_diagnostics_refresh_search_order_and_download(service):
    import shutil
    from time import monotonic

    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    with web_server(service.path) as (state, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1366, "height": 800})
        page.set_default_timeout(7000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        state.requests.record("GET", "/movie/1?q=a-private-term", 200, monotonic() - 10)
        state.requests.record("GET", "/poster/1", 404, monotonic())
        page.goto(base + "/bugs")
        page.get_by_label("Sort by").select_option("ms")
        visible = page.locator(".bug-log tbody tr:visible")
        assert "GET /movie/{number}" in visible.first.inner_text()
        search = page.get_by_role("searchbox")
        search.fill("a-private-term")
        assert not visible.count()
        search.fill("422")
        state.requests.record("POST", "/manage/import", 422, monotonic())
        page.locator("[data-refresh]").click()
        visible.filter(has_text="POST /manage/import").wait_for()
        assert search.input_value() == "422"
        page.get_by_text("Errors only", exact=True).click()
        page.wait_for_url("**/bugs?errors=1")
        assert "GET /movie/{number}" not in page.locator(".bug-log").inner_text()
        with page.expect_download() as downloaded:
            page.locator(".bug-heading a[download]").click()
        content = downloaded.value.path().read_text()
        assert "GET /movie/{number}" not in content and "GET /poster/{number}" in content
        for width in [320, 360, 760, 1024]:
            page.set_viewport_size({"width": width, "height": 760})
            page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
