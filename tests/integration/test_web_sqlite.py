"""Authenticated local table imports are read-only and use normal merge review."""

import json
import sqlite3
from contextlib import closing

import pytest
from test_web_editor import editor_server, field, login
from test_web_table_browser import catalog_browser as catalog_browser

from amc import web_sqlite
from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load


@pytest.fixture
def snapshot(tmp_path):
    source = tmp_path / "source.db"
    with closing(sqlite3.connect(source)) as db:
        db.executescript("""
        CREATE TABLE "Local films" ("Film name" TEXT, Year INTEGER, Image BLOB,
          Copy TEXT GENERATED ALWAYS AS ("Film name" || '!') VIRTUAL);
        INSERT INTO "Local films" VALUES('One, "film"',1998,x'00'),('Two',2023,null);
        CREATE TABLE "Extras" ("Extra name" TEXT);
        CREATE VIEW Names AS SELECT "Film name" FROM "Local films";
        """)
    return source.read_bytes()


def test_sqlite_inspection_mapping_preview_apply_and_undo(snapshot, tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def upload(**options):
            return request(
                "/manage/import",
                cookie=cookie,
                form={"csrf": csrf, **options},
                files={"catalog": ("local.sqlite3", snapshot)},
            )

        assert upload(inspect_tables="1", csrf="invalid")[0] == 403
        status, headers, data = upload(inspect_tables="1")
        assert status == 200 and headers["Cache-Control"] == "no-store"
        assert json.loads(data)["tables"] == {
            "Local films": ["Film name", "Year"],
            "Extras": ["Extra name"],
        }
        assert upload(sqlite_table="Names")[0] == 422
        assert upload(sqlite_table="SELECT * FROM Extras")[0] == 422
        assert upload()[0] == 422
        status, _, page = upload(
            sqlite_table="Local films",
            csv_columns="Film name=title\nYear=year",
            query_where="[Year] < 2000",
        )
        assert status == 200 and b"1 of 2" in page and b"One, &quot;film&quot;" in page
        assert b"name='sqlite_table' value='Local films'" in page
        assert len(load(service.path)) == 1
        apply = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert load(service.path).get(2).title == 'One, "film"'
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert len(load(service.path)) == 1


def test_sqlite_read_only_snapshot_and_limits(snapshot, monkeypatch):
    with web_sqlite._snapshot(snapshot) as db:
        assert db.execute("PRAGMA query_only").fetchone() == (1,)
        assert db.execute("PRAGMA trusted_schema").fetchone() == (0,)
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM Extras")
    with pytest.raises(ValueError):
        web_sqlite.inspect_tables(b"not a database")
    monkeypatch.setattr(web_sqlite, "MAX_ROWS", 1)
    with pytest.raises(ValueError, match="50,000"):
        web_sqlite.table_csv(snapshot, "Local films")
    monkeypatch.setattr(web_sqlite, "MAX_BYTES", len(snapshot) - 1)
    with pytest.raises(ValueError, match="32 MB"):
        web_sqlite.inspect_tables(snapshot)


def test_sqlite_picker_and_report_toolbar(catalog_browser, snapshot):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 760, "height": 700})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/login")
    page.locator("[name=secret]").fill("test-editor-secret")
    page.locator("[name=secret]").press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/manage/import")
    upload = page.locator("[name=catalog]")
    upload.set_input_files(
        {"name": "library.db", "mimeType": "application/octet-stream", "buffer": snapshot}
    )
    page.locator("[data-inspect]").click()
    page.wait_for_function("document.querySelector('#sqlite-tables').options.length===2")
    page.locator("[name=sqlite_table]").fill("Local films")
    assert page.locator("[data-map] input").count() == 2
    upload.set_input_files(
        {
            "name": "many.csv",
            "mimeType": "text/csv",
            "buffer": ("Title,Year\n" + "Movie,2000\n" * 70).encode(),
        }
    )
    page.locator("form:has([name=catalog])").get_by_text("Preview import", exact=True).click()
    page.locator("[data-apply]").click()
    page.wait_for_url(base + "/")
    page.goto(base + "/print?layout=cards&paper=A5&margin=14")
    assert page.locator(".sheet").count() > 1
    assert page.locator(".sheet article").count() == 71
    page.locator("#preview-next").click()
    assert page.locator("#preview-page").input_value() == "2"
    page.locator("#preview-prev").click()
    assert page.locator("#preview-page").input_value() == "1"
    before = page.locator("#preview-scale").text_content()
    page.locator("#preview-larger").click()
    assert page.locator("#preview-scale").text_content() != before
    page.locator("#preview-fit").click()
    assert page.locator("#preview-scale").text_content() == before
    assert "format=rtf" in page.locator("#preview-rtf").get_attribute("href")
    page.set_viewport_size({"width": 360, "height": 740})
    page.wait_for_function(
        "document.querySelector('.sheet').getBoundingClientRect().width <= innerWidth"
    )
    assert page.locator("#preview-bar").bounding_box()["height"] < 230
    page.keyboard.press("End")
    assert int(page.locator("#preview-page").input_value()) == page.locator(".sheet").count()
    page.keyboard.press("Home")
    assert page.locator("#preview-page").input_value() == "1"
    page.emulate_media(media="print")
    assert not page.locator("#preview-bar").is_visible()
    assert not errors
