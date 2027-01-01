"""The Backups window, failed saves, damaged catalogs and exports that replace files."""

import errno
import os
import shutil
import time
from pathlib import Path
from unittest.mock import patch

import pytest
import test_gui_display as display
from test_gui_display import _buttons, _descendants, _toplevels

from amc import gui, gui_backups
from amc.backups import list_copies
from amc.gui_export_html import HtmlTemplateDialog
from amc.model import Movie
from amc.portable import migration_wizard
from amc.storage import load

real_root = display.real_root


@pytest.fixture
def window(real_root, tmp_path):
    (tmp_path / "home").mkdir()
    window = display._open_window(real_root, tmp_path / "home")
    with (
        patch("tkinter.messagebox.showinfo") as window.infos,
        patch("tkinter.messagebox.showerror") as window.errors,
        patch("tkinter.messagebox.askyesno", return_value=True) as window.asked,
    ):
        yield window


def _open(window, catalog=None):
    dialog = gui_backups.BackupsWindow(window, catalog or window.service.path)
    _wait(window, dialog)
    return dialog


def _wait(window, dialog):
    limit = time.monotonic() + 10
    while time.monotonic() < limit:
        window.winfo_toplevel().update()
        if not any(copy.state == "unchecked" for copy in dialog.copies.values()):
            window.winfo_toplevel().update()
            return
        time.sleep(0.02)
    raise AssertionError("the backups were not checked")


def test_window_lists_checks_and_makes_backups(window):
    dialog = _open(window)
    assert dialog.summary.cget("text") == "There are no backups yet."
    assert dialog.buttons["Preview and Restore..."].instate(["disabled"])
    dialog.buttons["Back Up Now"].invoke()
    _wait(window, dialog)
    (key,) = dialog.table.get_children()
    values = dialog.table.item(key, "values")
    assert values[1] == "Made by a person" and str(values[2]) == "1" and values[4] == "Good"
    window.winfo_toplevel().update()
    dialog._show_summary()
    assert "Last good backup" in dialog.summary.cget("text")
    copy = dialog.copies[key].path
    copy.write_bytes(copy.read_bytes()[:40])
    dialog.refresh()
    _wait(window, dialog)
    assert dialog.table.item("1", "values")[4] == "Cannot be read"
    assert "damaged or cut off" in dialog.details.cget("text")
    assert dialog.buttons["Restore as New File..."].instate(["disabled"])
    dialog._show_summary()
    assert "None of these" in dialog.summary.cget("text")
    dialog.dialog.destroy()
    window.winfo_toplevel().update()
    assert dialog.stop.is_set()


def test_restore_shows_the_changes_and_can_be_undone(window, tmp_path):
    window.service.back_up_now()
    window.service.add(Movie(title="Later"))
    window.refresh()
    dialog = _open(window)
    row = next(key for key, copy in dialog.copies.items() if copy.kind == "named")
    dialog.table.selection_set(row)
    window.asked.return_value = False
    dialog.restore()
    assert "removed: 1. (#2 Later)" in window.asked.call_args.args[1]
    assert len(window.service.catalog) == 2 and dialog.dialog.winfo_exists()
    window.asked.return_value = True
    dialog.buttons["Preview and Restore..."].invoke()
    assert not dialog.dialog.winfo_exists()
    assert len(load(window.path)) == 1 and window.table.get_children() == ("1",)
    assert "Undo goes back" in window.infos.call_args.args[1]
    window.undo()
    assert len(load(window.path)) == 2 and window.table.exists("2")
    assert "restore" in {copy.kind for copy in list_copies(window.path)}


def test_restore_as_a_new_file_never_replaces_one(window, tmp_path):
    window.service.back_up_now()
    dialog = _open(window)
    taken = tmp_path / "taken.json"
    taken.write_text("mine", encoding="utf-8")
    with patch("tkinter.filedialog.asksaveasfilename", side_effect=["", str(taken)]):
        dialog.restore_as()
        dialog.restore_as()
    window.errors.assert_called_once()
    assert taken.read_text(encoding="utf-8") == "mine"
    before = window.path.read_bytes()
    old = window.path
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "new.json")):
        dialog.buttons["Restore as New File..."].invoke()
    assert window.path == tmp_path / "new.json" and old.read_bytes() == before


def test_a_drive_at_another_place_and_a_portable_archive(window, tmp_path):
    from amc.portable import scheduled_backup

    drive = tmp_path / "usb"
    scheduled_backup(window.path, drive, 2)
    shutil.move(drive, tmp_path / "usb1")
    dialog = _open(window)
    assert not dialog.copies
    dialog._show_summary()
    assert "Not reachable now" in dialog.summary.cget("text")
    with patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path / "usb1")):
        dialog.buttons["Look in Folder..."].invoke()
    _wait(window, dialog)
    assert dialog.table.item("1", "values")[1] == "Portable archive"
    with (
        patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)),
        patch("tkinter.simpledialog.askstring", side_effect=["../bad", "Restored"]),
    ):
        dialog.restore()
        window.errors.assert_called_once()
        dialog.restore()
    assert window.path == tmp_path / "Restored" / "catalog.json"


def test_archive_report_window_saves_a_list(window, tmp_path):
    window.service.add(Movie(title="Film", file_path="D:/films/film.mkv"))
    dialog = _open(window)
    dialog.buttons["Archive Report..."].invoke()
    report = _toplevels(dialog.dialog)[0]
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "list.txt")):
        _buttons(report)["Save as Text..."].invoke()
    text = (tmp_path / "list.txt").read_text(encoding="utf-8")
    assert "Media files to copy yourself: 1." in text and "D:/films/film.mkv" in text


@pytest.fixture
def full_disk(window, monkeypatch):
    """Refuse every write in the folder of the first catalog."""
    opened = Path.open

    def refuse(self, mode="r", *args, **kwargs):
        if self.parent.name == "home" and set(mode) & set("wxa+"):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return opened(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuse)


def _editor(window):
    window.table.selection_set("1")
    window.edit()
    return _toplevels(window)[-1]


def _title(dialog):
    return next(
        item
        for item in _descendants(dialog)
        if item.winfo_class() in {"TEntry", "TCombobox"} and item.get() == "Alien"
    )


def test_edits_survive_a_full_disk_and_go_to_another_file(window, tmp_path, full_disk):
    before = window.path.read_bytes()
    old = window.path
    dialog = _editor(window)
    entry = _title(dialog)
    entry.delete(0, "end")
    entry.insert(0, "Aliens")
    window.asked.return_value = False
    _buttons(dialog)["Save"].invoke()
    message = window.asked.call_args.args[1]
    assert "The disk is full" in message and "still in the editor" in message
    assert dialog.winfo_exists() and entry.get() == "Aliens"
    assert old.read_bytes() == before
    window.asked.return_value = True
    with patch("tkinter.filedialog.asksaveasfilename", side_effect=["", str(tmp_path / "b.json")]):
        _buttons(dialog)["Save"].invoke()
        assert dialog.winfo_exists() and entry.get() == "Aliens"
        _buttons(dialog)["Save"].invoke()
    assert not dialog.winfo_exists()
    assert window.path == tmp_path / "b.json"
    assert load(window.path).get(1).title == "Aliens" and old.read_bytes() == before


def test_a_deleted_file_offers_another_place_for_the_edits(window, tmp_path):
    window.path.unlink()
    dialog = _editor(window)
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "b.json")):
        _buttons(dialog)["Save"].invoke()
    assert "Save As" in window.asked.call_args.args[1]
    assert not dialog.winfo_exists() and len(load(tmp_path / "b.json")) == 1


def test_reload_and_open_offer_the_backups_of_a_damaged_catalog(window, tmp_path):
    window.service.back_up_now()
    window.path.write_text("damaged", encoding="utf-8")
    before = window.service.catalog
    with patch.object(gui_backups, "BackupsWindow") as opened:
        window.reload_catalog()
        opened.assert_called_once_with(window, window.path)
        window.asked.return_value = False
        window._open_catalog_path(str(window.path))
        opened.assert_called_once()
    assert "damaged or cut off" in window.asked.call_args.args[1]
    assert window.service.catalog is before
    lonely = tmp_path / "lonely.json"
    lonely.write_text("damaged", encoding="utf-8")
    window._open_catalog_path(str(lonely))
    window.errors.assert_called_once()
    # The file on the disk is damaged, and the window can still put a backup back.
    window.asked.return_value = True
    dialog = _open(window)
    dialog.table.selection_set(next(k for k, c in dialog.copies.items() if c.kind == "named"))
    dialog.restore()
    assert "Another program changed" in window.asked.call_args.args[1]
    assert len(load(window.path)) == 1


def test_a_damaged_catalog_does_not_stop_the_start(window, real_root, tmp_path, monkeypatch):
    window.service.back_up_now()
    path = window.path
    path.write_text("damaged", encoding="utf-8")
    window.destroy()
    preferences = tmp_path / "prefs.json"
    monkeypatch.setattr(gui, "default_preferences_path", lambda: preferences)
    # Windows can list the main window among its own children. It must stay open.
    listed = real_root.winfo_children
    monkeypatch.setattr(real_root, "winfo_children", lambda: [*listed(), real_root])
    with patch.object(gui_backups, "offer_backups") as offered:
        started = gui._first_window(real_root, path)
        real_root.update()
    offered.assert_called_once()
    assert offered.call_args.args[:2] == (started, path)
    assert started.path != path and not started.path.exists()
    dialog = _open(started, path)
    dialog.table.selection_set("1")
    dialog.restore()
    assert started.path == path and len(started.service.catalog) == 1
    started.destroy()


def test_wizard_reports_missing_pictures_and_adds_scripts(window, tmp_path):
    window.service.add(Movie(title="Lost", picture="gone.jpg", file_path="film.mkv"))
    scripts = window.preferences_path.parent / "Scripts"
    scripts.mkdir()
    (scripts / "mine.ifs").write_text("program x;", encoding="utf-8")
    target = tmp_path / "all.zip"
    with (
        patch("tkinter.messagebox.askyesnocancel", return_value=True),
        patch("tkinter.messagebox.askokcancel", return_value=True) as confirm,
        patch("tkinter.filedialog.askopenfilenames", return_value=()),
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
    ):
        window.asked.side_effect = [True, False]
        migration_wizard(window)
        assert not target.exists() and "#2 Lost: gone.jpg" in window.asked.call_args.args[1]
        window.asked.side_effect = [True, True]
        migration_wizard(window)
    assert "Scripts: 1." in confirm.call_args.args[1]
    assert "copy yourself: 1" in confirm.call_args.args[1]
    with (
        patch("tkinter.messagebox.askyesnocancel", return_value=False),
        patch("tkinter.filedialog.askopenfilename", return_value=str(target)),
        patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)),
        patch("tkinter.simpledialog.askstring", return_value="New"),
    ):
        migration_wizard(window)
    assert (tmp_path / "New" / "scripts" / "mine.ifs").is_file()
    assert "not-in-archive.txt" in window.infos.call_args.args[1]
    assert window.service.catalog.get(2).picture == "gone.jpg"


def test_html_export_names_the_pages_that_it_would_replace(window, tmp_path):
    window.service.add_many([Movie(title=str(n)) for n in range(2, 13)])
    template = tmp_path / "page.html"
    template.write_text("$$ITEM_FORMATTEDTITLE", encoding="utf-8")
    site = tmp_path / "site"
    site.mkdir()
    for number in (*range(1, 11), 99):
        (site / f"{number}.html").write_text("mine", encoding="utf-8")
    (site / "index.html").write_text("old", encoding="utf-8")

    def export():
        dialog = HtmlTemplateDialog(window, str(site / "index.html"))
        dialog.full_template.set(str(template))
        dialog.individual.set(True)
        dialog.individual_template.set(str(template))
        dialog.accept()
        return dialog

    window.asked.return_value = False
    dialog = export()
    text = window.asked.call_args.args[1]
    assert "replaces 10 existing files" in text and str(site / "1.html") in text
    assert "(+2)" in text and "index.html" not in text
    assert dialog.dialog.winfo_exists() and not (site / "12.html").exists()
    assert {(site / f"{n}.html").read_text(encoding="utf-8") for n in range(1, 11)} == {"mine"}
    window.asked.return_value = True
    dialog.accept()
    assert not dialog.dialog.winfo_exists()
    assert (site / "1.html").read_text(encoding="utf-8") == "Alien"
    assert (site / "99.html").read_text(encoding="utf-8") == "mine"
    window.asked.reset_mock()
    export()  # Pages with the same content are not asked about.
    window.asked.assert_not_called()


def test_menu_opens_the_window(window):
    window.open_backups()
    (dialog,) = _toplevels(window)
    assert dialog.title() == "Backups"
    dialog.event_generate("<Escape>")
    window.winfo_toplevel().update()


def test_desktop_upload_is_opt_in(window, monkeypatch):
    monkeypatch.setenv("AMC_BACKUP_SFTP", "sftp://backup@host/out")
    dialog = _open(window)
    assert not dialog.upload.get()
    dialog.upload.set(True)
    with patch("amc.gui_backups.SftpBackup.send") as send:
        dialog.buttons["Back Up Now"].invoke()
        _wait(window, dialog)
        until = time.monotonic() + 10
        while dialog.buttons["Back Up Now"].instate(["disabled"]) and time.monotonic() < until:
            window.update()
            time.sleep(0.02)
        assert not dialog.buttons["Back Up Now"].instate(["disabled"])
        send.assert_called_once()
        assert send.call_args.args[0].read_bytes() == window.service.path.read_bytes()
