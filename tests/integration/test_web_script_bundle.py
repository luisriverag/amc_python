"""Desktop Extras can be used without installing files into the catalog mount."""

from pathlib import Path
from zipfile import ZipFile

import pytest
from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie
from amc.web_script_bundle import ScriptFolder

ARCHIVE = Path(__file__).parents[2] / "tools/packaging/extras/amc-4.2.3.3-scripts.zip"


def test_bundled_scripts_editor_opt_in(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    target = tmp_path / "Scripts"
    defaults = tmp_path / "extras"
    with ZipFile(ARCHIVE) as archive:
        archive.extractall(defaults)
    with editor_server(service, scripts_dir=target, script_defaults=defaults) as request:
        cookie, csrf = login(request)
        page = request("/manage/scripts", cookie=cookie)[2]
        assert b"Keep these scripts" in page and b"SwapFields.ifs" in page
        assert not target.exists()
        url = "/manage/scripts/new"
        form = {"keep_bundle": "1"}
        assert request(url, cookie=cookie, form=form)[0] == 403
        assert not target.exists()
        form["csrf"] = csrf
        assert request(url, cookie=cookie, form=form)[0] == 303
        assert len(list(target.glob("*.ifs"))) == 112
        assert len(list(target.glob("*.pas"))) == 4
        assert b"Keep these scripts" not in request("/manage/scripts", cookie=cookie)[2]
        assert request(url, cookie=cookie, form=form)[0] == 422
    assert ScriptFolder(target, defaults).active == target
    assert service.catalog.get(1).title == "Original"


def test_empty_folder_and_temporary_edits(tmp_path):
    target = tmp_path / "Scripts"
    target.mkdir()
    defaults = tmp_path / "extras"
    defaults.mkdir()
    (defaults / "example.ifs").write_text("default")
    folder = ScriptFolder(target, defaults)
    assert folder.active not in (target, defaults)
    (folder.active / "example.ifs").write_text("edited")
    assert not list(target.iterdir())
    assert (defaults / "example.ifs").read_text() == "default"
    (target / ".custom").write_text("protected")
    with pytest.raises(ValueError):
        folder.keep()
    assert (target / ".custom").read_text() == "protected"
    assert ScriptFolder(target, defaults).active == target
    (target / ".custom").unlink()
    folder.keep()
    assert (target / "example.ifs").read_text() == "edited"
    assert folder.active == target


def test_read_only_empty_folder_allows_temporary_use(tmp_path, monkeypatch):
    target = tmp_path / "Scripts"
    target.mkdir()
    defaults = tmp_path / "extras"
    defaults.mkdir()
    (defaults / "example.ifs").write_text("default")
    target.chmod(0o555)
    try:
        folder = ScriptFolder(target, defaults)
        assert folder.active not in (target, defaults)
        (folder.active / "example.ifs").write_text("edited")
        # Also exercise the permission check when running tests as root.
        monkeypatch.setattr("amc.web_script_bundle.os.access", lambda *_: False)
        with pytest.raises(ValueError):
            folder.keep()
        assert not list(target.iterdir())
        assert (folder.active / "example.ifs").read_text() == "edited"
    finally:
        target.chmod(0o755)


def test_unreadable_directory_does_not_activate_defaults(tmp_path, monkeypatch):
    from amc.web import CatalogWebState

    directory = tmp_path / "Scripts"
    directory.mkdir()
    original = Path.iterdir

    def inaccessible(path):
        if path == directory:
            raise PermissionError
        return original(path)

    monkeypatch.setattr(Path, "iterdir", inaccessible)
    state = CatalogWebState(
        tmp_path / "movies.json", scripts_dir=directory, script_defaults=tmp_path / "extras"
    )
    assert state.script_folder.destination is None
    assert state.scripts() == {}
    assert "permissions" in state.script_notice


@pytest.mark.parametrize("outcome", ["publish", "concurrent", "denied"])
def test_empty_target_windows_rename(tmp_path, monkeypatch, outcome):
    target = tmp_path / "Scripts"
    defaults = tmp_path / "defaults"
    target.mkdir()
    defaults.mkdir()
    (defaults / "sample.ifs").write_text("sample")
    folder = ScriptFolder(target, defaults)
    rename = Path.rename

    def windows_rename(source, destination):
        if destination.exists():
            if outcome == "concurrent":
                (destination / "new.ifs").write_text("keep")
            raise FileExistsError()
        if outcome == "denied":
            raise PermissionError()
        return rename(source, destination)

    monkeypatch.setattr(Path, "rename", windows_rename)
    if outcome == "publish":
        folder.keep()
        assert (target / "sample.ifs").read_text() == "sample"
    else:
        with pytest.raises(ValueError):
            folder.keep()
        assert folder.destination == target and target.is_dir()
        assert not (target / "sample.ifs").exists()
        if outcome == "concurrent":
            assert (target / "new.ifs").read_text() == "keep"


def test_temporary_script_directory_alias(tmp_path, monkeypatch):
    """The temp directory can use a short path while resolved files use long names."""
    from tempfile import TemporaryDirectory

    from amc.web import CatalogWebState

    def aliased_temp(**kwargs):
        directory = TemporaryDirectory(dir=tmp_path, **kwargs)
        original = Path(directory.name)
        directory.name = str(original / ".." / original.name)
        return directory

    monkeypatch.setattr("amc.web_script_bundle.TemporaryDirectory", aliased_temp)
    defaults = tmp_path / "defaults"
    defaults.mkdir()
    (defaults / "Subject.ifs").write_text("sample")
    state = CatalogWebState(
        tmp_path / "movies.json", scripts_dir=tmp_path / "Scripts", script_defaults=defaults
    )
    assert list(state.scripts()) == ["Subject.ifs"]
