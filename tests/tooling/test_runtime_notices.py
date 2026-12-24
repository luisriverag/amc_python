import sys
from pathlib import Path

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
