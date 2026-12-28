import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "packaging"))

import runtime_notices


def test_system_library_notices_skip_wheel_files_and_reject_gaps(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    (bundle / "pillow.libs").mkdir(parents=True)
    for name in ("libwheel.so.1", "pillow.libs/libwheel.so.1", "libpython3.12.so.1.0"):
        (bundle / name).touch()
    lookups = []
    monkeypatch.setattr(runtime_notices, "_package_of", lookups.append)
    runtime_notices.collect_system_libraries(bundle, tmp_path / "notices")
    assert lookups == []
    (bundle / "libmystery.so.2").touch()
    with pytest.raises(RuntimeError, match="libmystery.so.2"):
        runtime_notices.collect_system_libraries(bundle, tmp_path / "notices")
    assert lookups == ["libmystery.so.2"]


def test_package_lookup_reads_the_owner(monkeypatch):
    class Result:
        stdout = (
            "diversion by dash from: /lib/libz.so.1\nzlib1g:amd64, other: /usr/lib/x/libz.so.1\n"
        )

    monkeypatch.setattr(runtime_notices.subprocess, "run", lambda *_args, **_kwargs: Result())
    assert runtime_notices._package_of("libz.so.1") == "zlib1g"


class _Distribution:
    """Stand in for the installed PyInstaller, which test jobs do not have."""

    def __init__(self, root: Path, *names: str) -> None:
        self.root = root
        self.files = [Path(name) for name in names]

    def locate_file(self, item: Path) -> Path:
        return self.root / item


@pytest.fixture
def build_machine(tmp_path, monkeypatch):
    (tmp_path / "stdlib").mkdir()
    (tmp_path / "stdlib/LICENSE.txt").write_text("python terms", encoding="utf-8")
    (tmp_path / "COPYING.txt").write_text("pyinstaller terms", encoding="utf-8")
    for name in ("tcl8.6", "tk8.6"):
        (tmp_path / name).mkdir()
    (tmp_path / "tcl8.6/license.terms").write_text("tcl terms", encoding="utf-8")
    monkeypatch.setattr(
        runtime_notices.sysconfig, "get_path", lambda _name: str(tmp_path / "stdlib")
    )
    monkeypatch.setattr(runtime_notices.sys, "base_prefix", str(tmp_path / "none"))
    monkeypatch.setattr(
        runtime_notices, "distribution", lambda _name: _Distribution(tmp_path, "COPYING.txt")
    )
    interpreter = SimpleNamespace(eval=lambda _command: str(tmp_path / "tcl8.6"))
    monkeypatch.setattr(runtime_notices.tkinter, "Tcl", lambda: interpreter)
    return tmp_path


def test_runtime_texts_are_copied(build_machine):
    target = build_machine / "notices"
    runtime_notices.collect_runtime(target)
    assert {path.name: path.read_text(encoding="utf-8") for path in target.iterdir()} == {
        "Python-LICENSE.txt": "python terms",
        "PyInstaller-COPYING.txt": "pyinstaller terms",
        "Tcl-license.terms": "tcl terms",
    }


def test_missing_python_text_stops_the_build(build_machine):
    (build_machine / "stdlib/LICENSE.txt").unlink()
    with pytest.raises(RuntimeError, match="Python license"):
        runtime_notices.collect_runtime(build_machine / "notices")


def test_missing_pyinstaller_text_stops_the_build(build_machine, monkeypatch):
    monkeypatch.setattr(
        runtime_notices, "distribution", lambda _name: _Distribution(build_machine, "README")
    )
    with pytest.raises(RuntimeError, match="PyInstaller license"):
        runtime_notices.collect_runtime(build_machine / "notices")


@pytest.mark.skipif(sys.platform != "linux", reason="Debian installer modes")
def test_private_build_umask_does_not_make_installed_program_root_only(tmp_path):
    import build_desktop

    stage = tmp_path / "package"
    control = stage / "DEBIAN"
    control.mkdir(parents=True, mode=0o700)
    data = control / "control"
    data.touch(mode=0o600)
    executable = stage / "amc-python"
    executable.touch(mode=0o700)
    outside = tmp_path / "outside"
    outside.touch(mode=0o600)
    (stage / "link").symlink_to(outside)
    build_desktop._debian_modes(stage)
    assert [
        path.stat().st_mode & 0o777 for path in (stage, control, data, executable, outside)
    ] == [0o755, 0o755, 0o644, 0o755, 0o600]
