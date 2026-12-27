"""Web pages for titles, suggestion lists, media import and import choices."""

import base64
import io
import json
import re
from urllib.parse import urlencode

import pytest
from PIL import Image
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save
from amc.supplementary import supplementary_rows
from amc.web import main


@pytest.fixture
def service(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="The Matrix", translated_title="Matrica", country="USA"),
            Movie(title="Heat", country="France"),
        ]
    )
    return service


def _cookie(headers):
    return headers["Set-Cookie"].split(";", 1)[0]


def _titles(page):
    found = re.findall(rb"href='/movie/(\d+)[^>]*>(?:<strong>)?([^<]+)<", page)
    return [title.decode() for _, title in found]


def test_a_visitor_chooses_the_displayed_title(service):
    with editor_server(service) as request:
        page = request("/preferences")[2]
        assert b"Displayed title" in page and b"title_articles" in page
        query = {"save": "1", "title_show": "translated", "title_articles": "end"}
        status, headers, _ = request("/preferences?" + urlencode(query))
        assert status == 303
        chosen = _cookie(headers)
        assert "title_show" in chosen and "title_words" not in chosen
        page = request("/", cookie=chosen)[2]
        assert b"Matrica" in page and b"The Matrix" not in page
        assert b"Matrica" in request("/movie/1", cookie=chosen)[2]
        assert b"Matrica" in request("/print?template=Catalog", cookie=chosen)[2]
        # Another visitor on the same connection sees the standard title.
        assert b"Matrica" not in request("/")[2]
        for bad in (
            {"title_show": "<b>"},
            {"title_show": "template"},
            {"title_articles": "x"},
            {"title_words": "it's"},
        ):
            status, headers, page = request("/preferences?" + urlencode({"save": "1", **bad}))
            assert status == 422 and "Set-Cookie" not in headers and b"<b>" not in page
        assert request("/", cookie="amc_preferences=title_show%3Dnope")[0] == 200


def test_titles_sort_without_their_article(service):
    service.add(Movie(title="Moon"))
    with editor_server(service) as request:
        style = {"save": "1", "title_articles": "end"}
        chosen = _cookie(request("/preferences?" + urlencode(style))[1])
        page = request("/?sort=title&layout=Table", cookie=chosen)[2].decode()
        assert page.index("Heat") < page.index("Matrix, The") < page.index("Moon")
        plain = request("/?sort=title&layout=Table")[2].decode()
        assert plain.index("Moon") < plain.index("The Matrix")
    assert load(service.path).get(1).title == "The Matrix"


def test_editors_change_suggestion_lists(service, tmp_path):
    path = tmp_path / "lists.json"
    path.write_text('{"kept": 1}', encoding="utf-8")
    with editor_server(service, lists=path) as request:
        assert request("/manage/lists")[0] == 403
        cookie, csrf = login(request)

        def post(**values):
            return request("/manage/lists", cookie=cookie, form={"csrf": csrf, **values})

        def open_list(name="country"):
            page = request("/manage/lists?" + urlencode({"list": name}), cookie=cookie)[2]
            return page, field(page, "revision")

        page, revision = open_list()
        assert b"Values in the catalog (2)" in page
        form = {"list": "country", "revision": revision, "values": "Peru\n<i>\nChile"}
        assert post(**form, action="save", sort="1", auto_add="1")[0] == 303
        assert post(**form, action="save")[0] == 422  # It changed after the form was opened.
        edit = request("/edit/1", cookie=cookie)[2]
        listed = re.search(rb"<datalist id='suggest-country'>(.*?)</datalist>", edit)[1]
        assert re.findall(rb"value='([^']*)'", listed) == [b"&lt;i&gt;", b"Chile", b"Peru"]
        # A saved movie adds its value.
        movie = {"csrf": csrf, "title": "Alien", "country": "Italy", "source": "Shop"}
        assert request("/edit/new", cookie=cookie, form=movie)[0] == 303
        stored = json.loads(path.read_text(encoding="utf-8"))
        assert stored["kept"] == 1 and list(stored["suggestion_lists"]) == ["country"]
        assert stored["suggestion_lists"]["country"]["values"][-1] == "Italy"

        _, revision = open_list()
        assert post(list="country", revision=revision, action="catalog", values="Peru")[0] == 303
        assert b"Peru\nFrance\nItaly\nUSA" in open_list()[0]
        assert post(list="country", revision=open_list()[1], action="reset")[0] == 303
        assert json.loads(path.read_text(encoding="utf-8"))["suggestion_lists"] == {}
        for bad in ({"list": "title"}, {"values": "x" * 300}, {"action": "nope"}):
            values = {"list": "country", "revision": open_list()[1], "action": "save", **bad}
            assert post(**values)[0] == 422


def test_lists_need_a_file_and_an_editor(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/manage/lists?list=<b>", cookie=cookie)[2]
        assert b"--lists FILE" in page and b"<b>" not in page and b"name='values'" not in page
        page = request("/manage/name-rules", cookie=cookie)[2]
        assert b"--lists FILE" in page and b"value='save'" not in page
        form = {"csrf": csrf, "action": "test", "rules": "a=b", "example": "<a>"}
        page = request("/manage/name-rules", cookie=cookie, form=form)[2]
        assert b"Result: &lt;b&gt;" in page
        form = {"csrf": csrf, "action": "save", "rules": "a=b", "revision": field(page, "revision")}
        assert request("/manage/name-rules", cookie=cookie, form=form)[0] == 422


def test_editors_change_file_name_replacements(service, tmp_path):
    path = tmp_path / "lists.json"
    with editor_server(service, lists=path) as request:
        cookie, csrf = login(request)

        def post(**values):
            return request("/manage/name-rules", cookie=cookie, form={"csrf": csrf, **values})

        revision = field(request("/manage/name-rules", cookie=cookie)[2], "revision")
        page = post(action="test", rules="(", example="x", revision=revision)[2]
        assert b"role='alert'" in page
        good = {"action": "save", "rules": "::>\\.x.*=", "revision": revision}
        assert post(**{**good, "rules": "::>(="})[0] == 422 and not path.exists()
        assert post(**good)[0] == 303
        assert post(**good)[0] == 422
        assert json.loads(path.read_text(encoding="utf-8"))["filename_rules"][0]["pattern"]


@pytest.fixture
def films(tmp_path):
    folder = tmp_path / "root" / "films"
    folder.mkdir(parents=True)
    for name in ("Alien.1979.720p.mkv", "Heat.mkv"):
        (folder / name).write_bytes(b"x" * 3000)
    Image.new("RGB", (4, 6), "red").save(folder / "Alien.1979.720p.png")
    return folder


def test_media_import_choices_are_used_and_remembered(service, films):
    with editor_server(service, media_root=films.parent) as request:
        cookie, csrf = login(request)
        form = {
            **{"csrf": csrf, "folder": "films", "depth": "0", "clean_names": "1"},
            **{"extraction": "defer", "fields_shown": "1", "fill_title": "1", "fill_url": "1"},
            **{"pictures": "catalog_folder", "duplicates": "title", "remember": "1"},
        }
        status, headers, page = request("/manage/media", cookie=cookie, form=form)
        assert status == 200 and b"Add 1 movies from media. Leave out 1 duplicates." in page
        assert not (service.path.parent / "Alien.1979.720p.png").exists()
        apply = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        alien = load(service.path).get(3)
        assert (alien.title, alien.media_label, alien.file_size) == ("Alien", "", None)
        assert alien.url.endswith("Alien.1979.720p.mkv")
        assert (service.path.parent / alien.picture).is_file()

        remembered = f"{cookie}; {_cookie(headers)}"
        page = request("/manage/media", cookie=remembered)[2]
        assert b"value='films'" in page and b"name='fill_url' value='1' checked" in page
        assert b"name='fill_length' value='1'>" in page
        films.rename(films.with_name("moved"))
        page = request("/manage/media", cookie=remembered)[2]
        assert b"This folder is gone: films" in page and b"value='films'" not in page
        for bad in ({"folder": ".."}, {"folder": "films"}, {"depth": "99"}, {"pictures": "x"}):
            assert request("/manage/media", cookie=cookie, form={**form, **bad})[0] == 422


@pytest.mark.parametrize(
    "storage", ["store", "catalog_folder", "pictures_folder", "relative", "absolute"]
)
def test_media_import_as_extras_through_editor(service, films, storage):
    with editor_server(service, media_root=films.parent) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "folder": "films",
            "pictures_as_extras": "1",
            "duplicates": "title",
            "remember": "1",
        }
        assert request("/manage/media", cookie=cookie, form=form)[0] == 422
        form["pictures"] = storage
        status, headers, page = request("/manage/media", cookie=cookie, form=form)
        assert status == 200 and len(load(service.path)) == 2
        remembered = f"{cookie}; {_cookie(headers)}"
        options = request("/manage/media", cookie=remembered)[2]
        assert b"name='pictures_as_extras' value='1' checked" in options
        apply = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 303
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 422
        movie = load(service.path).get(3)
        assert not movie.picture
        assert [row.title for row in supplementary_rows(movie)] == ["Alien.1979.720p"]
        if storage in {"relative", "absolute"}:
            from pathlib import Path

            link = Path(supplementary_rows(movie)[0].picture)
            assert link.is_absolute() == (storage == "absolute")
            assert (service.path.parent / link).resolve() == films / "Alien.1979.720p.png"
        assert b"/poster/3/extra/1" in request("/movie/3", cookie=cookie)[2]
        status, _, image = request("/poster/3/extra/1", cookie=cookie)
        assert status == 200 and Image.open(io.BytesIO(image)).size == (4, 6)
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert len(load(service.path)) == 2


def test_media_extra_rechecks_picture_before_apply(service, films, tmp_path):
    with editor_server(service, media_root=films.parent) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "folder": "films", "pictures": "store", "pictures_as_extras": "1"}
        status, _, page = request("/manage/media", cookie=cookie, form=form)
        assert status == 200
        picture = films / "Alien.1979.720p.png"
        moved = picture.rename(tmp_path / "outside.png")
        try:
            picture.symlink_to(moved)
        except OSError:
            pytest.skip("This system does not allow links.")
        apply = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=apply)[0] == 422
        assert len(load(service.path)) == 2


def test_media_pictures_cannot_leave_the_root(service, films, tmp_path):
    outside = tmp_path / "outside.png"
    Image.new("RGB", (4, 6), "blue").save(outside)
    try:
        (films / "Heat.png").symlink_to(outside)
    except OSError:
        pytest.skip("This system does not allow links.")
    with editor_server(service, media_root=films.parent) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "folder": "films", "extraction": "skip", "pictures": "store"}
        assert request("/manage/media", cookie=cookie, form=form)[0] == 422


def _upload(movies, tmp_path):
    path = tmp_path / "upload.json"
    save(Catalog(movies), path)
    return ("upload.json", path.read_bytes())


def test_catalog_import_places_pictures(service, tmp_path):
    stream = io.BytesIO()
    Image.new("RGB", (4, 6), "red").save(stream, "PNG")
    encoded = base64.b64encode(stream.getvalue()).decode("ascii")
    records = [{"title": "Extra"}]
    movies = [
        Movie(
            number=1,
            title="New",
            picture=".png",
            extras={"native_picture_base64": encoded, "native_supplementary_records": records},
        ),
        Movie(number=5, title="Outside", picture="/etc/hostname"),
    ]
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def preview(**values):
            return request(
                "/manage/import",
                cookie=cookie,
                form={"csrf": csrf, "mode": "merge", **values},
                files={"catalog": _upload(movies, tmp_path)},
            )

        assert preview(collision="error", pictures="store")[0] == 422
        assert preview(pictures="nope")[0] == 422
        status, _, page = preview(
            collision="renumber", pictures="catalog_folder", no_extras="1", remember="1"
        )
        assert status == 200

        def names():
            return {path.name for path in tmp_path.iterdir() if path.name[0] != "."}

        before = names()
        apply = {"csrf": csrf, "preview": field(page, "preview")}
        status, _, page = request("/manage/apply", cookie=cookie, form=apply)
        assert status == 200 and b"These pictures kept their link" in page
        [name] = names() - before
        movie = next(m for m in load(service.path) if m.title == "New")
        assert movie.picture == name and "native_picture_base64" not in movie.extras
        assert not movie.extras.get("native_supplementary_records")


def test_csv_without_headings(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            **{"csrf": csrf, "mode": "merge", "collision": "renumber"},
            **{"csv_no_headings": "1", "csv_columns": "1=title\n2=year"},
        }
        files = {"catalog": ("list.csv", b"Alien,1979\nMoon,2009\n")}
        page = request("/manage/import", cookie=cookie, form=form, files=files)[2]
        assert b"Alien" in page and b"Moon" in page and b"2009" in page


def test_renumber_remembers_its_order(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {"csrf": csrf, "start": "5", "sort": "country", "sort2": "title", "remember": "1"}
        status, headers, _ = request("/manage/renumber", cookie=cookie, form=form)
        assert status == 303
        assert [(m.number, m.title) for m in load(service.path)] == [(5, "Heat"), (6, "The Matrix")]
        page = request("/manage/renumber", cookie=f"{cookie}; {_cookie(headers)}")[2]
        assert b"<option value='country' selected>" in page


def test_a_damaged_lists_file_stops_the_server_from_starting(tmp_path, capsys):
    path = tmp_path / "lists.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(tmp_path / "movies.json"), "--lists", str(path)])
    assert "--lists:" in capsys.readouterr().err
