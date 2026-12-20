"""Reopen interrupted picture batches after handled errors and abrupt exits."""

import errno
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from amc import Movie
from amc.application import CatalogService


def interrupt_batch(service: CatalogService, stage: str, *, interruption: str) -> None:
    path = service.path
    replace = Path.replace
    directory = path.parent / f".{path.name}-pictures"
    pictures = 0

    def stop():
        if interruption == "process-exit":
            os._exit(73)  # Only in the child process, bypassing Python cleanup.
        if interruption == "cancel":
            raise KeyboardInterrupt("interrupted picture batch")
        raise OSError(errno.ENOSPC, "interrupted picture batch")

    def publish(source, destination):
        nonlocal pictures
        if destination.name == "before-batch" + path.suffix and stage == "before_backup":
            stop()
        if destination == path and stage == "before_catalog":
            stop()
        result = replace(source, destination)
        if destination.parent == directory:
            pictures += 1
            if stage == f"after_picture_{pictures}":
                stop()
        if destination == path and stage == "after_catalog":
            stop()
        return result

    uploads = {n: (path.parent / f"{n}.png").read_bytes() for n in (1, 2)}
    with patch.object(Path, "replace", publish):
        service.upload_pictures(uploads, embed=False)


@pytest.mark.parametrize("suffix", [".json", ".amc"])
@pytest.mark.parametrize(
    "stage",
    ["after_picture_1", "after_picture_2", "before_backup", "before_catalog", "after_catalog"],
)
@pytest.mark.parametrize("interruption", ["disk-full", "cancel", "process-exit"])
def test_interrupted_linked_picture_batch(tmp_path, suffix, stage, interruption):
    path = tmp_path / ("catalog" + suffix)
    service = CatalogService(path)
    directory = tmp_path / f".{path.name}-pictures"
    directory.mkdir()
    original = directory / "original.png"
    Image.new("RGB", (4, 4), "green").save(original)
    old_bytes = original.read_bytes()
    old_link = original.relative_to(tmp_path).as_posix()
    for n, color in enumerate(("red", "blue"), 1):
        service.add(Movie(title=str(n), picture=old_link))
        Image.new("RGB", (4, 4), color).save(tmp_path / f"{n}.png")
    before = path.read_bytes()
    backup = tmp_path / ".amc-backups" / path.name / ("before-batch" + suffix)
    if stage == "before_backup":
        service.backup(backup)
        service.add(Movie(title="Later"))
        before = path.read_bytes()
        previous_backup = backup.read_bytes()

    if interruption == "process-exit":
        child = subprocess.run(
            [sys.executable, __file__, str(path), stage],
            env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
            timeout=60,
            check=False,
        )
        assert child.returncode == 73
    else:
        error = KeyboardInterrupt if interruption == "cancel" else OSError
        with pytest.raises(error, match="interrupted picture batch"):
            interrupt_batch(service, stage, interruption=interruption)
        assert not service.dirty
        assert [service.catalog.get(n).picture for n in (1, 2)] == [old_link, old_link]

    reopened = CatalogService(path)
    committed = stage == "after_catalog"
    assert original.read_bytes() == old_bytes
    if not committed:
        assert path.read_bytes() == before
    for n in (1, 2):
        restored = tmp_path / f"export-{n}.png"
        reopened.export_picture(n, restored)
        expected = (tmp_path / f"{n}.png").read_bytes() if committed else old_bytes
        assert restored.read_bytes() == expected
    if stage == "before_backup":
        assert backup.read_bytes() == previous_backup
        assert len(CatalogService(backup).catalog) == 2
    if interruption != "process-exit" or committed:
        referenced = {tmp_path / movie.picture for movie in reopened.catalog if movie.picture}
        assert set(directory.iterdir()) == referenced | {original}

    if stage in ("before_catalog", "after_catalog"):
        assert backup.read_bytes() == before
        reopened.restore(backup)
        assert path.read_bytes() == before
        assert [m.picture for m in reopened.catalog] == [old_link, old_link]
    # The interrupted process must have released the catalog lock.
    size = len(reopened.catalog)
    reopened.add(Movie(title="After recovery"))
    assert len(CatalogService(path).catalog) == size + 1


if __name__ == "__main__":
    interrupt_batch(CatalogService(Path(sys.argv[1])), sys.argv[2], interruption="process-exit")
