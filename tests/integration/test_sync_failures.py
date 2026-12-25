"""A sync writes both copies or none, whatever goes wrong."""

from __future__ import annotations

import errno
import os
import shutil
import subprocess
import sys
from dataclasses import replace

import pytest

from amc import sync
from amc.application import CatalogService
from amc.cli import main
from amc.model import Movie
from amc.storage import load
from amc.sync import SyncError, SyncReview, prepare_copies

FORMATS = [(".json", ".json"), (".amc", ".amc"), (".json", ".amc")]


@pytest.fixture(params=FORMATS, ids=lambda item: "-".join(s[1:] for s in item))
def review(request, tmp_path):
    """Return a review in which both copies have to change."""
    paths = []
    for name, suffix in zip(("desktop", "laptop"), request.param):
        (tmp_path / name).mkdir()
        paths.append(tmp_path / name / f"movies{suffix}")
    base = tmp_path / "common.json"
    left = CatalogService(paths[0])
    left.add_many([Movie(original_title=f"Film {i}") for i in range(4)])
    prepare_copies(left, base, paths[1])
    left = CatalogService(paths[0])
    right = CatalogService(paths[1])
    left.replace(1, replace(left.catalog.get(1), director="Ana"))
    left.remove(4)
    right.replace(2, replace(right.catalog.get(2), director="Zoë"))
    right.add(Movie(original_title="New"))
    return SyncReview(left, paths[1], base)


def choose(review):
    return {row.key: row.suggested for row in review.open_rows}


def files(review):
    """Return every catalog, backup and temporary file with its contents."""
    return {
        path: path.read_bytes()
        for service in review.services[:2]
        for path in service.path.parent.rglob("*")
        if path.is_file() and not path.name.endswith(".amc-lock")
    }


def failing(original, turn, error, *, after=False):
    """Return a function that fails at one of its calls."""
    calls = []

    def run(*args, **options):
        calls.append(args)
        if len(calls) == turn and not after:
            raise error
        result = original(*args, **options)
        if len(calls) == turn:
            raise error
        return result

    return run


FULL = OSError(errno.ENOSPC, "No space left on device")
DENIED = PermissionError(errno.EACCES, "Permission denied")
STEPS = [
    *(("verified_backup", turn, after) for turn in (1, 2) for after in (False, True)),
    *(("copy_catalog", turn, False) for turn in (1, 2, 3, 4)),
    *(("save_working_catalog", turn, after) for turn in (1, 2) for after in (False, True)),
    *(("load", turn, False) for turn in (1, 2)),
    *(("replace_and_sync_directory", turn, after) for turn in (1, 2) for after in (False, True)),
]


@pytest.mark.parametrize("error", [FULL, DENIED, KeyboardInterrupt()], ids=["full", "denied", "^C"])
@pytest.mark.parametrize(("step", "turn", "after"), STEPS)
def test_a_failure_at_any_step_changes_nothing(review, monkeypatch, step, turn, after, error):
    before = files(review)
    with monkeypatch.context() as patch:
        patch.setattr(sync, step, failing(getattr(sync, step), turn, error, after=after))
        with pytest.raises(type(error) if isinstance(error, KeyboardInterrupt) else SyncError) as e:
            review.apply(choose(review))
    if isinstance(e.value, SyncError):
        assert str(error) in str(e.value) and "No catalog was changed" in str(e.value)
    assert files(review) == before
    # The program still knows its file, so the same sync works when the cause is gone.
    again = SyncReview(review.left, review.right.path, review.base.path)
    again.apply(choose(again))
    assert not again.again().open_rows


def test_a_failed_rollback_says_where_the_backup_is(review, monkeypatch, capsys):
    before = files(review)
    left, right = review.left.path, review.right.path
    install = sync.replace_and_sync_directory

    def fail(source, target):
        if target == right or source.name.startswith("before-"):
            raise FULL
        install(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(sync, "replace_and_sync_directory", fail)
        with pytest.raises(SyncError) as error:
            review.apply(choose(review))
    text = str(error.value)
    assert f"{left} could not be put back" in text and f"{right} is as it was before" in text
    assert right.read_bytes() == before[right] and left.read_bytes() != before[left]
    (backup,) = (left.parent / ".amc-backups" / left.name).glob("sync-*")
    assert backup.read_bytes() == before[left]
    assert f'amc -c "{left}" restore "{backup}"' in text
    assert main(["-c", str(left), "restore", str(backup)]) == 0
    assert left.read_bytes() == before[left]


# Windows cannot move a folder with an open file, so there only the other files disappear.
@pytest.mark.parametrize("whole", [False] if os.name == "nt" else [False, True])
def test_a_drive_that_disappears(review, monkeypatch, tmp_path, whole):
    before = files(review)
    left, right = review.left.path, review.right.path
    install = sync.replace_and_sync_directory
    away = tmp_path / "unplugged"

    def move(source, target):
        if whole:
            shutil.move(source, target)
            return
        target.mkdir(exist_ok=True)
        for path in list(source.iterdir()):
            if not path.name.endswith(".amc-lock"):
                shutil.move(path, target / path.name)

    def unplug(source, target):
        if target == right:
            move(right.parent, away)
        install(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(sync, "replace_and_sync_directory", unplug)
        with pytest.raises(SyncError, match="cannot be reached now"):
            review.apply(choose(review))
    assert left.read_bytes() == before[left]
    assert not right.exists()
    move(away, right.parent)
    assert right.read_bytes() == before[right]
    again = SyncReview(CatalogService(left), right, review.base.path)
    again.apply(choose(again))
    assert not again.again().open_rows


def test_a_killed_program_leaves_whole_files_and_the_sync_can_be_repeated(review):
    left, right, base = (service.path for service in review.services)
    right_before = right.read_bytes()
    code = """
import os, sys
from pathlib import Path
from amc import sync
from amc.application import CatalogService
left, right, base = map(Path, sys.argv[1:])
review = sync.SyncReview(CatalogService(left), right, base)
install = sync.replace_and_sync_directory
def stop(source, target):
    if target == right:
        os._exit(9)
    install(source, target)
sync.replace_and_sync_directory = stop
review.apply({row.key: row.suggested for row in review.open_rows})
"""
    result = subprocess.run(
        [sys.executable, "-c", code, left, right, base], env=dict(os.environ), timeout=60
    )
    assert result.returncode == 9
    assert load(left).get(2).director == "Zoë" and right.read_bytes() == right_before
    again = SyncReview(CatalogService(left), right, base)
    again.apply(choose(again))
    assert not again.again().open_rows
    for path in (left, right):
        assert [m.original_title for m in load(path)] == ["Film 0", "Film 1", "Film 2", "New"]


@pytest.mark.parametrize("which", [0, 1, 2])
def test_changes_on_disk_after_the_comparison_are_found(review, monkeypatch, which):
    path = review.services[which].path
    before = files(review)
    make = sync._writer

    def writer(target):
        write = make(target)

        def late(staged):
            write(staged)
            # Another program saves while the new files are prepared.
            path.write_bytes(path.read_bytes() + b"\n")

        return late

    monkeypatch.setattr(sync, "_writer", writer)
    with pytest.raises(ValueError, match="changed"):
        review.apply(choose(review))
    assert path.read_bytes().startswith(before.get(path, b""))
    for service in review.services[:2]:
        if service.path != path:
            assert service.path.read_bytes() == before[service.path]


def test_undo_restores_both_copies_and_the_common_copy(review):
    before = files(review)
    base = review.base.path.read_bytes()
    backups = review.apply(choose(review))
    common, old = review.save_common_copy()
    assert common == review.base.path and old.read_bytes() == base
    assert not SyncReview(CatalogService(review.left.path), review.right.path, common).open_rows
    review.undo()
    assert all(path.read_bytes() == data for path, data in before.items())
    assert common.read_bytes() == base and all(path.exists() for path in backups)
    with pytest.raises(ValueError, match="no finished sync"):
        review.undo()


def test_undo_never_removes_later_work(review):
    review.apply(choose(review))
    right = CatalogService(review.right.path)
    right.add(Movie(original_title="Later"))
    after = files(review)
    with pytest.raises(ValueError, match="changed after the sync"):
        review.undo()
    assert files(review) == after


def test_a_common_copy_that_cannot_be_saved_keeps_the_old_one(review, monkeypatch):
    review.apply(choose(review))
    old = review.base.path.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(sync, "save_working_catalog", failing(None, 1, FULL))
        with pytest.raises(SyncError, match="No space left"):
            review.save_common_copy()
    assert review.base.path.read_bytes() == old
    with pytest.raises(ValueError, match="Choose a new file"):
        review.save_common_copy(review.left.path)
    fresh, backup = review.save_common_copy(review.base.path.with_name("next.json"))
    assert backup is None and review.base.path.read_bytes() == old
    assert not SyncReview(CatalogService(review.left.path), review.right.path, fresh).open_rows


@pytest.mark.parametrize("fails", [False, True])
def test_picture_files_are_copied_and_never_replaced(review, monkeypatch, fails):
    left, right = review.left, review.right.path
    for name, data in (("a.png", b"left a"), ("covers/b.png", b"left b")):
        path = left.path.parent / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    (right.parent / "a.png").write_bytes(b"another picture")
    left.replace(2, replace(left.catalog.get(2), picture="a.png"))
    left.replace(3, replace(left.catalog.get(3), picture="covers/b.png"))
    review = SyncReview(left, right, review.base.path)
    before = files(review)
    if fails:
        monkeypatch.setattr(
            sync,
            "replace_and_sync_directory",
            failing(sync.replace_and_sync_directory, 2, FULL),
        )
        with pytest.raises(SyncError):
            review.apply(choose(review))
        assert files(review) == before
        return
    review.apply(choose(review))
    assert (right.parent / "a.png").read_bytes() == b"another picture"
    assert (right.parent / "a_2.png").read_bytes() == b"left a"
    assert (right.parent / "covers" / "b.png").read_bytes() == b"left b"
    assert load(right).get(2).picture == "a_2.png"
    # The names differ, but the pictures are the same.
    assert not review.again().open_rows
