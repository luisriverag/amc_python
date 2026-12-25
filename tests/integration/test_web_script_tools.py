"""The browser Script Manager: movies in parts, questions, locks, updates and versions."""

import io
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
