"""Cross-check release evidence against real fixtures and temporary revisions."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("pwsh"), reason="Windows PowerShell 7 required"
)
def test_windows_acceptance_rejects_modified_fixture_before_launch(tmp_path):
    checker = Path("tools/packaging/windows/Check-AMC.ps1")
    shutil.copyfile(checker, tmp_path / checker.name)
    files = {
        "AMC Python.exe": b"unused",
        "Checklist.md": b"checklist",
        "Fixtures/Legacy.amc": b"fixture",
    }
    for name, content in files.items():
        target = tmp_path / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(content)
    (tmp_path / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(content).hexdigest()}  {name}\n" for name, content in files.items()
        ),
        encoding="ascii",
    )
    (tmp_path / "Fixtures/Legacy.amc").write_bytes(b"modified")
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(tmp_path / checker.name), "-SmokeOnly"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "Kit file hash mismatch: Fixtures/Legacy.amc" in result.stderr
    assert not list(tmp_path.glob("Run *"))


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


def test_portable_exchange_cli_roundtrip(tmp_path, monkeypatch):
    import runpy

    archive = tmp_path / "exchange.zip"
    for action in ("produce", "verify"):
        monkeypatch.setattr(sys, "argv", ["check_transfer.py", action, str(archive)])
        runpy.run_path("tools/check_transfer.py", run_name="__main__")
    assert archive.is_file()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux virtual display benchmarks")
def test_display_benchmarks_emit_consistent_results(monkeypatch, capsys):
    import os
    import runpy

    if not os.environ.get("DISPLAY"):
        pytest.skip("requires a display")
    monkeypatch.setattr(sys, "argv", ["benchmark_catalog.py", "100", "--runs", "2"])
    runpy.run_path("tools/benchmark_catalog.py", run_name="__main__")
    metrics = json.loads(capsys.readouterr().out)
    assert metrics["movies"] == 100 and metrics["runs"] == 2
    assert set(metrics["medians"]) == {"open_s", "search_s", "save_s", "scroll_s", "populate_s"}
    assert all(value >= 0 for value in metrics["medians"].values())
    monkeypatch.setattr(sys, "argv", ["ux_check.py"])
    runpy.run_path("tools/ux_check.py", run_name="__main__")
    result = json.loads(capsys.readouterr().out)
    assert result["keyboard_actions"] == len(result["action_ms"]) == 13
    assert result["pointer_actions"] == 0 and result["movies"] == 5
    assert result["recovery_and_view_restore"]
    monkeypatch.setattr(sys, "argv", ["ux_check.py", "--restore", "100"])
    runpy.run_path("tools/ux_check.py", run_name="__main__")
    restored = json.loads(capsys.readouterr().out)
    assert restored["movies"] == 100 and restored["selected"] == 2


def test_coverage_gate_reports_missing_modules_and_changed_lines(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    import coverage_report as gate

    data = {"files": {}}
    for path in [
        "tools/check.py",
        "src/amc/web.py",
        "src/amc/gui.py",
        *(f"src/amc/{name}" for name in gate.FLOORS if name.endswith(".py")),
    ]:
        data["files"][path] = {
            "summary": {
                "num_statements": 100,
                "num_branches": 10,
                "covered_lines": 99,
                "covered_branches": 10,
            },
            "missing_lines": [10],
            "executed_lines": list(range(1, 10)),
        }
    diff = "+++ b/src/amc/gui.py\n@@ -1 +1,10 @@\n@@ -11 +11,0 @@"
    summary, errors = gate.report(data, diff)
    assert not errors and "9/10" in summary
    _, errors = gate.report(data, "+++ b/src/amc/gui.py\n@@ -9 +10 @@")
    assert len(errors) == 1 and "90%" in errors[0]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "report.md"))
    monkeypatch.delenv("COVERAGE_BASE", raising=False)
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps(data))
    assert gate.main() == 0
    data["files"]["src/amc/migration.py"]["summary"]["covered_branches"] = 3
    del data["files"]["src/amc/portable.py"]
    report.write_text(json.dumps(data))
    assert gate.main() == 1
    text = (tmp_path / "report.md").read_text()
    assert "migration.py branch coverage" in text and "Missing measurements for portable.py" in text


def test_fixture_manifest_rejects_unverifiable_evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    import validate_fixtures as manifests

    root = shutil.copytree("tests/fixtures/amc-4.2.3-expanded", tmp_path / "copy")
    path = root / "manifest.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    example = original["files"][0]
    check = original["verification"][0]
    path.write_text("{", encoding="utf-8")
    with pytest.raises(manifests.ManifestError):
        manifests.validate_manifest(path)
    invalid = [
        [],
        {**original, "origin": "invalid"},
        {**original, "redistribution": "other"},
        {**original, "origin": "upstream-generated", "redistribution": "unknown"},
    ]
    for files in [
        [],
        [None],
        [example, example],
        [dict(example, path="")],
        [dict(example, path="missing")],
        [dict(example, sha256="wrong")],
    ]:
        invalid.append(dict(original, files=files))
    for verification in [
        {},
        [None],
        *[
            [dict(check, **change)]
            for change in (
                {"path": "missing"},
                {"format": "other"},
                {"header": "bad"},
                {"movies": True},
                {"version": ""},
                {"metadata": {"owner": []}},
                {"movie_fields": [{"title": []}]},
                {"movies": 0, "movie_fields": [{}]},
            )
        ],
    ]:
        invalid.append(dict(original, verification=verification))
    for item in invalid:
        path.write_text(json.dumps(item), encoding="utf-8")
        with pytest.raises(manifests.ManifestError):
            manifests.validate_manifest(path)


def test_script_audit_distinguishes_recordings_from_failures(tmp_path, monkeypatch, capsys):
    import runpy

    monkeypatch.setattr(sys, "argv", ["audit_scripts.py", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path("tools/audit_scripts.py", run_name="__main__")
    assert exc.value.code == 2
    for name, value in [
        ("local", "'test'"),
        ("recorded", "GetPage('https://example.org')"),
        ("unsupported", "Unsupported()"),
    ]:
        (tmp_path / (name + ".ifs")).write_text("begin SetField(fieldComments," + value + "); end.")
    runpy.run_path("tools/audit_scripts.py", run_name="__main__")
    output = capsys.readouterr().out
    assert (
        "1 blocked" in output and "1 request reached" in output and "1 preview returned" in output
    )


@pytest.mark.parametrize("with_memory", [True, False])
def test_matched_benchmarks_flag_only_increases_above_ten_percent(
    tmp_path, monkeypatch, with_memory
):
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    from benchmark_catalog import regressions

    baseline = tmp_path / "baseline.jsonl"
    candidate = tmp_path / "candidate.jsonl"
    sample = {
        "movies": 10000,
        "runs": 3,
        "python": "3.12",
        "platform": "Linux" if with_memory else "Windows",
        "medians": dict.fromkeys(("open_s", "search_s", "populate_s", "save_s", "scroll_s"), 1),
    }
    if with_memory:
        sample["peak_mib"] = 100
    baseline.write_text(json.dumps(sample))
    if with_memory:
        sample["peak_mib"] = 110
    sample["medians"]["open_s"] = 1.11
    candidate.write_text(json.dumps(sample))
    (warning,) = regressions(baseline, candidate)
    assert "open_s" in warning
    for invalid in ["", json.dumps(dict(sample, runs=2)), "\n".join([json.dumps(sample)] * 2)]:
        candidate.write_text(invalid)
        with pytest.raises(ValueError):
            regressions(baseline, candidate)


def test_windows_acceptance_kit(tmp_path, monkeypatch):
    import runpy
    from zipfile import ZipFile

    from amc.storage import load

    monkeypatch.syspath_prepend(str(Path("tools/packaging").resolve()))
    from windows_acceptance import build

    exe = tmp_path / "test.exe"
    exe.write_bytes(b"placeholder")
    output = tmp_path / "kit.zip"
    builder = "tools/packaging/windows_acceptance.py"
    monkeypatch.setattr(sys, "argv", [builder, str(exe), str(output)])
    runpy.run_path(builder, run_name="__main__")
    with ZipFile(output) as kit:
        assert kit.read("AMC Python.exe") == exe.read_bytes()
        assert "Check-AMC.ps1" in kit.namelist()
        assert all(
            ".amc-lock" not in name and ".amc-backups" not in name for name in kit.namelist()
        )
        for line in kit.read("SHA256SUMS").decode().splitlines():
            digest, name = line.split("  ", 1)
            assert hashlib.sha256(kit.read(name)).hexdigest() == digest
        kit.extractall(tmp_path / "out")
    fixtures = tmp_path / "out" / "Fixtures"
    movie = load(fixtures / "Legacy.amc").get(1)
    assert (movie.display_title(), movie.year) == ("Café", 2004)
    assert (fixtures / movie.picture).is_file()
    sample = fixtures / "Sample"
    assert (sample / load(sample / "Sample.json").get(2).picture).is_file()
    with pytest.raises(FileExistsError):
        build(exe, output)


def test_offline_audit_replays_matching_tapes(tmp_path, monkeypatch, capsys):
    import runpy
    from unittest.mock import patch

    script = tmp_path / "site.ifs"
    script.write_text("begin SetField(fieldComments, GetPage('https://example.org')); end.")
    args = [
        "audit_scripts.py",
        str(tmp_path),
        "--json",
        "--recordings",
        str(tmp_path),
        "--pick-first",
    ]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        runpy.run_path("tools/audit_scripts.py", run_name="__main__")
    (tmp_path / "site.ifs.json").write_text(
        json.dumps([{"method": "GET", "url": "https://example.org", "response": "fixture"}])
    )
    with patch("socket.socket.connect", side_effect=AssertionError):
        runpy.run_path("tools/audit_scripts.py", run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert report["recordings"] == 1 and report["pick_first"]
    assert report["scripts"][0]["changes"] == 1
    assert report["counts"] == {"preview returned": 1}
    monkeypatch.setattr(sys, "argv", [*args, "--parse-only"])
    with pytest.raises(SystemExit):
        runpy.run_path("tools/audit_scripts.py", run_name="__main__")


def test_desktop_workflow_benchmark(monkeypatch, capsys, tmp_path):
    import os
    import runpy

    if not os.environ.get("DISPLAY"):
        pytest.skip("requires a display")
    monkeypatch.setattr(sys, "argv", ["benchmark_catalog.py", "101", "--workflows", "--runs", "2"])
    runpy.run_path("tools/benchmark_catalog.py", run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert report["movies"] == 101 and report["runs"] == 2
    assert set(report["medians"]) == {"refresh_s", "browse_s", "filtered_edit_s", "rotate_s"}
    monkeypatch.syspath_prepend(str(Path("tools").resolve()))
    from benchmark_catalog import regressions

    before, after = tmp_path / "before", tmp_path / "after"
    report["medians"]["rotate_s"] = 1
    before.write_text(json.dumps(report))
    report["medians"]["rotate_s"] = 1.2
    after.write_text(json.dumps(report))
    (warning,) = regressions(before, after)
    assert "rotate_s" in warning
    del report["medians"]["rotate_s"]
    after.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="metrics differ"):
        regressions(before, after)
