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
