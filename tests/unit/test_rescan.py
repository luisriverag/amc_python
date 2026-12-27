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


def test_scan_progress_cancel_and_limits(tmp_path, monkeypatch):
    from amc import rescan

    root = tmp_path / "library"
    root.mkdir()
    for i in range(100):
        (root / f"{i}.mkv").touch()
    path = tmp_path / "movies.json"
    progress = []
    rows = media_scan(Catalog(), path, root, "", Event(), progress.append)
    assert len(rows) == 100 and progress == [100, 50, 100, 100]
    stop = Event()
    assert media_scan(Catalog(), path, root, "", stop, lambda n: stop.set()) == []
    stop.clear()
    assert (
        media_scan(
            Catalog([Movie(number=1, title="Existing")]), path, root, "", stop, lambda n: stop.set()
        )
        == []
    )
    monkeypatch.setattr(rescan, "MAX_MEDIA_FILES", 1)
    with pytest.raises(ValueError, match="Too many"):
        media_scan(Catalog(), path, root, "", Event(), progress.append)


def test_failed_track_probe_and_bad_cache_entry_leave_catalog_unchanged(tmp_path):
    from unittest.mock import patch

    from amc.rescan import write_nfo

    movie = Movie(number=1, title="Example", category="Drama, Comedy", picture="image.png")
    path = tmp_path / "movies.json"
    catalog = Catalog([movie])
    (tmp_path / "video.mkv").touch()
    (tmp_path / "image.png").write_bytes(b"bad")
    cache = ThumbnailCache()
    assert cache.get(movie, path, 16, 16) is None and not cache.tiles
    with (
        patch("subprocess.run", side_effect=OSError("probe unavailable")),
        pytest.raises(ValueError, match="disable FFprobe"),
    ):
        media_scan(catalog, path, tmp_path, "", Event(), lambda n: None, "ffprobe")
    assert len(catalog) == 1 and not movie.file_path
    with pytest.raises(ValueError):
        write_nfo(movie, path)
    target = tmp_path / "export.nfo"
    write_nfo(movie, target)
    assert target.read_text().count("<genre>") == 2


def test_moved_multi_disc_tree_relinks_parts_without_duplicates(tmp_path):
    from amc.media import merge_media_parts, movie_from_media
    from amc.storage import load

    service = CatalogService(tmp_path / "movies.json")
    root = tmp_path / "original"
    root.mkdir()
    files = [root / f"Film CD{disc}.mkv" for disc in (1, 2)]
    for path in files:
        path.write_bytes(b"movie")
    service.add_many(merge_media_parts([(path, movie_from_media(path)) for path in files]))

    def scan(folder):
        return media_scan(service.catalog, service.path, folder, str(root), Event(), lambda _: None)

    assert scan(root) == []
    moved = root.rename(tmp_path / "moved")
    changes = scan(moved)
    assert [row.action for row in changes] == ["Relink", "Relink"]
    service.apply_media_scan(service.catalog, [changes[1]])
    partial = load(service.path).get(1)
    assert partial.extras["media_path"] == str(files[0])
    assert partial.extras["media_parts"][1] == str(moved / files[1].name)
    remaining = scan(moved)
    assert len(remaining) == 1 and remaining[0].path == moved / files[0].name
    service.apply_media_scan(service.catalog, remaining)
    saved = load(service.path)
    assert len(saved) == 1
    movie = saved.get(1)
    assert movie.file_path == movie.extras["media_path"] == str(moved / files[0].name)
    assert movie.extras["media_parts"] == [str(moved / path.name) for path in files]
    assert scan(moved) == []


def test_multi_disc_matching_never_guesses_from_combined_size(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    parts = [r"D:\A\film.mkv", r"D:\B\film.mkv"]
    service.add(
        Movie(title="Film", file_path=parts[0], file_size=20, extras={"media_parts": parts})
    )
    (tmp_path / "film.mkv").write_bytes(b"x" * 10)
    (tmp_path / "other.mkv").write_bytes(b"x" * 20)

    def scan():
        return media_scan(service.catalog, service.path, tmp_path, "", Event(), lambda _: None)

    rows = scan()
    assert [row.action for row in rows] == ["Ambiguous", "Ambiguous", "Add"]
    with pytest.raises(ValueError):
        service.apply_media_scan(service.catalog, rows[:1])
    (tmp_path / "film.mkv").unlink()
    assert [row.action for row in scan()] == ["Missing", "Missing", "Add"]
