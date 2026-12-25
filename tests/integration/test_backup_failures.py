"""Failed saves never report success, and the last good file always stays."""

import errno
import io
import os
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.backups import check_copy, list_copies, newest_good, protect
from amc.model import Movie
from amc.portable import pack_archive, read_archive, restore_archive, scheduled_backup
from amc.storage import load
from amc.write_guard import CatalogChanged, SaveProblem


class _File:
    """A file that counts its writes, and fails at one of them."""

    def __init__(self, stream, step):
        self._stream, self._step = stream, step

    def write(self, data):
        self._step()
        return self._stream.write(data)

    def flush(self):
        self._step()
        return self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)

    def __enter__(self):
        return self

    def __exit__(self, *details):
        self._stream.close()

    def __iter__(self):
        return iter(self._stream)


@contextmanager
def full_disk(fail_at, error=errno.ENOSPC):
    """Fail at one step: an opened file, a write, a flush, a sync or a rename."""
    steps = 0
    path_open, file_open, sync, move = Path.open, io.open, os.fsync, Path.replace
    rename = Path.rename

    def step():
        nonlocal steps
        steps += 1
        if steps == fail_at:
            raise OSError(error, os.strerror(error))

    def writes(mode):
        return bool(set(mode) & set("wxa+"))

    def opened(self, mode="r", *args, **kwargs):
        if writes(mode):
            step()
            return _File(path_open(self, mode, *args, **kwargs), step)
        return path_open(self, mode, *args, **kwargs)

    def synced(descriptor):
        step()
        return sync(descriptor)

    def moved(self, target):
        step()
        return move(self, target)

    def renamed(self, target):
        step()
        return rename(self, target)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "open", opened)
        patch.setattr(os, "fsync", synced)
        patch.setattr(Path, "replace", moved)
        patch.setattr(Path, "rename", renamed)
        yield lambda: steps
    assert io.open is file_open


def _steps(total):
    """Return the first and last steps, and some between them."""
    return sorted({*range(1, 8), *range(8, total, max(1, total // 12)), *range(total - 8, total)})


def _library(folder, suffix=".json"):
    folder.mkdir(parents=True, exist_ok=True)
    service = CatalogService(folder / f"library{suffix}")
    service.add_many([Movie(original_title="Alien"), Movie(original_title="Brazil")])
    service.set_checked(1, True)
    return service


@pytest.mark.parametrize("limit", [0, 2])
@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_a_full_disk_at_every_step_of_a_save(tmp_path, suffix, limit):
    """The file on the disk is always whole, and it can be saved again after each failure."""
    service = _library(tmp_path / "count", suffix)
    service.backup_limit = limit
    with full_disk(0) as steps:
        service.add(Movie(original_title="Counted"))
    total = steps()
    assert total > 10
    for fail_at in _steps(total + 1):
        if fail_at < 1:
            continue
        folder = tmp_path / str(fail_at)
        service = _library(folder, suffix)
        service.backup_limit = limit
        before = service.path.read_bytes()
        copies = {copy.path: copy.path.read_bytes() for copy in list_copies(service.path)}
        try:
            with full_disk(fail_at):
                service.add(Movie(original_title="Cube"))
        except SaveProblem as problem:
            assert "The disk is full" in str(problem) and not service.dirty
            assert len(service.catalog) == 2
            if service.path.read_bytes() == before:
                assert "unchanged" in str(problem)
                service.add(Movie(original_title="Cube"))
            else:
                # The rename was done, and only the sync of the folder failed.
                assert "already have the new version" in str(problem)
                service.reload()
        assert len(load(service.path)) == len(service.catalog) == 3
        # Every older copy is still whole. A newer one may have taken its name.
        for path in copies:
            assert len(load(path)) >= 2
        assert newest_good(service.path) is not None
        assert not list(folder.rglob("*.tmp"))


@pytest.mark.parametrize("action", ["restore", "backup", "archive", "unpack"])
def test_a_full_disk_at_every_step_of_a_backup_or_restore(tmp_path, action):
    def prepare(folder):
        service = _library(folder)
        service.backup(folder / "good.json")
        pack_archive(service.path, folder / "good.zip")
        service.add(Movie(original_title="Later"))
        return service

    def act(service):
        folder = service.path.parent
        if action == "restore":
            service.restore(folder / "good.json")
        elif action == "backup":
            service.backup(folder / "good.json")
        elif action == "archive":
            pack_archive(service.path, folder / "new.zip")
        else:
            restore_archive(folder / "good.zip", folder / "Restored")

    with full_disk(0) as steps:
        act(prepare(tmp_path / "count"))
    for fail_at in _steps(steps() + 1):
        folder = tmp_path / str(fail_at)
        service = prepare(folder)
        before = service.path.read_bytes()
        good = (folder / "good.json").read_bytes()
        failed = False
        try:
            with full_disk(fail_at):
                act(service)
        except OSError as problem:
            failed = True
            assert "The disk is full" in str(problem)
        assert len(read_archive(folder / "good.zip")) == 2
        assert len(load(folder / "good.json")) in (2, 3)
        assert len(load(service.path)) in (2, 3)
        if failed and action == "archive" and (folder / "new.zip").exists():
            assert len(read_archive(folder / "new.zip")) == 3
        if failed and action == "unpack":
            assert not (folder / "Restored").exists()
        if failed and action != "restore":
            assert service.path.read_bytes() == before
        if failed and action == "restore" and service.path.read_bytes() != before:
            service.reload()
        assert not list(folder.rglob("*.tmp")) and not list(folder.glob("tmp*"))
        assert action == "backup" or (folder / "good.json").read_bytes() == good


@pytest.mark.parametrize("code", [errno.EACCES, errno.EROFS])
def test_a_refused_write_reads_well_and_leaves_save_as(tmp_path, monkeypatch, code):
    service = _library(tmp_path / "locked")
    before = service.path.read_bytes()
    opened = os.open

    def refuse(path, flags, *args, **kwargs):
        if flags & os.O_CREAT and Path(path).parent.name == "locked":
            raise OSError(code, os.strerror(code), str(path))
        return opened(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", refuse)
    with pytest.raises(OSError) as caught:
        service.add(Movie(title="Cube"))
    assert "Could not save library.json" in str(caught.value) and "read-only" in str(caught.value)
    assert caught.value.errno == code and "Errno" not in str(caught.value)
    assert service.path.read_bytes() == before
    service.save_as(tmp_path / "elsewhere.json")
    assert service.path == tmp_path / "elsewhere.json"
    service.add(Movie(title="Cube"))
    assert len(load(service.path)) == 3


def test_a_file_without_locks_can_still_be_saved(tmp_path, monkeypatch):
    fcntl = pytest.importorskip("fcntl")

    def unsupported(*_args):
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr(fcntl, "flock", unsupported)
    service = _library(tmp_path)
    assert len(load(service.path)) == 2


def test_a_drive_that_cannot_sync_folders_reports_no_false_failure(tmp_path, monkeypatch):
    import stat

    if os.name == "nt":
        pytest.skip("Windows does not sync folders")
    service = _library(tmp_path)
    sync = os.fsync

    def refuse(descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(errno.EINVAL, "Invalid argument")
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", refuse)
    service.add(Movie(title="Cube"))
    service.add(Movie(title="Dune"))
    assert len(load(service.path)) == len(service.catalog) == 4


def test_a_deleted_file_never_becomes_an_empty_catalog(tmp_path):
    service = _library(tmp_path)
    service.path.unlink()
    for change in (service.reload, service.save, lambda: service.add(Movie(title="Cube"))):
        with pytest.raises(CatalogChanged, match="not in its folder"):
            change()
    assert len(service.catalog) == 2 and not service.path.exists()
    service.save_as(service.path)
    assert len(load(service.path)) == 2


def test_a_catalog_on_a_missing_drive(tmp_path):
    drive = tmp_path / "drive"
    service = _library(drive)
    drive.rename(tmp_path / "other name")
    with pytest.raises(CatalogChanged, match="Save As"):
        service.add(Movie(title="Cube"))
    # A folder here would hide the drive when it comes back.
    assert not drive.exists()
    with pytest.raises(ValueError, match="is not there"):
        service.save_as(drive / "library2.json")
    assert not drive.exists()
    service.open(tmp_path / "other name" / "library.json")
    service.add(Movie(title="Cube"))
    assert len(service.catalog) == 3


def test_a_backup_drive_that_goes_and_comes_back_elsewhere(tmp_path):
    service = _library(tmp_path / "home")
    drive = tmp_path / "usb"
    drive.mkdir()
    with pytest.raises(ValueError, match="Connect its drive"):
        scheduled_backup(service.path, drive / "gone" / "backups", 2)
    first = scheduled_backup(service.path, drive / "backups", 2)
    moved = tmp_path / "usb1"
    drive.rename(moved)
    for _ in range(2):
        with pytest.raises(ValueError, match="No backup was made"):
            scheduled_backup(service.path, drive / "backups", 2)
    assert not drive.exists()
    # The system can also show an empty folder where the drive was.
    drive.mkdir()
    (drive / "backups").mkdir()
    with pytest.raises(ValueError, match="earlier backups are not in"):
        scheduled_backup(service.path, drive / "backups", 2)
    assert list((drive / "backups").iterdir()) == []
    with pytest.raises(ValueError, match="No backup was made"):
        service.backup(drive / "lost" / "copy.json")

    second = scheduled_backup(service.path, moved / "backups", 2)
    assert len(list(second.parent.iterdir())) == 2
    found = [copy.path.name for copy in list_copies(service.path, [moved / "backups"])]
    assert first.name in found and second.name in found
    assert scheduled_backup(service.path, drive / "backups", 2, new_folder=True).is_file()


def test_a_drive_that_disappears_while_it_is_written(tmp_path, monkeypatch):
    service = _library(tmp_path / "home")
    drive = tmp_path / "usb"
    drive.mkdir()
    good = scheduled_backup(service.path, drive, 1)
    move = Path.replace

    def disappear(self, target):
        if Path(target).suffix == ".zip":
            shutil.move(drive, tmp_path / "usb1")  # No file in it is open now.
        return move(self, target)

    monkeypatch.setattr(Path, "replace", disappear)
    with pytest.raises(OSError, match="drive may be disconnected"):
        scheduled_backup(service.path, drive, 1)
    monkeypatch.undo()
    assert not drive.exists()
    kept = tmp_path / "usb1" / good.relative_to(drive)
    assert len(read_archive(kept)) == 2
    assert len(newest_good(service.path, list_copies(service.path, [tmp_path / "usb1"])).path.name)


def test_a_bad_copy_on_the_drive_is_not_a_backup(tmp_path, monkeypatch):
    from amc import portable

    service = _library(tmp_path)
    digest = portable._digest

    def damaged(path):
        return "0" * 64 if path.suffix == ".tmp" else digest(path)

    monkeypatch.setattr(portable, "_digest", damaged)
    with pytest.raises(ValueError, match="No backup was made"):
        pack_archive(service.path, tmp_path / "new.zip")
    assert not (tmp_path / "new.zip").exists() and not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_every_save_keeps_the_previous_version(tmp_path, suffix):
    """The original program renames the old file to .bak. JSON files get such a copy too."""
    service = _library(tmp_path, suffix)
    before = service.path.read_bytes()
    service.set_checked(2, True)
    name = "library.bak" if suffix == ".amc" else "library.json.bak"
    assert (tmp_path / name).read_bytes() == before
    assert "previous" in {copy.kind for copy in list_copies(service.path)}


def test_json_and_amc_catalogs_with_one_name_have_separate_copies(tmp_path):
    native, other = _library(tmp_path, ".amc"), _library(tmp_path)
    native.set_checked(2, True)
    before = (tmp_path / "library.bak").read_bytes()
    other.set_checked(2, True)
    assert (tmp_path / "library.bak").read_bytes() == before


def test_a_damaged_file_does_not_replace_a_good_bak(tmp_path):
    good = _library(tmp_path / "a", ".amc")
    target = tmp_path / "target.amc"
    shutil.copy(good.path, tmp_path / "target.bak")
    target.write_bytes(b"damaged")
    good.save_as(target)
    copies = [copy for copy in list_copies(target) if copy.kind == "restore"]
    contents = {copy.path.read_bytes() for copy in copies}
    assert b"damaged" in contents and any(len(data) > 100 for data in contents)
    assert newest_good(target).movies == 2


def test_save_as_and_conversion_keep_an_existing_json_catalog(tmp_path):
    old, new = _library(tmp_path / "a"), _library(tmp_path / "b")
    old.add(Movie(title="Only here"))
    before = old.path.read_bytes()
    new.save_as(old.path)
    assert (tmp_path / "a" / "library.json.bak").read_bytes() == before
    source = tmp_path / "source.xml"
    new.export(source, format="xml")
    before = old.path.read_bytes()
    CatalogService.convert_to(source, old.path)
    assert (tmp_path / "a" / "library.json.bak").read_bytes() == before
    protect(tmp_path / "missing.json")
    assert not (tmp_path / "missing.json.bak").exists()


def test_a_picture_date_before_1980_does_not_stop_a_backup(tmp_path):
    service = _library(tmp_path)
    Image.new("RGB", (4, 4)).save(tmp_path / "old.png")
    os.utime(tmp_path / "old.png", (0, 0))
    service.add(Movie(title="Old picture", picture="old.png"))
    pack_archive(service.path, tmp_path / "new.zip")
    assert len(read_archive(tmp_path / "new.zip")) == 3


def test_copies_from_a_sync_are_listed_and_never_rotated(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.backup_limit = 1
    service.add(Movie(title="One"))
    folder = tmp_path / ".amc-backups" / "movies.json"
    folder.mkdir(parents=True, exist_ok=True)
    kept = folder / "sync-20200102-030405-0a1b2c3d.json"
    kept.write_bytes(service.path.read_bytes())
    for title in ("Two", "Three", "Four"):
        service.add(Movie(title=title))
    (copy,) = [item for item in list_copies(service.path) if item.kind == "sync"]
    assert copy.path == kept and copy.made == datetime(2020, 1, 2, 3, 4, 5)
    assert check_copy(service.path, copy).movies == 1
    assert len([item for item in list_copies(service.path) if item.kind == "automatic"]) == 1


def test_copies_in_one_step_of_a_coarse_clock_keep_their_own_names(tmp_path, monkeypatch):
    now = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr("amc.backups.datetime", Clock)
    service = _library(tmp_path)
    first = service.back_up_now()
    archives = {scheduled_backup(service.path, tmp_path / "zips", 5) for _ in range(3)}
    assert len({first, *(service.back_up_now() for _ in range(5))}) == 6
    assert len(archives) == 3 and all(path.is_file() for path in archives)
    for _ in range(3):
        service.restore(first)
    assert len([copy for copy in list_copies(service.path) if copy.kind == "restore"]) == 3
