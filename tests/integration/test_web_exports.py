import re

import pytest
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie
from amc.web_remember import choices_cookie, read_choices


def _movies() -> list[Movie]:
    extras = {"native_supplementary_records": [{"title": "Clip", "picture_path": ""}]}
    return [
        Movie(title="B", year=2000, date="2024-03-09", extras=extras),
        Movie(title="A", year=2000),
        Movie(title="C", year=2010),
    ]


def test_exports_and_reports_sort_by_three_fields(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(_movies())
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def titles(**values):
            form = {"csrf": csrf, "format": "csv", "csv_fields": "title", **values}
            status, _, body = request("/manage/export", cookie=cookie, form=form)
            return status, body.decode("utf-8-sig").split()[1:]

        order = {"sort": "year", "descending": "1", "sort2": "title"}
        assert titles(**order) == (200, ["C", "A", "B"])
        five = dict(sort="year", sort2="director", sort3="country", sort4="category", sort5="title")
        assert titles(**five) == (200, ["A", "B", "C"])
        assert titles(**five, descending5="1") == (200, ["B", "A", "C"])
        assert (
            request("/print?sort=year&sort2=director&sort3=country&sort4=category&sort5=title")[0]
            == 200
        )
        assert titles(sort="year", sort2="title", descending2="1") == (200, ["B", "A", "C"])
        assert titles(sort="", descending="1") == (200, ["C", "A", "B"])
        assert titles() == (200, ["B", "A", "C"])
        for bad in ({"sort2": "nope"}, {"sort2": "number"}, {"sort3": "custom:none"}):
            assert titles(**bad)[0] == 422, bad
        report = request("/print?sort=year&descending=1&sort2=title")[2]
        text = re.sub(rb"<[^>]+>", b"|", report)
        assert text.index(b"|C") < text.index(b"|A") < text.index(b"|B")
        assert request("/print?sort=year&sort2=year")[0] == 422
        assert request("/print?sort=custom:none")[0] == 422
        page = request("/reports")[2]
        assert b"name='sort3'" in page and b"name='descending3'" in page
        api = "/api/v1/export/csv?sort=year&desc=1&sort2=title"
        body = request(api, token="test-editor-secret")[2].decode("utf-8-sig")
        assert [line.split(",")[0] for line in body.splitlines()[1:]] == ["3", "2", "1"]
        for key in ("desc2", "desc4", "desc5"):
            assert request(f"{api}&{key}=x", token="test-editor-secret")[0] == 422


def test_csv_extras_and_characters_come_back_through_the_import(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(_movies())
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def export(**values):
            form = {"csrf": csrf, "format": "csv", **values}
            return request("/manage/export", cookie=cookie, form=form)

        status, _, body = export(
            csv_extras="1", csv_separator="|", csv_quote_character="'", csv_extra_separator="<&>"
        )
        assert status == 200 and b"|ETitle|" in body and b"|Clip|" in body
        form = {"csrf": csrf, "mode": "replace", "delimiter": "|", "csv_quote": "'"}
        form["csv_extra_separator"] = "<&>"
        page = request(
            "/manage/import", cookie=cookie, form=form, files={"catalog": ("a.csv", body)}
        )
        assert page[0] == 200 and b"with 3 movies" in page[2]
        for bad in ({"csv_separator": "||"}, {"csv_quote_character": ","}, {"csv_separator": '"'}):
            assert export(**bad)[0] == 422, bad
        bad_form = {**form, "delimiter": "pipe"}
        assert (
            request(
                "/manage/import", cookie=cookie, form=bad_form, files={"catalog": ("a.csv", b"x")}
            )[0]
            == 422
        )
        sql = {"csrf": csrf, "format": "sql", "sql_date_format": "dd/mm/yyyy"}
        assert b"'09/03/2024'" in request("/manage/export", cookie=cookie, form=sql)[2]
        sql["sql_date_format"] = "nope"
        assert request("/manage/export", cookie=cookie, form=sql)[0] == 422


def test_the_browser_remembers_the_last_choices(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(_movies())
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            **{"csrf": csrf, "format": "csv", "remember": "1", "scope": "Selected"},
            **{"numbers": "1", "csv_separator": "|", "csv_line_break": "<'\">", "csv_quote": "1"},
        }
        status, headers, _ = request("/manage/export", cookie=cookie, form=form)
        stored = headers["Set-Cookie"]
        assert status == 200 and stored.startswith("amc_export=")
        for part in ("HttpOnly", "SameSite=Strict", "Path=/manage"):
            assert part in stored
        assert csrf not in stored and "Selected" not in stored and "numbers" not in stored
        both = f"{cookie}; {stored.partition(';')[0]}"
        page = request("/manage/export", cookie=both)[2]
        assert b"<option selected>csv</option>" in page and b"value='|'" in page
        assert b"value='&lt;&#x27;&quot;&gt;'" in page and b"<'\">" not in page
        assert b"<option selected>Selected" not in page and b"selected>All" in page

        # A preview keeps nothing, and an export with the box cleared forgets.
        for extra, expected in (({"preflight": "1"}, None), ({}, "Max-Age=0")):
            again = {key: value for key, value in form.items() if key != "remember"} | extra
            again.pop("csv_quote")
            _, headers, _ = request("/manage/export", cookie=both, form=again)
            found = headers.get("Set-Cookie")
            assert found is None if expected is None else expected in found
        form = {
            "csrf": csrf,
            "remember": "1",
            "delimiter": "Semicolon",
            "csv_columns": "Film=title",
        }
        _, headers, _ = request(
            "/manage/import",
            cookie=cookie,
            form=form,
            files={"catalog": ("a.csv", b"Film;x\nA;\n")},
        )
        both = f"{cookie}; {headers['Set-Cookie'].partition(';')[0]}"
        page = request("/manage/import", cookie=both)[2]
        assert b"value='Semicolon'" in page and b"Film=title</textarea>" in page


@pytest.mark.parametrize("value", ["", "%ff=1", "a" * 4000, "&".join("abcdefgh" * 20), "\x00"])
def test_damaged_choice_cookies_are_ignored(value):
    assert read_choices(f"amc_export={value}", "export") == {}


def test_choice_cookies_are_limited():
    form = {"remember": "1", "csv_fields": "x" * 4000, "sort": "title"}
    assert "Max-Age=0" in choices_cookie("export", form, secure=False)
    cookie = choices_cookie("export", {"remember": "1", "sort": "title", "csrf": "s"}, secure=True)
    assert cookie.endswith("; Secure") and "csrf" not in cookie
    assert read_choices(cookie.partition(";")[0], "export")["sort"] == "title"


def test_web_csv_export_can_stop_formulas_and_remembers_it(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="=1+1"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "format": "csv", "remember": "1"}
        assert b",=1+1," in request("/manage/export", cookie=cookie, form=form)[2]
        form["csv_protect"] = "1"
        _, headers, body = request("/manage/export", cookie=cookie, form=form)
        assert b",'=1+1," in body
        both = f"{cookie}; {headers['Set-Cookie'].partition(';')[0]}"
        assert b"name='csv_protect' value='1' checked" in request("/manage/export", cookie=both)[2]


def test_web_report_layout_and_rtf_download(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Café 🎥", description="a\n{\\field HYPERLINK} <b>", borrower="Camille"),
            Movie(title="Excluded"),
            Movie(title="Another"),
        ]
    )
    with editor_server(service) as request:
        page = request("/reports")[2]
        assert b"Download RTF" in page and page.count(b"name='layout'") == 3
        path = (
            "/print?scope=Selected&numbers=1,3&sort=title&template=Details&lang=fr"
            "&layout=cards&paper=A5&landscape=1&margin=10"
        )
        status, _, preview = request(path)
        assert status == 200 and b"size:A5 landscape;margin:10mm" in preview
        assert preview.count(b"<article>") == 2 and b"Excluded" not in preview
        assert b"&lt;b&gt;" in preview and preview.index(b"Another") < preview.index(b"Caf")
        status, headers, body = request(path + "&format=rtf")
        assert status == 200 and headers["Content-Type"] == "application/rtf"
        assert headers["Content-Disposition"] == 'attachment; filename="report.rtf"'
        assert headers["Cache-Control"] == "no-store"
        assert body.startswith(rb"{\rtf1") and body.endswith(b"}")
        assert rb"D\u233?tails" in body and rb"\landscape\paperw11906\paperh8391\margl567" in body
        assert rb"Caf\u233? \u-10180?\u-8283?" in body
        assert rb"a\line \{\\field HYPERLINK\}" in body
        assert b"Excluded" not in body and body.index(b"Another") < body.index(b"Caf")
        table = request("/print?format=rtf&template=Loans&layout=compact")[2]
        assert table.count(rb"\trowd") == 2 and rb"\fs18" in table
        assert b"Camille" in table and b"Another" not in table and b"HYPERLINK" not in table
        for bad in ("layout=other", "paper=x", "format=bad", "margin=-1", "margin=41"):
            assert request("/print?" + bad)[0] == 422


def test_sort_priorities_past_five_are_preserved_by_reports_api_and_export(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(_movies())
    with editor_server(service) as request:
        cookie, csrf = login(request)
        keys = dict(
            sort="year",
            sort2="director",
            sort3="country",
            sort4="category",
            sort5="writer",
            sort6="title",
        )
        status, _, body = request(
            "/manage/export",
            cookie=cookie,
            form={"csrf": csrf, "format": "csv", "csv_fields": "title", **keys},
        )
        assert status == 200 and body.decode("utf-8-sig").split()[1:] == ["A", "B", "C"]
        query = "&".join(f"{key}={value}" for key, value in keys.items())
        status, _, body = request("/print?" + query)
        text = re.sub(rb"<[^>]+>", b"|", body)
        assert status == 200 and text.index(b"|A") < text.index(b"|B")
        api = "/api/v1/export/csv?" + query
        for direction, order in [("0", ["2", "1", "3"]), ("1", ["1", "2", "3"])]:
            status, _, body = request(api + "&desc6=" + direction, token="test-editor-secret")
            assert status == 200
            assert [
                line.split(",")[0] for line in body.decode("utf-8-sig").splitlines()[1:]
            ] == order
        assert request(api + "&desc6=x", token="test-editor-secret")[0] == 422
        assert request("/print?" + query + "&sort7=title")[0] == 422
        cookie = choices_cookie(
            "export", {**keys, "remember": "1", "descending6": "1"}, secure=False
        )
        restored = read_choices(cookie.split(";")[0], "export")
        assert restored["sort6"] == "title" and restored["descending6"] == "1"
