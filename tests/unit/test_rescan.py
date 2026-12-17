from threading import Event

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.rescan import ThumbnailCache, media_scan


@pytest.mark.parametrize("ext", ["amc", "json"])
def test_mapping_rescan_and_conflict(tmp_path, ext):
    service = CatalogService(tmp_path / f"movies.{ext}")
    service.add(Movie(title="A", file_path=r"D:\Films\A\film.mkv"))

    def scan(old=""):
        return media_scan(service.catalog, service.path, tmp_path, old, Event(), lambda _: None)

    assert scan()[0].action == "Missing"
    for folder in ("A", "B"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "film.mkv").write_bytes(b"test")
    ambiguous = scan()
    assert [row.action for row in ambiguous] == ["Ambiguous", "Ambiguous"]
    with pytest.raises(ValueError):
        service.apply_media_scan(service.catalog, ambiguous)
    changes = scan(r"D:\Films")
    assert [row.action for row in changes] == ["Relink", "Add"]
    original = service.catalog
    service.apply_media_scan(original, changes)
    assert len(service.catalog) == 2 and scan() == []
    with pytest.raises(ValueError):
        service.apply_media_scan(original, changes)
    (tmp_path / "B/film.mkv").rename(tmp_path / "B/renamed.mkv")
    rename = scan()
    assert rename[0].action == "Same size"
    rename[0].path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        service.apply_media_scan(service.catalog, rename)
    assert len(service.catalog) == 2
    stop = Event()
    stop.set()
    assert media_scan(Catalog(), service.path, tmp_path, "", stop, lambda n: None) == []


def test_thumbnail_cache_reloads_replaced_image(tmp_path):
    image = tmp_path / "poster.png"
    cache = ThumbnailCache(1)
    movie = Movie(picture=image.name)

    def get():
        return cache.get(movie, tmp_path / "movies.amc", 20, 30)

    assert get() is None
    Image.new("RGB", (20, 30), "red").save(image)
    first = get()
    assert first is get()
    Image.new("RGB", (20, 30), "blue").save(tmp_path / "new.png")
    (tmp_path / "new.png").replace(image)
    second = get()
    assert second is not first and second.getpixel((1, 1)) == (0, 0, 255)
    assert len(cache.tiles) == 1


def test_local_probe_and_nfo(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from xml.etree import ElementTree

    from amc.rescan import probe_tracks, write_nfo

    path = tmp_path / "movie.mkv"
    movie = Movie(file_path=str(path), original_title="A & B")
    with pytest.raises(ValueError):
        probe_tracks(movie, "ffprobe")
    path.touch()

    def probe(args, **options):
        assert args[args.index("-protocol_whitelist") + 1] == "file"
        assert options["timeout"] == 12
        return SimpleNamespace(
            stdout=b'{"streams":[{"codec_type":"video","codec_name":"hevc","color_transfer":"smpte2084","width":3840,"height":2160},{"codec_type":"audio","codec_name":"aac","tags":{"language":"eng"}}],"format":{"duration":"600"}}'
        )

    monkeypatch.setattr("subprocess.run", probe)
    result = probe_tracks(movie, "ffprobe")
    assert (result.video_format, result.resolution, result.languages) == (
        "hevc PQ",
        "3840x2160",
        "eng",
    )
    target = path.with_suffix(".nfo")
    write_nfo(result, target)
    root = ElementTree.parse(target)
    assert root.findtext("originaltitle") == "A & B"
    assert root.findtext("runtime") == "10"
