"""One-shot script configuration and server-controlled website access."""

import io
import socket
import time
from email.message import Message
from urllib.response import addinfourl

import pytest
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.script_public_https import PublicConnection, PublicHTTPS, public_address
from amc.script_web import ScriptWeb
from amc.storage import load

PREVIEW = "/manage/scripts/preview"
MANAGER = "/manage/scripts?script=demo.ifs"


def test_named_after_add_uses_only_configured_session_values(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    script = tmp_path / "demo.ifs"
    script.write_text(
        "(*\n[Options]\nMode=1|1|1=One|2=Two\n[Parameters]\nQuery=Moon|Moon|Title\n*)\nbegin SetField(fieldComments,GetParam('Query')); end."
    )
    secret = tmp_path / "key.ifs"
    secret.write_text("(*\n[Parameters]\nApiKey=||Credential\n*)\nbegin end.")
    with editor_server(service, scripts_dir=tmp_path) as request:
        editor, csrf = login(request)
        page = request(MANAGER, cookie=editor)[2]
        form = dict(
            csrf=csrf,
            script="demo.ifs",
            option_Mode="2",
            parameter_Query="Dune",
            after_script="set",
            script_revision=field(page, "script_revision"),
        )
        endpoint = "/manage/scripts/defaults"
        assert request(endpoint, cookie=editor, form={**form, "option_Mode": "3"})[0] == 422
        assert request(endpoint, cookie=editor, form=form)[0] == 303
        key = request("/manage/scripts?script=key.ifs", cookie=editor)[2]
        assert b"Configure automatic preview" not in key
        assert (
            request(
                endpoint,
                cookie=editor,
                form={
                    **form,
                    "script": "key.ifs",
                    "script_revision": field(key, "script_revision"),
                },
            )[0]
            == 422
        )
        assert b"Dune" not in request(MANAGER + "&open=configured", cookie=login(request)[0])[2]
        status, headers, _ = request("/preferences?save=1&after_add=configured", cookie=editor)
        cookie = editor + "; " + headers["Set-Cookie"].split(";", 1)[0]
        assert "Dune" not in cookie

        def add():
            status, headers, _ = request(
                "/edit/new", cookie=cookie, form={"csrf": csrf, "title": "New"}
            )
            assert status == 303
            return headers["Location"]

        url = add()
        page = request(url, cookie=cookie)[2]
        assert (
            b"data-auto-preview" in page
            and b"value='Dune'" in page
            and b"value='2' selected" in page
        )
        assert b"data-auto-preview" not in request(url, cookie=cookie)[2]
        url = add()
        script.write_text("begin end.")
        assert b"data-auto-preview" not in request(url, cookie=cookie)[2]
        assert request(endpoint, cookie=editor, form=form)[0] == 422
        assert not load(service.path).get(2).comments


def test_manual_public_preview_requires_server_and_editor_approval(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="One"), Movie(title="Two")])
    (tmp_path / "demo.ifs").write_text(
        "begin SetField(fieldComments, GetPage('https://movies.example/demo')); end."
    )
    sent = []

    def fake_open(self, request):
        sent.append(request)
        reply = addinfourl(io.BytesIO(b"Approved"), Message(), request.full_url, 200)
        reply.msg = "OK"
        return reply

    monkeypatch.setattr(PublicHTTPS, "https_open", fake_open)
    for hosts in ("", "movies.example,images.example"):
        monkeypatch.setenv("AMC_WEB_SCRIPT_HOSTS", hosts)
        with editor_server(service, scripts_dir=tmp_path) as request:
            editor, csrf = login(request)
            page = request(MANAGER, cookie=editor)[2]
            form = dict(
                csrf=csrf,
                script="demo.ifs",
                numbers="1",
                background="1",
                live_0="1",
                script_revision=field(page, "script_revision"),
            )

            def preview(editor=editor, form=form, **extra):
                return request(PREVIEW, cookie=editor, form={**form, **extra})

            if not hosts:
                assert b"live_0" not in page and preview()[0] == 422
                continue
            assert b"movies.example" in page
            for extra in [
                dict(live_2="1"),
                dict(numbers="1,2"),
                dict(automatic="1"),
                dict(background=""),
                dict(script_revision="stale"),
            ]:
                assert preview(**extra)[0] == 422
            assert (
                request(PREVIEW, cookie=editor, form=form, files={"responses": ("r.json", b"[]")})[
                    0
                ]
                == 422
            )
            assert not sent
            status, _, page = preview()
            assert status == 200
            job = field(page, "job")
            for _ in range(100):
                page = request(
                    "/manage/scripts/progress", cookie=editor, form=dict(csrf=csrf, job=job)
                )[2]
                if b"Approved" in page:
                    break
                time.sleep(0.02)
            assert b"Approved" in page and not load(service.path).get(1).comments
    web = ScriptWeb(("movies.example",), public_only=True)
    for url in ["https://other.example/", "http://movies.example/", "https://user@movies.example/"]:
        with pytest.raises(ValueError):
            web.request("GET", url, "", "")
    with pytest.raises(ValueError):
        web.request("POST", "https://movies.example/", "data", "application/json")
    web.request(
        "GET",
        "https://movies.example/",
        "",
        "",
        headers="Authorization: secret",
        cookies="id=secret",
        referer="https://private.example",
    )
    assert len(sent) == 2
    assert all(
        "secret" not in str(r.header_items()) and "private.example" not in str(r.header_items())
        for r in sent
    )


def test_pinned_public_tls_connection(monkeypatch):
    import ssl
    from unittest.mock import MagicMock

    host = "movies.example"

    def result(ip):
        return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))

    public = result("8.8.8.8")
    for ip in ("127.0.0.1", "169.254.169.254", "10.0.0.1", "192.168.1.1", "224.0.0.1"):
        monkeypatch.setattr(socket, "getaddrinfo", MagicMock(return_value=[public, result(ip)]))
        with pytest.raises(OSError):
            public_address(host)
    dns = MagicMock(side_effect=[[public], [result("127.0.0.1")]])
    monkeypatch.setattr(socket, "getaddrinfo", dns)
    connection = PublicConnection(host, timeout=8)
    raw = MagicMock()
    monkeypatch.setattr(socket, "socket", MagicMock(return_value=raw))
    context = MagicMock()
    monkeypatch.setattr(ssl, "create_default_context", MagicMock(return_value=context))
    connection.connect()
    assert dns.call_count == 1
    raw.__enter__.return_value.connect.assert_called_once_with(("8.8.8.8", 443))
    context.wrap_socket.assert_called_once_with(raw.__enter__.return_value, server_hostname=host)


def test_configured_preview_uses_public_parameters_after_add(tmp_path):
    import shutil

    from test_access_table import web_server

    if not shutil.which("chromium"):
        pytest.skip("requires Chromium")
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    (tmp_path / "demo.ifs").write_text(
        "(*\n[Parameters]\nQuery=Moon|Moon|Title\n*)\nbegin SetField(fieldComments,GetParam('Query')); end."
    )
    with (
        web_server(service.path, scripts_dir=tmp_path) as (_, request),
        playwright.sync_playwright() as driver,
    ):
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + MANAGER)
        page.locator("[name=parameter_Query]").fill("Session preview")
        page.get_by_text("After adding a movie", exact=True).click()
        page.locator("[name=after_script][value=set]").click()
        page.wait_for_url("**/manage/scripts?script=demo.ifs&open=configured")
        page.goto(base + "/preferences")
        page.locator("[name=after_add]").select_option("configured")
        page.locator("[name=save][value='1']").click()
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/new")
        page.locator("[name=title]").fill("Second")
        page.locator("[name=title]").press("Control+s")
        page.locator(".script-values").first.wait_for()
        assert "Session preview" in page.locator(".script-values").first.inner_text()
        assert load(service.path).get(2).comments == ""
        browser.close()


def test_manager_preferences_filter_and_open_recent_without_running(tmp_path, monkeypatch):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    monkeypatch.setenv("AMC_WEB_SCRIPT_HOSTS", "movies.example")
    for language in ("EN", "FR"):
        (tmp_path / f"{language}.ifs").write_text(
            f"(*\n[Infos]\nLanguage={language}\n*)\nbegin SetField(fieldComments,'updated'); end."
        )
    endpoint = "/manage/scripts/defaults"
    manager = "/manage/scripts"
    with editor_server(service, scripts_dir=tmp_path) as request:
        cookie, csrf = login(request)
        other, _ = login(request)
        form = {
            "manager_preferences": "save",
            "default_language": "FR",
            "default_protect": "1",
            "default_pause": "1",
            "open_recent": "1",
            "live_0": "1",
            "parameter_Query": "secret query",
            "debug": "1",
            "numbers": "1",
            "scope": "Selected",
        }
        assert request(endpoint, cookie=cookie, form=form)[0] == 403
        form["csrf"] = csrf
        assert (
            request(endpoint, cookie=cookie, form={**form, "default_language": "unknown"})[0] == 422
        )
        status, headers, _ = request(endpoint, cookie=cookie, form=form)
        assert status == 303
        assert headers["Location"] == "/manage/scripts?numbers=1&scope=Selected"
        page = request(manager, cookie=cookie)[2]
        assert b"FR.ifs" in page and b"EN.ifs" not in page
        assert b"Preview script" not in page
        assert not (tmp_path / "web-recent-scripts.json").exists()
        for name in ("FR.ifs", "EN.ifs"):
            assert (
                request(PREVIEW, cookie=cookie, form=dict(csrf=csrf, numbers="1", script=name))[0]
                == 200
            )
        page = request(manager, cookie=cookie)[2]
        assert b"name='script' value='FR.ifs'" in page
        assert b"name='protect_fields' value='1' checked" in page
        assert b"name='stop_messages' value='1' checked" in page
        assert b"name='debug' value='1' checked" not in page
        assert b"name='live_0' value='1' autocomplete='off' checked" not in page
        assert b"secret query" not in page and b"data-auto-preview" not in page
        assert b"Preview script" not in request(manager + "?language=", cookie=cookie)[2]
        assert b"<option value='EN.ifs'" in request(manager + "?language=", cookie=cookie)[2]
        assert b"Preview script" not in request(manager, cookie=other)[2]
        assert (
            b"name='protect_fields' value='1' checked"
            not in request(manager + "?script=FR.ifs", cookie=other)[2]
        )
        assert (
            request(endpoint, cookie=cookie, form=dict(csrf=csrf, manager_preferences="reset"))[0]
            == 303
        )
        page = request(manager, cookie=cookie)[2]
        assert b"Preview script" not in page and b"<option value='EN.ifs'" in page
        assert not load(service.path).get(1).comments
