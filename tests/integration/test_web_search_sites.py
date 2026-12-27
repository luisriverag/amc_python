"""Desktop search site editing is shared, revision checked and inert until saved."""

import json
from urllib.parse import urlsplit

from test_web_editor import editor_server, field, login
from test_web_grouping import service as service
from test_web_table_browser import catalog_browser as catalog_browser

from amc.search_sites import read_sites

PATH = "/manage/search-sites"


def test_sample_preview_and_conflict_preserve_draft(service):
    target = service.path.parent / "web-search-sites.json"
    with editor_server(service) as request:
        assert request(PATH)[0] == 403
        cookie, csrf = login(request)
        page = request(PATH, cookie=cookie)[2]
        assert b"[Shelf]" in page and b"&lt;Top&gt;" not in page
        assert b"Aper" in request(PATH, cookie=cookie, language="fr")[2]
        assert b"Vista previa de enlaces" in request(PATH, cookie=cookie, language="es")[2]
        rows = [
            ["Name | with pipe", "https://example.test/%s?q=[Director]&year=[Year]&extra=[Shelf]"],
            ["-", ""],
            ["<Other>", "https://another.test/%s"],
        ]
        form = dict(site_rows=json.dumps(rows), revision=field(page, "revision"))
        assert request(PATH, cookie=cookie, form=form)[0] == 403
        form["csrf"] = csrf
        status, _, page = request(PATH, cookie=cookie, form=dict(form, site_action="preview"))
        assert status == 200 and not target.exists()
        assert b"Night%20%26%20Day?q=L%C3%A9a%20Roy&amp;year=2001&amp;extra=" in page
        assert b"href='https://example.test/" not in page
        assert b"&lt;Other&gt;" in page and b"<Other>" not in page
        bad = json.dumps([["Test", "javascript:alert(1)"]])
        status, _, page = request(PATH, cookie=cookie, form=dict(form, site_rows=bad))
        assert status == 422 and b"javascript:alert(1)" in page
        assert not target.exists()
        assert request(PATH, cookie=cookie, form=form)[0] == 303
        assert read_sites(target)[0].name == "Name | with pipe"
        assert b"role='separator'" in request("/movie/1", cookie=cookie)[2]
        stale = json.dumps([["Lost", "https://other.test/%s?x=1&y=2"]])
        status, _, page = request(PATH, cookie=cookie, form=dict(form, site_rows=stale))
        assert status == 409 and b"Lost | https://other.test/%s?x=1&amp;y=2" in page
        assert read_sites(target)[0].name == "Name | with pipe"


def test_plain_text_recover_and_preview(service):
    target = service.path.parent / "web-search-sites.json"
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(PATH, cookie=cookie)[2]
        form = dict(csrf=csrf, revision=field(page, "revision"))
        for bad in ("{}", "[42]", "[[1, 2]]", '[["test","url","extra"]]'):
            assert request(PATH, cookie=cookie, form=dict(form, site_rows=bad))[0] == 422
        status, _, page = request(PATH, cookie=cookie, form=dict(form, sites="Bad | https://%s/"))
        assert status == 422 and b"Bad | https://%s/" in page
        status, _, page = request(
            PATH,
            cookie=cookie,
            form=dict(form, sites="A | https://a.test/%s", site_action="preview"),
        )
        assert status == 200 and b"Night%20%26%20Day" in page
        assert not target.exists()
        assert request(PATH, cookie=cookie, form=dict(form, sites=""))[0] == 303
        assert read_sites(target) == ()


def test_browser_edit_order_insert_sample_and_reset(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 360, "height": 800})
    page.set_default_timeout(5000)
    contacted = []
    page.on("request", lambda r: contacted.append(urlsplit(r.url).hostname))
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + PATH)
    assert page.locator("#site-list button").count() == 7
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#site-add").click()
    page.locator("#site-name").fill("Cinema")
    address = page.locator("#site-address")
    address.fill("https://cinema.example/?q=%s&year=NA")
    address.evaluate("e => e.setSelectionRange(e.value.length-2,e.value.length)")
    page.locator("#site-insert").select_option("[Year]")
    assert address.input_value().endswith("year=[Year]")
    page.locator("#site-up").click()
    assert "Cinema" in page.locator("#site-list button").first.inner_text()
    page.locator("#site-line").click()
    assert address.is_disabled()
    page.locator("#site-down").click()
    page.locator("#site-remove").click()
    assert page.locator("#site-list button").count() == 8
    page.locator("#site-as-text").click()
    assert page.locator("[name=sites]").input_value().startswith("Cinema | ")
    page.locator("#site-as-rows").click()
    page.locator("[value=preview]").click()
    assert "Night%20%26%20Day&year=2001" in page.locator(".site-samples").inner_text()
    assert page.locator(".site-samples a").count() == 0
    assert set(contacted) == {"127.0.0.1"}
    page.locator("#site-form [value=save]").click()
    page.wait_for_url(base + PATH)
    page.goto(base + "/movie/1")
    assert page.locator(".search-links a").first.inner_text() == "Cinema"
    page.goto(base + PATH)
    page.on("dialog", lambda d: d.accept())
    page.locator("#site-standard").click()
    assert page.locator("#site-list button").count() == 7
    page.reload()
    assert page.locator("#site-list button").count() == 8
