"""Build the separate AMC Extras archive from the reviewed script fixtures."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "scripts"
DOCS = Path(__file__).with_name("extras")
SCRIPTS = (
    "Allocine (FR).ifs",
    "Amazon (FR).ifs",
    "Filmweb (PL).ifs",
    "IMDB (Actor images).ifs",
    "IMDB.ifs",
    "IMDB_ALT.ifs",
    "IMDB_ALT_ES.ifs",
    "ItalianMultisite (IT).ifs",
    "JsonUtils.pas",
    "MyMovies (IT).ifs",
    "OFDb-mobi-IMDb.ifs",
    "cp1250.pas",
    "csfd.cz.ifs",
    "en2pl.pas",
)


def build(output: Path) -> None:
    entries = {
        "README.md": DOCS / "README.md",
        "PROVENANCE.md": FIXTURES / "PROVENANCE.md",
        "licenses/GPL-2.0.txt": ROOT / "LICENSE",
        "licenses/GPL-3.0.txt": DOCS / "GPL-3.0.txt",
        "SwapFields-provenance.md": FIXTURES.parent / "script-runtime" / "README.md",
        "Scripts/SwapFields.ifs": FIXTURES.parent / "script-runtime" / "SwapFields.ifs",
        "Scripts/Add Actor Extra.ifs": DOCS / "Add Actor Extra.ifs",
        **{f"Scripts/{name}": FIXTURES / name for name in SCRIPTS},
    }
    # Read every source first so a missing fixture cannot leave an incomplete bundle.
    files = {name: path.read_bytes() for name, path in entries.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w") as archive:
        for name, data in files.items():
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("amc-python-amc-extras.zip"))
    build(parser.parse_args().output)
