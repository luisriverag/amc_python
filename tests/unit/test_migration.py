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
