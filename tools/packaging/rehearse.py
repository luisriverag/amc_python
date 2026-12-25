"""Install and roll back desktop builds on disposable GitHub runners only."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from amc import __version__
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.storage import load

PRIOR = {
    "amc-python_0.8.1_amd64.deb": "b869360546dc3242bb8477bbd687c33449b30bdcdf93f80686024909c438db2a",
    "amc-python_0.8.2_amd64.deb": "e8bd685b98168fe90432b0fbf34a2fcea91c63364cebdbabf04326e9a5a01f60",
    "amc-python-0.8.1-macos-arm64.dmg": "977feed122311643db6bcb89cbf2d489e77fff8f2b88a28e84d24f3d92523728",
    "amc-python-0.8.1-macos-x64.dmg": "54a96d6b89e43b60c4cda175823d26b3f14c59279201a07d87bdc32396821092",
    "amc-python-0.8.2-macos-arm64.dmg": "ce2b3b65811d80db12d9fb742d9d91691dc5460cedf28587b668459dbc1540dd",
    "amc-python-0.8.2-macos-x64.dmg": "b90bc934feafff474cadb346d367fd30977590dbe13cbdec3f528189e109e464",
    "amc-python-0.9.3-macos-arm64.dmg": "e0cb9f480a0fb0faf365512947768ff12bb3f310b7e58990238c71ac351aa7f0",
    "amc-python-0.9.3-macos-x64.dmg": "dd7697200152730887261f5e0e72b1a35087a751eb73f4e66976c721f6525993",
    "amc-python_0.9.3_amd64.deb": "5407ccc59accfa3234bb88ebcbfd098438f07f1bdbec5f22b9f24fa0bede0ec8",
}


def run(*args: str | Path) -> None:
    subprocess.run(args, check=True, timeout=240)


def install(package: Path, work: Path) -> Path:
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    print(package.name, digest, flush=True)
    if package.parent.name == "previous" and PRIOR.get(package.name) != digest:
        raise ValueError("Unexpected release digest")
    if sys.platform == "linux":
        run("sudo", "dpkg", "-i", package)
        version = subprocess.check_output(
            ["dpkg-query", "-W", "-f=${Version}", "amc-python"], text=True
        )
        if version.replace("~", "") not in package.name:
            raise ValueError("Installed version mismatch")
        return Path("/usr/bin/amc-python")
    mount = work / "mounted"
    mount.mkdir(exist_ok=True)
    app = work / "Applications" / "AMC Python.app"
    app.parent.mkdir(exist_ok=True)
    if app.exists():
        shutil.rmtree(app)
    run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, package)
    try:
        run("ditto", mount / app.name, app)
    finally:
        run("hdiutil", "detach", mount)
    run("codesign", "--verify", "--deep", "--strict", app)
    return app / "Contents/MacOS/AMC Python"


def exercise(exe: Path, profile: Path, expected: int) -> None:
    marker = profile / "desktop-smoke.ok"
    marker.unlink(missing_ok=True)
    prefix = ["xvfb-run", "-a"] if sys.platform == "linux" else []
    try:
        run(*prefix, exe, "--package-smoke-test", profile)
    except subprocess.CalledProcessError:
        log = profile / "desktop-smoke.log"
        if log.exists():
            print(log.read_text())
        raise
    movies = load(profile / "catalog.amc")
    if not marker.exists() or [m.display_title() for m in movies] != ["Example"] * expected:
        raise ValueError("Catalog failed to reopen after installation")
    if load_preferences(profile / "prefs.json").history_limit != 23:
        raise ValueError("Preferences were lost")


def main() -> None:
    if os.getenv("AMC_RUNNER") != "github-hosted" or sys.platform not in (
        "linux",
        "darwin",
    ):
        raise RuntimeError("Requires a disposable hosted Linux or Mac runner")
    suffix = ".deb" if sys.platform == "linux" else ".dmg"
    (candidate,) = Path("candidate").glob(f"*{__version__}*{suffix}")
    previous = sorted(Path("previous").glob("*" + suffix))
    if len(previous) != 3:
        raise ValueError("Expected three earlier releases")
    with TemporaryDirectory() as root:
        work = Path(root)
        for old in previous:
            with TemporaryDirectory(dir=work) as directory:
                profile = Path(directory)
                save_preferences(GuiPreferences(history_limit=23), profile / "prefs.json")
                exercise(install(old, work), profile, 1)
                catalog = profile / "catalog.amc"
                backup = catalog.read_bytes()
                exercise(install(candidate, work), profile, 2)
                rollback = install(old, work)
                exercise(rollback, profile, 3)
                catalog.write_bytes(backup)
                if len(load(catalog)) != 1 or catalog.read_bytes() != backup:
                    raise ValueError("Original catalog did not restore")
                exercise(rollback, profile, 2)
                print(f"Upgrade and rollback passed for {old.name}")


if __name__ == "__main__":
    main()
