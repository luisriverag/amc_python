"""Exercise path handling without starting a Docker daemon."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "linux" or os.getuid() == 0, reason="Linux non-root helper")
def test_external_catalog_is_copied_once(tmp_path):
    repo = tmp_path / "source"
    tools = repo / "tools"
    tools.mkdir(parents=True)
    script = tools / "lan-editor.sh"
    shutil.copyfile(Path(__file__).parents[2] / "tools" / script.name, script)
    docker = tools / "docker"
    docker.write_text(
        '#!/bin/sh\nset -eu\ntest "$AMC_CATALOG" = "/data/My Movies.amc"\n'
        'test "$AMC_DATA_DIR" = "$PWD/data"\n',
        encoding="utf-8",
    )
    docker.chmod(0o700)
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "AMC_WEB_EDITOR_SECRET": "test"}
    source = tmp_path / "external" / "My Movies.amc"
    source.parent.mkdir()
    source.write_bytes(b"original")
    working = repo / "data" / source.name
    for path in (source, source.relative_to(tmp_path), source.name):
        subprocess.run(["bash", script, "192.168.1.16", path], cwd=tmp_path, env=env, check=True)
        assert working.read_bytes() == (b"original" if path == source else b"edited")
        working.write_bytes(b"edited")
        assert source.read_bytes() == b"original"


@pytest.mark.skipif(sys.platform != "linux" or os.getuid() == 0, reason="Linux non-root helper")
def test_in_place_mounts_the_catalog_parent_without_writes(tmp_path):
    repo = tmp_path / "source"
    tools = repo / "tools"
    tools.mkdir(parents=True)
    script = tools / "lan-editor.sh"
    shutil.copyfile(Path(__file__).parents[2] / "tools" / script.name, script)
    folder = tmp_path / "My library"
    folder.mkdir()
    catalog = folder / "RPlex_Mov.amc"
    catalog.write_bytes(b"original")
    for directory, name in (("RPlex_Mov.amc_pics", "cover.jpg"), ("Template", "film.html")):
        (folder / directory).mkdir()
        (folder / directory / name).write_bytes(b"unchanged")

    def contents():
        return {p: p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}

    original = contents()
    docker = tools / "docker"
    docker.write_text(
        """#!/bin/sh
set -eu
test "$AMC_CATALOG" = "/data/RPlex_Mov.amc"
test "$AMC_DATA_DIR" = "$EXPECTED_PARENT"
test "$AMC_UID" = "$(id -u)"
test "$AMC_GID" = "$(stat -c %g "$AMC_DATA_DIR/RPlex_Mov.amc")"
test "$AMC_LAN_IP" = "192.168.1.16"
echo "$*" >> calls
""",
        encoding="utf-8",
    )
    docker.chmod(0o700)
    env = {
        **os.environ,
        "PATH": f"{tools}:{os.environ['PATH']}",
        "AMC_WEB_EDITOR_SECRET": "test",
        "EXPECTED_PARENT": str(folder),
    }
    command = ["bash", script, "--in-place", "192.168.1.16"]
    calls = repo / "calls"
    for path in (catalog, Path(catalog.name)):
        subprocess.run([*command, path], cwd=folder, env=env, check=True)
        assert not (repo / "data").exists()
        assert contents() == original
    assert (
        calls.read_text().splitlines()
        == [
            "compose -f compose.editor.yaml up -d --build --wait",
            "compose -f compose.editor.yaml ps",
        ]
        * 2
    )

    calls.unlink()
    link = folder / "link.amc"
    link.symlink_to(catalog)
    empty = folder / "empty.amc"
    empty.touch()
    for path in (link, empty, folder / "missing.amc"):
        assert subprocess.run([*command, path], cwd=folder, env=env).returncode != 0
    for path, error in ((catalog, "catalog owner"), (folder, "access to the folder")):
        mode = path.stat().st_mode
        path.chmod(0o555)
        try:
            result = subprocess.run(
                [*command, catalog], cwd=folder, env=env, capture_output=True, text=True
            )
            assert result.returncode != 0 and error in result.stderr
        finally:
            path.chmod(mode)
    assert not calls.exists()
    assert catalog.read_bytes() == b"original"
