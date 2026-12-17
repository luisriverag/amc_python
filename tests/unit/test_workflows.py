from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.maintenance import apply_differences, clean_values, differences
from amc.model import Movie
from amc.storage import load


@pytest.mark.parametrize("ext", ["json", "amc"])
def test_rollback_and_sync(tmp_path, ext):
    service = CatalogService(tmp_path / f"movies.{ext}")
    service.add(Movie(title="Film", director="Alpha"))
    service.enable_identities()
    old = load(service.path)
    service.replace(1, replace(service.catalog.get(1), director="Beta", country="Canada"))
    service.replace(1, replace(service.catalog.get(1), country="Spain"))
    rows = service.history_changes(2)
    assert rows == [(1, "director", "Beta", "Alpha")]
    service.replace_many(apply_differences(service.catalog, rows))
    assert service.catalog.get(1).country == "Spain"
    with pytest.raises(ValueError):
        apply_differences(service.catalog, rows)
    service.renumber(42)
    assert differences(service.catalog, old) == [(42, "country", "Spain", "")]


def test_cleanup_regex():
    movies = [Movie(director="Lee, Ang")]
    assert (
        clean_values(movies, ["director"], "Regular expression", r"(.*), (.*)", r"\2 \1")[
            0
        ].director
        == "Ang Lee"
    )
    with pytest.raises(ValueError):
        clean_values(movies, ["director"], "Regular expression", "(")


def test_collection_insights(tmp_path):
    from amc.insights import report

    service = CatalogService(tmp_path / "movies.amc")
    for i in (1, 2):
        service.add(Movie(title=f"Film {i}", actors="A, B", year=1991))
        service.set_profile(
            i,
            {
                "Edition": "Shared",
                "Price": "1.20",
                "Currency": "eur",
                "Franchise": "Set",
                "Installment": str(i * 2 - 1),
            },
        )
    catalog = load(service.path)
    assert report(catalog, "Edition")[0] == {"Shared": [1, 2]}
    assert report(catalog, "Missing installments")[0] == {"Set • 2": []}
    assert report(catalog, "Actors")[0]["A"] == [1, 2]
    assert str(report(catalog, "Decade")[1]["Price EUR"]) == "2.40"
    with pytest.raises(ValueError):
        service.set_profile(1, {"Price": "NaN"})


@pytest.mark.parametrize(
    "data",
    [
        "<Collection><DVD><Title>Film</Title><ProductionYear>2020</ProductionYear></DVD></Collection>",
        '<collection><item title="Film" date="2020"/></collection>',
        "<movie><title>Film</title><year>2020</year></movie>",
    ],
)
def test_external(tmp_path, data):
    from amc.connectors import import_external

    path = tmp_path / "test.xml"
    path.write_text(data)
    m = import_external(path).get(1)
    assert m.title == "Film" and m.year == 2020
    path.write_text("<!DOCTYPE movie><movie><title>T</title></movie>")
    with pytest.raises(ValueError):
        import_external(path)


def test_jellyfin(monkeypatch):
    import json

    from amc.connectors import jellyfin_movies

    pages = iter(["One", "Two"])

    class Connection:
        status = 200

        def __init__(self, host, port, timeout):
            assert host == "media.example"

        def request(self, method, path, headers):
            assert method == "GET" and "myKey" not in path
            assert "myKey" in headers["Authorization"]

        def getresponse(self):
            return self

        def read(self, n):
            title = next(pages)
            return json.dumps(
                {"Items": [{"Id": title, "Name": title}], "TotalRecordCount": 2}
            ).encode()

        def close(self):
            pass

    monkeypatch.setattr("amc.connectors.HTTPSConnection", Connection)
    assert jellyfin_movies("https://media.example", "myKey").get(2).title == "Two"
    with pytest.raises(ValueError):
        jellyfin_movies("http://media.example", "myKey")


def test_app_manifest_and_qr():
    import json

    from amc.web import app_asset, share_qr

    data, mime = app_asset("/manifest.webmanifest")
    assert mime == "application/manifest+json"
    for icon in json.loads(data)["icons"]:
        assert app_asset(icon["src"])[0].startswith(b"\x89PNG")
    assert share_qr("https://movies.example").startswith(b"\x89PNG")
    for origin in (
        "https://user:secret@example.com",
        "https://example.com/?token=abc",
        "https://example.com/secret",
        "http://example.com",
    ):
        with pytest.raises(ValueError):
            share_qr(origin)


def test_profile_upgrade_failure_leaves_original_unchanged(tmp_path, monkeypatch):
    from amc.portable import pack_archive, restore_archive

    path = tmp_path / "source.amc"
    service = CatalogService(path)
    service.add(Movie(title="Original"))
    expected = path.read_bytes()

    def fail(*args):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr("amc.native.replace_and_sync_directory", fail)
        with pytest.raises(OSError):
            service.set_profile(1, {"Shelf": "Top"})
    assert path.read_bytes() == expected
    service.set_profile(1, {"Shelf": "Top"})
    archive = tmp_path / "archive.zip"
    pack_archive(path, archive)
    with monkeypatch.context() as patch:
        patch.setattr("pathlib.Path.rename", fail)
        with pytest.raises(OSError):
            restore_archive(archive, tmp_path / "copy")
    assert not (tmp_path / "copy").exists()
    assert load(path).movie_id(1) == service.catalog.movie_id(1)
