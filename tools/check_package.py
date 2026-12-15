#!/usr/bin/env python3
"""Build and smoke-test an installed AMC Python wheel in an isolated environment."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE_NOTICES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
FORBIDDEN_SDIST_PARTS = {
    ("src", "original"),
    ("src", "original_compressed"),
    ("src", "antcomponents"),
    ("src", "components_compressed"),
}


def run(command: list[str], *, environment: dict[str, str] | None = None) -> None:
    """Run one packaging check from the repository root."""
    print(f"+ {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=ROOT, env=environment, check=True)


def run_with_output(
    command: list[str], expected: str, *, environment: dict[str, str] | None = None
) -> None:
    """Run an installed command and require its exact standard output."""
    print(f"+ {' '.join(command)}", flush=True)
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    if result.stdout != expected:
        raise RuntimeError(f"unexpected output from {' '.join(command)}: {result.stdout!r}")


def environment_python(environment: Path) -> Path:
    """Return the interpreter path for a virtual environment on this platform."""
    directory = "Scripts" if os.name == "nt" else "bin"
    executable = "python.exe" if os.name == "nt" else "python"
    return environment / directory / executable


def environment_script(environment: Path, name: str) -> Path:
    """Return an installed console-script path for the current platform."""
    directory = "Scripts" if os.name == "nt" else "bin"
    executable = f"{name}.exe" if os.name == "nt" else name
    return environment / directory / executable


def validate_sdist(path: Path) -> None:
    """Reject source distributions containing retained historical evidence trees."""
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
    if not members:
        raise RuntimeError("source distribution is empty")
    roots = {Path(member.name).parts[0] for member in members if member.name}
    if len(roots) != 1:
        raise RuntimeError("source distribution must have one top-level directory")
    root = next(iter(roots))
    relative_names = []
    for member in members:
        parts = Path(member.name).parts
        if not parts or parts[0] != root or ".." in parts or Path(member.name).is_absolute():
            raise RuntimeError(f"unsafe source-distribution member: {member.name}")
        relative = parts[1:]
        relative_names.append(relative)
        if any(relative[: len(prefix)] == prefix for prefix in FORBIDDEN_SDIST_PARTS):
            raise RuntimeError(f"source distribution contains historical evidence: {member.name}")
    required = {("README.md",), ("pyproject.toml",), ("src", "amc")}
    required.update((name,) for name in RELEASE_NOTICES)
    missing = sorted(
        "/".join(prefix)
        for prefix in required
        if not any(name[: len(prefix)] == prefix for name in relative_names)
    )
    if missing:
        raise RuntimeError(f"source distribution is missing: {', '.join(missing)}")


def validate_wheel_notices(path: Path) -> None:
    """Require the project license and third-party notices in the wheel."""
    with zipfile.ZipFile(path) as archive:
        notices = {
            parts[2]
            for name in archive.namelist()
            if len(parts := name.split("/")) == 3
            and parts[0].endswith(".dist-info")
            and parts[1] == "licenses"
        }
    if missing := sorted(set(RELEASE_NOTICES) - notices):
        raise RuntimeError(f"wheel is missing release notices: {', '.join(missing)}")


def main(*, bundle: Path | None = None) -> int:
    """Build and smoke-test the package, optionally preserving an offline bundle."""
    with tempfile.TemporaryDirectory(prefix="amc-package-check-") as temporary:
        workspace = Path(temporary)
        wheelhouse = workspace / "wheelhouse"
        dist = workspace / "dist"
        environment = workspace / "venv"
        wheelhouse.mkdir()
        run([sys.executable, "-m", "build", "--sdist", "--outdir", str(dist), "."])
        sdists = list(dist.glob("amc_python-*.tar.gz"))
        if len(sdists) != 1:
            raise RuntimeError(f"expected one AMC Python source distribution, found {len(sdists)}")
        validate_sdist(sdists[0])
        run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                ".",
                "--no-deps",
                "--wheel-dir",
                str(wheelhouse),
            ]
        )
        wheels = list(wheelhouse.glob("amc_python-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"expected one AMC Python wheel, found {len(wheels)}")
        validate_wheel_notices(wheels[0])
        install_options: list[str] = []
        if bundle is not None:
            run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "download",
                    "--only-binary=:all:",
                    "--dest",
                    str(wheelhouse),
                    str(wheels[0]),
                ]
            )
            install_options = ["--no-index", "--find-links", str(wheelhouse)]
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment_python(environment)
        run([str(python), "-m", "pip", "install", *install_options, str(wheels[0])])
        clean_environment = os.environ.copy()
        clean_environment.pop("PYTHONPATH", None)
        run([str(python), "-m", "amc.cli", "--help"], environment=clean_environment)
        run(
            [str(environment_script(environment, "amc")), "--help"],
            environment=clean_environment,
        )
        run(
            [str(python), "-c", "import tkinter; import amc.gui"],
            environment=clean_environment,
        )
        run(
            [
                str(python),
                "-c",
                "from importlib.metadata import entry_points; "
                "assert any(e.name == 'amc-gui' for e in entry_points(group='console_scripts'))",
            ],
            environment=clean_environment,
        )
        run(
            [str(environment_script(environment, "amc-gui")), "--help"],
            environment=clean_environment,
        )
        run(
            [str(environment_script(environment, "amc-web")), "--help"],
            environment=clean_environment,
        )
        run_with_output(
            [
                str(environment_script(environment, "amc")),
                "--catalog",
                str(workspace / "missing.json"),
                "list",
                "--json",
            ],
            "[]\n",
            environment=clean_environment,
        )
        if bundle is not None:
            bundle.mkdir(parents=True)
            shutil.copytree(wheelhouse, bundle / "wheelhouse")
            shutil.copy2(sdists[0], bundle)
            shutil.copy2(ROOT / "docs" / "packages.md", bundle / "README.md")
            shutil.copy2(ROOT / "LICENSE", bundle)
            shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", bundle)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="write a tested offline package bundle")
    raise SystemExit(main(bundle=parser.parse_args().bundle))
