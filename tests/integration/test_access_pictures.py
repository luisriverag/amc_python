"""Which linked picture files the web server reads."""

import io
import json
import os
import zipfile
from pathlib import Path, PureWindowsPath

import pytest
from test_access_table import png, sign_in, web_server

from amc import picture_access
from amc.application import CatalogService
from amc.model import Movie
from amc.picture_access import (
    OPTION,
    VARIABLE,
    PictureAccess,
    foreign_share,
    leaves_folder,
    picture_folders,
    public_link,
)
from amc.supplementary import paste_extras


@pytest.fixture
def folders(tmp_path):
    for name in ("catalog", "elsewhere", "catalog-2"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.png").write_bytes(png())
    (tmp_path / "secret.txt").write_text("private text", encoding="utf-8")
    return tmp_path


def test_only_files_below_the_allowed_folders_are_found(folders):
    catalog, elsewhere = folders / "catalog", folders / "elsewhere"
    access = PictureAccess(catalog / "movies.json")
    assert access.find("catalog.png") == (catalog / "catalog.png").resolve()
    assert access.find("CATALOG.PNG") == (catalog / "catalog.png").resolve()
    assert access.find(str(catalog / "catalog.png"))
    outside = [
        str(elsewhere / "elsewhere.png"),
        "../elsewhere/elsewhere.png",
        "..\\elsewhere\\elsewhere.png",
        "x/../../elsewhere/elsewhere.png",
        f"{catalog}/../elsewhere/elsewhere.png",
        # The name of this folder starts with the name of the catalog folder.
        str(folders / "catalog-2" / "catalog-2.png"),
        "../catalog-2/catalog-2.png",
        "\0",
        "a" * 5000,
    ]
    for link in outside:
        assert access.find(link) is None, link
    allowed = PictureAccess(catalog / "movies.json", (elsewhere.resolve(),))
    assert allowed.find(outside[0]) == (elsewhere / "elsewhere.png").resolve()
    assert allowed.find(outside[1]) and allowed.find(outside[2])
    assert allowed.find(outside[5]) is None


def test_links_on_the_disk_are_followed_before_the_check(folders):
    catalog, elsewhere = folders / "catalog", folders / "elsewhere"
    try:
        (catalog / "file.png").symlink_to(elsewhere / "elsewhere.png")
        (catalog / "folder").symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot make links.")
    for link in ("file.png", "folder/elsewhere.png", "FILE.PNG"):
        assert PictureAccess(catalog / "movies.json").find(link) is None
        assert PictureAccess(catalog / "movies.json", (elsewhere.resolve(),)).find(link)


def test_a_disk_can_have_two_names_for_one_folder(folders, monkeypatch):
    """Compare folders by identity, as on a disk that ignores case."""
    catalog = folders / "catalog"
    access = PictureAccess(catalog / "movies.json")
    monkeypatch.setattr(PictureAccess, "roots", lambda self: (folders / "CATALOG",))
    assert access.allows(catalog / "catalog.png") is (folders / "CATALOG").exists()
    real = picture_access._mark
    monkeypatch.setattr(picture_access, "_mark", lambda path: real(Path(str(path).lower())))
    if str(folders) == str(folders).lower():
        assert access.allows(catalog / "catalog.png")
        assert not access.allows(folders / "elsewhere" / "elsewhere.png")


def test_other_network_shares_are_not_touched(monkeypatch):
    roots = [PureWindowsPath("C:\\Movies"), PureWindowsPath("\\\\nas\\films\\covers")]
    for path in ("\\\\evil\\share\\x.png", "//evil/share/x.png", "\\\\?\\UNC\\evil\\s\\x.png"):
        assert foreign_share(PureWindowsPath(path), roots)
        assert leaves_folder(path)
    assert not foreign_share(PureWindowsPath("\\\\NAS\\Films\\covers\\x.png"), roots)
    assert not foreign_share(PureWindowsPath("D:\\x.png"), roots)

    monkeypatch.setattr(picture_access, "foreign_share", lambda path, roots: True)
    monkeypatch.setattr(Path, "is_file", lambda self: pytest.fail("looked at the share"))
    assert not PictureAccess(Path("movies.json")).allows(Path("x.png"))


@pytest.mark.parametrize(
    ("link", "leaves", "shown"),
    [
        ("cover.png", False, "cover.png"),
        ("Pictures\\cover.png", False, "Pictures\\cover.png"),
        ("a/../cover.png", False, "a/../cover.png"),
        ("..\\cover.png", True, "cover.png"),
        ("a/../../b/cover.png", True, "cover.png"),
        ("/home/me/cover.png", True, "cover.png"),
        ("C:\\Users\\me\\cover.png", True, "cover.png"),
        ("C:cover.png", True, "cover.png"),
        ("\\\\nas\\share\\cover.png", True, "cover.png"),
        ('"D:\\x\\cover.png"', True, "cover.png"),
        ("..", True, ".."),
        ("", False, ""),
    ],
)
def test_public_links_name_no_folder(link, leaves, shown):
    assert leaves_folder(link) is leaves
    assert public_link(link) == shown


def test_the_person_who_runs_the_server_names_folders(folders):
    one, two = folders / "elsewhere", folders / "catalog-2"
    value = os.pathsep.join([str(two), "", str(one)])
    assert picture_folders([one], {VARIABLE: value}) == (one.resolve(), two.resolve())
    assert picture_folders(None, {}) == ()
    with pytest.raises(ValueError, match=f"{OPTION}: this folder does not exist"):
        picture_folders([folders / "gone"], {})
    with pytest.raises(ValueError, match=VARIABLE):
        picture_folders([], {VARIABLE: str(folders / "gone")})


def _catalog(folders):
    service = CatalogService(folders / "catalog" / "movies.json")
    link = str(folders / "elsewhere" / "elsewhere.png")
    records = [{"title": "Extra", "picture_path": link}]
    service.add(paste_extras(Movie(title="Outside", picture=link), records, xml=False))
    service.add(Movie(title="Gone", picture=str(folders / "elsewhere" / "gone.png")))
    service.add(Movie(title="Text", picture="notes.png"))
    (folders / "catalog" / "notes.png").write_text("private text", encoding="utf-8")
    service.add(Movie(title="Inside", picture="catalog.png"))
    return service


def test_only_editors_learn_why_a_picture_is_not_shown(folders):
    service = _catalog(folders)
    with web_server(service.path) as (_, request):
        cookie = sign_in(request)
        for number in (1, 2):  # The answer does not tell which other files exist.
            guest = request(f"/movie/{number}")[2].decode()
            assert "No poster assigned" in guest and OPTION not in guest
            assert "elsewhere/" not in guest and str(folders) not in guest
            assert request(f"/poster/{number}")[0] == 404
            assert request(f"/api/v1/movies/{number}/picture")[0] == 404
            assert OPTION in request(f"/movie/{number}", cookie=cookie)[2].decode()
            assert request(f"/poster/{number}", cookie=cookie)[0] == 404
        assert request("/poster/1/extra/1", cookie=cookie)[0] == 404
        assert OPTION.encode() in request("/edit/1/extras/1", cookie=cookie)[2]
        assert request("/poster/4")[0] == 200
        for path in ("/", "/?layout=Posters", "/manage"):
            text = request(path, cookie=cookie)[2].decode()
            assert "pictures of 2 movie(s)" in text and OPTION in text
        assert OPTION not in request("/")[2].decode()
        # Only real picture data leaves the server.
        status, _, body = request("/poster/3")
        assert status == 422 and b"private text" not in body and str(folders).encode() not in body
    options = {"picture_folders": ((folders / "elsewhere").resolve(),)}
    with web_server(service.path, **options) as (_, request):
        assert request("/poster/1")[0] == 200
        assert request("/poster/1/extra/1")[0] == 200
        assert request("/poster/2")[0] == 404
        assert b"/poster/1" in request("/?layout=Posters")[2]
        guest = request("/movie/1")[2].decode()
        assert "/poster/1" in guest and str(folders) not in guest


def test_editors_cannot_reach_other_pictures(folders):
    """Not with an edit, an import, a default, a template, an export or a picture tool."""
    service = _catalog(folders)
    secret = str(folders / "elsewhere" / "elsewhere.png")
    data = png()
    with web_server(service.path) as (state, request):
        cookie = sign_in(request)
        csrf = state.auth.csrf(cookie.partition("=")[2])

        def send(path, **form):
            return request(path, cookie=cookie, form={"csrf": csrf, **form})

        def api(path, value, method="POST"):
            body = json.dumps(value)
            headers = {"Authorization": "Bearer test-editor-secret"}
            return request(
                path, method=method, body=body, Content_Type="application/json", **headers
            )

        for link in (secret, "../elsewhere/elsewhere.png"):
            assert api("/api/v1/movies/4", {"picture": link}, "PATCH")[0] == 200
            assert request("/poster/4", cookie=cookie)[0] == 404
        extras = {"native_supplementary_records": [{"title": "E", "picture_path": secret}]}
        assert api("/api/v1/movies", {"title": "New", "extras": extras})[0] == 201
        assert request("/poster/5/extra/1", cookie=cookie)[0] == 404
        template = "$$ITEM_PICTURE$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_END"
        page = send("/manage/template", number="1", template=template)
        assert page[0] == 200 and b"<img" not in page[2]

        for values in (
            {"format": "html", "html_pictures": "Movie and Extra pictures"},
            {"format": "pictures"},
        ):
            status, _, body = send("/manage/export", **values)
            assert status == 200
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                assert not [name for name in archive.namelist() if archive.read(name) == data]
                problems = archive.read("picture-problems.txt").decode()
            assert OPTION in problems and str(folders) not in problems
        converted = send(
            "/manage/convert-pictures", action="Store pictures in the catalog", include="Movies and Extras",
            source_linked="1", source_copied="1", numbers="1",
        )  # fmt: skip
        assert converted[0] == 200 and OPTION.encode() in converted[2]
        assert b"native_picture_base64" not in service.path.read_bytes()


def test_startup_names_the_option(folders, capsys, monkeypatch):
    from amc import web

    service = _catalog(folders)
    monkeypatch.setattr(web.ThreadingHTTPServer, "serve_forever", lambda self: self.server_close())
    monkeypatch.delenv("AMC_WEB_EDITOR_SECRET", raising=False)
    web.main([str(service.path), "--host", "127.0.0.1", "--port", "0"])
    assert "pictures of 2 movie(s) are outside the catalog folder" in capsys.readouterr().out
    folder = str(folders / "elsewhere")
    web.main([str(service.path), "--host", "127.0.0.1", "--port", "0", OPTION, folder])
    assert "pictures of 1 movie(s)" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        web.main([str(service.path), OPTION, folder + "-gone"])
    assert "this folder does not exist" in capsys.readouterr().err


def test_moved_amc_pictures_keep_their_named_folder_over_a_loose_file(tmp_path):
    service = CatalogService(tmp_path / "RPlex_Mov.amc")
    link = r"D:\Archive\RPlex_Mov.amc_pics\RPlex_Mov_10.jpg"
    service.add(Movie(title="Ten", picture=link))
    pictures = tmp_path / "RPLEX_MOV.AMC_PICS"
    pictures.mkdir()
    (pictures / "rplex_mov_10.JPG").write_bytes(png("blue"))
    (tmp_path / "RPlex_Mov_10.jpg").write_bytes(png("red"))
    before = service.path.read_bytes()
    with web_server(service.path) as (_, request):
        for route in ("/poster/1", "/api/v1/movies/1/picture"):
            status, _, data = request(route)
            assert status == 200 and data == png("blue")
        assert b"Archive" not in request("/movie/1")[2]
    assert service.path.read_bytes() == before


def test_relocated_amc_pictures_in_explicit_server_folders(folders):
    service = CatalogService(folders / "catalog" / "RPlex_Mov.amc")
    link = r"C:\Old\RPlex_Mov.amc_pics\Posters\RPlex_Mov_10.jpg"
    records = [{"title": "Extra", "picture_path": link}]
    service.add(paste_extras(Movie(title="Ten", picture=link), records, xml=False))
    roots = [folders / name / "RPlex_Mov.amc_pics" for name in ("elsewhere", "catalog-2")]
    for root in roots:
        (root / "POSTERS").mkdir(parents=True)
        (root / "POSTERS" / "rplex_mov_10.JPG").write_bytes(png("blue"))
    with web_server(service.path) as (_, request):
        assert request("/poster/1")[0] == 404
    for allowed in (roots[0], roots[0].parent):
        with web_server(service.path, picture_folders=(allowed,)) as (_, request):
            for route in ("/poster/1", "/poster/1/extra/1"):
                status, _, data = request(route)
                assert status == 200 and data == png("blue")
    with web_server(service.path, picture_folders=tuple(roots)) as (_, request):
        assert request("/poster/1")[0] == 404


def test_moved_amc_bare_poster_links_use_the_catalog_picture_folder(folders):
    service = CatalogService(folders / "catalog" / "RPlex_Mov.amc")
    service.add(Movie(title="Ten", picture="RPlex_Mov_10.jpg"))
    pictures = folders / "elsewhere" / "rplex_mov.amc_pics"
    pictures.mkdir()
    (pictures / "RPLEX_MOV_10.JPG").write_bytes(png())
    with web_server(service.path, picture_folders=(pictures,)) as (_, request):
        assert request("/poster/1")[0] == 200


def test_rebased_amc_pictures_do_not_follow_links_outside_allowed_folders(folders):
    service = CatalogService(folders / "catalog" / "RPlex_Mov.amc")
    link = r"D:\Movies\RPlex_Mov.amc_pics\POSTERS\elsewhere.png"
    service.add(Movie(title="Ten", picture=link))
    pictures = folders / "catalog-2" / "rplex_mov.amc_pics"
    pictures.mkdir()
    try:
        (pictures / "posters").symlink_to(folders / "elsewhere", target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot make links.")
    with web_server(service.path, picture_folders=(pictures,)) as (_, request):
        assert request("/poster/1")[0] == 404
        assert request("/api/v1/movies/1/picture")[0] == 404
