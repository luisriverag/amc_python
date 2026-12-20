"""Bundle one Windows executable and disposable acceptance fixtures."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from amc.catalog import Catalog
from amc.getting_started import create_sample
from amc.model import Movie
from amc.storage import save_native


def build(executable: Path, output: Path) -> None:
    with TemporaryDirectory() as work:
        fixtures = Path(work) / "Fixtures"
        fixtures.mkdir()
        create_sample(fixtures / "Sample")
        Image.new("RGB", (160, 240), "teal").save(fixtures / "Poster.png")
        save_native(
            Catalog([Movie(number=1, title="Café", year=2004, picture="Poster.png")]),
            fixtures / "Legacy.amc",
        )
        files = {"AMC Python.exe": executable}
        for name in ("Check-AMC.ps1", "Checklist.md"):
            files[name] = Path(__file__).with_name("windows") / name
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            files[name] = Path(__file__).resolve().parents[2] / name
        for path in sorted(fixtures.rglob("*")):
            if (
                path.is_file()
                and ".amc-backups" not in path.parts
                and not path.name.endswith(".amc-lock")
            ):
                files[path.relative_to(work).as_posix()] = path
        hashes = []
        with ZipFile(output, "x", ZIP_DEFLATED) as archive:
            for name, path in files.items():
                data = path.read_bytes()
                archive.writestr(name, data)
                hashes.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
            archive.writestr("SHA256SUMS", "".join(hashes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.executable, args.output)
