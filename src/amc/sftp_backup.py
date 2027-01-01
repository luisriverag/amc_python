"""Publish a completed local backup to an operator-configured OpenSSH SFTP server."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4


@dataclass(frozen=True)
class SftpBackup:
    destination: str
    folder: str
    port: int

    @classmethod
    def configured(cls) -> SftpBackup:
        raw = os.environ.get("AMC_BACKUP_SFTP", "")
        try:
            url = urlsplit(raw)
            port = url.port
            host = url.hostname or ""
        except ValueError:
            raise ValueError("Invalid AMC_BACKUP_SFTP server.") from None
        folder = unquote(url.path)
        if (
            url.scheme != "sftp"
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*|[a-fA-F0-9:]*:[a-fA-F0-9:]+", host)
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._-]*", url.username or "")
            or url.password is not None
            or port == 0
            or url.query
            or url.fragment
            or not folder.startswith("/")
            or any(ord(c) < 32 for c in raw + folder)
            or any(c in folder for c in '"\\*?[]')
        ):
            raise ValueError(
                "Set AMC_BACKUP_SFTP to sftp://user@host:port/folder without a password."
            )
        if ":" in host:
            host = f"[{host}]"
        return cls(f"{url.username}@{host}", folder, port or 22)

    def send(self, path: Path) -> str:
        # Batch mode aborts before rename if put fails. A new name on every
        # run protects previous off-site copies even when local names repeat.
        name = re.sub(r"[^a-zA-Z0-9._-]", "_", path.stem)[:100]
        suffix = re.sub(r"[^a-zA-Z0-9.]", "_", path.suffix)[:20]
        remote = f"amc-{name}-{uuid4().hex}{suffix}"
        source = path.absolute().as_posix()
        if any(ord(c) < 32 for c in source):
            raise ValueError("SFTP cannot upload this file name. The local backup was kept.")
        # OpenSSH already quotes glob characters inside double quotes.
        source = source.replace(chr(92), chr(92) * 2).replace('"', chr(92) + '"')
        batch = f'cd "{self.folder}"\nput "{source}" {remote}.part\nrename {remote}.part {remote}\n'
        command = [
            "sftp",
            "-b",
            "-",
            "-P",
            str(self.port),
            "-oBatchMode=yes",
            "-oStrictHostKeyChecking=yes",
            "-oConnectTimeout=15",
        ]
        if key := os.environ.get("AMC_BACKUP_SFTP_KEY"):
            command.extend(["-i", key, "-oIdentitiesOnly=yes"])
        if hosts := os.environ.get("AMC_BACKUP_SFTP_KNOWN_HOSTS"):
            command.append(f"-oUserKnownHostsFile={hosts}")
        try:
            subprocess.run(
                [*command, self.destination],
                input=batch.encode(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=600,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(
                "SFTP upload failed. The local backup was kept. Check the SFTP client, host key, login and destination folder."
            ) from error
        return remote
