"""Only the browser session that edited a movie gets its shortcut."""

import re

from test_access_table import READER, sign_in, web_server
from test_web_editor import field

from amc.application import CatalogService
from amc.model import Movie


def test_recently_edited_uses_only_confirmed_edits_in_this_session(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    with web_server(service.path) as (state, request):
        first, second, reader = sign_in(request), sign_in(request), sign_in(request, READER)

        def menu(cookie):
            status, _, page = request("/", cookie=cookie)
            assert status == 200
            found = re.search(rb"<details id='recent-edits'>(.*?)</details>", page)
            return found[1] if found else b""

        def edit(cookie, path, title):
            page = request(path, cookie=cookie)[2]
            form = {"csrf": field(page, "csrf"), "title": title}
            if path != "/edit/new":
                form["revision"] = field(page, "revision")
            return request(path, cookie=cookie, form=form)[0]

        assert not menu(first) and not menu(reader)
        assert edit(first, "/edit/1", "Heat <i>") == 303
        assert edit(first, "/edit/new", "Second movie") == 303
        assert menu(first).index(b"#2 Second movie") < menu(first).index(b"#1 Heat &lt;i&gt;")
        assert not menu(second) and not menu(reader) and not menu("")
        failed = {
            "csrf": field(request("/edit/1", cookie=second)[2], "csrf"),
            "revision": "0" * 64,
            "title": "Rejected",
        }
        assert request("/edit/1", cookie=second, form=failed)[0] == 422
        assert not menu(second)
        assert edit(second, "/edit/1", "Different") == 303
        assert b"#1" not in menu(first) and b"#1 Different" in menu(second)
        csrf = field(request("/edit/1", cookie=second)[2], "csrf")
        assert request("/logout", cookie=second, form={"csrf": csrf})[0] == 303
        assert not menu(second) and not menu(sign_in(request))
        assert not state.recent_edits.menu(second.split("=", 1)[1], state.service.catalog)
        csrf = field(request("/edit/1", cookie=first)[2], "csrf")
        assert request("/revoke", cookie=first, form={"csrf": csrf})[0] == 303
        assert not menu(first)
        assert not state.recent_edits.menu(first.split("=", 1)[1], state.service.catalog)
