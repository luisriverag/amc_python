"""Cross-check release evidence against real fixtures and temporary revisions."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest


def test_verify_native_fixtures_and_report_metadata_drift(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    import verify_fixtures

    assert verify_fixtures.main(["tests/fixtures", "--require-expectations"]) == 0
    assert "Verified " in capsys.readouterr().out
    folder = shutil.copytree("tests/fixtures/amc-4.2.3-expanded", tmp_path / "copy")
    manifest = folder / "manifest.json"
    document = json.loads(manifest.read_text(encoding="utf-8"))
    item = document["verification"][0]
    for key, value, reason in [
        ("movies", 3, "movie(s)"),
        ("version", "4.1", "expected version"),
        ("metadata", {"owner": "wrong"}, "metadata 'owner'"),
        ("movie_fields", [{"director": "wrong"}], "field 'director'"),
        ("movie_fields", [{"unknown": "wrong"}], "unknown field"),
    ]:
        original = item[key]
        item[key] = value
        manifest.write_text(json.dumps(document), encoding="utf-8")
        assert verify_fixtures.main([str(folder)]) == 1
        assert reason in capsys.readouterr().err
        item[key] = original


def test_audit_revisions_are_isolated_and_hash_bound(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    import audit_scripts

    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    original = scripts / "broken.ifs"
    raw = b"program Two Words;\r\nbegin end.\r\n"
    original.write_bytes(raw)
    (scripts / "unit.pas").write_text("unit example;")
    (scripts / "other.ifs").write_text("begin end.")
    settings = tmp_path / "script-revisions.json"
    recipe = {"sha256": hashlib.sha256(raw).hexdigest(), "lines": {"1": "program TwoWords;"}}
    settings.write_text(json.dumps({original.name: recipe}))
    monkeypatch.setattr(audit_scripts, "__file__", str(tmp_path / "audit_scripts.py"))
    args = ["audit_scripts.py", str(scripts), "--parse-only", "--json"]
    monkeypatch.setattr(sys, "argv", args)
    audit_scripts.main()
    assert json.loads(capsys.readouterr().out)["counts"] == {"blocked": 1, "parsed": 1}
    monkeypatch.setattr(sys, "argv", [*args, "--revisions"])
    audit_scripts.main()
    report = json.loads(capsys.readouterr().out)
    assert report["revisions"] and report["counts"] == {"parsed": 2}
    assert original.read_bytes() == raw
    original.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="differs"):
        audit_scripts.main()
