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


@pytest.mark.skipif(sys.platform != "linux" or os.getuid() == 0, reason="Linux non-root helper")
@pytest.mark.parametrize("source", ["dotenv", "exported", "prompt"])
def test_password_sources(tmp_path, source):
    repo = tmp_path / "source"
    tools = repo / "tools"
    tools.mkdir(parents=True)
    script = tools / "lan-editor.sh"
    shutil.copyfile(Path(__file__).parents[2] / "tools" / script.name, script)
    catalog = tmp_path / "movies.amc"
    catalog.write_bytes(b"sample")
    (repo / ".env").write_text("AMC_WEB_EDITOR_SECRET='from file'\ntouch executed\n")
    docker = tools / "docker"
    docker.write_text("""#!/bin/sh
set -eu
case "$4" in
config)
    test "$5" = "--quiet"
    test "$SOURCE" != exported
    test "$SOURCE" = dotenv ;;
up|ps)
    case "$SOURCE" in
    dotenv) test "${AMC_WEB_EDITOR_SECRET-unset}" = unset ;;
    exported) test "$AMC_WEB_EDITOR_SECRET" = 'from shell' ;;
    prompt) test "$AMC_WEB_EDITOR_SECRET" = 'from prompt' ;;
    esac ;;
*) exit 1 ;;
esac
""")
    docker.chmod(0o700)
    env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", SOURCE=source)
    env["AMC_WEB_EDITOR_SECRET"] = "from shell" if source == "exported" else ""
    result = subprocess.run(
        ["bash", script, "--in-place", "192.168.1.16", catalog],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=True,
        input="from prompt\n" if source == "prompt" else "",
    )
    assert not (repo / "executed").exists()
    assert "from " not in result.stdout + result.stderr


@pytest.mark.skipif(
    sys.platform != "linux" or os.getuid() == 0 or not shutil.which("docker"),
    reason="requires non-root Linux and Docker Compose",
)
def test_configure_plain_compose(tmp_path):
    import json

    repo = tmp_path / "source"
    tools = repo / "tools"
    tools.mkdir(parents=True)
    root = Path(__file__).parents[2]
    script = tools / "lan-editor.sh"
    shutil.copyfile(root / "tools" / script.name, script)
    shutil.copy(root / "compose.editor.yaml", repo)
    catalog = tmp_path / "My Movies.amc"
    catalog.write_bytes(b"sample")
    dotenv = repo / ".env"
    dotenv.write_text("AMC_PUBLISHED_PORT=12345\nAMC_CATALOG=/data/old.json\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AMC_", "COMPOSE_"))}
    password = """a $HOME ' " # \\ test"""
    for entry in (password + "\n", ""):
        result = subprocess.run(
            ["bash", script, "--configure", "192.168.1.16", catalog],
            cwd=repo,
            env=env,
            input=entry,
            text=True,
            capture_output=True,
            check=True,
        )
        assert password not in result.stdout + result.stderr
        assert dotenv.stat().st_mode & 0o777 == 0o600
        config = subprocess.check_output(
            ["docker", "compose", "config", "--format", "json"], cwd=repo, env=env
        )
        service = json.loads(config)["services"]["amc"]
        # Compose escapes dollars again when serializing the model to JSON.
        variables = subprocess.check_output(
            ["docker", "compose", "config", "--environment"], cwd=repo, env=env, text=True
        )
        assert f"AMC_WEB_EDITOR_SECRET={password}" in variables.splitlines()
        assert service["environment"]["AMC_CATALOG"] == "/data/My Movies.amc"
        assert service["volumes"][0]["source"] == str(tmp_path)
        assert service["ports"][0]["published"] == "12345"
        assert service["ports"][0]["host_ip"] == "192.168.1.16"
        assert service["user"] == f"{os.getuid()}:{catalog.stat().st_gid}"
        assert catalog.read_bytes() == b"sample"
