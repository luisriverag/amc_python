"""Private, writable copies of the packaged editor scripts."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

UNAVAILABLE = "Cannot keep scripts. Check that the Scripts folder is empty and writable."


def _empty(path: Path) -> bool:
    # Never follow a redirected destination or merge even hidden files.
    try:
        return not path.is_symlink() and (
            not path.exists() or (path.is_dir() and not any(path.iterdir()))
        )
    except OSError:
        # An unreadable mount must never be treated as an empty destination.
        return False


class ScriptFolder:
    def __init__(self, directory: Path | None, defaults: Path | None = None) -> None:
        self.active = directory.resolve() if directory is not None else None
        self.destination: Path | None = None
        self._temporary: TemporaryDirectory[str] | None = None
        if directory is None or defaults is None or not _empty(directory):
            return
        self._temporary = TemporaryDirectory(prefix="amc-scripts-")
        self.active = Path(self._temporary.name) / "Scripts"
        # Use the editor's ownership and permissions, not the image's root-owned modes.
        shutil.copytree(defaults, self.active, copy_function=shutil.copyfile)
        # Match the canonical parent used for script containment checks, even
        # when Windows TEMP uses an 8.3 alias or a parent is a symlink.
        self.active = self.active.resolve(strict=True)
        self.destination = directory.absolute()

    def keep(self) -> None:
        """Publish the current copies together. Caller holds the editor state lock."""
        target = self.destination
        if target is None or self.active is None:
            raise ValueError(UNAVAILABLE)
        try:
            if not _empty(target) or (target.exists() and not os.access(target, os.W_OK)):
                raise ValueError(UNAVAILABLE)
            with TemporaryDirectory(dir=target.parent, prefix=".amc-scripts-") as staging:
                pending = Path(staging) / "Scripts"
                shutil.copytree(self.active, pending, symlinks=True)
                if any(item.is_symlink() for item in pending.rglob("*")):
                    raise ValueError(UNAVAILABLE)
                # Atomic rename on the bind mount refuses a nonempty destination.
                try:
                    pending.rename(target)
                except FileExistsError:
                    # Windows refuses to replace even an empty directory. rmdir
                    # rechecks emptiness atomically. Never merge with a new arrival.
                    if not _empty(target):
                        raise
                    target.rmdir()
                    try:
                        pending.rename(target)
                    except OSError:
                        if not target.exists():
                            target.mkdir()
                        raise
        except OSError:
            raise ValueError(UNAVAILABLE) from None
        self.active = target.resolve()
        self.destination = None
