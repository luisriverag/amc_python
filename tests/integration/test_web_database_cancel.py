"""Cancellation interrupts bounded database reads without publishing partial CSV."""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Event
from unittest.mock import Mock, call

import pytest
from test_web_postgres import ALIAS, iter_rows
from test_web_postgres import database as database
from test_web_sqlite import snapshot as snapshot

from amc import web_postgres, web_sqlite


@pytest.mark.parametrize("postgres", [False, True])
def test_row_progress_has_no_private_data(snapshot, database, postgres):
    _, db, cursor = database
    progress = Mock()
    cancel = Event()
    if postgres:
        cursor.stream.return_value = iter_rows([("Heat", "1995"), ("Up", "2009")])
        data = web_postgres.table_csv(ALIAS, {}, cancel=cancel, progress=progress)
        assert b"Heat,1995" in data
        db.cancel_safe.assert_not_called()
    else:
        data = web_sqlite.table_csv(snapshot, "Local films", cancel=cancel, progress=progress)
        assert b"Two,2023" in data
    assert progress.call_args_list == [call(1, 0, ""), call(2, 0, "")]


@pytest.mark.parametrize("postgres", [False, True])
def test_cancel_after_first_row_discards_csv(snapshot, database, postgres):
    _, _, cursor = database
    cancel = Event()
    progress = Mock(side_effect=lambda *_: cancel.set())
    with pytest.raises(InterruptedError):
        if postgres:
            cursor.stream.return_value = iter_rows([("Heat", "1995"), ("Up", "2009")])
            web_postgres.table_csv(ALIAS, {}, cancel=cancel, progress=progress)
        else:
            web_sqlite.table_csv(snapshot, "Local films", cancel=cancel, progress=progress)
    progress.assert_called_once_with(1, 0, "")


def test_precancelled_does_not_open_database(database):
    connect, _, _ = database
    cancel = Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        web_postgres.table_csv(ALIAS, {}, cancel=cancel)
    connect.assert_not_called()
    with pytest.raises(InterruptedError):
        web_sqlite.table_csv(b"invalid", "", cancel=cancel)


def test_sqlite_vm_interrupts_before_first_result(snapshot, monkeypatch):
    # A query with no intermediate results exercises the opcode callback directly.
    query = """
        WITH RECURSIVE seq(x) AS (
            VALUES(1) UNION ALL SELECT x+1 FROM seq WHERE x < 10000
        ) SELECT sum(x) FROM seq
    """
    cancel = Event()
    with pytest.raises(InterruptedError):
        with web_sqlite._snapshot(snapshot, cancel=cancel) as db:
            cancel.set()
            db.execute(query)
    # The same callback still enforces the original work budget independently.
    monkeypatch.setattr(web_sqlite, "MAX_STEPS", 1000)
    with pytest.raises(ValueError, match="Cannot read"):
        with web_sqlite._snapshot(snapshot, cancel=Event()) as db:
            db.execute(query)


def test_native_postgres_cancel_while_blocked(database, monkeypatch):
    _, db, cursor = database
    entered, interrupted, cancel = Event(), Event(), Event()
    progress = Mock()

    def blocked(*_):
        entered.set()
        if interrupted.wait(3):
            raise RuntimeError("private driver message")

    db.cancel_safe.side_effect = lambda **_: interrupted.set()
    cursor.execute.side_effect = blocked
    # A successful subsequent query proves the slot was returned.
    monkeypatch.setattr(web_postgres, "_BUSY", BoundedSemaphore(1))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(web_postgres.table_csv, ALIAS, {}, cancel=cancel, progress=progress)
        assert entered.wait(2)
        cancel.set()
        with pytest.raises(InterruptedError) as error:
            future.result(timeout=2)
    assert "private" not in str(error.value)
    assert error.value.__suppress_context__
    db.cancel_safe.assert_called_once_with(timeout=1.0)
    progress.assert_not_called()
    cursor.stream.assert_not_called()
    cursor.execute.side_effect = None
    assert b"Heat" in web_postgres.table_csv(ALIAS, {})
