"""Headless benchmark checks, including the read-only existing file path."""

import json
import runpy
import sys
from pathlib import Path

import pytest

from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import save_working_catalog


def benchmark(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["benchmark_catalog.py", *args])
    runpy.run_path("tools/benchmark_catalog.py", run_name="__main__")


def test_web_benchmark_uses_native_file_or_read_only_catalog(tmp_path: Path, monkeypatch, capsys):
    benchmark(monkeypatch, "--web", "6", "--runs", "2")
    result = json.loads(capsys.readouterr().out)
    assert (result["movies"], result["runs"]) == (6, 2)
    assert set(result["medians"]) == {
        "reader_table_ms",
        "editor_table_ms",
        "posters_ms",
        "details_ms",
        "search_ms",
    }
    assert all(value >= 0 for value in result["medians"].values())

    path = tmp_path / "Private catalog.amc"
    save_working_catalog(Catalog([Movie(number=1, title="Private movie")]), path)
    original = path.read_bytes(), path.stat().st_mtime_ns
    benchmark(monkeypatch, "--web", "--catalog", str(path), "--runs", "1")
    report = capsys.readouterr().out
    assert "Private" not in report
    assert json.loads(report)["movies"] == 1
    assert (path.read_bytes(), path.stat().st_mtime_ns) == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--web", "0"],
        ["--web", "1", "--runs", "0"],
        ["--catalog", "README.md"],
        ["--web", "1", "--catalog", "README.md"],
    ],
)
def test_web_benchmark_rejects_invalid_invocations(monkeypatch, args):
    with pytest.raises(SystemExit) as error:
        benchmark(monkeypatch, *args)
    assert error.value.code == 2
