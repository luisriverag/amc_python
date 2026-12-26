"""Imports from other programs into JSON and AMC catalogs. All movies are invented."""

import json
import re
from pathlib import Path

import pytest
from PIL import Image
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.cli import main
from amc.csv_custom import filled_columns
from amc.custom_fields import with_custom_values
from amc.errors import CatalogError
from amc.import_pictures import ImportPictures
from amc.import_plan import ImportPlan, find_matches
from amc.media_import import STANDARD_MEDIA
from amc.model import Movie
from amc.storage import load, save, save_xml

FORMATS = pytest.mark.parametrize("suffix", [".json", ".amc"])
NFO = (
    "<movie><title>Rain</title><originaltitle>Regn</originaltitle><year>2001</year>"
    "<userrating>7.25</userrating><tagline>Look up</tagline><shelf>A3</shelf></movie>"
)


def service_for(tmp_path, suffix=".json", *movies):
    folder = tmp_path / "catalog"
    folder.mkdir(exist_ok=True)
    service = CatalogService(folder / f"movies{suffix}")
    if movies:
        service.add_many(movies)
    return service


def add_field(service, tag, label, kind):
    namespace = "native" if service.path.suffix == ".amc" else "amc_xml"
    service.add_custom_field_definition(namespace=namespace, tag=tag, label=label, field_type=kind)


def files(folder):
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def apply(service, incoming, plan=None, pictures=""):
    choice = ImportPictures(pictures)
    return service.import_with_pictures(incoming, plan or ImportPlan(), choice, metadata="add")


def messages(catalog):
    return "\n".join(map(str, catalog.notes))


@FORMATS
def test_values_without_a_place_are_kept_and_undone(tmp_path, suffix):
    service = service_for(tmp_path, suffix, Movie(title="Old"))
    source = tmp_path / "rain.nfo"
    source.write_text(NFO, encoding="utf-8")
    incoming = service.prepare_import(source)
    assert ("Movie → Extra Values shows them" in messages(incoming)) == (suffix == ".json")
    assert "Updates of existing movies do not take" in messages(incoming)
    assert "Tagline (1)" in messages(incoming) and "Shelf (1)" in messages(incoming)
    assert ("comments of new movies" in messages(incoming)) == (suffix == ".amc")
    assert ("rounded" in messages(incoming)) == (suffix == ".amc")
    apply(service, incoming)
    movie = load(service.path).get(2)
    assert movie.display_title() == "Rain" and movie.original_title == "Regn"
    if suffix == ".amc":
        assert movie.comments == "Tagline: Look up\nShelf: A3"
    else:
        assert movie.extras["Tagline"] == "Look up" and movie.user_rating == 7.25
    service.undo()
    assert [movie.display_title() for movie in load(service.path)] == ["Old"]


@FORMATS
def test_custom_fields_take_values_with_their_name(tmp_path, suffix):
    service = service_for(tmp_path, suffix, Movie(title="Old"))
    add_field(service, "Shelf", "Place", "ftString")
    source = tmp_path / "rain.nfo"
    source.write_text(NFO, encoding="utf-8")
    incoming = service.prepare_import(source)
    assert "Shelf" not in messages(incoming)
    apply(service, incoming)
    assert filled_columns([service.catalog.get(2)], service.catalog.metadata) == {"custom:Shelf"}


@FORMATS
def test_a_catalog_with_other_settings_can_be_imported(tmp_path, suffix):
    other = service_for(tmp_path, ".other.json", Movie(title="Rain", original_title="Regn"))
    add_field(other, "Shelf", "Place", "ftString")
    add_field(other, "Discs", "Discs", "ftInteger")
    metadata = other.catalog.metadata
    other.replace(
        1, with_custom_values(other.catalog.get(1), metadata, {"Shelf": "A", "Discs": "2"})
    )
    source = tmp_path / "other.xml"
    save_xml(other.catalog, source)

    service = service_for(tmp_path, suffix, Movie(title="Old"))
    add_field(service, "Discs", "Discs", "ftBoolean")
    apply(service, service.prepare_import(source))
    text = json.dumps(load(service.path).get(2).to_dict())
    assert "Shelf" in text and "Discs (custom field)" in text
    # The same file again changes nothing.
    count, _ = apply(
        service, service.prepare_import(source), ImportPlan("update_add", "title_year")
    )
    assert count == 0 and len(service.catalog) == 2


def test_letters_that_amc_cannot_hold_are_named_and_nothing_changes(tmp_path):
    picture = tmp_path / "p.png"
    Image.new("RGB", (3, 3)).save(picture)
    source = tmp_path / "in.json"
    save(Catalog([Movie(1, title="Ok"), Movie(2, title="Дождь", picture=str(picture))]), source)
    service = service_for(tmp_path, ".amc", Movie(title="Old"))
    before = files(service.path.parent)
    incoming = service.prepare_import(source)
    assert "Western European letters only" in messages(incoming) and "Дождь" in messages(incoming)
    with pytest.raises(ValueError, match="Дождь"):
        apply(service, incoming, pictures="pictures_folder")
    assert files(service.path.parent) == before
    apply(service, incoming, ImportPlan(rows=frozenset({0})))
    assert len(service.catalog) == 2


@FORMATS
@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.nfo", b"<movie><title>A"),
        ("a.xml", b"<other/>"),
        ("a.xml", b'<!DOCTYPE a [<!ENTITY x "y">]><movie><title>&x;</title></movie>'),
        ("a.csv", b'Title\n"open'),
        ("a.csv", b"Title,Title\nA,B\n"),
        ("a.gcs", b""),
        ("a.json", b"{"),
        ("a.amc", b"garbage"),
    ],
)
def test_a_failed_import_changes_nothing(tmp_path, suffix, name, data):
    service = service_for(tmp_path, suffix, Movie(title="Old"))
    before = files(tmp_path)
    source = tmp_path / "source"
    source.mkdir()
    (source / name).write_bytes(data)
    with pytest.raises((ValueError, CatalogError)):
        service.prepare_import(source / name)
    (source / name).unlink()
    assert files(tmp_path) == before and len(service.catalog) == 1


def test_pictures_of_every_kind(tmp_path):
    source = tmp_path / "source"
    (source / "art").mkdir(parents=True)
    Image.new("RGB", (3, 3), "red").save(source / "art" / "near.png")
    outside = tmp_path / "outside.png"
    Image.new("RGB", (3, 3), "blue").save(outside)
    links = ["art\\near.png", "gone.png", "D:\\Movies\\far.jpg", "https://example.org/w.jpg"]
    rows = "".join(f"Film {i},{link}\n" for i, link in enumerate([*links, outside], 1))
    path = source / "list.csv"
    path.write_text("Title,Picture\n" + rows, encoding="utf-8")
    service = service_for(tmp_path)
    incoming = service.prepare_import(path)
    assert "not found: 2" in messages(incoming)
    _, result = apply(service, incoming, pictures="catalog_folder")
    near, gone, far, web, full = service.catalog
    folder = service.path.parent
    assert (folder / near.picture).is_file() and (folder / full.picture).is_file()
    assert gone.picture == "gone.png" and "far.jpg" in far.picture
    assert not web.picture and web.extras["Picture address"] == "https://example.org/w.jpg"
    assert "Film 3" in result.problems[0] and outside.is_file()


def test_many_missing_pictures_reuse_the_catalog_location(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    for number in range(500):
        (source / f"other{number}.txt").touch()
    rows = "".join(f"Film {number},Images\\{number}.jpg\n" for number in range(2000))
    csv_path = source / "list.csv"
    csv_path.write_text("Title,Picture\n" + rows, encoding="utf-8")
    service = service_for(tmp_path)
    resolve = Path.resolve
    resolutions = 0

    def count_source_resolutions(path, *args, **kwargs):
        nonlocal resolutions
        if path == csv_path:
            resolutions += 1
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", count_source_resolutions)
    incoming = service.prepare_import(csv_path)
    assert "not found: 2000" in messages(incoming)
    assert resolutions == 1


def test_media_files_can_be_added_to_an_amc_catalog(tmp_path):
    service = service_for(tmp_path, ".amc")
    movie = Movie(title="Clip", extras={"media_path": "/films/clip.mkv", "Note": "kept"})
    assert service.import_media([movie], STANDARD_MEDIA)[0] == 1
    saved = load(service.path).get(1)
    assert saved.file_path == "/films/clip.mkv" and saved.comments == "Note: kept"


def test_any_field_can_find_the_matching_movie(tmp_path):
    service = service_for(tmp_path, ".json", Movie(title="A", media_label="B-1"), Movie(title="B"))
    add_field(service, "Code", "Code", "ftString")
    source = tmp_path / "in.csv"
    source.write_text("Title,Media label,Code\nNew,b-1 ,X\n,,\n", encoding="utf-8")
    incoming = service.prepare_import(source)
    assert find_matches(service.catalog, incoming, "media_label") == [1]
    apply(service, incoming, ImportPlan("update", "media_label", fields=("custom:Code",)))
    assert find_matches(service.catalog, incoming, "custom:Code") == [1]
    apply(service, incoming, ImportPlan("update", "custom:Code", fields=("title",)))
    assert service.catalog.get(1).title == "New"
    for bad in ("nothing", "custom:", "borrower"):
        with pytest.raises(ValueError):
            ImportPlan("update", bad)
    with pytest.raises(ValueError, match="does not have the field"):
        find_matches(service.catalog, incoming, "custom:Gone")


@FORMATS
def test_command_line_previews_and_reports(tmp_path, suffix, capsys):
    service = service_for(tmp_path, suffix, Movie(title="Old", source="x"))
    source = tmp_path / "in.csv"
    source.write_bytes("Titel;Jahr;Regal\nÉté;1990;A1\nZwei;1991;\n".encode("cp1252"))
    run = ["-c", str(service.path), "import", str(source)]
    before = service.path.read_bytes()
    assert main([*run, "--preview"]) == 0
    output = capsys.readouterr()
    assert "Add\t2\tÉté" in output.out and "Regal (1)" in output.err
    assert service.path.read_bytes() == before
    assert main([*run, "--rows", "2"]) == 0
    assert [m.display_title() for m in load(service.path)] == ["Old", "Zwei"]
    assert main([*run, "--rows", "9"]) != 0
    capsys.readouterr()
    nfo = tmp_path / "a.nfo"
    nfo.write_bytes("<movie><title>Βροχή</title><source>x</source></movie>".encode("cp1253"))
    run = ["-c", str(service.path), "import", str(nfo), "--xml-encoding", "cp1253"]
    assert main([*run, "--preview", "--collision", "update", "--match", "title"]) == 0
    assert "Nothing was saved" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main([*run, "--match", "nothing"])


@FORMATS
@pytest.mark.parametrize("mode", ["merge", "replace"])
def test_web_import_shows_notes_and_can_be_undone(tmp_path, suffix, mode):
    service = service_for(tmp_path, suffix, Movie(title="Old"))
    text = (
        NFO.replace("Look up", "&lt;script&gt;x")
        .replace("<shelf>", "<a_b>")
        .replace("</shelf>", "</a_b>")
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/manage/import", cookie=cookie)[2].decode()
        assert ".nfo" in page and "xml_encoding" in page and "Media label" in page
        form = {"csrf": csrf, "mode": mode, "metadata": "add", "delimiter": "Auto"}
        upload = {"catalog": ("movie.nfo", text.encode())}
        status, _, page = request("/manage/import", cookie=cookie, form=form, files=upload)
        assert status == 200 and b"Notes about this file" in page and b"Tagline (1)" in page
        token = re.search(rb"name='preview' value='([^']+)'", page)[1].decode()
        apply_form = {"csrf": csrf, "preview": token}
        assert request("/manage/apply", cookie=cookie, form=apply_form)[0] == 303
        titles = [movie.display_title() for movie in load(service.path)]
        assert titles == (["Rain"] if mode == "replace" else ["Old", "Rain"])
        number = 1 if mode == "replace" else 2
        page = request(f"/movie/{number}", cookie=cookie)[2]
        assert b"<script>x" not in page and (b"script&gt;x" in page) == (suffix == ".amc")
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert [movie.display_title() for movie in load(service.path)] == ["Old"]
        for name, data in (
            ("a.nfo", b'<!DOCTYPE a [<!ENTITY x "y">]><movie>&x;</movie>'),
            ("a.xml", b"<other/>"),
            ("a.csv", b'Title\n"open'),
            ("a.exe", b"x"),
        ):
            upload = {"catalog": (name, data)}
            status = request("/manage/import", cookie=cookie, form=form, files=upload)[0]
            assert status == 422, name
        for bad in ({"xml_encoding": "nope"}, {"dates": "x"}, {"match": "borrower"}):
            upload = {"catalog": ("movie.nfo", text.encode())}
            bad_form = {**form, "mode": "merge", "collision": "update", **bad}
            assert (
                request("/manage/import", cookie=cookie, form=bad_form, files=upload)[0] == 422
            ), bad
        # Without a sign-in nothing is read.
        assert request("/manage/import", form=form, files=upload)[0] == 403


def test_api_import_returns_the_notes(tmp_path):
    service = service_for(tmp_path)
    with editor_server(service) as request:
        status, _, payload = request(
            "/api/v1/import",
            token="test-editor-secret",
            form={"match": "title"},
            files={"catalog": ("movie.nfo", NFO.encode())},
        )
        assert status == 200
        assert any("Tagline" in note for note in json.loads(payload)["notes"])
