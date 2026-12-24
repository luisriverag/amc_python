"""Collect license texts for the runtime files that PyInstaller bundles."""

from __future__ import annotations

import shutil
import subprocess
import sys
import sysconfig
import tkinter
from importlib.metadata import distribution
from pathlib import Path


def _first(*candidates: Path) -> Path | None:
    return next((path for path in candidates if path.is_file()), None)


def collect_runtime(destination: Path) -> None:
    """Copy the Python, PyInstaller and Tcl/Tk license texts from this build machine."""
    destination.mkdir(parents=True)
    python = _first(
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE.txt",
    )
    if python is None:
        raise RuntimeError("The Python license text was not found on this build machine.")
    shutil.copyfile(python, destination / "Python-LICENSE.txt")

    pyinstaller = distribution("pyinstaller")
    for item in pyinstaller.files or ():
        if item.name == "COPYING.txt":
            shutil.copyfile(
                Path(str(pyinstaller.locate_file(item))), destination / "PyInstaller-COPYING.txt"
            )
            break
    else:
        raise RuntimeError("The PyInstaller license text was not found on this build machine.")

    interpreter = tkinter.Tcl()
    tcl = Path(interpreter.eval("info library"))
    tk = tcl.with_name(tcl.name.replace("tcl", "tk"))
    for name, folder in (("Tcl", tcl), ("Tk", tk)):
        # Some Linux distributions keep this text in the package copyright file instead.
        if terms := _first(folder / "license.terms"):
            shutil.copyfile(terms, destination / f"{name}-license.terms")


def _package_of(library: str) -> str | None:
    """Name the installed Debian package that owns a bundled library."""
    result = subprocess.run(
        ["dpkg-query", "--search", f"*/{library}"], capture_output=True, text=True, timeout=30
    )
    for line in result.stdout.splitlines():
        owner, separator, _path = line.partition(": ")
        if separator and not owner.startswith("diversion"):
            return owner.split(",")[0].split(":")[0]
    return None


def collect_system_libraries(bundle: Path, destination: Path) -> None:
    """Copy the Debian copyright file for each system library in a Linux bundle.

    Libraries from Python wheels are covered by the metadata copied with each wheel.
    """
    wheel_libraries = {path.name for path in bundle.glob("*.libs/*")}
    destination.mkdir(parents=True, exist_ok=True)
    unknown = []
    for library in sorted(path.name for path in bundle.glob("lib*.so*")):
        if library in wheel_libraries or library.startswith("libpy"):
            continue
        package = _package_of(library)
        text = Path("/usr/share/doc") / package / "copyright" if package else None
        if text is None or not text.is_file():
            unknown.append(library)
            continue
        shutil.copyfile(text, destination / f"{package}-copyright")
    if unknown:
        raise RuntimeError(f"No license text was found for: {', '.join(unknown)}")
