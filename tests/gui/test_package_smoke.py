"""Run the check of the packaged desktop app from the source tree."""

from __future__ import annotations

import subprocess
import sys
import tkinter as tk
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
# The bundled scripts are only put in place while a package is built.
RUN = """
import runpy, sys
from pathlib import Path
import amc.gui_common
amc.gui_common.BUNDLED_SCRIPTS = Path(sys.argv.pop())
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def test_package_smoke_check_passes_from_source(tmp_path: Path):
    try:
        tk.Tk().destroy()
    except tk.TclError as error:
        pytest.skip(f"no Tk display available: {error}")
    archive, extras = tmp_path / "extras.zip", tmp_path / "extras"
    builder = ROOT / "tools/packaging/build_extras.py"
    subprocess.run([sys.executable, builder, "--output", archive], check=True, timeout=60)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extras)
    desktop = ROOT / "tools/packaging/desktop.py"
    result = subprocess.run(
        [sys.executable, "-c", RUN, desktop, "--package-smoke-test", tmp_path, extras / "Scripts"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    log = tmp_path / "desktop-smoke.log"
    details = log.read_text(encoding="utf-8") if log.exists() else result.stderr
    assert result.returncode == 0, details
