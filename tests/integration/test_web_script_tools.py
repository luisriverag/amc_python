"""The browser Script Manager: movies in parts, questions, locks, updates and versions."""

import io
import json
import re
import time

import pytest
from PIL import Image
from test_web_editor import editor_server, field, login

from amc import script_versions
from amc.application import CatalogService
from amc.model import Movie
from amc.script_pictures import SCRIPT_PICTURES
from amc.storage import load
from amc.supplementary import paste_extras

UNIT = b"unit Helper;\nconst Text='old';\nend."
NEW_UNIT = b"unit Helper;\nconst Text='new <b>';\nend."
SCRIPT = b"uses Helper;\nbegin SetField(fieldComments, Text); end."
NEW = b"uses Helper;\nbegin SetField(fieldComments, Text + 'er'); end."


@pytest.fixture
def folder(tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    return scripts


@pytest.fixture
def service(tmp_path):
    return CatalogService(tmp_path / "movies.json")


def test_long_runs_go_in_parts(service, folder):
    service.add_many([Movie(title=f"Film {n}", checked=n % 2 == 0) for n in range(1, 61)])
    (folder / "all.ifs").write_bytes(b"begin SetField(fieldComments, 'Done'); end.")
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        page = request("/", cookie=cookie)[2]
        link = re.search(rb"href='(/manage/scripts\?scope=Filtered[^']*)'", page)
        assert link is not None
        page = request(link[1].decode().replace("&amp;", "&"), cookie=cookie)[2]
        assert field(page, "scope") == "Filtered"

        def preview(**form):
            form = {"csrf": csrf, "script": "all.ifs", **form}
            return request("/manage/scripts/preview", cookie=cookie, form=form)

        page = preview(scope="Filtered", catalog_query="q=Film+1&view=All")[2]
        assert b"11 of 11 movies will change." in page and b"continue</a>" not in page
        page = preview(scope="Checked")[2]
        assert b"25 of 25 movies will change." in page and b"(5 more)" in page
        form = {"csrf": csrf, "preview": field(page, "preview")}
        status, headers, _ = request("/manage/apply", cookie=cookie, form=form)
        assert status == 303
        following = headers["Location"]
        assert following == "/manage/scripts?script=all.ifs&scope=Checked&after=50"
        page = request(following, cookie=cookie)[2]
        assert b"This part starts after movie 50." in page and field(page, "after") == "50"
        page = preview(scope="Checked", after="50")[2]
        assert b"5 of 5 movies will change." in page
        form["preview"] = field(page, "preview")
        assert request("/manage/apply", cookie=cookie, form=form)[1]["Location"] == "/"
        done = [movie.number for movie in load(service.path) if movie.comments]
        assert done == list(range(2, 61, 2))
        for bad in (
            {"scope": "Other"},
            {"scope": "All", "after": "x"},
            {"scope": "All", "after": "60"},
        ):
            assert preview(**bad)[0] == 422


def test_questions_have_headings_links_and_skip(service, folder):
    service.add_many([Movie(title="Alien"), Movie(title="Heat")])
    (folder / "tree.ifs").write_bytes(
        b"var a: string; begin PickTreeClear; PickTreeAdd('Popular <i>', ''); "
        b"PickTreeAdd('First', 'https://example.test/1?a=1&b=2'); "
        b"PickTreeAdd('Second', 'javascript:alert(1)'); "
        b"if PickTreeExec(a) then SetField(fieldComments, a); end."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        start = {"csrf": csrf, "script": "tree.ifs", "numbers": "1,2", "background": "1"}
        page = request("/manage/scripts/preview", cookie=cookie, form=start)[2]
        job = {"csrf": csrf, "job": field(page, "job")}

        def progress(**form):
            return request("/manage/scripts/progress", cookie=cookie, form={**job, **form})

        def wait(needle, old=b"\0"):
            for _ in range(100):
                page = progress()[2]
                if needle in page and old not in page:
                    return page
                time.sleep(0.02)
            pytest.fail(page[-600:].decode())

        page = wait(b"name='nonce'")
        assert b"<legend>Popular &lt;i&gt;</legend>" in page and b"Skip this movie" in page
        assert b"href='https://example.test/1?a=1&amp;b=2' target='_blank' rel='noreferrer" in page
        assert b"href='javascript" not in page and b"javascript:alert(1)" in page
        nonce = field(page, "nonce")
        assert progress(nonce=nonce, answer="7")[0] == 422
        assert progress(nonce=nonce, answer="")[0] == 422
        assert progress(nonce=nonce, skip="1")[0] == 200
        page = wait(b"name='nonce'", nonce.encode())
        assert progress(nonce=field(page, "nonce"), answer="1")[0] == 200
        page = wait(b"name='preview'")
        assert b"Skipped. No changes." in page and b"1 of 2 movies will change." in page


def png() -> bytes:
    data = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(data, "PNG")
    return data.getvalue()


def test_new_pictures_have_a_place(service, folder, tmp_path):
    service.add(Movie(title="Alien"))
    (folder / "picture.ifs").write_bytes(b"begin ImportPicture('new.png'); end.")
    (folder / "text.ifs").write_bytes(b"begin SetField(fieldComments, 'x'); end.")
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)

        def preview(script):
            form = {"csrf": csrf, "script": script, "numbers": "1"}
            files = {"input_file_1": ("new.png", png())}
            return request("/manage/scripts/preview", cookie=cookie, form=form, files=files)[2]

        assert b"name='pictures'" not in preview("text.ifs")
        page = preview("picture.ifs")
        for key in SCRIPT_PICTURES:
            assert f"<option value='{key}'".encode() in page
        form = {"csrf": csrf, "preview": field(page, "preview"), "choose": "1"}
        form = {**form, "movie_1": "1", "change_1_0": "1"}
        before = service.path.read_bytes()
        status, _, _ = request("/manage/apply", cookie=cookie, form={**form, "pictures": "../x"})
        assert status == 422 and service.path.read_bytes() == before
        form["pictures"] = "pictures_folder"
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
        movie = load(service.path).get(1)
        assert movie.picture and "native_picture_base64" not in movie.extras
        assert len(list((tmp_path / "movies_pics").iterdir())) == 1


def test_locks_new_and_recent_scripts(service, folder):
    service.add(Movie(title="Alien"))
    (folder / "a.ifs").write_bytes(b"begin SetField(fieldComments, 'x'); end.")
    with editor_server(service, scripts_dir=folder) as request:
        assert request("/manage/scripts/locks")[0] == 403
        cookie, csrf = login(request)
        page = request("/manage/scripts/locks", cookie=cookie)[2]
        assert b"name='lock_picture' value='1'>" in page
        form = {"csrf": csrf, "before": "", "lock_comments": "1"}
        assert (
            request("/manage/scripts/locks", cookie=cookie, form={**form, "lock_x": "1"})[0] == 422
        )
        assert request("/manage/scripts/locks", form=form)[0] == 403
        assert request("/manage/scripts/locks", cookie=cookie, form=form)[0] == 303
        assert load(service.path).metadata["script_field_locks"] == ["comments"]
        # The form was opened before that change.
        assert request("/manage/scripts/locks", cookie=cookie, form=form)[0] == 422
        assert (
            b"name='lock_comments' value='1' checked"
            in (request("/manage/scripts/locks", cookie=cookie)[2])
        )

        for name in ("", "../up", "A.ifs", "con"):
            form = {"csrf": csrf, "name": name}
            assert request("/manage/scripts/new", cookie=cookie, form=form)[0] == 422
        assert [path.name for path in folder.iterdir()] == ["a.ifs"]
        form = {"csrf": csrf, "name": "My script"}
        status, headers, _ = request("/manage/scripts/new", cookie=cookie, form=form)
        assert status == 303 and headers["Location"] == "/manage/scripts/edit?script=My+script.ifs"
        assert b"Title=My script" in (folder / "My script.ifs").read_bytes()

        assert b"Recent scripts" not in request("/manage/scripts", cookie=cookie)[2]
        form = {"csrf": csrf, "script": "a.ifs", "numbers": "1"}
        assert request("/manage/scripts/preview", cookie=cookie, form=form)[0] == 200
        page = request("/manage/scripts", cookie=cookie)[2]
        assert b"Recent scripts: <a href='/manage/scripts?script=a.ifs'>a.ifs</a>" in page
        other = login(request)[0]
        assert b"Recent scripts" not in request("/manage/scripts", cookie=other)[2]


def test_shared_update_is_reviewed_installed_and_taken_back(service, folder, monkeypatch):
    files = {"a.ifs": SCRIPT, "b.ifs": SCRIPT, "Helper.pas": UNIT}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    monkeypatch.setattr("amc.web.download_script_update", lambda _name: NEW)
    monkeypatch.setattr("amc.web.PublisherUnits.download", lambda _self, _name: NEW_UNIT)

    def now():
        return {name: (folder / name).read_bytes() for name in files}

    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)

        def post(path, **form):
            form = {"csrf": csrf, "script": "a.ifs", **form}
            return request(f"/manage/scripts/{path}", cookie=cookie, form=form)

        def review():
            page = request("/manage/scripts/edit?script=a.ifs", cookie=cookie)[2]
            return post("update", revision=field(page, "revision"))[2]

        page = review()
        assert b"Also used by: b.ifs" in page and b"new &lt;b&gt;" in page
        assert str(folder).encode() not in page
        assert b"Added or changed on the server" in page and b"Checksum (SHA-256)" in page
        assert now() == files
        form = {"preview": field(page, "preview"), "unit_helper": "shared"}
        # Changed files are never replaced without the tick.
        status, _, page = post("install", **form)
        assert status == 422 and b"changed on this computer" in page and now() == files
        assert post("install", **{**form, "unit_helper": "other"}, replace="1")[0] == 422
        assert post("back", **form, replace="1")[0] == 422
        assert request("/manage/scripts/install", form=form)[0] == 403
        assert post("install", **form, replace="1")[0] == 303
        assert now() == {**files, "a.ifs": NEW, "Helper.pas": NEW_UNIT}
        assert post("install", **form, replace="1")[0] == 422

        page = request("/manage/scripts/versions?script=a.ifs", cookie=cookie)[2]
        link = re.search(rb"/manage/scripts/versions\?script=a.ifs&amp;version=[^']+", page)
        assert link is not None
        page = request(link[0].decode().replace("&amp;", "&"), cookie=cookie)[2]
        assert b"Going back makes these changes" in page
        assert post("back", preview=field(page, "preview"))[0] == 303
        assert now() == files
        missing = "/manage/scripts/versions?script=a.ifs&version=none"
        assert request(missing, cookie=cookie)[0] == 422
        assert request("/manage/scripts/versions?script=../a.ifs", cookie=cookie)[0] == 404

        # A file that changes between the review and the install stops everything.
        form["preview"] = field(review(), "preview")
        (folder / "Helper.pas").write_bytes(b"unit Helper;\nconst Text='mine';\nend.")
        before = now()
        assert post("install", **form)[0] == 422 and now() == before

        # An update that stopped halfway is taken back when the page opens.
        (folder / "Helper.pas").write_bytes(UNIT)
        put = script_versions._put

        def stop(path, data):
            if path.name == "a.ifs":
                raise KeyboardInterrupt
            put(path, data)

        change = [
            script_versions.FileChange("Helper.pas", UNIT, NEW_UNIT),
            script_versions.FileChange("a.ifs", SCRIPT, NEW),
        ]
        with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
            patch.setattr(script_versions, "_put", stop)
            patch.setattr(script_versions, "_put_back", lambda *_: stop(folder / "a.ifs", None))
            script_versions.replace_files(folder, "a.ifs", change)
        assert (folder / "Helper.pas").read_bytes() == NEW_UNIT
        page = request("/manage/scripts", cookie=cookie)[2]
        assert b"An update of a.ifs was interrupted." in page and now() == files


def test_readers_never_see_the_script_pages(service, folder):
    (folder / "a.ifs").write_bytes(SCRIPT)
    service.add(Movie(title="Alien"))
    with editor_server(service, scripts_dir=folder) as request:
        assert b"/manage/scripts" not in request("/")[2]
        for page in ("", "/locks", "/versions?script=a.ifs", "/edit?script=a.ifs"):
            assert request(f"/manage/scripts{page}")[0] == 403
        for page in ("install", "back", "locks", "new"):
            assert request(f"/manage/scripts/{page}", form={"script": "a.ifs"})[0] == 403


def test_debugger_steps_and_pauses_at_messages_before_preview(service, folder):
    service.add(Movie(title="Heat"))
    (folder / "test.ifs").write_text(
        "begin\n  if true then\n    ShowMessage('<tag>');\n"
        "  ShowMessage('again');\n  SetField(fieldComments, 'OK');\nend."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        page = request("/manage/scripts?script=test.ifs", cookie=cookie)[2]
        assert b"name='debug'" in page and b"name='stop_messages'" in page
        form = {
            "csrf": csrf,
            "script": "test.ifs",
            "numbers": "1",
            "debug": "1",
            "stop_messages": "1",
        }
        page = request("/manage/scripts/preview", cookie=cookie, form=form)[2]
        job = {"csrf": csrf, "job": field(page, "job")}

        def progress(**args):
            return request("/manage/scripts/progress", cookie=cookie, form={**job, **args})

        def wait(needle):
            for _ in range(100):
                status, _, page = progress()
                assert status == 200
                if needle in page:
                    return page
                time.sleep(0.02)
            pytest.fail(page[-600:].decode())

        page = wait(b"test.ifs:2")
        assert b"Step" in page and b"Continue" in page
        assert progress(nonce=field(page, "nonce"), answer="0")[0] == 200
        page = wait(b"test.ifs:3")
        assert progress(nonce=field(page, "nonce"), answer="1")[0] == 200
        page = wait(b"&lt;tag&gt;")
        assert b"<tag>" not in page
        assert progress(nonce=field(page, "nonce"), answer="1")[0] == 200
        page = wait(b"name='preview'")
        assert b"again" in page and b"1 of 1 movies will change." in page
        assert not load(service.path).get(1).comments


def test_script_preferences_are_scoped_to_the_session_and_script(service, folder):
    service.add(Movie(title="Heat"))
    source = (
        "(*\n[Options]\nMode=1|1|1=One|2=Two\n[Parameters]\n"
        "Query=Moon|Moon|Title\nApiKey=||Credential\n*)\nbegin end."
    )
    for name in ("alpha.ifs", "beta.ifs"):
        (folder / name).write_text(source)
    history = folder.parent / "web-recent-scripts.json"
    previous = [f"old{n}.ifs" for n in range(20)]
    history.write_text(json.dumps(previous))

    def mode(cookie, name="alpha.ifs"):
        page = request(f"/manage/scripts?script={name}", cookie=cookie)[2]
        assert b"private-query" not in page and b"private-key" not in page
        return re.search(rb"<option value='(\d)' selected>(?:One|Two)", page)[1]

    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "script": "alpha.ifs",
            "numbers": "1",
            "option_Mode": "2",
            "parameter_Query": "private-query",
            "parameter_ApiKey": "private-key",
            "remember": "1",
        }
        assert request("/manage/scripts/preview", cookie=cookie, form=form)[0] == 200
        assert mode(cookie) == b"2"
        assert mode(cookie, "beta.ifs") == b"1"
        assert mode(login(request)[0]) == b"1"
        assert request("/logout", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert mode(login(request)[0]) == b"1"

    assert json.loads(history.read_text()) == ["alpha.ifs", *previous[:-1]]
    assert (folder / "alpha.ifs").read_text() == source
    with editor_server(service, scripts_dir=folder) as request:
        cookie, _ = login(request)
        assert mode(cookie) == b"1"
        assert b"Recent scripts:" in request("/manage/scripts", cookie=cookie)[2]


def test_script_compatibility_checks_units_and_branches_without_running(service, folder):
    service.add(Movie(title="Heat"))
    (folder / "helper.pas").write_text(
        "unit Helper; procedure Download; begin GetPage('https://example.test/'); end; "
        "begin Launch('private-name', ''); end."
    )
    (folder / "review.ifs").write_text(
        "(*\n[Options]\nInvalid=bad|value\n*)\nuses Helper; var log: TStringList; "
        "begin if ShowConfirmation('Run?') then log.SaveToFile('report.txt'); end."
    )
    (folder / "local.ifs").write_text(
        "procedure Launch; begin end; begin Launch; {GetPage('ignored')} "
        "SetField(fieldComments, 'AddMovie()'); end."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, _ = login(request)
        path = "/manage/scripts?script=review.ifs"
        status, _, page = request(path, cookie=cookie)
        assert status == 200 and b"Script compatibility" in page
        assert b"Unsupported operations <code>launch</code>" in page
        assert b"Web requests need a response recording" in page
        assert b"Choose input files" in page
        assert b"Run in the background to answer prompts" in page
        assert b"Some script settings could not be read" in page
        assert b"private-name" not in page and b"Preview script" in page
        assert b"Operaciones no admitidas" in request(path, cookie=cookie, language="es")[2]
        page = request("/manage/scripts?script=local.ifs", cookie=cookie)[2]
        assert b"Syntax and shared units checked" in page
        assert b"Unsupported operations" not in page
        assert b"Web requests need" not in page
        assert not load(service.path).get(1).comments


def test_script_selects_extras_for_one_unchanged_movie(service, folder):
    movie = paste_extras(Movie(title="Heat"), [{"title": "<A>"}, {"title": "B"}], xml=False)
    service.add(movie)
    service.add(Movie(title="Other"))
    (folder / "choose.ifs").write_text(
        "begin if IsExtraSelected(1) then SetField(fieldComments, 'Second only'); end."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        page = request("/manage/scripts?script=choose.ifs&numbers=1", cookie=cookie)[2]
        assert b"script_extra_1" in page and b"&lt;A&gt;" in page
        form = {
            "csrf": csrf,
            "script": "choose.ifs",
            "numbers": "1",
            "extra_revision": field(page, "extra_revision"),
            "script_extra_2": "1",
        }

        def preview(**changes):
            return request("/manage/scripts/preview", cookie=cookie, form={**form, **changes})

        assert preview(numbers="1,2")[0] == 422
        assert preview(numbers="2")[0] == 422
        assert preview(extra_revision="")[0] == 422
        assert b"Second only" in preview()[2]
        service.replace(1, Movie(title="Changed"))
        assert preview()[0] == 422
        assert not load(service.path).get(1).comments


def test_breakpoint_watches_and_protected_fields(service, folder):
    service.add(Movie(title="Heat", comments="keep me"))
    (folder / "trace.ifs").write_text(
        "var x: string;\nbegin\n x := '<tag>';\n SetField(fieldComments, '');\n SetField(fieldDirector, x);\nend."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)

        def preview(**values):
            return request(
                "/manage/scripts/preview",
                cookie=cookie,
                form=dict(
                    csrf=csrf,
                    script="trace.ifs",
                    numbers="1",
                    breakpoints="4",
                    protect_fields="1",
                    **values,
                ),
            )

        assert preview(watches="x()")[0] == 422
        assert preview(watches="ApiKey")[0] == 422
        page = preview(watches="x")[2]
        job = dict(csrf=csrf, job=field(page, "job"))

        def poll(**values):
            return request("/manage/scripts/progress", cookie=cookie, form={**job, **values})[2]

        def wait(needle):
            for _ in range(100):
                page = poll()
                if needle in page:
                    return page
                time.sleep(0.02)
            pytest.fail(page[-500:].decode())

        page = wait(b"trace.ifs:4")
        assert b"x = &lt;tag&gt;" in page and b"data-remove-watch='x'" in page
        poll(nonce=field(page, "nonce"), answer="2", breakpoints="", watches="x,other", cursor="5")
        page = wait(b"other = ")
        poll(nonce=field(page, "nonce"), answer="1")
        page = wait(b"trace.ifs:5")
        poll(nonce=field(page, "nonce"), answer="1")
        page = wait(b"name='preview'")
        assert b"keep me" not in page and b"&lt;tag&gt;" in page
        assert (
            request(
                "/manage/apply",
                cookie=cookie,
                form={"csrf": csrf, "preview": field(page, "preview")},
            )[0]
            == 303
        )
        movie = load(service.path).get(1)
        assert movie.comments == "keep me" and movie.director == "<tag>"


def test_uploaded_scripts_save_as_and_selected_batches(service, folder):
    service.add_many([Movie(title=f"Film {n}") for n in range(1, 28)])
    source = b"begin SetField(fieldComments,'After'); end."
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)

        def upload(filename, data):
            return request(
                "/manage/scripts/new",
                cookie=cookie,
                form={"csrf": csrf},
                files={"open_script": (filename, data)},
            )

        assert upload("../bad.ifs", source)[0] == 422
        assert upload("broken.ifs", b"begin end")[0] == 422
        assert upload("a.ifs", source)[0] == 303
        assert upload("A.ifs", source)[0] == 422
        page = request("/manage/scripts/edit?script=a.ifs", cookie=cookie)[2]
        form = dict(
            csrf=csrf,
            script="a.ifs",
            revision=field(page, "revision"),
            action="save_as",
            source="begin end.",
        )
        for copy in ("a.ifs", "../escape", ""):
            assert (
                request("/manage/scripts/save", cookie=cookie, form={**form, "copy_name": copy})[0]
                == 422
            )
        assert (folder / "a.ifs").read_bytes() == source
        numbers = ",".join(map(str, range(27, 0, -1)))
        page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form=dict(csrf=csrf, script="a.ifs", numbers=numbers),
        )[2]
        assert b"25 of 25 movies" in page and b"numbers=2%2C1" in page
        assert b"name='movie_27'" in page and b"name='movie_2'" not in page


def test_step_over_runs_nested_procedure_without_pausing(service, folder):
    service.add(Movie(title="Heat"))
    (folder / "nested.ifs").write_text(
        "procedure AssignTitle;\nbegin\n SetField(fieldComments,'inside');\nend;\nbegin\n AssignTitle;\n SetField(fieldDirector,'after');\nend."
    )
    with editor_server(service, scripts_dir=folder) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/scripts/preview",
            cookie=cookie,
            form=dict(csrf=csrf, script="nested.ifs", numbers="1", debug="1"),
        )[2]
        form = dict(csrf=csrf, job=field(page, "job"))

        def post(**values):
            return request("/manage/scripts/progress", cookie=cookie, form={**form, **values})[2]

        def wait():
            for _ in range(100):
                page = post()
                if b"name='nonce'" in page:
                    return page
                time.sleep(0.02)
            pytest.fail("No debugger pause")

        page = wait()
        assert b"nested.ifs:6" in page and b"Step over" in page
        post(nonce=field(page, "nonce"), answer="3")
        assert b"nested.ifs:7" in wait()
        post(cancel="1")
        assert not load(service.path).get(1).comments
