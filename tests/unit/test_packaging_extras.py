import json
from zipfile import ZipFile

from tools.packaging.build_extras import build


def test_mac_script_names_survive_unicode_normalization(tmp_path):
    original = tmp_path / "extras.zip"
    mac = tmp_path / "mac.zip"
    build(original)
    build(mac, macos_bundle=True)
    with ZipFile(original) as source, ZipFile(mac) as bundle:
        assert bundle.read("Scripts/Cinestore.ifs") == source.read("Scripts/Cinéstore.ifs")
        assert all(name.isascii() for name in bundle.namelist())
        scripts = sorted(
            name.removeprefix("Scripts/") for name in bundle.namelist() if name.endswith(".ifs")
        )
        assert json.loads(bundle.read("Scripts/bundled-scripts.json")) == scripts
        assert len(scripts) == len([n for n in source.namelist() if n.endswith(".ifs")])


def test_extras_inventory_matches_every_payload(tmp_path):
    import hashlib

    archive = tmp_path / "extras.zip"
    build(archive)
    with ZipFile(archive) as source:
        entries = json.loads(source.read("Scripts/inventory.json"))
        assert len(entries) == 118
        assert entries["omdb.ifs"]["source"] == "compatibility revision"
        assert entries["JsonUtils.pas"]["license"] == "GPL (version unspecified)"
        for name, record in entries.items():
            assert record["sha256"] == hashlib.sha256(source.read("Scripts/" + name)).hexdigest()
            assert record["license"].startswith("GPL")
