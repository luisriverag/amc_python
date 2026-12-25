"""Sign-in, sessions, wrong secrets and requests of other websites."""

import threading
import time
from types import SimpleNamespace

import pytest
from test_access_table import (
    ACCOUNT,
    EDITOR,
    READER,
    files_below,
    private_catalog,
    sign_in,
    web_server,
)

from amc.web_access import SignInLimit, client_name, foreign_form, rebound_host, same
from amc.web_edit import ACCOUNT_SESSIONS, SESSION_SECONDS, EditorAuth


@pytest.fixture
def path(tmp_path):
    return private_catalog(tmp_path / "catalog").path


def test_cookie_flags_with_and_without_a_proxy(path):
    def cookies(request, **headers):
        answer = request("/login", form={"secret": EDITOR}, **headers)[1]
        return {item.partition("=")[0]: item for item in answer.get_all("Set-Cookie")}

    with web_server(path) as (_, request):
        plain = cookies(request)
        assert set(plain) == {"amc_editor", "amc_known"}
        for text in plain.values():
            assert "HttpOnly" in text and "SameSite=Strict" in text and "Secure" not in text
        assert f"Max-Age={SESSION_SECONDS}" in plain["amc_editor"]
        proxied = cookies(request, X_Forwarded_Proto="https")
        assert all(text.endswith("; Secure") for text in proxied.values())
        saved = request("/preferences?save=1", X_Forwarded_Proto="https")[1]["Set-Cookie"]
        assert "Secure" in saved
    with web_server(path, secure=True) as (_, request):
        assert all("; Secure" in text for text in cookies(request).values())


def test_sign_out_ends_one_session_and_revoke_ends_all(path):
    with web_server(path, private=True) as (state, request):
        first, second, reader = sign_in(request), sign_in(request), sign_in(request, READER)

        def send(cookie, address):
            form = {"csrf": state.auth.csrf(cookie.partition("=")[2])}
            return request(address, cookie=cookie, form=form)

        assert send(first, "/logout")[1]["Set-Cookie"].startswith("amc_editor=; Path=/; Max-Age=0")
        assert request("/", cookie=first)[0] == 303
        assert request("/", cookie=second)[0] == request("/", cookie=reader)[0] == 200
        assert send(reader, "/revoke")[0] == 403
        assert send(second, "/revoke")[0] == 303
        assert request("/", cookie=second)[0] == request("/", cookie=reader)[0] == 303


def test_an_editor_blocks_one_reader(path):
    with web_server(path, private=True) as (state, request):
        editor, reader = sign_in(request), sign_in(request, READER)
        csrf = state.auth.csrf(editor.partition("=")[2])
        page = request("/manage/readers", cookie=editor)[2].decode()
        assert ACCOUNT in page and "Open sessions: 1" in page and READER not in page
        assert b"/manage/readers" in request("/manage", cookie=editor)[2]
        form = {"csrf": csrf, "reader": ACCOUNT}
        assert request("/manage/readers", cookie=editor, form=form)[0] == 422
        assert request("/", cookie=reader)[0] == 200
        form["confirm"] = "yes"
        assert b"is blocked now" in request("/manage/readers", cookie=editor, form=form)[2]
        assert request("/", cookie=reader)[0] == 303
        assert request("/login", form={"secret": READER})[0] == 403
        assert request("/", cookie=editor)[0] == 200
        assert request("/manage/readers", cookie=editor, form=form)[0] == 422


def test_a_reader_cannot_push_out_the_sessions_of_others():
    auth = EditorAuth("editor", readers={"One": "a", "Two": "b"})
    editor, other = auth.authenticate("editor"), auth.authenticate("b")
    tokens = [auth.authenticate("a") for _ in range(ACCOUNT_SESSIONS + 5)]
    assert auth.session(f"amc_editor={editor}") and auth.session(f"amc_editor={other}")
    assert auth.session(f"amc_editor={tokens[0]}") is None
    assert auth.session(f"amc_editor={tokens[-1]}")
    assert auth.reader_sessions() == {"One": ACCOUNT_SESSIONS, "Two": 1}


def test_expired_sessions_are_forgotten(monkeypatch):
    auth = EditorAuth("editor", readers={"One": "a"})
    now = time.time()
    token = auth.authenticate("a")
    monkeypatch.setattr("amc.web_edit.time.time", lambda: now + SESSION_SECONDS + 1)
    assert auth.session(f"amc_editor={token}") is None
    assert auth.reader_sessions() == {"One": 0}


def test_signed_values_do_not_help_to_guess_the_secret():
    """A reader could otherwise try secrets on another computer."""
    one, two = EditorAuth("editor"), EditorAuth("editor")
    assert one.csrf("token") != two.csrf("token")
    assert one._sign("session", "x") != two._sign("session", "x")


def test_secrets_of_all_lengths_are_compared():
    assert same("abc", "abc") and same("\u00e9", "\u00e9")
    for wrong in ("", "ab", "abcd", "ABC", "abc\0"):
        assert not same("abc", wrong)


def test_wrong_secrets_slow_down_only_the_same_visitor(path, monkeypatch):
    # The clock of some computers is too coarse to measure a wait, so the waits are recorded.
    waits = []
    clock = SimpleNamespace(sleep=waits.append, monotonic=time.monotonic)
    monkeypatch.setattr("amc.web_access.time", clock)
    with web_server(path) as (state, request):
        limit = state.auth.limit = SignInLimit(free=3, wait=0.3)
        known = request("/login", form={"secret": EDITOR})[1].get_all("Set-Cookie")
        known = next(item.split(";")[0] for item in known if item.startswith("amc_known"))

        def attempt(secret, **headers):
            waits.clear()
            status = request("/login", form={"secret": secret}, **headers)[0]
            assert waits in ([], [limit.wait])
            return status, bool(waits)

        assert [attempt("no", X_Forwarded_For="x, 9.9.9.9")[1] for _ in range(5)] == [
            *(False, False, False),
            *(True, True),
        ]
        # The right secret still works from there, after the same wait.
        assert attempt(EDITOR, X_Forwarded_For="9.9.9.9") == (303, True)
        assert attempt(EDITOR, X_Forwarded_For="9.9.9.9", cookie=known) == (303, False)
        assert attempt(EDITOR, X_Forwarded_For="8.8.8.8") == (303, False)
        assert attempt("no", X_Forwarded_For="9.9.9.9", cookie="amc_known=x.y")[1]
        # Bearer secrets have the same limit.
        waits.clear()
        headers = {"Authorization": "Bearer no", "X-Forwarded-For": "9.9.9.9"}
        assert request("/api/v1/backups", **headers)[0] == 401
        assert waits == [limit.wait]


def test_a_reader_has_one_mark_for_all_sign_ins():
    auth = EditorAuth("editor", readers={"One": "a", "Two": "b"})

    def mark(secret):
        return auth.known(auth.known_cookie(auth.authenticate(secret)).split(";")[0])

    assert mark("a") == mark("a") != mark("b") and mark("editor") not in {"", mark("a")}


def test_too_many_waiting_attempts_get_an_answer_at_once(path):
    with web_server(path) as (state, request):
        limit = state.auth.limit = SignInLimit(free=1, wait=1.0, waiting=2)
        limit.wrong("127.0.0.1")
        found = []
        threads = [
            threading.Thread(
                target=lambda: found.append(request("/login", form={"secret": "no"})[0])
            )
            for _ in range(5)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(found) == [403, 403, 429, 429, 429]
        assert request("/login", form={"secret": EDITOR})[0] == 303
        limit.wrong("127.0.0.1")
        with limit._lock:
            limit._queue["127.0.0.1"] = 2
        headers = {"Authorization": f"Bearer {EDITOR}"}
        assert request("/api/v1/backups", **headers)[0] == 429


def test_the_limit_forgets_old_and_too_many_addresses(monkeypatch):
    limit = SignInLimit(free=2, wait=60)
    for number in range(1500):
        limit.wrong(str(number))
    assert len(limit._wrong) == 1024
    limit.wrong("1499")
    now = time.monotonic()
    monkeypatch.setattr("amc.web_access.time.monotonic", lambda: now + limit.window + 1)
    assert limit.enter("1499")


def test_only_a_proxy_on_this_computer_names_the_visitor():
    assert client_name("127.0.0.1", "1.1.1.1, 2.2.2.2") == "2.2.2.2"
    assert client_name("127.0.0.1", "") == "127.0.0.1"
    assert client_name("10.0.0.5", "2.2.2.2") == "10.0.0.5"


@pytest.mark.parametrize(
    ("host", "refused"),
    [
        ("localhost:6910", False),
        ("127.0.0.1:6910", False),
        ("127.8.8.8:6910", False),
        ("[::1]:6910", False),
        ("LOCALHOST.:6910", False),
        ("", False),
        ("movies.example", False),  # A proxy passes on the name of the website.
        ("movies.example:443", False),
        ("evil.example:6910", True),
        ("127.0.0.1.evil.example:6910", True),
        ("evil.example:x", True),
    ],
)
def test_another_name_for_this_computer_is_refused(host, refused):
    assert rebound_host({"Host": host}, ("127.0.0.1", 6910)) is refused
    assert not rebound_host({"Host": host}, ("0.0.0.0", 6910))


def test_a_rebound_name_gets_nothing(path, tmp_path):
    before = files_below(tmp_path)
    with web_server(path) as (_, request):
        host = {"Host": f"evil.example:{request.port}"}
        token = {"Authorization": f"Bearer {EDITOR}"}
        for method, address in (
            ("GET", "/"),
            ("GET", "/api/v1/movies"),
            ("POST", "/login"),
            ("DELETE", "/api/v1/movies/1"),
        ):
            status, headers, body = request(address, method=method, **host, **token)
            assert status == 421 and b"localhost" in body and b"Known title" not in body
            assert headers["Cache-Control"] == "no-store"
        assert files_below(tmp_path) == before


@pytest.mark.parametrize(
    ("headers", "foreign"),
    [
        ({}, False),
        ({"Sec-Fetch-Site": "same-origin", "Origin": "https://x"}, False),
        ({"Sec-Fetch-Site": "none"}, False),
        ({"Sec-Fetch-Site": "same-site"}, True),
        ({"Origin": "http://localhost:6910", "Host": "localhost:6910"}, False),
        ({"Origin": "https://movies.example", "Host": "movies.example:443"}, False),
        (
            {
                "Origin": "https://movies.example",
                "Host": "127.0.0.1:6910",
                "X-Forwarded-Host": "movies.example",
            },
            False,
        ),
        ({"Origin": "https://movies.example", "Host": "127.0.0.1:6910"}, True),
        ({"Origin": "http://localhost:1234", "Host": "localhost:6910"}, True),
        ({"Origin": "null", "Host": "localhost"}, True),
        ({"Origin": "http://[", "Host": "localhost"}, True),
    ],
)
def test_forms_need_the_same_origin(headers, foreign):
    assert foreign_form(headers) is foreign


def test_browsers_may_name_the_origin_of_our_forms(path):
    """With ``no-referrer``, a browser sends ``Origin: null`` for every form."""
    with web_server(path) as (_, request):
        assert request("/login")[1]["Referrer-Policy"] == "same-origin"


def test_large_forms_need_a_session(path):
    with web_server(path) as (_, request):
        # Only the size is sent. The server must refuse it without waiting for the form.
        kind = "application/x-www-form-urlencoded"
        size = {"Content_Type": kind, "Content_Length": "3000000"}
        assert request("/login", body="", **size)[0] == 400


def test_previews_belong_to_one_session(path):
    from amc.catalog import Catalog

    with web_server(path) as (state, request):
        one, two = sign_in(request), sign_in(request)
        state.current()
        token = state.stage(one.partition("=")[2], "media", Catalog(), {"choices": None})
        form = {"csrf": state.auth.csrf(two.partition("=")[2]), "preview": token}
        for address in ("/manage/apply", "/manage/scripts/files"):
            status, _, body = request(address, cookie=two, form=form)
            assert status == 422 and b"expired" in body
        assert token in state.pending
        bearer = {"Authorization": f"Bearer {EDITOR}", "Content-Type": "application/json"}
        body = f'{{"preview": "{token}"}}'
        assert request("/api/v1/import/apply", body=body, **bearer)[0] == 422
        logout = {"csrf": state.auth.csrf(one.partition("=")[2])}
        assert request("/logout", cookie=one, form=logout)[0] == 303
        assert token not in state.pending
