"""Damaged and hostile archives, retention, reports and restore previews."""

import base64
import errno
import hashlib
import io
import json
import shutil
import unicodedata
import zipfile
import zlib
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.archive_report import archive_report
from amc.backups import (
    backup_folder,
    check_copy,
    find_copy,
    keep_snapshot,
    list_copies,
    lost_places,
    newest_good,
    remember,
    size_text,
)
from amc.model import Movie
from amc.portable import (
    KEY,
    NOT_INCLUDED,
    pack_archive,
    read_archive,
    restore_archive,
    scheduled_backup,
)
from amc.storage import load, save_xml


def _library(folder, titles=("Alien", "Brazil"), suffix=".json"):
    folder.mkdir(parents=True, exist_ok=True)
    service = CatalogService(folder / f"library{suffix}")
    for title in titles:
        service.add(Movie(original_title=title))
    return service


def _picture(path, color="red"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (4, 4), color).save(path)
    return path


def _archive(path, members, *, manifest=None, compression=zipfile.ZIP_DEFLATED):
    """Write an archive with valid checksums, and with any names."""
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in members}
    with zipfile.ZipFile(path, "w", compression) as archive:
        archive.comment = b"AMC Python: Extra artwork included"
        for name, data in members:
            info = zipfile.ZipInfo(name)
            info.filename = name  # ZipInfo changes some hostile names.
            info.compress_type = compression
            archive.writestr(info, data)
        archive.writestr("manifest.json", json.dumps(hashes if manifest is None else manifest))
    return path


def _catalog_bytes(tmp_path, *movies, metadata=None):
    service = CatalogService(tmp_path / "make.json")
    service.catalog.metadata.update(metadata or {})
    service.add_many(movies or [Movie(title="Alien")])
    data = service.path.read_bytes()
    for path in tmp_path.glob("*make.json*"):
        path.unlink()
    return data


HOSTILE = [
    "../outside.ifs",
    "/tmp/outside.ifs",
    "scripts/../../outside.ifs",
    "scripts/a/b.ifs",
    "scripts\\outside.ifs",
    "C:\\outside.ifs",
    "scripts/C:outside.ifs",
    "scripts/CON.ifs",
    "scripts/nul.pas",
    "scripts/aux .ifs",
    "scripts/" + "映" * 84 + ".ifs",
    "scripts/COM¹.ifs",
    "scripts/aux .ifs.",
    "scripts/.hidden.ifs",
    "scripts/tab\there.ifs",
    "scripts/program.exe",
    "scripts/" + "x" * 200 + ".ifs",
    "scripts/" + unicodedata.normalize("NFD", "é") + ".ifs",
    "pictures/1.svg",
    "pictures/../1.png",
    "templates/1.html/",
    "pictures/１.png",
    "other.txt",
]


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_names_write_nothing(tmp_path, name):
    archive = _archive(
        tmp_path / "bad.zip", [("catalog.json", _catalog_bytes(tmp_path)), (name, b"hostile")]
    )
    before = set(tmp_path.rglob("*"))
    with pytest.raises(ValueError):
        restore_archive(archive, tmp_path / "Restored")
    assert set(tmp_path.rglob("*")) == before
    assert not (tmp_path.parent / "outside.ifs").exists()


@pytest.mark.parametrize(
    "names",
    [
        ("scripts/a.ifs", "scripts/a.ifs"),
        ("scripts/a.ifs", "scripts/A.IFS"),
        ("scripts/é.ifs", "scripts/" + unicodedata.normalize("NFD", "é") + ".ifs"),
        ("scripts/straße.ifs", "scripts/STRASSE.ifs"),
    ],
)
@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_names_that_are_one_file_on_some_systems(tmp_path, names):
    members = [("catalog.json", _catalog_bytes(tmp_path))]
    archive = _archive(tmp_path / "bad.zip", [*members, *((name, b"x") for name in names)])
    with pytest.raises(ValueError, match="Invalid"):
        restore_archive(archive, tmp_path / "Restored")
    assert not (tmp_path / "Restored").exists()


def test_a_link_in_an_archive_is_refused(tmp_path):
    archive = tmp_path / "link.zip"
    data = _catalog_bytes(tmp_path)
    link = zipfile.ZipInfo("templates/1.html")
    link.create_system, link.external_attr = 3, 0o120777 << 16
    target = b"/etc/passwd"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("catalog.json", data)
        output.writestr(link, target)
        hashes = {"catalog.json": data, "templates/1.html": target}
        output.writestr(
            "manifest.json",
            json.dumps({key: hashlib.sha256(item).hexdigest() for key, item in hashes.items()}),
        )
    with pytest.raises(ValueError, match="link"):
        restore_archive(archive, tmp_path / "Restored")
    assert not (tmp_path / "Restored").exists()


def test_every_cut_and_changed_byte_is_noticed(tmp_path):
    service = _library(tmp_path / "home")
    _picture(tmp_path / "home" / "a.png")
    service.add(Movie(title="Cube", picture="a.png"))
    good = tmp_path / "good.zip"
    pack_archive(service.path, good)
    data = good.read_bytes()
    bad = tmp_path / "bad.zip"
    # Only the short comment at the end can be cut off without a loss.
    end = len(data) - len(b"AMC Python: Extra artwork included")
    for length in (*range(0, end, max(1, end // 25)), end - 1):
        bad.write_bytes(data[:length])
        with pytest.raises(ValueError):
            restore_archive(bad, tmp_path / "Restored")
        assert not (tmp_path / "Restored").exists()
    accepted = 0
    for place in range(0, len(data), max(1, len(data) // 150)):
        changed = bytearray(data)
        changed[place] ^= 0xFF
        bad.write_bytes(changed)
        try:
            restore_archive(bad, tmp_path / "Restored")
        except ValueError:
            assert not (tmp_path / "Restored").exists()
        else:
            # A date or an attribute has no meaning here. The content must be complete.
            accepted += 1
            assert len(load(tmp_path / "Restored" / "catalog.json")) == 3
            shutil.rmtree(tmp_path / "Restored")
    assert accepted < 60


@pytest.mark.parametrize("compression", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_damaged_data_of_other_compressions_reads_well(tmp_path, compression):
    data = _catalog_bytes(tmp_path)
    archive = _archive(tmp_path / "a.zip", [("catalog.json", data)], compression=compression)
    assert len(read_archive(archive)) == 1
    raw = bytearray(archive.read_bytes())
    for place in range(60, 120):
        raw[place] ^= 0x5A
    archive.write_bytes(raw)
    with pytest.raises(ValueError, match="Unreadable"):
        restore_archive(archive, tmp_path / "Restored")


def test_a_damaged_position_on_windows_reads_well(tmp_path, monkeypatch):
    archive = _archive(tmp_path / "a.zip", [("catalog.json", _catalog_bytes(tmp_path))])

    def read(self, name):
        raise OSError(errno.EINVAL, "Invalid argument")

    monkeypatch.setattr(zipfile.ZipFile, "read", read)
    with pytest.raises(ValueError, match="Unreadable"):
        restore_archive(archive, tmp_path / "Restored")
    assert not (tmp_path / "Restored").exists()


def test_wrong_manifests(tmp_path):
    data = _catalog_bytes(tmp_path)
    good = {"catalog.json": hashlib.sha256(data).hexdigest()}
    for index, manifest in enumerate(
        ({}, {"catalog.json": "0" * 64}, {"catalog.json": 5}, [1], {**good, "more": "x"})
    ):
        archive = _archive(tmp_path / f"{index}.zip", [("catalog.json", data)], manifest=manifest)
        with pytest.raises(ValueError):
            restore_archive(archive, tmp_path / "Restored")
    for index, text in enumerate((b"{", b"\xff\xfe", b"[" * 100_000)):
        archive = tmp_path / f"text{index}.zip"
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("catalog.json", data)
            output.writestr("manifest.json", text)
        with pytest.raises(ValueError, match="Unreadable"):
            restore_archive(archive, tmp_path / "Restored")


def test_huge_archives_are_refused_before_anything_is_written(tmp_path, monkeypatch):
    from amc import portable

    data = _catalog_bytes(tmp_path)
    archive = _archive(
        tmp_path / "big.zip", [("catalog.json", data), ("templates/1.html", b"0" * 3_000_000)]
    )
    assert archive.stat().st_size < 50_000
    usage = shutil.disk_usage(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(shutil, "disk_usage", lambda _path: usage._replace(free=1_000_000))
        with pytest.raises(ValueError, match="less free space"):
            restore_archive(archive, tmp_path / "Restored")
    monkeypatch.setattr(portable, "LIMIT", 2_000_000)
    with pytest.raises(ValueError, match="oversized"):
        restore_archive(archive, tmp_path / "Restored")
    monkeypatch.setattr(portable, "LIMIT", 4_000_000)
    monkeypatch.setattr(portable, "CATALOG_LIMIT", 10)
    with pytest.raises(ValueError, match="oversized"):
        restore_archive(archive, tmp_path / "Restored")
    assert not (tmp_path / "Restored").exists()


def test_a_size_that_is_not_true(tmp_path):
    """The archive says that a file is small, but its data are larger."""
    data = _catalog_bytes(tmp_path)
    archive = _archive(tmp_path / "a.zip", [("catalog.json", data)])
    raw = archive.read_bytes()
    crc = zlib.crc32(data).to_bytes(4, "little")
    changed = raw.replace(len(data).to_bytes(4, "little"), (10).to_bytes(4, "little"))
    assert changed != raw and crc in raw
    archive.write_bytes(changed)
    with pytest.raises(ValueError):
        restore_archive(archive, tmp_path / "Restored")
    assert not (tmp_path / "Restored").exists()


# Restore on another computer.


def test_an_archive_carries_pictures_templates_and_scripts(tmp_path):
    service = _library(tmp_path / "home")
    home = tmp_path / "home"
    _picture(home / "posters" / "É.png")
    _picture(tmp_path / "elsewhere" / "extra.png", "blue")
    (tmp_path / "elsewhere" / "page.html").write_text("$$ITEM_TITLE", encoding="utf-8")
    script = tmp_path / "elsewhere" / "Mi guion é.ifs"
    script.write_text("program x;", encoding="utf-8")
    film = tmp_path / "elsewhere" / "film.mkv"
    film.write_bytes(b"film")
    stored = base64.b64encode((home / "posters" / "É.png").read_bytes()).decode()
    service.add(
        Movie(
            title="Cube",
            picture="posters\\É.png",
            file_path=str(film),
            extras={
                "native_supplementary_records": [
                    {"title": "a", "picture_path": str(tmp_path / "elsewhere" / "extra.png")},
                    {"title": "b", "picture_path": "gone.png"},
                    {"title": "c", "picture_path": ".png", "picture_base64": stored},
                ]
            },
        )
    )
    service.check_out(3, "Sam")
    service.add(Movie(title="Lost", picture="1.png", file_path="gone.avi"))
    source, archive = service.path, tmp_path / "all.zip"
    templates, scripts = (tmp_path / "elsewhere" / "page.html",), (script,)

    report = archive_report(source, templates, scripts)
    assert (report.linked_pictures, report.stored_pictures) == (2, 1)
    assert [item.path for item in report.missing_pictures] == ["gone.png", "1.png"]
    assert [(item.movie, item.found) for item in report.media] == [(3, True), (4, False)]
    text = report.text()
    assert "Media files to copy yourself: 2." in text and str(film) in text
    assert "gone.avi (not found)" in text and "Not in the archive: preferences" in text

    with pytest.raises(ValueError, match=r"movie 3: gone.png; Missing picture for movie 4: 1.png"):
        pack_archive(source, archive, templates, scripts=scripts)
    assert not archive.exists()
    pack_archive(source, archive, templates, scripts=scripts, leave_out_missing=True)
    # The other computer has none of the files.
    shutil.rmtree(tmp_path / "elsewhere")
    shutil.rmtree(home)
    path = restore_archive(archive, tmp_path / "New computer")
    folder = path.parent
    catalog = load(path)
    movie = catalog.get(3)
    assert movie.borrower == "Sam" and (folder / movie.picture).is_file()
    extras = movie.extras["native_supplementary_records"]
    assert Image.open(folder / extras[0]["picture_path"]).getpixel((0, 0))[2] > 200
    assert extras[1]["picture_path"] == "gone.png" and extras[2]["picture_base64"] == stored
    assert catalog.get(4).picture == "1.png"
    # The missing picture does not find the picture of another movie.
    assert "1.png" not in {item.name for item in (folder / "pictures").iterdir()}
    assert (folder / "scripts" / "Mi guion é.ifs").read_text(encoding="utf-8") == "program x;"
    assert (folder / "templates" / "1.html").is_file()
    note = (folder / NOT_INCLUDED).read_text(encoding="utf-8")
    assert str(film) in note and "templates/1.html was page.html" in note
    assert KEY not in catalog.metadata
    assert len(CatalogService(path).loan_history()) == 1


def test_scripts_with_one_name_or_a_strange_name_are_refused(tmp_path):
    service = _library(tmp_path)
    paths = []
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        paths.append(tmp_path / folder / "one.ifs")
        paths[-1].write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="Two scripts"):
        pack_archive(service.path, tmp_path / "x.zip", scripts=tuple(paths))
    odd = tmp_path / "notes.txt"
    odd.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot hold"):
        pack_archive(service.path, tmp_path / "x.zip", scripts=(odd,))
    assert not (tmp_path / "x.zip").exists()


def test_a_picture_with_another_ending_is_kept(tmp_path):
    service = _library(tmp_path)
    _picture(tmp_path / "poster.png").rename(tmp_path / "poster.jfif")
    service.add(Movie(title="Cube", picture="poster.jfif"))
    pack_archive(service.path, tmp_path / "x.zip")
    path = restore_archive(tmp_path / "x.zip", tmp_path / "New")
    assert load(path).get(3).picture == "pictures/3.png"


# Retention and the list of copies.


def test_rotation_never_counts_damaged_archives_or_touches_other_files(tmp_path):
    service = _library(tmp_path / "home")
    folder = tmp_path / "backups"
    first = scheduled_backup(service.path, folder, 3)
    second = scheduled_backup(service.path, folder, 3)
    others = [first.parent / "notes.txt", first.parent / "amc-1.zip", folder / "mine.zip"]
    for path in others:
        path.write_bytes(b"mine")
    fake = first.parent / "amc-20200101T000000000000Z.zip"
    fake.write_bytes(b"also mine")
    third = scheduled_backup(service.path, folder, 3)
    second.write_bytes(second.read_bytes()[:-200])
    third.write_bytes(b"\0" * third.stat().st_size)
    fourth = scheduled_backup(service.path, folder, 2)
    assert first.is_file() and fourth.is_file()  # The only two that are good.
    fifth = scheduled_backup(service.path, folder, 2)
    assert not first.exists() and fourth.is_file() and fifth.is_file()
    assert second.is_file() and third.is_file() and fake.read_bytes() == b"also mine"
    assert all(path.read_bytes() == b"mine" for path in others)
    states = {copy.path: check_copy(service.path, copy).state for copy in list_copies(service.path)}
    assert states[second] == states[third] == states[fake] == "damaged"
    assert states[fifth] == "good"


def test_automatic_copies_with_damage_a_wrong_clock_and_strange_files(tmp_path):
    service = _library(tmp_path)
    service.backup_limit = 2
    folder = backup_folder(service.path)
    folder.mkdir(parents=True)
    future = folder / "20990101-000000-000000.json"
    shutil.copy(service.path, future)
    other = folder / "20990101-000000-00000x.json"
    other.write_text("mine", encoding="utf-8")
    service.set_checked(1, True)
    made = [path for path in service.snapshots(service.path) if path != future]
    assert len(made) == 1 and future.is_file()  # The new copy stays, whatever the clock says.
    made[0].write_bytes(made[0].read_bytes()[:50])
    service.set_checked(1, False)
    service.set_checked(1, True)
    left = service.snapshots(service.path)
    assert made[0] in left and future in left and len(left) == 3
    assert other.read_text(encoding="utf-8") == "mine"
    assert newest_good(service.path).path == future


@pytest.mark.parametrize("suffix", [".json", ".amc"])
@pytest.mark.parametrize("with_index", [True, False])
def test_same_size_damage_does_not_displace_a_good_snapshot(tmp_path, suffix, with_index):
    catalog = _library(tmp_path, suffix=suffix).path
    original = catalog.read_bytes()
    keep_snapshot(catalog, 2, 2)
    keep_snapshot(catalog, 2, 2)
    first, damaged = CatalogService.snapshots(catalog)
    # Keep both the header and the end intact, including the final JSON brace.
    damaged_bytes = original[:65] + b"\xff" * 8 + original[73:]
    damaged.write_bytes(damaged_bytes)
    if not with_index:
        (tmp_path / ".amc-backups" / f"{catalog.name}.info").unlink()

    keep_snapshot(catalog, 2, 2)
    assert first.read_bytes() == original
    assert len(CatalogService.snapshots(catalog)) == 3
    keep_snapshot(catalog, 2, 2)
    assert not first.exists()
    assert damaged.read_bytes() == damaged_bytes
    assert catalog.read_bytes() == original
    copies = CatalogService.snapshots(catalog)
    assert [copy.read_bytes() for copy in copies if copy != damaged] == [original, original]


def test_an_old_copy_that_cannot_be_deleted_does_not_stop_a_save(tmp_path, monkeypatch):
    service = _library(tmp_path)
    service.backup_limit = 1
    service.set_checked(1, True)
    unlink = Path.unlink

    def refuse(self, missing_ok=False):
        if ".amc-backups" in self.parts and self.suffix == ".json":
            raise PermissionError(13, "in use")
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse)
    service.set_checked(2, True)
    assert load(service.path).get(2).checked


def test_list_shows_every_kind_with_its_check(tmp_path):
    service = _library(tmp_path / "home")
    service.back_up_now()
    service.add_many([Movie(title="C"), Movie(title="D")])
    copy = tmp_path / "copy.json"
    service.backup(copy)
    service.restore(copy)
    scheduled_backup(service.path, tmp_path / "zips", 2)
    copies = [check_copy(service.path, item) for item in list_copies(service.path)]
    kinds = {item.kind: item for item in copies}
    assert set(kinds) == {"named", "batch", "previous", "file", "restore", "archive"}
    assert all(item.state == "good" for item in copies)
    assert (kinds["named"].movies, kinds["archive"].movies) == (2, 4)
    assert copies == sorted(copies, key=lambda item: item.made, reverse=True)
    assert find_copy(service.path, kinds["named"].key).path == kinds["named"].path
    for key in ("named:../x.json", "", "archive:" + kinds["archive"].path.name):
        with pytest.raises(ValueError, match="not there any more"):
            find_copy(service.path, key)
    # The checksum notices a change that keeps the size.
    data = copy.read_bytes()
    copy.write_bytes(data[:-3] + b"xxx")
    assert check_copy(service.path, kinds["file"]).state == "damaged"
    shutil.move(tmp_path / "zips", tmp_path / "moved")
    assert lost_places(service.path) == [tmp_path / "zips"]
    found = list_copies(service.path, [tmp_path / "moved"])
    assert "archive" in {item.kind for item in found}


def test_a_damaged_list_file_is_ignored(tmp_path):
    service = _library(tmp_path)
    copy = service.back_up_now()
    info = tmp_path / ".amc-backups" / "library.json.info"
    for text in (
        "{",
        "[]",
        '{"copies": 5, "places": {"a": 1}}',
        '{"copies": {"x": {"size": "1"}}}',
    ):
        info.write_text(text, encoding="utf-8")
        assert newest_good(service.path).path == copy
        remember(service.path, copy, 2)
        assert json.loads(info.read_text(encoding="utf-8"))["copies"]


def test_sizes():
    assert [size_text(n) for n in (5, 2048, 5 * 1024**2, 3 * 1024**3)] == [
        "5 B",
        "2.0 KB",
        "5.0 MB",
        "3.0 GB",
    ]


# Restore in place.


def test_a_restore_keeps_the_current_file_and_can_be_undone(tmp_path):
    service = _library(tmp_path)
    copy = service.back_up_now()
    service.remove(1)
    service.replace(2, Movie(original_title="Changed"))
    service.add(Movie(title="New"))
    before = service.path.read_bytes()
    preview = service.preview_restore(copy)
    assert service.path.read_bytes() == before
    assert preview.back == ("#1 Alien",) and preview.changed == 1
    text = preview.text()
    assert "The backup has 2 movies." in text and "come back: 1. (#1 Alien)" in text
    assert "kept as a backup first" in text and "removed: 1. (#3 New)" in text
    service.restore(copy, seen=preview)
    assert [movie.display_title() for movie in service.catalog] == ["Alien", "Brazil"]
    kept = [item for item in list_copies(service.path) if item.kind == "restore"]
    assert kept[0].path.read_bytes() == before
    assert service.preview_restore(copy).same
    service.undo()
    assert load(service.path).get(3).title == "New"
    service.redo()
    service.restore(kept[0].path)
    assert service.path.read_bytes() == before


def test_restoring_the_oldest_automatic_copy_never_deletes_it(tmp_path):
    service = _library(tmp_path, ("A", "B", "C", "D"))
    service.backup_limit = 2
    service.add(Movie(title="E"))
    service.add(Movie(title="F"))
    oldest = service.snapshots(service.path)[0]
    service.restore(oldest)
    assert oldest.is_file() and len(service.catalog) == 4


@pytest.mark.parametrize("damage", ["damaged", "deleted", "changed"])
def test_a_restore_over_a_file_that_another_program_changed(tmp_path, damage):
    service = _library(tmp_path)
    copy = service.back_up_now()
    service.add(Movie(title="Unsaved elsewhere"))
    if damage == "deleted":
        service.path.unlink()
    elif damage == "damaged":
        service.path.write_bytes(b"\0" * 100)
    else:
        CatalogService(service.path).add(Movie(title="Other"))
    found = service.path.read_bytes() if service.path.exists() else None
    with pytest.raises(ValueError):
        service.restore(copy)
    preview = service.preview_restore(copy)
    assert preview.disk_changed and "Another program" in preview.text()
    service.restore(copy, seen=preview)
    assert len(load(service.path)) == len(service.catalog) == 2
    kept = [item.path for item in list_copies(service.path) if item.kind == "restore"]
    assert [path.read_bytes() for path in kept] == ([found] if found else [])
    service.undo()  # The movies of this window are still there.
    assert len(load(service.path)) == 3


def test_a_restore_from_another_format_and_from_an_archive(tmp_path):
    service = _library(tmp_path)
    save_xml(service.catalog, tmp_path / "old.xml")
    service.export(tmp_path / "old.csv", format="csv")
    service.remove(1)
    for name in ("old.xml", "old.csv"):
        service.restore(tmp_path / name)
        assert len(load(service.path)) == 2
        CatalogService.restore_to(tmp_path / name, tmp_path / f"{name}.amc")
        assert len(load(tmp_path / f"{name}.amc")) == 2
    pack_archive(service.path, tmp_path / "x.zip")
    before = service.path.read_bytes()
    for action in (service.restore, service.preview_restore):
        with pytest.raises(ValueError, match="portable archive"):
            action(tmp_path / "x.zip")
    assert service.path.read_bytes() == before
    xml = CatalogService(tmp_path / "old.xml")
    xml.backup(tmp_path / "copy.xml")
    assert len(load(tmp_path / "copy.xml")) == 2
    with pytest.raises(ValueError, match="ending .xml"):
        xml.backup(tmp_path / "copy.json")
    with pytest.raises(ValueError, match="read-only"):
        xml.restore(tmp_path / "copy.xml")


def test_a_preview_counts_pictures_that_are_gone(tmp_path):
    service = _library(tmp_path)
    _picture(tmp_path / "a.png")
    service.add(
        Movie(
            title="Cube",
            picture="a.png",
            extras={"native_supplementary_records": [{"picture_path": "a.png"}]},
        )
    )
    copy = service.back_up_now()
    assert service.preview_restore(copy).missing_pictures == 0
    (tmp_path / "a.png").unlink()
    preview = service.preview_restore(copy)
    assert preview.missing_pictures == 2 and "not found: 2" in preview.text()


def test_recover_latest_finds_every_nearby_copy(tmp_path):
    service = _library(tmp_path)
    before = service.path.read_bytes()
    service.add_many([Movie(title="C"), Movie(title="D")])
    service.path.write_bytes(b"damaged")
    source = CatalogService.recover_latest(service.path, tmp_path / "new.json")
    assert source.name == "before-batch.json"
    assert (tmp_path / "new.json").read_bytes() == before
    assert io.BytesIO(service.path.read_bytes()).read() == b"damaged"
