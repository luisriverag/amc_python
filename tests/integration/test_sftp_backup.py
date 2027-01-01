"""Only a completed local backup may be sent to the configured destination."""

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from amc import Catalog, Movie
from amc.application import CatalogService
from amc.cli import main
from amc.sftp_backup import SftpBackup
from amc.storage import save
from amc.web_backups import backups_page, make_backup


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(number=1, title="Moon")]), path)
    return path


@pytest.mark.parametrize(
    "target",
    [
        "",
        "scp://backup@host/out",
        "sftp://a:secret@host/out",
        "sftp://-bad@host/out",
        "sftp://u@host/out%0Aput",
        "sftp://u@host:0/out",
    ],
)
def test_bad_destination(monkeypatch, target):
    monkeypatch.setenv("AMC_BACKUP_SFTP", target)
    with pytest.raises(ValueError) as error:
        SftpBackup.configured()
    assert "secret" not in str(error.value)


def test_cli_sftp_failure_keeps_backup(catalog, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AMC_BACKUP_SFTP", "sftp://backup@server:2222/safe%20copies")
    monkeypatch.setenv("AMC_BACKUP_SFTP_KEY", "id")
    monkeypatch.setenv("AMC_BACKUP_SFTP_KNOWN_HOSTS", "hosts")
    dest = tmp_path / "saved file.json"
    with patch("amc.sftp_backup.subprocess.run", side_effect=OSError("private diagnostic")) as run:
        assert main(["-c", str(catalog), "backup", str(dest), "--sftp"]) != 0
    err = capsys.readouterr().err
    assert "local backup was kept" in err and "private diagnostic" not in err
    assert dest.read_bytes() == catalog.read_bytes()
    cmd = run.call_args.args[0]
    assert cmd[0] == "sftp" and cmd[-1] == "backup@server"
    assert "-oStrictHostKeyChecking=yes" in cmd and "2222" in cmd
    assert "-oUserKnownHostsFile=hosts" in cmd and "id" in cmd
    assert run.call_args.kwargs["input"].startswith(b'cd "/safe copies"\nput ')


def test_backup_opt_in(catalog, monkeypatch, tmp_path):
    service = CatalogService(catalog)
    monkeypatch.delenv("AMC_BACKUP_SFTP", raising=False)
    assert "name='sftp'" not in backups_page(service, "token")
    monkeypatch.setenv("AMC_BACKUP_SFTP", "sftp://backup@host/out")
    assert "name='sftp'" in backups_page(service, "token")
    with patch.object(SftpBackup, "send", return_value="backup") as send:
        make_backup(service, {})
        send.assert_not_called()
        make_backup(service, {"sftp": "1", "name": "second.json"})
        assert send.call_args.args[0].read_bytes() == catalog.read_bytes()
        for action, dest in (("pack", tmp_path / "portable.zip"), ("rotate", tmp_path / "rotate")):
            assert main(["-c", str(catalog), "portable", action, str(dest), "--sftp"]) == 0
            assert send.call_args.args[0].is_file()
        assert send.call_count == 3


def test_openssh_batch_round_trip(tmp_path, monkeypatch):
    server = Path("/usr/lib/openssh/sftp-server")
    if not server.exists():
        pytest.skip("OpenSSH local SFTP subsystem unavailable")
    folder = tmp_path / "server folder"
    folder.mkdir()
    original = tmp_path / "My [2024] catalog.json"
    original.write_bytes(b"test backup")
    monkeypatch.setenv("AMC_BACKUP_SFTP", f"sftp://test@localhost{folder}")
    run = subprocess.run
    with patch(
        "amc.sftp_backup.subprocess.run",
        side_effect=lambda cmd, **kw: run(["sftp", "-D", str(server), "-b", "-"], **kw),
    ):
        client = SftpBackup.configured()
        first = client.send(original)
        second = client.send(original)
    assert first != second
    assert {p.name for p in folder.iterdir()} == {first, second}
    assert (folder / first).read_bytes() == original.read_bytes()
