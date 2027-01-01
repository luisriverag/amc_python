"""Cross-page lending, returns and borrower navigation in a real browser."""

import shutil

import pytest
from test_access_table import EDITOR, web_server

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_loan_selection_sorting_and_check_in_out(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    # Keep the check-in table small while exercising the same paging path.
    monkeypatch.setattr("amc.web_loans._ROWS", 2)
    service = CatalogService(tmp_path / "Collection.json")
    service.add_many(
        [Movie(title=f"Film {number:03}") for number in range(1, 102)]
        + [
            Movie(title=f"Disc {number}", borrower="Pat" if number < 4 else "Sam")
            for number in range(1, 5)
        ]
    )
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on("pageerror", errors.append)
        page.set_default_timeout(7000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill(EDITOR)
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/loans?find=Film")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.locator("#borrower-list a", has_text="On loan").click()
        assert page.locator("#borrower-list li a").all_text_contents() == ["Everyone", "Sam", "Pat"]
        page.locator("#borrower-list a", has_text="Pat").click()
        page.locator("[name=in_102]").check()
        page.locator("#loan-list a[rel=next]").click()
        page.locator("[name=in_104]").check()
        page.locator("#loan-list th a", has_text="Movie").click()
        assert page.locator("#loan-checkin output").inner_text() == "2 selected · 1 out of view"
        assert page.locator("#loan-checkin small").inner_text() == "#102, #104"
        page.locator("#loan-checkin button[value=in]").click()
        page.wait_for_url("**/loans?borrower=Pat")
        current = load(service.path)
        assert [current.get(n).borrower for n in range(102, 106)] == ["", "Pat", "", "Sam"]

        page.goto(base + "/loans?find=Film")
        page.locator("[name=pick_1]").check()
        name = page.locator("#loan-checkout [name=borrower]")
        numbers = page.locator("#loan-checkout [name=numbers]")
        name.fill("Private draft")
        numbers.fill("99, 100")
        page.keyboard.press("Control+f")
        page.keyboard.press("F3")
        page.locator("#movie-list .loan-current [name=pick_1]").wait_for()
        page.keyboard.press("Shift+F3")
        page.locator("#movie-list .loan-current [name=pick_101]").wait_for()
        page.keyboard.press("F3")
        page.locator("#movie-list .loan-current [name=pick_1]").wait_for()
        assert name.input_value() == "Private draft" and numbers.input_value() == "99, 100"
        page.locator("#movie-list a[rel=next]").click()
        page.locator("[name=pick_101]").check()
        assert name.input_value() == "Private draft" and numbers.input_value() == "99, 100"
        assert "Private" not in page.url
        assert "Private draft" not in page.evaluate("JSON.stringify(sessionStorage)")
        page.locator("#movie-list th a", has_text="Movie").click()
        page.locator("#movie-list th[aria-sort=ascending]").wait_for()
        page.locator("#movie-list th a", has_text="Movie").click()
        page.locator("#movie-list th[aria-sort=descending]").wait_for()
        assert name.input_value() == "Private draft" and numbers.input_value() == "99, 100"
        numbers.fill("")
        assert page.locator("#movie-list tbody tr td").first.inner_text() == "101"
        assert page.locator("#loan-checkout output").inner_text() == "2 selected · 1 out of view"
        page.locator("#loan-checkout .loan-selection").get_by_text("Select none").click()
        assert page.locator("#loan-checkout output").inner_text() == "0 selected"
        page.locator("[name=pick_101]").check()
        page.locator("#movie-list a[rel=next]").click()
        page.locator("[name=pick_1]").check()
        page.locator("#borrower-list a", has_text="Sam").click()
        playwright.expect(page.locator("#loan-checkout [name=borrower]")).to_have_value("Sam")
        assert "Sam" not in page.evaluate("sessionStorage.getItem('amc-loan-checkout')")
        page.locator("#loan-checkout button[value=out]").click()
        page.wait_for_url("**/loans?borrower=Sam")
        current = load(service.path)
        assert [current.get(n).borrower for n in (1, 2, 101)] == ["Sam", "", "Sam"]
        assert page.locator("#loan-checkout output").inner_text() == "0 selected"
        assert not errors
        browser.close()


def test_packed_ids_require_the_snapshot_for_loans_and_batch(tmp_path):
    from test_web_editor import editor_server, field, login

    service = CatalogService(tmp_path / "films.json")
    service.add_many([Movie(title=f"Film {number}") for number in range(1, 1003)])
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/loans", cookie=cookie)[2]
        picked = ",".join(str(n) for n in range(1, 1003) if n != 503)
        form = {"csrf": csrf, "picked_numbers": picked, "action": "loan"}
        assert request("/manage/selection", cookie=cookie, form=form)[0] == 422
        form["catalog_revision"] = field(page, "catalog_revision")
        status, headers, _ = request("/manage/selection", cookie=cookie, form=form)
        assert status == 303 and "numbers=review-1001-" in headers["Location"]
        location = headers["Location"]
        assert picked.encode() in request(location, cookie=cookie)[2]
        assert request(location, cookie=login(request)[0])[0] == 422
        form["action"] = "batch_edit"
        status, _, review = request("/manage/selection", cookie=cookie, form=form)
        assert status == 200 and field(review, "numbers") == picked
        form.update(action="out", borrower="Morgan")
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 303
        assert request(location, cookie=cookie)[0] == 422
        assert not load(service.path).get(503).borrower
        form["action"] = "in"
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 422
        form["catalog_revision"] = field(request("/loans", cookie=cookie)[2], "catalog_revision")
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 303
        assert not any(m.borrower for m in load(service.path))
