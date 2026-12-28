"""Exercise desktop packaging without requiring native compilers or signing keys."""

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "packaging"))

import build_desktop as builder


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("dpkg-deb"), reason="Debian tools")
def test_debian_install_tree(tmp_path, monkeypatch):
    frozen = tmp_path / "dist"
    licenses = frozen / "_internal/runtime-licenses"
    licenses.mkdir(parents=True)
    (licenses / "python").write_text("runtime notice")
    program = frozen / "amc-python"
    program.write_text("test program")
    program.chmod(0o700)
    output = tmp_path / "test.deb"
    smoke = Mock()
    monkeypatch.setattr(builder, "smoke_test", smoke)
    builder.make_deb(frozen, tmp_path, output)
    installed = tmp_path / "extracted/usr"
    launcher = installed / "bin/amc-python"
    smoke.assert_called_once_with(launcher, tmp_path)
    assert launcher.is_symlink() and launcher.read_text() == "test program"
    assert launcher.stat().st_mode & 0o777 == 0o755
    assert (
        installed / "share/doc/amc-python/runtime-licenses/python"
    ).read_text() == "runtime notice"
    assert "Exec=amc-python" in (installed / "share/applications/amc-python.desktop").read_text()


@pytest.mark.parametrize("diagnostic", [None, "Tk initialization failed"])
def test_failed_smoke_requires_fresh_marker(tmp_path, monkeypatch, diagnostic):
    marker = tmp_path / "desktop-smoke.ok"
    log = tmp_path / "desktop-smoke.log"
    marker.touch()
    log.write_text("stale")

    def fail(*args):
        assert not marker.exists() and not log.exists()
        if diagnostic:
            log.write_text(diagnostic)
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(builder, "run", fail)
    with pytest.raises(RuntimeError if diagnostic else subprocess.CalledProcessError) as error:
        builder.smoke_test(tmp_path / "program", tmp_path)
    if diagnostic:
        assert str(error.value) == diagnostic
    monkeypatch.setattr(builder, "run", Mock())
    with pytest.raises(RuntimeError, match="startup did not complete"):
        builder.smoke_test(tmp_path / "program", tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="DMG uses POSIX symbolic links")
@pytest.mark.parametrize("fatal", [False, True])
def test_dmg_retry_and_detach(tmp_path, monkeypatch, fatal):
    calls = []
    sleeps = []
    monkeypatch.setattr(builder, "time", SimpleNamespace(sleep=sleeps.append))

    def command(args, **kwargs):
        action = args[1]
        calls.append(action)
        if action in ("create", "verify") and calls.count(action) == 1:
            return subprocess.CompletedProcess(args, 16, "Resource busy")
        if action == "detach" and calls.count(action) == 1:
            raise subprocess.CalledProcessError(16, args)
        if action == "--package-smoke-test":
            if fatal:
                raise subprocess.CalledProcessError(1, args)
            (tmp_path / "desktop-smoke.ok").touch()
        return subprocess.CompletedProcess(args, 0, "OK")

    monkeypatch.setattr(
        builder,
        "subprocess",
        SimpleNamespace(
            run=command, PIPE=-1, STDOUT=-2, CalledProcessError=subprocess.CalledProcessError
        ),
    )
    monkeypatch.setattr(builder, "sys", SimpleNamespace(platform="darwin"))

    def build():
        builder.make_dmg(tmp_path / "test.app", tmp_path, tmp_path / "test.dmg")

    if fatal:
        with pytest.raises(subprocess.CalledProcessError):
            build()
    else:
        build()
    assert sleeps == [1, 1, 1]
    assert calls.count("--verify") == 2
    assert calls.count("--package-smoke-test") == (1 if fatal else 2)
    assert calls[-2:] == ["detach", "detach"]


@pytest.mark.parametrize(
    ("system", "machine", "suffix"),
    [
        ("win32", "AMD64", "windows-x64.exe"),
        ("darwin", "arm64", "macos-arm64.dmg"),
        ("linux", "x86_64", "amd64.deb"),
        ("linux", "arm64", None),
        ("linux", "other", None),
    ],
)
def test_build_target(tmp_path, monkeypatch, system, machine, suffix):
    def extras(path, *, macos_bundle):
        assert macos_bundle == (system == "darwin")
        with ZipFile(path, "w") as archive:
            archive.writestr("sample", "extra")

    def freeze(*args):
        assert "PyInstaller" in args
        assert ("--onefile" in args) == (system == "win32")
        frozen = args[args.index("--distpath") + 1]
        frozen.mkdir()
        (frozen / "amc-python.exe").write_bytes(b"program")

    def package(source, workspace, target):
        assert source.name == ("AMC Python.app" if system == "darwin" else "amc-python")
        target.write_bytes(b"program")

    monkeypatch.setattr(builder, "sys", SimpleNamespace(platform=system, executable=sys.executable))
    monkeypatch.setattr(builder.platform, "machine", lambda: machine)
    monkeypatch.setattr(builder, "run", freeze)
    monkeypatch.setattr(builder, "build_extras", extras)
    monkeypatch.setattr(builder, "collect_runtime", Mock())
    monkeypatch.setattr(builder, "smoke_test", Mock())
    monkeypatch.setattr(builder, "make_dmg", package)
    monkeypatch.setattr(builder, "make_deb", package)
    if suffix is None:
        with pytest.raises(ValueError, match="unsupported desktop"):
            builder.build(tmp_path)
        return
    builder.build(tmp_path)
    assert next(tmp_path.glob("*" + suffix)).read_bytes() == b"program"
    assert (tmp_path / "LICENSE").is_file()
    assert (tmp_path / "THIRD_PARTY_NOTICES.md").is_file()
