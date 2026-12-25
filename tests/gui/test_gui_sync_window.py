"""The sync windows: choices, filters, pairs, problems, the way back, and copies."""

import tkinter as tk
from dataclasses import replace
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _descendants,
    _open_window,
    _start_sync,
    _toplevels,
    _treeviews,
    real_root,  # noqa: F401
)

from amc import gui_sync, sync
from amc.application import CatalogService
from amc.gui_sync import BUTTONS, CHOICE_LABELS, STATUS_HELP, STATUS_LABELS, sync_window
from amc.model import Movie
from amc.storage import load
from amc.sync import prepare_copies
from amc.sync_review import CHOICES, STATUSES
from amc.translations import command_label


@pytest.fixture
def copies(real_root, tmp_path):  # noqa: F811
    """Return a function that opens the review of two copies after some changes."""

    def make(change, suffix=".json"):
        window = _open_window(real_root, tmp_path)
        window.service.add_many([Movie(title=f"Film {i}", year=2000) for i in range(2, 6)])
        other, common = tmp_path / f"laptop{suffix}", tmp_path / "common.json"
        prepare_copies(window.service, common, other)
        change(window.service, CatalogService(other))
        window.refresh()
        (dialog,) = _start_sync(real_root, window, other, common)
        return window, dialog, other, common

    return make


def table(dialog):
    return _treeviews(dialog)[0]


def by(dialog, column):
    tree = table(dialog)
    return {tree.set(row, column): row for row in tree.get_children()}


def texts(dialog):
    found = [w.get("1.0", "end") for w in _descendants(dialog) if isinstance(w, tk.Text)]
    found += [w.cget("text") for w in _descendants(dialog) if isinstance(w, ttk.Label)]
    return "\n".join(map(str, found))


def test_a_movie_on_loan_needs_its_own_answer(copies):
    def change(left, right):
        left.check_out(2, "Sam")
        left.replace(3, replace(left.catalog.get(3), comments="Mine"))
        right.remove_many([2, 3])

    window, dialog, other, _ = copies(change)
    rows, buttons, tree = by(dialog, "movie"), _buttons(dialog), table(dialog)
    tree.selection_set(rows["Film 3"])
    dialog.update()
    assert "Comments: — → Mine" in texts(dialog)
    tree.selection_set(*tree.get_children())
    with patch("tkinter.messagebox.showwarning") as warning:
        buttons["Delete in Both"].invoke()
    assert "on loan" in warning.call_args.args[1]
    assert [tree.set(rows[name], "choice") for name in ("Film 2", "Film 3")] == ["—", "Delete"]
    tree.selection_set(rows["Film 2"])
    dialog.update()
    assert "Warning: this movie is lent to Sam." in texts(dialog)
    with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as ask:
        buttons["Delete in Both"].invoke()
        assert tree.set(rows["Film 2"], "choice") == "—"
        buttons["Delete in Both"].invoke()
        assert "lent to Sam" in ask.call_args.args[1]
    buttons["Synchronize..."].invoke()
    (summary,) = _toplevels(dialog)
    assert texts(summary).startswith("• Warning: “Film 2” (#2) is lent to Sam")
    _buttons(summary)["Synchronize"].invoke()
    assert [movie.number for movie in load(window.path)] == [1, 4, 5]


def test_filters_counts_and_choices_for_the_whole_list(copies, monkeypatch):
    monkeypatch.setattr(gui_sync, "MAX_ROWS", 2)

    def change(left, right):
        for service, text in ((left, "Mine"), (right, "Theirs")):
            service.replace_many([replace(m, comments=text) for m in service.catalog])
        left.replace(1, replace(left.catalog.get(1), year=1950))

    _, dialog, _, _ = copies(change)
    box = next(w for w in _descendants(dialog) if isinstance(w, ttk.Combobox))
    assert list(box["values"]) == [
        *("All differences (6)", "Changed in both (5)", "Changed in this copy (1)")
    ]
    box.current(1)
    box.event_generate("<<ComboboxSelected>>")
    dialog.update()
    assert len(table(dialog).get_children()) == 2
    assert "The first 2 of 5 rows." in texts(dialog)
    whole = next(
        w
        for w in _descendants(dialog)
        if isinstance(w, ttk.Radiobutton) and "every row" in w.cget("text")
    )
    whole.invoke()
    # The choice reaches the rows that the table has no room for.
    _buttons(dialog)["Use This Copy"].invoke()
    assert "5 of 6 differences have a choice" in texts(dialog)
    entry = next(w for w in _descendants(dialog) if type(w) is ttk.Entry)
    entry.insert(0, "film 5")
    dialog.update()
    assert set(by(dialog, "movie")) == {"Film 5"}
    _buttons(dialog)["No Choice"].invoke()
    assert "4 of 6 differences have a choice" in texts(dialog)


def test_suggested_pairs_wait_for_the_person(copies):
    def change(left, right):
        left.add(Movie(title="Twin", year=1999, director="A"))
        right.add(Movie(title="Twin", year=1999, director="B"))
        right.replace(1, replace(right.catalog.get(1), comments="New"))

    window, dialog, other, _ = copies(change)
    buttons, pairs = _buttons(dialog), _treeviews(dialog)[1]
    assert [pairs.set(row, "state") for row in pairs.get_children()] == ["Suggestion"]
    assert set(by(dialog, "status")) == {
        *("New in this copy", "New in other copy", "Changed in other copy")
    }
    with patch("tkinter.messagebox.askokcancel", return_value=False) as ask:
        buttons["Choose All One-Sided Changes"].invoke()
    assert "Pair them first" in ask.call_args.args[1]
    table(dialog).selection_set(by(dialog, "movie")["Alien"])
    buttons["Use Other Copy"].invoke()
    pairs.selection_set(*pairs.get_children())
    buttons["Pair Selected"].invoke()
    assert {"Same movie", "Director"} <= set(by(dialog, "field"))
    # The other choice is still there. Separating the pair shows two new movies again.
    assert table(dialog).set(by(dialog, "movie")["Alien"], "choice") == "Other copy"
    pairs.selection_set(*pairs.get_children())
    buttons["Separate Pair"].invoke()
    assert "New in this copy" in by(dialog, "status")
    pairs.selection_set(*pairs.get_children())
    buttons["Pair Selected"].invoke()
    fields = by(dialog, "field")
    table(dialog).selection_set(fields["Same movie"])
    buttons["Combine"].invoke()
    buttons["Synchronize..."].invoke()
    _buttons(_toplevels(dialog)[0])["Synchronize"].invoke()
    assert load(window.path).movie_id(6) == load(other).movie_id(6)
    assert load(other).get(6).director == "B"


def test_letters_that_do_not_fit_can_be_left_out(copies):
    def change(left, right):
        left.replace(1, replace(left.catalog.get(1), director="黒澤"))
        left.replace(2, replace(left.catalog.get(2), director="Ana"))

    _, dialog, other, _ = copies(change, ".amc")
    before = other.read_bytes()
    buttons = _buttons(dialog)
    table(dialog).selection_set(*table(dialog).get_children())
    buttons["Use This Copy"].invoke()
    buttons["Synchronize..."].invoke()
    (summary,) = _toplevels(dialog)
    assert "Western European letters only" in texts(summary)
    assert "Synchronize" not in _buttons(summary)
    _buttons(summary)["Leave These Choices Out"].invoke()
    assert other.read_bytes() == before
    assert "1 of 2 differences have a choice" in texts(dialog)
    buttons["Synchronize..."].invoke()
    _buttons(_toplevels(dialog)[0])["Synchronize"].invoke()
    assert [movie.director for movie in load(other)][:2] == ["Scott", "Ana"]


def one_change(left, right):
    left.replace(1, replace(left.catalog.get(1), director="Ana"))
    right.replace(2, replace(right.catalog.get(2), director="Zoë"))


def test_save_the_common_copy_then_undo_everything(copies, real_root):  # noqa: F811
    window, dialog, other, common = copies(one_change)
    before = [path.read_bytes() for path in (window.path, other, common)]
    _buttons(dialog)["Choose All One-Sided Changes"].invoke()
    _buttons(dialog)["Synchronize..."].invoke()
    _buttons(_toplevels(dialog)[0])["Synchronize"].invoke()
    (finished,) = _toplevels(real_root)
    assert "Every difference is settled" in texts(finished)
    assert str(common) in texts(finished) and ".amc-backups" in texts(finished)
    assert window.service.catalog.get(2).director == "Zoë"
    _buttons(finished)["Save Common Copy"].invoke()
    assert "The common copy is saved" in texts(finished)
    assert [movie.director for movie in load(common)][:2] == ["Ana", "Zoë"]
    with (
        patch("tkinter.messagebox.askokcancel", side_effect=[False, True]),
        patch("tkinter.messagebox.showinfo") as info,
    ):
        _buttons(finished)["Undo This Sync"].invoke()
        assert window.path.read_bytes() != before[0]
        _buttons(finished)["Undo This Sync"].invoke()
    assert "as they were before" in info.call_args.args[1]
    assert [path.read_bytes() for path in (window.path, other, common)] == before
    assert window.service.catalog.get(2).director == ""


def test_a_failed_write_keeps_the_choices(copies):
    window, dialog, other, _ = copies(one_change)
    before = window.path.read_bytes(), other.read_bytes()
    _buttons(dialog)["Choose All One-Sided Changes"].invoke()
    _buttons(dialog)["Synchronize..."].invoke()
    with (
        patch.object(sync, "save_working_catalog", side_effect=OSError("Disk full")),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(_toplevels(dialog)[0])["Synchronize"].invoke()
    assert "Disk full" in error.call_args.args[1]
    assert "No catalog was changed" in error.call_args.args[1]
    assert (window.path.read_bytes(), other.read_bytes()) == before
    assert "2 of 2 differences have a choice" in texts(dialog)
    with patch("tkinter.messagebox.askyesno", side_effect=[False, True]):
        _buttons(dialog)["Close"].invoke()
        assert dialog.winfo_exists()
        _buttons(dialog)["Close"].invoke()
        assert not dialog.winfo_exists()


def test_prepare_the_copies_from_the_first_window(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    sync_window(window)
    (start,) = _toplevels(real_root)
    common, other = tmp_path / "common.json", tmp_path / "laptop.amc"
    with (
        patch("tkinter.filedialog.asksaveasfilename", side_effect=["", str(common), str(other)]),
        patch("tkinter.messagebox.showinfo") as info,
    ):
        _buttons(start)["Prepare Copies..."].invoke()
        assert not common.exists()
        _buttons(start)["Prepare Copies..."].invoke()
        assert str(other) in info.call_args.args[1]
        _buttons(start)["Compare"].invoke()
        assert "nothing to synchronize" in info.call_args.args[1]
    assert load(common).movie_id(1) == load(other).movie_id(1)


def test_every_table_text_is_translated():
    assert STATUS_LABELS.keys() == STATUS_HELP.keys() == STATUSES.keys()
    assert CHOICE_LABELS.keys() == set(CHOICES)
    assert {name for _, wanted in BUTTONS for name in wanted} == set(CHOICES)
    names = [*STATUS_LABELS.values(), *STATUS_HELP.values(), *CHOICE_LABELS.values()]
    names += [text for text, _ in BUTTONS] + [text for _, text, _ in gui_sync._COLUMNS]
    for language in ("es", "fr"):
        same = {name for name in names if command_label(language, name) == name}
        assert not same
