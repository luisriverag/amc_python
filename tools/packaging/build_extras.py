"""Build the AMC Extras archive from scripts verified by the native runtime."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "script-runtime"
WEB_FIXTURES = FIXTURES.with_name("scripts")
DOCS = Path(__file__).with_name("extras")


def build(output: Path) -> None:
    entries = {
        "README.md": DOCS / "README.md",
        "licenses/GPL-2.0.txt": ROOT / "LICENSE",
        "SwapFields-provenance.md": FIXTURES / "README.md",
        "IMDb-provenance.md": WEB_FIXTURES / "PROVENANCE.md",
        "Scripts/omdb.ifs": FIXTURES / "omdb.ifs",
        "Scripts/IMDB (Actor images).ifs": WEB_FIXTURES / "IMDB (Actor images).ifs",
        "Scripts/JsonUtils.pas": WEB_FIXTURES / "JsonUtils.pas",
        "Scripts/SwapFields.ifs": FIXTURES / "SwapFields.ifs",
        "Scripts/Add Actor Extra.ifs": DOCS / "Add Actor Extra.ifs",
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
