"""Access snapshots never execute DDL or queries supplied by an Access file."""

import os
import sys
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest

from amc import access_import, web_sqlite


def test_access_snapshot_round_trip(tmp_path, monkeypatch):
    path = tmp_path / "source.ACCDB"
    original = b"\0\1\0\0Standard ACE DB\0"
    path.write_bytes(original)
    monkeypatch.setattr(access_import, "_program", Path)
    copies = []

    def output(program, args, maximum, cancel, deadline):
        copy = Path(args[args.index("--") + 1])
        assert copy != path and copy.read_bytes() == original
        copies.append(copy)
        if program.name == "mdb-tables":
            assert args[:2] == ["-t", "table"]
            return b'Movie "list"\n'
        assert args[-1] == 'Movie "list"' and args[:2] == ["-b", "strip"]
        null = args[args.index("-0") + 1]
        return f'ID,"Movie Title",Note\n002,"Café, noir",{null}\n003,"Test",""\n'.encode()

    monkeypatch.setattr(access_import, "_output", output)
    data = access_import.snapshot(path, Event())
    assert len(copies) == 2 and not copies[0].exists()
    assert path.read_bytes() == original
    assert web_sqlite.inspect_tables(data) == {'Movie "list"': ["ID", "Movie Title", "Note"]}
    csv = web_sqlite.table_csv(
        data, 'Movie "list"', {"sqlite_filter_1": "Note", "sqlite_compare_1": "null"}
    )
    assert '002,"Café, noir",' in csv.decode() and b"003" not in csv


def test_source_and_table_checks(tmp_path, monkeypatch):
    path = tmp_path / "source.mdb"
    monkeypatch.setattr(access_import, "_program", Path)
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="closed Access"):
        access_import.snapshot(path, Event())
    path.write_bytes(b"\0\1\0\0Standard Jet DB\0")
    lock = path.with_suffix(".ldb")
    lock.touch()
    with pytest.raises(ValueError, match="closed Access"):
        access_import.snapshot(path, Event())
    lock.unlink()
    for tables, rows in (
        (b"", b""),
        (b"MSysUsers", b""),
        (b"Movies", b"year,year\n"),
        (b"Movies", b"year,title\n1979\n"),
        (b"Movies", b"year,title\n1979,Alien\0\n"),
    ):
        with patch.object(access_import, "_output", side_effect=[tables, rows]):
            with pytest.raises(ValueError, match="Cannot read"):
                access_import.snapshot(path, Event())


def test_mdb_programs_and_bounds(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", ".")
    with pytest.raises(ValueError, match="MDB Tools"):
        access_import._program("mdb-export")
    executable = Path(sys.executable)
    monkeypatch.setenv("PATH", str(executable.parent))
    assert (
        access_import._program(executable.stem if os.name == "nt" else executable.name)
        == executable
    )
    end = time.monotonic() + 15
    assert access_import._output(executable, ["-c", "print(42)"], 16, Event(), end).strip() == b"42"
    with pytest.raises(ValueError, match="Cannot read"):
        access_import._output(executable, ["-c", "print(42)"], 1, Event(), end)
    with pytest.raises(ValueError, match="Cannot read"):
        access_import._output(
            executable, ["-c", "import time;time.sleep(10)"], 16, Event(), time.monotonic() + 0.2
        )
    cancelled = Event()
    cancelled.set()
    with pytest.raises(InterruptedError):
        access_import.snapshot(tmp_path / "ignored.mdb", cancelled)
