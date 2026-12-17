"""Cross-feature checks for the 0.8.2 catalog safety baseline."""

from dataclasses import replace
from hashlib import sha256

import pytest

from amc.application import CatalogService
from amc.maintenance import differences
from amc.model import Movie
from amc.portable import pack_archive, restore_archive
from amc.storage import load


@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_renumber_stale_edit_and_disconnected_restore(tmp_path, suffix):
    drive = tmp_path / "source"
    drive.mkdir()
    path = drive / ("library" + suffix)
    app = CatalogService(path)
    for n, borrower in enumerate(("Pat", "Sam"), 1):
        poster = drive / f"cinéma{n}.jpg"
        poster.write_bytes(f"cover {n}".encode())
        app.add(Movie(title="Café", picture=poster.name))
        app.check_out(n, borrower)
    app.enable_identities()

    def records(catalog, root):
        return {
            catalog.movie_id(movie.number): (
                movie.borrower,
                movie.title,
                sha256((root / movie.picture).read_bytes()).digest(),
            )
            for movie in catalog
        }

    stale = CatalogService(path)
    expected = records(stale.catalog, drive)
    assert len(expected) == 2
    app.renumber(2)
    saved = path.read_bytes()
    with pytest.raises(ValueError, match="changed on disk"):
        stale.replace(2, replace(stale.catalog.get(2), title="Wrong copy"))
    assert path.read_bytes() == saved
    fresh = load(path)
    assert [m.number for m in fresh] == [2, 3]
    assert records(fresh, drive) == expected
    assert differences(fresh, stale.catalog) == []

    archive = tmp_path / "backup.zip"
    pack_archive(path, archive)
    assert path.read_bytes() == saved
    drive.rename(tmp_path / "disconnected")
    restored = restore_archive(archive, tmp_path / "restored")
    assert records(load(restored), restored.parent) == expected

    archive.write_bytes(archive.read_bytes()[:32])
    with pytest.raises(ValueError, match="Unreadable"):
        restore_archive(archive, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()
    assert records(load(restored), restored.parent) == expected


@pytest.mark.parametrize("fmt", ["json", "amc", "xml", "csv"])
def test_scoped_export_keeps_selected_values_and_excludes_other_people(tmp_path, fmt):
    app = CatalogService(tmp_path / "source.json")
    app.add(Movie(title="Café", checked=True, year=2000, rating=8, user_rating=6))
    app.add(Movie(title="Other"))
    app.check_out(1, "Pat")
    app.check_out(2, "Private borrower")
    app.add_borrower("Private contact")
    app.record_activity([1, 2], "view", "2020-01-02")
    app.set_profile(1, {"Shelf": "Left"})
    app.set_profile(2, {"Shelf": "Private shelf"})
    before = app.path.read_bytes()
    path = tmp_path / ("export." + fmt)
    app.export(path, format=fmt, movies=[app.catalog.get(1)])
    exported = load(path)
    assert len(exported) == 1
    movie = exported.get(1)
    assert movie.display_title() == "Café"
    assert (movie.year, movie.checked, movie.borrower) == (2000, True, "Pat")
    assert (movie.rating, movie.user_rating) == (8, 6)
    assert "Private" not in str(exported.metadata)
    if fmt == "json":
        assert exported.movie_id(1) == app.catalog.movie_id(1)
        assert "Left" in str(exported.metadata)
    assert app.path.read_bytes() == before


def test_partial_json_omits_catalog_wide_records_but_full_sorted_export_keeps_them(tmp_path):
    app = CatalogService(tmp_path / "source.json")
    app.add(Movie(title="First"))
    app.add(Movie(title="Second"))
    app.check_out(2, "Private borrower")
    app.add_borrower("Private contact")
    app.catalog.metadata["amc_python_duplicate_archive"] = [{"title": "Private film"}]
    app.catalog.metadata["amc_python_merge_namespaces"] = {"import_1": {"notes": "Private note"}}
    app.catalog.metadata["custom"] = "retained"
    full = tmp_path / "full.json"
    app.export(full, format="json", sort_by="title", sort_reverse=True)
    assert load(full).metadata == app.catalog.metadata
    for selection in ([], [app.catalog.get(1)]):
        app.export(tmp_path / "partial.json", format="json", movies=selection)
        assert load(tmp_path / "partial.json").metadata == {"custom": "retained"}
