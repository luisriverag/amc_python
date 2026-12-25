"""The windows of the Script Manager: questions, movies, locks, updates and versions."""

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _comboboxes,
    _script_manager,
    _toplevels,
    _treeviews,
    real_root,
)

from amc import script_versions
from amc.dialog_keys import descendants
from amc.gui_script_questions import ScriptPicker
from amc.model import Movie
from amc.preferences import load_preferences
from amc.script_questions import Offer
from amc.storage import load

__all__ = ["real_root"]

TREE = b"""var a: string;
begin
  PickTreeClear;
  PickTreeAdd('Popular', '');
  PickTreeAdd('Alien (1979)', 'https://example.test/1');
  PickTreeAdd('Aliens (1986)', 'https://example.test/2');
  PickTreeAdd('Other', '');
  PickTreeAdd('Heat (1995)', 'javascript:alert(1)');
  if PickTreeExec(a) then SetField(fieldURL, a);
end."""


def answers(*steps):
    """Use one function for each window that waits for an answer."""
    waiting = list(steps)
    return patch.object(tk.Toplevel, "wait_window", lambda dialog: waiting.pop(0)(dialog))


def press(name):
    return lambda dialog: _buttons(dialog)[name].invoke()


def results(manager):
    texts = [c for c in descendants(manager) if isinstance(c, tk.Text)]
    return texts[-1].get("1.0", "end")


def key(widget, name):
    widget.focus_force()
    widget.update()
    widget.event_generate(name)
    widget.update()


def test_tree_has_headings_details_typing_and_the_web_page(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"tree.ifs": TREE})

    def choose(dialog):
        (table,) = _treeviews(dialog)
        buttons = _buttons(dialog)
        details = next(c for c in descendants(dialog) if isinstance(c, tk.Text))
        assert [table.item(row, "text") for row in table.get_children()] == ["Popular", "Other"]
        # The first entry is ready. Its details are there before it is accepted.
        assert "Alien (1979)\nGroup: Popular\nAddress: https://example.test/1" in details.get(
            "1.0", "end"
        )
        assert "Skip This Movie" not in buttons  # There is only one movie.
        with patch("webbrowser.open") as browser:
            buttons["View Page"].invoke()
        browser.assert_called_once_with("https://example.test/1")
        table.selection_set(table.get_children()[0])
        dialog.update()
        assert buttons["OK"].instate(("disabled",)) and buttons["View Page"].instate(("disabled",))
        key(table, "<h>")
        assert table.item(table.selection()[0], "text") == "Heat (1995)"
        # Only a web address can be opened.
        assert buttons["View Page"].instate(("disabled",)) and not buttons["OK"].instate(
            ("disabled",)
        )
        key(table, "<Up>")
        key(table, "<Up>")
        assert table.item(table.selection()[0], "text") == "Aliens (1986)"
        key(table, "<Return>")
        assert not dialog.winfo_exists()

    with answers(choose):
        _buttons(manager)["Preview"].invoke()
    _buttons(manager)["Apply"].invoke()
    assert load(window.path).get(1).url == "https://example.test/2"


def test_a_question_can_leave_out_one_movie_or_stop_the_run(real_root, tmp_path, monkeypatch):
    movies = [Movie(title="Heat"), Movie(title="Moon")]
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"tree.ifs": TREE}, movies)
    with answers(press("OK"), lambda dialog: key(_treeviews(dialog)[0], "<Escape>"), press("OK")):
        _buttons(manager)["Preview"].invoke()
    text = results(manager)
    assert "2 to change · 0 unchanged · 0 failed · 1 skipped" in text
    assert "Heat\nSkipped. No changes." in text
    with answers(press("OK"), press("Stop the Run")):
        _buttons(manager)["Preview"].invoke()
    assert "Preview cancelled." in results(manager)
    assert _buttons(manager)["Apply"].instate(("disabled",))
    assert [movie.url for movie in load(window.path)] == ["", "", ""]


def test_list_input_and_question_windows(real_root, tmp_path, monkeypatch):
    long = "A long text. " * 30
    script = (
        "var a: string; begin PickListClear; "
        f"PickListAdd('{long}'); PickListAdd('Short'); "
        "if PickListExec('Which text?', a) then SetField(fieldDescription, a); "
        "a := 'start'; if Input('Search', 'Which title?', a) then SetField(fieldDirector, a); "
        "if ShowConfirmation('Really?') then SetField(fieldComments, 'yes') "
        "else SetField(fieldComments, 'no'); end."
    )
    window, manager = _script_manager(
        real_root, tmp_path, monkeypatch, {"ask.ifs": script.encode()}
    )

    def pick(dialog):
        table = _treeviews(dialog)[0]
        details = next(c for c in descendants(dialog) if isinstance(c, tk.Text))
        assert table.item("0", "text").endswith("(…)")
        assert long.strip() in details.get("1.0", "end")
        _buttons(dialog)["OK"].invoke()

    def write(dialog):
        entry = next(c for c in descendants(dialog) if type(c) is ttk.Entry)
        assert entry.get() == "start"
        entry.delete(0, "end")
        entry.insert(0, "Mann")
        _buttons(dialog)["OK"].invoke()

    with answers(pick, write, press("No")):
        _buttons(manager)["Preview"].invoke()
    _buttons(manager)["Apply"].invoke()
    movie = load(window.path).get(1)
    assert (movie.description.strip(), movie.director, movie.comments) == (
        long.strip(),
        "Mann",
        "no",
    )


def test_find_more_is_a_button(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": b"begin end."})
    offer = Offer(("One", "Find more"), more=True)
    picker = ScriptPicker(window, manager, "Search", "", offer)
    assert len(_treeviews(picker.dialog)[0].get_children()) == 1
    with answers(press("Find More")):
        assert picker.ask() == 1


def test_movies_can_be_chosen_without_a_selection(real_root, tmp_path, monkeypatch):
    script = b"begin SetField(fieldComments, 'Done'); end."
    movies = [Movie(title="Heat", checked=True), Movie(title="Moon")]
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": script}, movies)
    manager.destroy()
    window.table.selection_set(())
    window.run_catalog_script()
    manager = _toplevels(real_root)[0]
    scope = next(box for box in _comboboxes(manager) if "movies (" in box.get())
    assert scope.get() == "Shown movies (3)"
    assert scope.cget("values") == (
        "Selected movies (0)",
        "Shown movies (3)",
        "Checked movies (1)",
        "All movies (3)",
    )
    scope.current(0)
    scope.event_generate("<<ComboboxSelected>>")
    _buttons(manager)["Preview"].invoke()
    assert "There are no movies for this choice." in results(manager)
    scope.current(2)
    scope.event_generate("<<ComboboxSelected>>")
    _buttons(manager)["Preview"].invoke()
    # The window can stay open for the next script.
    close = next(
        c
        for c in descendants(manager)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Close after Apply"
    )
    close.invoke()
    _buttons(manager)["Apply"].invoke()
    assert manager.winfo_exists() and "Changes saved in 1 movies." in results(manager)
    assert [movie.comments for movie in load(window.path)] == ["", "Done", ""]
    assert load_preferences(tmp_path / "prefs.json").options.script_close is False


def test_the_place_for_new_pictures_is_remembered_and_used(real_root, tmp_path, monkeypatch):
    script = b"begin SetField(fieldComments, 'Done'); end."
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": script})
    box = next(box for box in _comboboxes(manager) if box.get() == "Store in the catalog")
    box.current(2)
    box.event_generate("<<ComboboxSelected>>")
    assert load_preferences(tmp_path / "prefs.json").options.script_pictures == "pictures_folder"
    _buttons(manager)["Preview"].invoke()
    with patch("amc.gui_scripts.apply_previews", side_effect=ValueError("stop")) as apply:
        with patch("tkinter.messagebox.showerror") as error:
            _buttons(manager)["Apply"].invoke()
    assert apply.call_args.args[2] == "pictures_folder"
    error.assert_called_once()


def test_locks_are_chosen_in_a_list(real_root, tmp_path, monkeypatch):
    script = b"begin SetField(fieldComments, 'x'); SetField(fieldDirector, 'y'); end."
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": script})
    window.service.set_script_locks(["url"])
    _buttons(manager)["Lock Fields…"].invoke()
    dialog = _toplevels(manager)[0]
    (table,) = _treeviews(dialog)
    assert table.set("url", "use") == "☑" and {"picture", "extras"} <= set(table.get_children())
    table.see("director")
    dialog.update()
    x, y, width, height = table.bbox("director", "use")
    table.event_generate("<ButtonRelease-1>", x=x + width // 2, y=y + height // 2)
    dialog.update()
    _buttons(dialog)["Save Locks"].invoke()
    assert load(window.path).metadata["script_field_locks"] == ["director", "url"]
    _buttons(manager)["Preview"].invoke()
    assert "Comments" in results(manager) and "Director" not in results(manager)


def test_new_script_save_as_and_recent_scripts(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": b"begin end."})
    folder = tmp_path / "Scripts"

    def name(*texts):
        def fill(dialog):
            entry = next(c for c in descendants(dialog) if type(c) is ttk.Entry)
            for text in texts:
                entry.delete(0, "end")
                entry.insert(0, text)
                _buttons(dialog)["OK"].invoke()

        return fill

    def editor():
        return next(d for d in _toplevels(manager) if d.title().startswith("Edit Script"))

    with answers(name("a")), patch("tkinter.messagebox.showerror") as error:
        _buttons(manager)["New Script…"].invoke()
    error.assert_called_once()
    # A name that cannot be a file is refused, and the window stays open.
    with answers(name("../up", "CON", "Mine")):
        _buttons(manager)["New Script…"].invoke()
    assert not (folder / "Mine.ifs").exists()
    _buttons(editor())["Save Script"].invoke()
    assert "Title=Mine" in (folder / "Mine.ifs").read_text(encoding="utf-8")
    assert _comboboxes(manager)[0].get() == "Mine.ifs — Scripts"
    _buttons(manager)["Edit Script…"].invoke()
    with answers(name("Copy")):
        _buttons(editor())["Save As…"].invoke()
    assert (folder / "Copy.ifs").read_bytes() == (folder / "Mine.ifs").read_bytes()

    # A file that changed in the meantime is not replaced without asking.
    _buttons(manager)["Edit Script…"].invoke()
    (folder / "Copy.ifs").write_bytes(b"begin { other } end.")
    with patch("tkinter.messagebox.askyesno", return_value=False) as ask:
        _buttons(editor())["Save Script"].invoke()
    ask.assert_called_once()
    assert (folder / "Copy.ifs").read_bytes() == b"begin { other } end."
    editor().destroy()

    _buttons(manager)["Preview"].invoke()
    recent = str(folder / "Copy.ifs")
    assert load_preferences(tmp_path / "prefs.json").recent_scripts == (recent,)
    button = next(c for c in descendants(manager) if isinstance(c, ttk.Menubutton))
    menu = button.nametowidget(button.cget("menu"))
    menu.tk.call(menu.cget("postcommand"))
    assert menu.entrycget(0, "label") == recent
    _comboboxes(manager)[0].current(0)
    menu.invoke(0)
    assert _comboboxes(manager)[0].get() == "Copy.ifs — Scripts"
    menu.invoke("end")
    assert load_preferences(tmp_path / "prefs.json").recent_scripts == ()


SAMPLE = {
    "sample.ifs": b"uses Helper;\nbegin SetField(fieldComments, Text); end.",
    "other.ifs": b"uses Helper;\nbegin SetField(fieldComments, Text); end.",
    "Helper.pas": b"unit Helper;\nconst Text='old';\nend.",
}
NEW = b"uses Helper;\nbegin SetField(fieldComments, Text + 'er'); end."
NEW_UNIT = b"unit Helper;\nconst Text='new';\nend."


def update(manager, *steps, agree=True):
    boxes = _comboboxes(manager)[0]
    boxes.current(boxes.cget("values").index("sample.ifs — Scripts"))
    boxes.event_generate("<<ComboboxSelected>>")
    manager.update()
    with (
        answers(*steps),
        patch("amc.gui_scripts.download_script_update", return_value=NEW),
        patch("amc.gui_scripts.PublisherUnits.download", return_value=NEW_UNIT),
        patch("tkinter.messagebox.askyesno", side_effect=[True, agree]) as ask,
        patch("tkinter.messagebox.showerror", side_effect=AssertionError),
    ):
        _buttons(manager)["Check for Update…"].invoke()
    return ask


def test_update_with_a_shared_unit_and_going_back(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, SAMPLE)
    folder = tmp_path / "Scripts"

    def install(shared):
        def act(dialog):
            texts = [str(c.cget("text")) for c in descendants(dialog) if isinstance(c, ttk.Label)]
            assert any("Also used by: other.ifs" in text for text in texts)
            assert any("Added or changed on this computer" in text for text in texts)
            diff = next(c for c in dialog.winfo_children() if isinstance(c, tk.Text))
            text = diff.get("1.0", "end")
            assert "-const Text='old';" in text and "+const Text='new';" in text
            if shared:
                _comboboxes(dialog)[0].current(1)
            _buttons(dialog)["Install Script Revision"].invoke()
            if dialog.winfo_exists():
                dialog.destroy()

        return act

    before = {path.name: path.read_bytes() for path in folder.glob("*.*")}
    # The person says no to replacing changed files, so nothing changes.
    ask = update(manager, install(True), agree=False)
    assert "Helper.pas" in ask.call_args.args[1] and "sample.ifs" in ask.call_args.args[1]
    assert {path.name: path.read_bytes() for path in folder.glob("*.*")} == before
    update(manager, install(True))
    assert (folder / "sample.ifs").read_bytes() == NEW
    assert (folder / "Helper.pas").read_bytes() == NEW_UNIT

    _buttons(manager)["Previous Versions…"].invoke()
    dialog = next(d for d in _toplevels(manager) if d.title().startswith("Previous Versions"))
    table = _treeviews(dialog)[0]
    assert table.set("0", "files") == "Helper.pas, sample.ifs"
    diff = next(c for c in dialog.winfo_children() if isinstance(c, tk.Text))
    dialog.update()
    assert "+const Text='old';" in diff.get("1.0", "end")
    _buttons(dialog)["Go Back to This Version"].invoke()
    assert not dialog.winfo_exists()
    assert (folder / "sample.ifs").read_bytes() == SAMPLE["sample.ifs"]
    assert (folder / "Helper.pas").read_bytes() == SAMPLE["Helper.pas"]


def test_no_older_version_and_interrupted_update_are_reported(real_root, tmp_path, monkeypatch):
    window, manager = _script_manager(real_root, tmp_path, monkeypatch, SAMPLE)
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(manager)["Previous Versions…"].invoke()
    assert "There is no older version" in info.call_args.args[1]
    manager.destroy()
    folder = tmp_path / "Scripts"
    changes = [
        script_versions.FileChange(name, SAMPLE[name], new, True)
        for name, new in (("Helper.pas", NEW_UNIT), ("sample.ifs", NEW))
    ]
    put = script_versions._put

    def stop(path, data):
        if path.name == "sample.ifs":
            raise KeyboardInterrupt
        put(path, data)

    with (
        patch.object(script_versions, "_put", stop),
        patch.object(script_versions, "_put_back", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        script_versions.replace_files(folder, "sample.ifs", changes)
    assert (folder / "Helper.pas").read_bytes() == NEW_UNIT
    with patch("tkinter.messagebox.showinfo") as info:
        window.run_catalog_script()
    assert "An update of sample.ifs was interrupted." in info.call_args.args[1]
    assert (folder / "Helper.pas").read_bytes() == SAMPLE["Helper.pas"]


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_windows_fit_a_small_screen(real_root, tmp_path, monkeypatch, language):
    from dataclasses import replace

    window, manager = _script_manager(real_root, tmp_path, monkeypatch, SAMPLE)
    window._preferences = replace(window._preferences, language=language)
    manager.destroy()
    window.run_catalog_script()
    manager = _toplevels(real_root)[0]
    seen = []

    def check(dialog):
        dialog.update()
        seen.append(dialog)
        assert dialog.winfo_width() <= 1024 and dialog.winfo_height() <= 768 - 60
        for button in _buttons(dialog).values():
            right = button.winfo_rootx() + button.winfo_width()
            assert button.winfo_ismapped() and button.winfo_width() >= button.winfo_reqwidth() - 2
            assert right <= dialog.winfo_rootx() + dialog.winfo_width()
        dialog.destroy()

    from amc.gui_script_tools import LockFields
    from amc.gui_script_updates import UpdateWindow
    from amc.script_updates import review_update

    folder = tmp_path / "Scripts"
    review = review_update(folder / "sample.ifs", folder, NEW, lambda _name: NEW_UNIT)
    with answers(check, check):
        assert UpdateWindow(window, manager, review).ask() is None
        offer = Offer(("One", "Two"), kind="tree", more=True, headings=("Group",), places=(0, 0))
        ScriptPicker(window, manager, "T", "M", offer, several=True).ask()
    manager_object = type("M", (), {"window": window, "dialog": manager, "take_grab": print})
    check(LockFields(manager_object).dialog)
    assert len(seen) == 3
