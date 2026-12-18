"""Build the AMC Extras archive with the vetted upstream installer scripts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "script-runtime"
WEB_FIXTURES = FIXTURES.with_name("scripts")
DOCS = Path(__file__).with_name("extras")


def build(output: Path, *, macos_bundle: bool = False) -> None:
    entries = {
        "README.md": DOCS / "README.md",
        "licenses/GPL-2.0.txt": ROOT / "LICENSE",
        "licenses/GPL-3.0.txt": DOCS / "GPL-3.0.txt",
        "IMDb-provenance.md": WEB_FIXTURES / "PROVENANCE.md",
        "Scripts/omdb.ifs": FIXTURES / "omdb.ifs",
        "Scripts/Add Actor Extra.ifs": DOCS / "Add Actor Extra.ifs",
    }
    # Read every source first so a missing fixture cannot leave an incomplete bundle.
    files = {name: path.read_bytes() for name, path in entries.items()}
    with ZipFile(DOCS / "amc-4.2.3.3-scripts.zip") as upstream:
        for name in upstream.namelist():
            path = Path(name)
            if path.name != name or path.suffix.lower() not in {".ifs", ".pas"}:
                raise ValueError(f"unexpected upstream archive entry: {name}")
            # A change in accent normalization during a macOS copy breaks the
            # signed resource seal. Use the same ASCII name in the manifest.
            filename = "Cinestore.ifs" if macos_bundle and name == "Cinéstore.ifs" else name
            target = f"Scripts/{filename}"
            if target in files:
                raise ValueError(f"duplicate script bundle entry: {name}")
            files[target] = upstream.read(name)
    scripts = sorted(Path(name).name for name in files if name.lower().endswith(".ifs"))
    inventory = {}
    for member, data in files.items():
        if not member.startswith("Scripts/"):
            continue
        name = Path(member).name
        header = re.search(rb"^License=([^\r\n]*)", data, re.I | re.M)
        if not header:
            raise ValueError(f"Missing license for {name}")
        notice = header[1].strip()
        match = re.search(rb"either version ([23])", notice, re.I)
        if match and b"any later version" in notice.lower():
            license_id = f"GPL-{match[1].decode()}.0-or-later"
        elif name == "JsonUtils.pas" and notice == b"GPL":
            license_id = "GPL (version unspecified)"
        elif name == "Add Actor Extra.ifs" and notice == b"GPL-2.0-or-later":
            license_id = notice.decode()
        else:
            raise ValueError(f"Check license for {name}")
        inventory[name] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "license": license_id,
            "source": {
                "omdb.ifs": "compatibility revision",
                "Add Actor Extra.ifs": "AMC Python example",
            }.get(name, "AMC 4.2.3.3"),
            "check": {
                "omdb.ifs": "recorded preview",
                "SwapFields.ifs": "offline preview",
                "Add Actor Extra.ifs": "offline preview",
            }.get(name, "syntax only" if name.endswith(".ifs") else "shared unit"),
        }
    files["Scripts/inventory.json"] = json.dumps(inventory, sort_keys=True, indent=2).encode()
    files["Scripts/bundled-scripts.json"] = json.dumps(scripts, indent=2).encode("utf-8")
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
