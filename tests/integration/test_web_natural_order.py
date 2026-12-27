"""Check that each visitor gets one comparison rule across catalog and downloads."""

from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie


def test_natural_preferences_sort_navigation_exports_and_reports(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title="Episode 10"), Movie(title="The Episode 2"), Movie(title="Episode 3")]
    )
    before = service.path.read_bytes()
    with editor_server(service) as request:
        auth, csrf = login(request)
        page = request("/preferences")[2]
        assert b"name='natural_sort' value='1'>" in page
        status, headers, _ = request(
            "/preferences?save=1&sort=title&title_articles=sort&natural_sort=1"
        )
        assert status == 303
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        assert b"name='natural_sort' value='1' checked" in request("/preferences", cookie=cookie)[2]
        for path in ("/", "/?sort=title", "/print?sort=title"):
            page = request(path, cookie=cookie)[2]
            assert (
                page.index(b"The Episode 2") < page.index(b"Episode 3") < page.index(b"Episode 10")
            )
        details = request("/movie/2?sort=title", cookie=cookie)[2]
        assert b"rel='next' href='/movie/3?" in details
        page = request("/?sort=title&desc=1", cookie=cookie)[2]
        assert page.index(b"The Episode 2") > page.index(b"Episode 3") > page.index(b"Episode 10")
        form = {"csrf": csrf, "format": "csv", "csv_fields": "title", "sort": "title"}
        for desc in ("0", "1"):
            status, _, data = request(
                "/manage/export", cookie=auth + "; " + cookie, form={**form, "descending": desc}
            )
            assert status == 200
            expected = ["The Episode 2", "Episode 3", "Episode 10"]
            assert data.decode("utf-8-sig").splitlines()[1:] == (
                expected if desc == "0" else expected[::-1]
            )
        plain = request("/?sort=title")[2]
        assert plain.index(b"Episode 10") < plain.index(b"Episode 3")
        reset = request("/preferences?save=reset", cookie=cookie)[1]
        assert "Max-Age=0" in reset["Set-Cookie"]
    assert service.path.read_bytes() == before
