"""Remote query policy, editor authentication and ordinary import review."""

from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_web_editor import editor_server, field, login

from amc import web_postgres
from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load

URL = "/manage/import"
ALIAS = "postgres:Library"
CONFIG = {
    "host": "films.example",
    "database": "private_database",
    "user": "private_user",
    "schema": "media",
    "table": "private_table",
    "columns": ["Film name", "Year"],
}


@pytest.fixture
def database(monkeypatch):
    monkeypatch.setenv("AMC_WEB_POSTGRES_SOURCES", json.dumps({"Library": CONFIG}))
    monkeypatch.setenv("AMC_WEB_POSTGRES_PASSWORD", "test_password")
    cursor = MagicMock()
    cursor.__iter__.return_value = [("Film name",), ("Year",)]
    cursor.stream.return_value = iter_rows([("Heat", "1995")])
    db = MagicMock()
    db.cursor.return_value = nullcontext(cursor)
    connect = MagicMock(return_value=nullcontext(db))
    monkeypatch.setitem(sys.modules, "psycopg", SimpleNamespace(connect=connect))
    return connect, db, cursor


def iter_rows(rows):
    yield from rows


def test_postgres_editor_readonly_preview_apply_undo(tmp_path, database):
    connect, db, cursor = database
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="First"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(URL, cookie=cookie)[2]
        assert (
            b"postgres:Library" in page and b"private_" not in page and b"test_password" not in page
        )
        form = dict(
            csrf=csrf,
            sqlite_source=ALIAS,
            sqlite_table="Library",
            csv_columns="Film name=title\nYear=year",
            sqlite_filter_1="Year",
            sqlite_compare_1="ge",
            sqlite_value_1="1995",
            sqlite_sort="Film name",
            sqlite_direction="desc",
            sqlite_limit="20",
        )
        assert request(URL, form=form)[0] == 403
        assert request(URL, cookie=cookie, form={**form, "csrf": "wrong"})[0] == 403
        assert (
            request(URL, cookie=cookie, form=form, files={"catalog": ("movie.csv", b"Title\nNew")})[
                0
            ]
            == 400
        )
        status, headers, data = request(URL, cookie=cookie, form={**form, "inspect_tables": "1"})
        assert status == 200 and headers["Cache-Control"] == "no-store"
        assert json.loads(data) == {"tables": {"Library": ["Film name", "Year"]}}
        assert not connect.called
        status, _, page = request(URL, cookie=cookie, form=form)
        assert status == 200 and b"Heat" in page and b"private_" not in page
        assert (
            b"name='sqlite_source' value='postgres:Library'" in page
            and b"type='file' name='catalog'" not in page
        )
        assert len(load(service.path)) == 1
        apply = dict(csrf=csrf, preview=field(page, "preview"))
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert load(service.path).get(2).title == "Heat"
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert len(load(service.path)) == 1
    assert connect.call_count == 1 and db.read_only is True
    args = connect.call_args.kwargs
    assert (
        args["sslmode"] == "verify-full"
        and args["sslrootcert"] == "system"
        and args["connect_timeout"] == 5
    )
    assert (
        "default_transaction_read_only=on" in args["options"]
        and "statement_timeout=15000" in args["options"]
    )
    assert args["user"] == "private_user" and args["host"] == "films.example"
    assert cursor.execute.call_args.args[1] == ("media", "private_table")
    query, values = cursor.stream.call_args.args
    assert 'FROM ONLY "media"."private_table"' in query
    assert 'WHERE "Year" >= %s ORDER BY "Film name" DESC LIMIT %s' in query
    assert values == ["1995", 20]


def test_postgres_rejects_unconfigured_objects_and_binds_values(database):
    connect, _, cursor = database
    for extra in [
        dict(sqlite_table="other"),
        dict(sqlite_columns="secret"),
        dict(sqlite_sort="Year DESC"),
        dict(sqlite_filter_1="unknown"),
        dict(sqlite_limit="50001"),
    ]:
        with pytest.raises(ValueError):
            web_postgres.table_csv(ALIAS, extra)
    with pytest.raises(ValueError):
        web_postgres.table_csv("postgres:https://example.invalid", {})
    assert not connect.called
    value = "Alice's 100% movie?"
    cursor.stream.return_value = iter_rows([("Heat",)])
    data = web_postgres.table_csv(
        ALIAS,
        dict(
            sqlite_columns="Film name",
            sqlite_filter_1="Film name",
            sqlite_compare_1="contains",
            sqlite_value_1=value,
        ),
    )
    assert data == b"Film name\r\nHeat\r\n"
    query, values = cursor.stream.call_args.args
    assert value not in query and values == [value, 50001]
    assert "strpos" in query


def test_postgres_errors_and_limits_hide_connection_details(database, monkeypatch):
    connect, _, cursor = database
    for rows in [[], [("x" * 16385, "1995")]]:
        cursor.stream.return_value = iter_rows(rows)
        with pytest.raises(ValueError):
            web_postgres.table_csv(ALIAS, {})
    cursor.__iter__.return_value = [("Year",)]
    with pytest.raises(ValueError, match="Could not read"):
        web_postgres.table_csv(ALIAS, {})
    connect.side_effect = RuntimeError("test_password private_database")
    with pytest.raises(ValueError) as caught:
        web_postgres.table_csv(ALIAS, {})
    assert "test_password" not in str(caught.value) and "private_" not in str(caught.value)
    for changes in (
        {"host": "postgresql://not-allowed"},
        {"schema": "unexpected%"},
        {"columns": []},
        {"table": "test;alter"},
        {"port": 65536},
    ):
        monkeypatch.setenv(
            "AMC_WEB_POSTGRES_SOURCES", json.dumps({"Library": {**CONFIG, **changes}})
        )
        assert not web_postgres.sources()


def test_browser_postgres_picker_and_preview(tmp_path, database):
    import shutil

    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 400, "height": 800})
        page.set_default_timeout(7000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + URL)
        page.locator("[name=sqlite_source]").select_option(ALIAS)
        page.locator("[data-inspect]").click()
        page.locator("[data-map] input").first.fill("title")
        assert page.locator("[name=sqlite_table]").input_value() == "Library"
        assert not database[0].called
        page.locator("[name=sqlite_filter_1]").fill("Year")
        page.locator("[name=sqlite_compare_1]").select_option("ge")
        page.locator("[name=sqlite_value_1]").fill("1995")
        page.locator("[data-sqlite]").get_by_text("Run query", exact=True).click()
        page.locator("[data-apply]").wait_for()
        assert "Heat" in page.locator("main").inner_text() and len(load(service.path)) == 1
        browser.close()
