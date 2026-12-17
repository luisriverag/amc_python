"""Portable archives must remain useful after the source drive disappears."""

from pathlib import Path
from shutil import copytree

import pytest

from amc import storage
from amc.application import CatalogService
from amc.model import Movie
from amc.portable import pack_archive, restore_archive, scheduled_backup
from amc.storage import load
from amc.supplementary import supplementary_rows

FIXTURE = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"


@pytest.mark.parametrize("suffix", [".amc", ".xml"])
def test_disconnected_restore_retains_custom_fields_and_extra_images(tmp_path, suffix):
    drive = copytree(FIXTURE, tmp_path / "source")
    source = drive / ("expanded" + suffix)
    original = load(source)
    before = {p.name: p.read_bytes() for p in drive.iterdir()}
    archive = tmp_path / "packed.zip"
    pack_archive(source, archive)
    assert before == {p.name: p.read_bytes() for p in drive.iterdir()}
    drive.rename(tmp_path / "offline")

    folder = tmp_path / "restored"
    restored = load(restore_archive(archive, folder))
    assert restored.metadata == original.metadata
    assert len(restored) == len(original)
    for movie in restored:
        previous = original.get(movie.number)
        if previous.picture:
            assert (folder / movie.picture).read_bytes() == before[previous.picture]
        old_rows = supplementary_rows(previous)
        rows = supplementary_rows(movie)
        assert len(old_rows) == len(rows)
        for old, row in zip(old_rows, rows, strict=True):
            assert (row.title, row.description) == (old.title, old.description)
            assert (folder / row.picture).read_bytes() == before[old.picture]
            assert row.picture != movie.picture
        if suffix == ".amc":
            assert movie.extras["native_custom_values"] == previous.extras["native_custom_values"]
        elif old_rows:
            assert movie.extras["xml_movie_sections"][0] == previous.extras["xml_movie_sections"][0]


def test_missing_extra_or_interrupted_write_keeps_last_backup(tmp_path, monkeypatch):
    folder = tmp_path / "backups"
    source = tmp_path / "library.json"
    picture = tmp_path / "extra.png"
    picture.write_bytes(b"image")
    app = CatalogService(source)
    app.add(
        Movie(
            title="Movie", extras={"native_supplementary_records": [{"picture_path": picture.name}]}
        )
    )
    good = scheduled_backup(source, folder, keep=1)
    original = good.read_bytes()
    picture.unlink()
    with pytest.raises(ValueError, match="picture"):
        scheduled_backup(source, folder, keep=1)
    assert good.read_bytes() == original
    picture.write_bytes(b"updated")

    replace = storage.replace_and_sync_directory

    def interrupt(temporary, target):
        if target.suffix == ".zip":
            raise OSError("disk full")
        replace(temporary, target)

    monkeypatch.setattr("amc.storage.replace_and_sync_directory", interrupt)
    with pytest.raises(OSError, match="disk full"):
        scheduled_backup(source, folder, keep=1)
    assert list(good.parent.iterdir()) == [good]
    assert good.read_bytes() == original


def test_mixed_artwork_keeps_embedded_bytes_and_distinct_same_named_images(tmp_path):
    source = tmp_path / "source.json"
    app = CatalogService(source)
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "cover.png").write_bytes(folder.encode())
    app.add(
        Movie(
            title="First",
            extras={
                "native_picture_base64": "YWJj",
                "native_supplementary_records": [
                    {"picture_path": "gone.jpg", "picture_base64": "ZGVm", "tag": "unchanged"},
                    {"picture_path": "a/cover.png"},
                    {"picture_path": "b/cover.png"},
                    {"picture_path": "a/cover.png"},
                ],
            },
        )
    )
    app.add(Movie(title="Second", picture="b/cover.png"))
    target = tmp_path / "portable.zip"
    pack_archive(source, target)
    folder = tmp_path / "new"
    catalog = load(restore_archive(target, folder))
    movie = catalog.get(1)
    assert movie.extras["native_picture_base64"] == "YWJj"
    embedded, first, second, repeated = movie.extras["native_supplementary_records"]
    assert embedded == {"picture_path": "", "picture_base64": "ZGVm", "tag": "unchanged"}
    assert (folder / first["picture_path"]).read_bytes() == b"a"
    assert (folder / second["picture_path"]).read_bytes() == b"b"
    assert first["picture_path"] == repeated["picture_path"]
    assert (folder / catalog.get(2).picture).read_bytes() == b"b"


def test_concurrent_edit_during_rotation_preserves_previous_archive(tmp_path, monkeypatch):
    from amc import portable

    source = tmp_path / "source.json"
    app = CatalogService(source)
    app.add(Movie(title="Original"))
    good = scheduled_backup(source, tmp_path, 1)
    before = good.read_bytes()
    unpack = portable._unpack

    def change_after_verification(archive, root):
        unpack(archive, root)
        app.add(Movie(title="New edit"))

    monkeypatch.setattr(portable, "_unpack", change_after_verification)
    with pytest.raises(ValueError, match="changed"):
        scheduled_backup(source, tmp_path, 1)
    assert list(good.parent.iterdir()) == [good]
    assert good.read_bytes() == before
    assert load(source).get(2).title == "New edit"


@pytest.mark.parametrize("suffix", [".amc", ".xml"])
@pytest.mark.parametrize("name", ["custom-values", "remaining-types"])
def test_portable_round_trip_preserves_custom_types_and_raw_values(tmp_path, name, suffix):
    source = FIXTURE.parent / f"amc-4.2.3-{name}" / (name + suffix)
    original = load(source)
    archive = tmp_path / "catalog.zip"
    pack_archive(source, archive)
    restored = load(restore_archive(archive, tmp_path / "restore"))
    assert restored.metadata == original.metadata
    assert [movie.to_dict() for movie in restored] == [movie.to_dict() for movie in original]


def test_interrupted_restore_discards_staging_folder(tmp_path, monkeypatch):
    archive = tmp_path / "backup.zip"
    pack_archive(FIXTURE / "expanded.amc", archive)
    previous = archive.read_bytes()
    target = tmp_path / "restored"
    rename = Path.rename

    def interrupt(self, destination):
        if destination == target:
            raise OSError("drive disconnected")
        return rename(self, destination)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", interrupt)
        with pytest.raises(OSError, match="drive disconnected"):
            restore_archive(archive, target)
    assert list(tmp_path.iterdir()) == [archive]
    assert archive.read_bytes() == previous
    assert len(load(restore_archive(archive, target))) == 2
