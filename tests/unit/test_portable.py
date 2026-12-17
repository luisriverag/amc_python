from zipfile import ZipFile

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.portable import diagnostics, pack_archive, restore_archive, scheduled_backup
from amc.storage import load


def test_archive_migrate_rotate_and_redact(tmp_path):
    source = tmp_path / "private.json"
    posters = tmp_path / "Images"
    posters.mkdir()
    (posters / "Film.jpg").write_bytes(b"poster")
    service = CatalogService(source)
    service.add(
        Movie(
            title="private",
            picture=r"images\Film.jpg",
            comments="token123",
            extras={"personal": "private"},
        )
    )
    service.record_activity([1], "favorite")
    template = tmp_path / "sample.html"
    template.write_text("test")
    archive = tmp_path / "backup.zip"
    pack_archive(source, archive, (template,))
    folder = tmp_path / "new"
    catalog = load(restore_archive(archive, folder))
    assert catalog.movie_id(1) == service.catalog.movie_id(1)
    assert catalog.get(1).extras["personal"] == "private"
    assert (folder / catalog.get(1).picture).read_bytes() == b"poster"
    assert (folder / "templates/1.html").read_text() == "test"
    report = str(diagnostics(source))
    assert all(value not in report for value in ("private", "token123", str(tmp_path)))
    first = scheduled_backup(source, tmp_path, 1)
    second = scheduled_backup(source, tmp_path, 1)
    assert second.exists() and not first.exists()
    with pytest.raises(ValueError):
        restore_archive(archive, folder)
    with ZipFile(archive, "a") as z:
        z.writestr("../bad", "bad")
    with pytest.raises(ValueError):
        restore_archive(archive, tmp_path / "other")
    assert not (tmp_path / "other").exists() and not (tmp_path / "bad").exists()
    assert load(source).movie_id(1) == catalog.movie_id(1)
