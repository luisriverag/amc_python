"""Build and smoke-test one native desktop artifact on its target platform."""

from __future__ import annotations

import argparse
import platform
import shutil
import ssl
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_extras import build as build_extras
from runtime_notices import collect_runtime, collect_system_libraries

from amc import __version__

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
APP_ICON = ROOT / "src/amc/assets/amc-python.png"


def run(*arguments: str | Path) -> None:
    command = [str(argument) for argument in arguments]
    print("+", *command, flush=True)
    subprocess.run(command, cwd=ROOT, check=True, timeout=600)


def smoke_test(executable: Path, workspace: Path) -> None:
    marker = workspace / "desktop-smoke.ok"
    diagnostics = workspace / "desktop-smoke.log"
    marker.unlink(missing_ok=True)
    diagnostics.unlink(missing_ok=True)
    command: list[str | Path] = [executable, "--package-smoke-test", workspace]
    if sys.platform == "linux":
        command = ["xvfb-run", "-a", *command]
    try:
        run(*command)
    except subprocess.CalledProcessError as error:
        if diagnostics.is_file():
            raise RuntimeError(diagnostics.read_text(encoding="utf-8")) from error
        raise
    if not marker.is_file():
        raise RuntimeError(f"desktop startup did not complete: {executable}")


def _debian_modes(stage: Path) -> None:
    """Keep installed files usable by non-root users even with a private build umask."""
    stage.chmod(0o755)
    for path in stage.rglob("*"):
        if path.is_symlink():
            continue
        path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644)


def make_deb(frozen: Path, workspace: Path, output: Path) -> None:
    stage = workspace / "debian"
    stage.mkdir()
    control = stage / "DEBIAN"
    control.mkdir()
    (control / "control").write_text(
        "Package: amc-python\n"
        f"Version: {__version__.replace('rc', '~rc').replace('a', '~a').replace('b', '~b')}\n"
        "Architecture: amd64\n"
        "Maintainer: AMC Python maintainers <register@luisriverag.com>\n"
        "Depends: libc6 (>= 2.39), libx11-6, libxext6, libxrender1, libxft2\n"
        "Section: video\n"
        "Priority: optional\n"
        "Description: AMC Python desktop movie catalog\n",
        encoding="utf-8",
    )
    shutil.copytree(frozen, stage / "usr/lib/amc-python", symlinks=True)
    commands = stage / "usr/bin"
    commands.mkdir(parents=True)
    (commands / "amc-python").symlink_to("../lib/amc-python/amc-python")
    applications = stage / "usr/share/applications"
    applications.mkdir(parents=True)
    (applications / "amc-python.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=AMC Python\nExec=amc-python\n"
        "Icon=amc-python\nTerminal=false\nCategories=AudioVideo;Video;\n",
        encoding="utf-8",
    )
    icons = stage / "usr/share/icons/hicolor/256x256/apps"
    icons.mkdir(parents=True)
    shutil.copyfile(APP_ICON, icons / "amc-python.png")
    documentation = stage / "usr/share/doc/amc-python"
    documentation.mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE", documentation / "copyright")
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", documentation)
    licenses = documentation / "runtime-licenses"
    shutil.copytree(frozen / "_internal/runtime-licenses", licenses)
    collect_system_libraries(frozen / "_internal", licenses)
    _debian_modes(stage)
    run("dpkg-deb", "--root-owner-group", "--build", stage, output)
    extracted = workspace / "extracted"
    run("dpkg-deb", "--extract", output, extracted)
    smoke_test(extracted / "usr/bin/amc-python", workspace)


def make_dmg(app: Path, workspace: Path, output: Path) -> None:
    volume = workspace / "volume"
    volume.mkdir()
    run("ditto", app, volume / app.name)
    (volume / "Applications").symlink_to("/Applications")
    for attempt in range(7):
        result = subprocess.run(
            [
                "hdiutil",
                "create",
                "-volname",
                "AMC Python",
                "-srcfolder",
                str(volume),
                "-format",
                "UDZO",
                "-ov",
                str(output),
            ],
            cwd=ROOT,
            timeout=600,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        print(result.stdout, flush=True)
        if not result.returncode:
            break
        if attempt == 6 or not any(
            reason in result.stdout
            for reason in ("Resource busy", "Resource temporarily unavailable")
        ):
            result.check_returncode()
        time.sleep(2**attempt)
    for attempt in range(7):
        result = subprocess.run(
            ["hdiutil", "verify", str(output)],
            cwd=ROOT,
            timeout=600,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        print(result.stdout, flush=True)
        if not result.returncode:
            break
        if attempt == 6 or (
            "Resource temporarily unavailable" not in result.stdout and result.returncode != 16
        ):
            result.check_returncode()
        time.sleep(2**attempt)
    mounted = workspace / "mounted"
    mounted.mkdir()
    run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mounted, output)
    try:
        # Direct executable startup can miss a broken app bundle signature.
        mounted_app = mounted / app.name
        run("codesign", "--verify", "--deep", "--strict", "--verbose=2", mounted_app)
        installed = workspace / "Applications" / app.name
        installed.parent.mkdir()
        run("ditto", mounted_app, installed)
        run("codesign", "--verify", "--deep", "--strict", "--verbose=2", installed)
        smoke_test(installed / "Contents/MacOS/AMC Python", workspace)
        smoke_test(mounted_app / "Contents/MacOS/AMC Python", workspace)
    finally:
        for attempt in range(4):
            try:
                run("hdiutil", "detach", mounted)
                break
            except subprocess.CalledProcessError as error:
                if error.returncode != 16 or attempt == 3:
                    raise
                time.sleep(2**attempt)


def build(output: Path) -> None:
    machine = platform.machine().lower()
    if machine not in {"amd64", "x86_64", "arm64"}:
        raise ValueError(f"unsupported desktop architecture: {machine}")
    architecture = "arm64" if machine == "arm64" else "x64"
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="amc-desktop-") as directory:
        workspace = Path(directory)
        frozen = workspace / "dist"
        extras_archive = workspace / "amc-extras.zip"
        extras = workspace / "amc-extras"
        build_extras(extras_archive, macos_bundle=sys.platform == "darwin")
        with ZipFile(extras_archive) as bundle:
            bundle.extractall(extras)
        licenses = workspace / "runtime-licenses"
        collect_runtime(licenses)
        options: list[str] = []
        name = "amc-python"
        if sys.platform == "win32" and architecture == "x64":
            options = ["--onefile", "--windowed", "--icon", str(APP_ICON)]
        elif sys.platform == "darwin":
            name = "AMC Python"
            options = [
                "--onedir",
                "--windowed",
                "--icon",
                str(APP_ICON),
                "--osx-bundle-identifier",
                "io.github.luisriverag.amc",
            ]
        elif sys.platform == "linux" and architecture == "x64":
            options = ["--onedir"]
        else:
            raise ValueError(f"unsupported desktop platform: {sys.platform}/{architecture}")
        import tkinterdnd2

        platform_name = {"win32": "win", "darwin": "osx", "linux": "linux"}[sys.platform]
        dnd = f"{platform_name}-{architecture}"
        library = Path(tkinterdnd2.__file__).parent / "tkdnd" / dnd
        options.extend(
            ["--add-data", f"{library}:tkinterdnd2/tkdnd/{dnd}", "--copy-metadata", "tkinterdnd2"]
        )
        # Some Windows Python runtimes load a supplemental certificate policy
        # from a file adjacent to ssl.py even when a caller supplies its CA roots.
        supplemental_trust = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
        if supplemental_trust.is_file():
            options.extend(("--add-data", f"{supplemental_trust}:."))
        run(
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--name",
            name,
            "--distpath",
            frozen,
            "--workpath",
            workspace / "build",
            "--specpath",
            workspace,
            "--collect-all",
            "tkinterweb",
            "--collect-all",
            "tkinterweb_tkhtml",
            "--hidden-import",
            "PIL._tkinter_finder",
            "--collect-data",
            "certifi",
            *[
                arg
                for package in (
                    "certifi",
                    "Pillow",
                    "regex",
                    "qrcode",
                    "defusedxml",
                    "tkinterweb",
                    "tkinterweb-tkhtml",
                )
                for arg in ("--copy-metadata", package)
            ],
            "--add-data",
            f"{ROOT / 'LICENSE'}:.",
            "--add-data",
            f"{ROOT / 'THIRD_PARTY_NOTICES.md'}:.",
            "--add-data",
            f"{APP_ICON}:amc/assets",
            "--add-data",
            f"{extras}:amc/assets/amc-extras",
            "--add-data",
            f"{licenses}:runtime-licenses",
            *options,
            HERE / "desktop.py",
        )
        if sys.platform == "win32":
            executable = frozen / "amc-python.exe"
            smoke_test(executable, workspace)
            shutil.copy2(executable, output / f"amc-python-{__version__}-windows-x64.exe")
        elif sys.platform == "darwin":
            make_dmg(
                frozen / "AMC Python.app",
                workspace,
                output / f"amc-python-{__version__}-macos-{architecture}.dmg",
            )
        else:
            make_deb(frozen / name, workspace, output / f"amc-python_{__version__}_amd64.deb")
    shutil.copy2(ROOT / "LICENSE", output)
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=Path("native-package"))
    build(parser.parse_args().outdir.resolve())
