"""Diagnostic records expose no request values, messages or local paths."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from amc import web_bugs
from amc.web import CatalogWebState
from amc.web_bugs import RequestEntry, RequestLog, checks


def test_entries_are_redacted_newest_first_and_match_plain_text(monkeypatch):
    monkeypatch.setattr(web_bugs, "time", SimpleNamespace(monotonic=lambda: 10.0))
    log = RequestLog()
    assert log.entries() == []
    log.record("GET", "/movie/9999?token=private", 200, 9.75)
    log.record("GET", "/secret-path", 404, 9.5)
    try:
        raise PermissionError(13, "sensitive error", "/private/folder")
    except PermissionError:
        log.record("POST", "/edit/9999?secret=value", 500, 9.0)
    log.record("GET", "/bugs?download=1", 200, 9.5)

    entries = log.entries()
    failed, missing, ok = entries
    assert all(datetime.fromisoformat(item.when).tzinfo == timezone.utc for item in entries)
    assert failed == RequestEntry(
        failed.when, 500, 1000.0, "POST /edit/{number}", "Server error PermissionError errno=13"
    )
    assert missing == RequestEntry(
        missing.when, 404, 500.0, "Unknown request", "Route or resource unavailable"
    )
    assert ok == RequestEntry(ok.when, 200, 250.0, "GET /movie/{number}", "")
    assert log.entries(errors=True) == [failed, missing]
    assert log.snapshot(errors=True) == (
        f"{failed.when}  500  1000.0 ms  POST /edit/{{number}}  Server error PermissionError errno=13\n"
        f"{missing.when}  404  500.0 ms  Unknown request  Route or resource unavailable"
    )
    assert log.snapshot().endswith(f"{ok.when}  200  250.0 ms  GET /movie/{{number}}")
    entries.clear()
    assert len(log.entries()) == 3
    with pytest.raises(FrozenInstanceError):
        ok.status = 404


def test_checks_report_uptime_and_directory_access_without_paths(tmp_path, monkeypatch):
    now = 100.0
    monkeypatch.setattr(web_bugs, "time", SimpleNamespace(monotonic=lambda: now))
    pictures = tmp_path / "secret-pictures"
    pictures.mkdir()
    media = tmp_path / "private-media"
    media.mkdir()
    state = CatalogWebState(
        tmp_path / "private.json",
        media_root=media,
        picture_folders=(pictures, tmp_path / "unmounted"),
    )
    now += 25 * 3600 + 2 * 60 + 3.9
    data = dict(checks(state))
    assert data["Server uptime"] == "25:02:03"
    assert data["Media root"] == "Accessible"
    assert data["Additional picture roots"] == "1/2"
    assert str(tmp_path) not in str(data) and "secret-pictures" not in str(data)
    media.rmdir()
    pictures.rmdir()
    data = dict(checks(state))
    assert data["Media root"] == "Unavailable"
    assert data["Additional picture roots"] == "0/2"
