"""Offline copy, preview and rollback acceptance checks."""

import hashlib
import json
from unittest.mock import patch

import pytest

from amc.catalog import Catalog
from amc.custom_fields import editable_custom_fields
from amc.getting_started import create_sample
from amc.migration import discover, display_preferences, migrate, preview
from amc.model import Movie
from amc.portable import restore_archive
from amc.preferences import load_preferences
from amc.storage import load, save, save_native, save_xml
from amc.supplementary import supplementary_rows


def test_playground_offline_reset_and_migration(tmp_path):
    with patch("socket.socket.connect", side_effect=AssertionError("network access")):
        path = create_sample(tmp_path / "Practice")
        original = path.read_bytes()
        plan = preview(path)
        assert not plan.problems
        copied = migrate(plan, tmp_path / "Move")
        catalog = load(copied)
        assert len(catalog) == 5
        assert catalog.get(3).borrower == "Sam Example"
        assert supplementary_rows(catalog.get(1))[0].title == "The lighthouse set"
        assert editable_custom_fields(catalog.get(2), catalog.metadata)[0].value == "A-2"
        assert (copied.parent / catalog.get(2).picture).is_file()
        assert catalog.get(1).extras["native_picture_base64"]
        assert path.read_bytes() == original
        with pytest.raises(ValueError):
            create_sample(path.parent)
        save(Catalog(), path)
        reset = restore_archive(path.parent / "Reset.zip", tmp_path / "Fresh")
        assert len(load(reset)) == 5 and not len(load(path))


@pytest.mark.parametrize("ext,writer", [(".amc", save_native), (".xml", save_xml), (".json", save)])
def test_original_preserved_and_display_settings_are_opt_in(tmp_path, ext, writer):
    source = tmp_path / ("Movies" + ext)
    writer(Catalog([Movie(number=13, title="Café")]), source)
    before = source.read_bytes()
    prefs = tmp_path / "prefs.xml"
    prefs.write_text(
        '<Settings><Main Statusbar="False" WindowWidth="999" DisplayThumbnails="1"><MRU Name="private"/></Main></Settings>'
    )
    for name in ("Scripts/a.ifs", "Scripts/lib.pas", "Templates/cards.html", "Scripts/ignore.exe"):
        p = tmp_path / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"test only")
    catalogs, folders = discover((tmp_path, tmp_path / "absent"))
    assert catalogs == ([source] if ext == ".amc" else [])
    assert folders == [tmp_path]
    assert preview(source).resources == ()
    plan = preview(source, tmp_path)
    assert len(plan.resources) == 3
    target = tmp_path / "Result"
    result = migrate(plan, target)
    assert load(result).get(13).display_title() == "Café"
    assert load(result).get(13).to_dict() == load(source).get(13).to_dict()
    assert source.read_bytes() == before
    workspace = load_preferences(target / "AMC.workspace")
    assert workspace.layout == "Thumbnails" and workspace.window_width == 999
    assert not workspace.show_status_bar and not workspace.recent_catalogs
    assert "private" not in (target / "AMC.workspace").read_text()
    assert (target / "Review/Scripts/a.ifs").read_bytes() == b"test only"
    assert not (target / "Review/Scripts/ignore.exe").exists()
    report = json.loads((target / "migration.json").read_text(encoding="utf-8"))
    assert report["verified_movie_numbers"] == [13]
    for name, digest in report["sha256"].items():
        assert hashlib.sha256((target / name).read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="new folder"):
        migrate(plan, target)


def test_failed_preview_or_stale_picture_leaves_destination_absent(tmp_path):
    source = tmp_path / "movies.json"
    target = tmp_path / "New"
    save(Catalog([Movie(number=1, title="Missing", picture="poster.png")]), source)
    plan = preview(source)
    assert "Missing picture" in plan.problems[0]
    with pytest.raises(ValueError, match="picture problems"):
        migrate(plan, target)
    poster = tmp_path / "poster.png"
    poster.write_bytes(b"original")
    plan = preview(source)
    poster.write_bytes(b"replaced image")
    with pytest.raises(ValueError, match="changed"):
        migrate(plan, target)
    with (
        patch("amc.migration.restore_archive", side_effect=OSError("disk full")),
        pytest.raises(OSError),
    ):
        migrate(preview(source), target)
    assert not target.exists() and load(source).get(1).picture == "poster.png"


def test_invalid_preferences_cannot_be_applied(tmp_path):
    path = tmp_path / "prefs.xml"
    for text in ("<bad", "<Settings/>", "<Main>" + " " * 1048576 + "</Main>"):
        path.write_text(text)
        with pytest.raises(ValueError):
            display_preferences(path)


@pytest.mark.parametrize(
    "extra",
    [
        {"native_supplementary_records": [{"picture_path": "pictures/77.png"}]},
        {"xml_movie_sections": ['<Extras><Extra EPicture="pictures/77.png"/></Extras>']},
    ],
)
def test_restore_rejects_missing_extra_even_with_valid_catalog_checksum(tmp_path, extra, capsys):
    from zipfile import ZipFile

    source = tmp_path / "source.json"
    save(Catalog([Movie(number=1, title="Missing", extras=extra)]), source)
    archive = tmp_path / "test.zip"
    with ZipFile(archive, "w") as out:
        out.write(source, "catalog.json")
        out.writestr(
            "manifest.json",
            json.dumps({"catalog.json": hashlib.sha256(source.read_bytes()).hexdigest()}),
        )
    with pytest.raises(ValueError, match="archived picture"):
        restore_archive(archive, tmp_path / "Result")
    assert not (tmp_path / "Result").exists()
    from amc.portable import pack_archive, restore_with_prompt

    target = tmp_path / "Result"
    with patch("tkinter.messagebox.askyesno", return_value=False):
        assert restore_with_prompt(None, archive, target) is None
        assert not target.exists()
    with patch("tkinter.messagebox.askyesno", return_value=True):
        assert restore_with_prompt(None, archive, target) == target / "catalog.json"
    assert json.loads((target / "missing-extra-pictures.json").read_text()) == [
        {"movie": 1, "picture": "pictures/77.png"}
    ]
    pack_archive(target / "catalog.json", tmp_path / "repacked.zip")
    from amc.cli import main

    args = ["-c", str(archive), "portable"]
    assert main([*args, "restore", str(tmp_path / "CLI"), "--recover-legacy-extras"]) == 0
    assert "missing-extra-pictures.json" in capsys.readouterr().err
    assert main([*args, "pack", str(tmp_path / "invalid.zip"), "--recover-legacy-extras"]) != 0
    with ZipFile(archive, "a") as out:
        out.comment = b"AMC Python: Extra artwork included"
    with pytest.raises(ValueError, match="archived picture"):
        restore_archive(archive, tmp_path / "Rejected", recover_legacy_extras=True)


@pytest.mark.parametrize("change", ["number", "title"])
def test_migration_aborts_when_staged_data_differs(tmp_path, change):
    source = create_sample(tmp_path / "Source")
    original = source.read_bytes()

    def alter(archive, folder):
        path = restore_archive(archive, folder)
        catalog = load(path)
        setattr(catalog.get(1), change, 17 if change == "number" else "Different")
        save(catalog, path)
        return path

    with (
        patch("amc.migration.restore_archive", side_effect=alter),
        pytest.raises(ValueError, match="numbers changed|differ"),
    ):
        migrate(preview(source), tmp_path / "Result")
    assert source.read_bytes() == original and not (tmp_path / "Result").exists()


def test_windows_discovery_unsupported_art_and_unreadable_data(tmp_path, monkeypatch):
    from amc.migration import common_folders

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    folder = tmp_path / "Ant Movie Catalog"
    folder.mkdir()
    (folder / "MovieCatalog.exe").touch()
    (folder / "movies.amc").touch()
    assert common_folders().count(folder) == 1
    assert discover((folder,)) == ([folder / "movies.amc"], [folder])
    source = tmp_path / "test.json"
    (tmp_path / "poster.xyz").touch()
    save(Catalog([Movie(number=1, title="Test", picture="poster.xyz")]), source)
    assert "Unsupported picture" in preview(source).problems[0]
    with pytest.raises(ValueError, match="data folder"):
        preview(source, source)
    with pytest.raises(ValueError, match="catalog"):
        preview(folder)
