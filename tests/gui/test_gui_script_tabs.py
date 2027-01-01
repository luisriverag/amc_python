"""AMC script tabs, watch editing and movie review."""

from unittest.mock import patch

from test_gui_display import _buttons, _press_key, _script_manager, real_root
from test_gui_script_debug import SCRIPT

from amc.gui_script_windows import ScriptEditor
from amc.gui_scripts import ScriptManager
from amc.model import Movie

__all__ = ["real_root"]


def test_switch_tabs_and_manage_watches(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    code = editor.code
    code.insert("1.0", "// temporary\n")
    code.mark_set("insert", "4.2")
    _press_key(real_root, code, "<Control-F5>")
    assert editor.watch_list.get(0, "end") == ("a",)
    editor.watch_entry.insert(0, "password")
    _buttons(editor.watch_bar)["Add watch"].invoke()
    assert manager.watches[path] == ["a"]
    editor.watch_entry.delete(0, "end")
    editor.watch_entry.insert(0, "result")
    _press_key(real_root, editor.watch_entry, "<Return>")
    assert manager.watches[path] == ["a", "result"]
    _press_key(real_root, editor.watch_list, "<Delete>")
    assert manager.watches[path] == ["a"]
    _press_key(real_root, code, "<Control-Tab>")
    assert editor.on_list() and editor.browser
    editor.browser.entry.insert(0, "sample")
    with patch("tkinter.messagebox.showinfo") as info:
        _press_key(real_root, editor.browser.entry, "<F1>")
        assert "Ctrl+Tab" in info.call_args.args[1]
    _press_key(real_root, editor.browser.entry, "<Control-Tab>")
    assert not editor.on_list()
    assert code.index("insert") == "4.2"
    assert code.get("1.0", "1.end") == "// temporary"
    code.edit_undo()
    assert code.get("1.0", "end-1c").encode() == SCRIPT
    _buttons(editor.watch_bar)["Clear list"].invoke()
    assert not manager.watches[path]


def test_review_movies_before_apply(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root,
        tmp_path,
        monkeypatch,
        {"sample.ifs": SCRIPT},
        [Movie(title="Moon"), Movie(title="Alien")],
    )
    dialog.destroy()
    manager = ScriptManager(window)
    manager.run_saved()
    choices = manager.choices
    assert choices is not None
    review = choices.review_menu
    review.invoke("Next")
    assert choices.table.selection() == ("1",)
    review.invoke("Skip and continue")
    assert choices.table.selection() == ("2",)
    review.invoke("Keep and continue")
    assert choices.table.selection() == ("3",)
    review.invoke("Previous")
    choices.check_all(False)
    review.invoke("Keep remaining movies")
    assert choices.checked[2] and choices.checked[3] and not choices.checked[1]
    assert window.service.catalog.get(2).comments != "Edited"
    manager.apply()
    assert window.service.catalog.get(1).comments != "Edited"
    assert (
        window.service.catalog.get(2).comments == window.service.catalog.get(3).comments == "Edited"
    )


def test_run_from_script_tab(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    editor.code.replace("3.8", "3.14", "Draft")
    _press_key(real_root, editor.code, "<Control-Tab>")
    _press_key(real_root, editor.browser.table, "<F9>")
    assert editor.tabs.select() == str(editor.review_page)
    assert "Draft" in editor.review_source
    assert not editor.on_list() and editor.dialog.winfo_exists()
    assert path.read_bytes() == SCRIPT
    assert not manager.current_previews


def test_lookup_review_commands_and_help(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT}, [Movie(title="Moon")]
    )
    dialog.destroy()
    path = tmp_path / "Scripts" / "sample.ifs"
    window._set_options(run_last_script=True, last_script=str(path))
    with patch.object(ScriptManager, "run_saved", autospec=True) as run:
        manager = ScriptManager(window, lookup=True)
        real_root.update()
        run.assert_called_once_with(manager)
    manager.run_saved()
    choices = manager.choices
    assert choices
    assert choices.table.get_children() == ("1",)
    assert manager.apply_button.instate(["disabled"])
    choices.check_all(False)
    assert not choices.checked[1] and choices.checked[2]
    choices.review("next")
    assert choices.table.get_children() == ("2",)
    _buttons(choices.review_bar)["Finish review"].invoke()
    assert manager.apply_button.instate(["!disabled"])
    assert choices.table.get_children() == ("1", "2")
    choices.table.selection_set("1:0", "2:0")
    choices.popup.invoke("Uncheck Selection")
    assert not choices.is_checked("1:0") and not choices.is_checked("2:0")
    choices.popup.invoke("Check Selection")
    assert choices.is_checked("1:0") and choices.is_checked("2:0")
    _press_key(real_root, choices.table, "<Control-Down>")
    assert choices.table.selection() == ("2",)
    _press_key(real_root, choices.table, "<Control-Up>")
    assert choices.table.selection() == ("1",)
    assert window.service.catalog.get(1).comments != "Edited"
    with patch("webbrowser.open") as guide:
        _press_key(real_root, choices.table, "<Shift-F1>")
        assert guide.call_args.args[0].endswith("/desktop-debugger.md")
        editor = ScriptEditor(manager, path)
        editor.menu.invoke("User Guide")
        assert guide.call_args.args[0].endswith("#follow-an-execution")
        editor.cancel()
        _buttons(manager.dialog)["Properties…"].invoke()
        _buttons(manager.dialog.grab_current())["User Guide"].invoke()
        assert guide.call_args.args[0].endswith("#edit-option-values")


def test_save_copy_transfers_stops(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {})
    dialog.destroy()
    path = tmp_path / "bundled" / "sample.ifs"
    path.write_bytes(SCRIPT)
    manager = ScriptManager(window)
    editor = ScriptEditor(manager, path)
    editor.code.insert("1.0", "// note\n")
    editor.stops.add(4)
    manager.unit_stops[path] = {"helper.pas": {5}}
    manager.watches[path] = ["a"]
    editor.save(close=False)
    copy = tmp_path / "Scripts" / path.name
    assert path.read_bytes() == SCRIPT
    assert copy.read_bytes().startswith(b"// note")
    assert editor.path == copy and editor.save_button["text"] == "Save Script"
    assert manager.unit_stops[copy] == {"helper.pas": {5}}
    assert manager.watches[copy] == ["a"]
    assert manager.breakpoints[copy] == {4}
    editor.clear_stops()
    assert manager.breakpoints[path] == {4} and manager.unit_stops[path]["helper.pas"] == {5}


def test_apply_unsaved_preview_and_discard_stale_results(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT}, [Movie(title="Moon")]
    )
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    editor.code.replace("3.8", "3.14", "Draft")
    manager.close_after.set(True)
    editor.run()
    choices = editor.review_choices
    choices.check_all(False)
    apply = _buttons(editor.review_page)["Apply"]
    assert apply.instate(["disabled"])
    choices.set_rows(["2"], True)
    apply.invoke()
    assert window.service.catalog.get(1).comments != "Draft"
    assert window.service.catalog.get(2).comments == "Draft"
    assert editor.review_page is None
    assert path.read_bytes() == SCRIPT
    assert editor.dialog.winfo_exists() and not manager.current_previews
    window.service.undo()
    assert window.service.catalog.get(2).comments != "Draft"
    manager.show_results.set(False)
    editor.run()
    assert editor.review_page and editor.tabs.select() == str(editor.page)
    editor.code.insert("1.0", "// changed\n")
    real_root.update()
    assert editor.review_page is None
    editor.run()
    window.service.replace(2, Movie(number=2, title="Modified elsewhere"))
    with patch("tkinter.messagebox.showwarning") as notice:
        _buttons(editor.review_page)["Apply"].invoke()
        assert "selected movies changed" in notice.call_args.args[1]
    manager.movies = []
    _buttons(editor.review_page)["Apply"].invoke()
    assert editor.review_page is None
    assert window.service.catalog.get(2).comments != "Draft"


def test_save_as_continues_editing_new_file(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "sample.ifs"
    editor = ScriptEditor(manager, path)
    editor.code.insert("1.0", "// my copy\n")
    editor.stops.add(4)
    manager.watches[path] = ["a"]
    with patch("amc.gui_script_windows.ask_script_name", return_value="copy.ifs"):
        editor.save_as()
    copy = path.with_name("copy.ifs")
    assert editor.dialog.winfo_exists() and editor.path == copy
    assert manager.selected_path() == copy
    assert manager.breakpoints[copy] == {4} and manager.watches[copy] == ["a"]
    editor.code.insert("1.0", "// another edit\n")
    editor.save(close=False)
    assert copy.read_bytes().startswith(b"// another edit\n// my copy")
    assert path.read_bytes() == SCRIPT


def test_repeat_matching_script_fields(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(
        real_root,
        tmp_path,
        monkeypatch,
        {"sample.ifs": SCRIPT},
        [Movie(title="Moon", director="Jones"), Movie(title="Alien", year=2003)],
    )
    dialog.destroy()
    manager = ScriptManager(window, lookup=True)
    manager.run_saved()
    choices = manager.choices
    assert choices.single.get()
    choices.set_rows([f"1:{choices.labels[1].index('Year')}"], False)
    with patch("tkinter.messagebox.showinfo") as info:
        _press_key(real_root, choices.table, "<F1>")
        assert "Repeat checked fields" in info.call_args.args[1]
    choices.review_menu.invoke("Repeat checked fields")
    assert not choices.single.get()
    for number in (2, 3):
        assert [choices.labels[number][i] for i in choices.checked[number]] == ["Comments"]
    assert window.service.catalog.get(2).comments != "Edited"
    manager.apply()
    assert window.service.catalog.get(2).comments == "Edited"
    assert window.service.catalog.get(2).director == "Jones"
    assert window.service.catalog.get(2).year != 2003


def test_saved_script_editor_review_and_save(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    path = tmp_path / "Scripts" / "sample.ifs"
    manager = ScriptManager(window)
    editor = ScriptEditor(manager, path)
    editor.code.insert("1.0", "{ revision }")
    editor.file_menu.invoke("Save")
    assert path.read_bytes().startswith(b"{ revision }")
    editor.run()
    assert editor.tabs.tab("current", "text") == "Preview"
    with patch("tkinter.messagebox.showinfo") as info:
        editor.menu.invoke("Help")
        assert "Repeat checked fields" in info.call_args.args[1]
    editor.tabs.select(editor.page)
    editor.code.edit_undo()
    real_root.update()
    assert editor.review_page is None and not manager.current_previews
    assert window.service.catalog.get(1).director == "Scott"


def test_original_script_help_topics(real_root, tmp_path, monkeypatch):
    from amc.gui_script_tools import original_help

    windows = tmp_path / "Windows"
    windows.mkdir()
    viewer = windows / "hh.exe"
    viewer.touch()
    help_file = tmp_path / "English.chm"
    help_file.touch()
    monkeypatch.setenv("SystemRoot", str(windows))
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(help_file)) as choose,
        patch("tkinter.messagebox.askyesno", return_value=False) as trust,
        patch("amc.gui_script_tools.subprocess.Popen") as launch,
        patch("tkinter.messagebox.showerror") as error,
    ):
        original_help(real_root, technical=False)
        launch.assert_not_called()
        assert trust.call_args.kwargs["default"] == "no"
        trust.return_value = True
        for technical, page in ((True, "1073"), (False, "1080")):
            original_help(real_root, technical=technical)
            launch.assert_called_with(
                [str(viewer), "-mapid", page, str(help_file.resolve())], cwd=windows
            )
        choose.return_value = str(viewer)
        original_help(real_root, technical=False)
        error.assert_called_once()
        assert launch.call_count == 2


def test_run_once_without_movie(real_root, tmp_path, monkeypatch):
    script = (
        b"(*\n[Infos]\nRequiresMovies=0\n*)\nbegin\n"
        b"ShowMessage(IntToStr(GetIterationCount) + ':' + GetField(fieldOriginalTitle)); "
        b"SetField(fieldComments, 'Scratch only'); end."
    )
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"once.ifs": script}, [Movie(title="Moon")]
    )
    dialog.destroy()
    manager = ScriptManager(window)
    before = window.path.read_bytes()
    with patch.object(manager, "tell", return_value=True) as tell:
        manager.run_saved()
        assert tell.call_count == 1 and tell.call_args.args[1] == "1:"
        assert not manager.current_previews
        assert manager.apply_button.instate(["disabled"])
        assert "Ran once" in manager.result_details
        window.table.selection_remove(*window.table.selection())
        manager.scope_choice.current(0)
        manager.run_saved()
        assert tell.call_count == 2 and not manager.current_previews
    assert window.path.read_bytes() == before


def test_confirm_compact_lookup_once(real_root, tmp_path, monkeypatch):
    script = b"begin SetField(fieldComments, 'One edit'); end."
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"lookup.ifs": script}, [Movie(title="Moon")]
    )
    dialog.destroy()
    path = tmp_path / "Scripts" / "lookup.ifs"
    window._set_options(
        run_last_script=True, last_script=str(path), lookup_show_results=False, lookup_close=False
    )
    with patch("tkinter.messagebox.askyesno", return_value=False) as confirm:
        manager = ScriptManager(window, lookup=True)
        real_root.update()
        assert manager.quick_button.winfo_ismapped()
        assert manager.quick_button.cget("text") == "Confirm preview…"
        assert manager.choices
        preview = manager.choices
        confirm.assert_not_called()
        _press_key(real_root, manager.script_choice, "<Shift-F9>")
        assert confirm.call_count == 1 and confirm.call_args.kwargs["default"] == "no"
        assert "2 movies" in confirm.call_args.args[1]
        assert manager.choices is preview and preview.frame.winfo_ismapped()
        assert all(m.comments != "One edit" for m in window.service.catalog)
        confirm.return_value = True
        with patch.object(manager, "preview_script") as replay:
            manager.quick_button.invoke()
            replay.assert_not_called()
        assert manager.quick_button.cget("text") == "Run and Apply…"
        assert all(m.comments == "One edit" for m in window.service.catalog)
        window.service.undo()
        assert all(m.comments != "One edit" for m in window.service.catalog)
        manager.show_results.set(True)
        manager.change_results()
        manager.quick_run()
        assert confirm.call_count == 2 and manager.quick_button is None


def test_compact_run_keeps_deletions_for_review(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    manager = ScriptManager(window)
    manager.show_results.set(False)
    manager.change_results()
    manager.allow_clear.set(True)
    with patch("tkinter.messagebox.askyesno", return_value=True) as confirm:
        manager.quick_run()
        confirm.assert_not_called()
    assert manager.choices and "Review this batch" in manager.results.get("1.0", "end")
    assert window.service.catalog.get(1).director == "Scott"


def test_save_preserves_windows_script_bytes(real_root, tmp_path, monkeypatch):
    source = b"// Caf\xe9\r\nbegin end.\r\n"
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"win.ifs": source, "bom.ifs": b"\xef\xbb\xbfbegin end."}
    )
    dialog.destroy()
    manager = ScriptManager(window)
    path = tmp_path / "Scripts" / "win.ifs"
    editor = ScriptEditor(manager, path)
    editor.code.insert("1.0", "// Note\n")
    _press_key(real_root, editor.code, "<Control-s>")
    assert path.read_bytes() == b"// Note\r\n" + source
    editor.file_menu.invoke("Save")
    assert path.with_suffix(".ifs.bak").read_bytes() == source
    editor.code.insert("1.0", "// 春\n")
    editor.file_menu.invoke("Save")
    assert path.read_bytes().decode("utf-8").startswith("// 春\r\n// Note\r\n// Café")
    editor.close()
    path = path.with_name("bom.ifs")
    editor = ScriptEditor(manager, path)
    editor.code.insert("1.0", "// Test\n")
    editor.save(close=False)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf// Test\n")


def test_compact_run_is_reachable_on_scaled_display(real_root, tmp_path, monkeypatch):
    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    window._set_options(script_show_results=False)
    manager = ScriptManager(window)
    manager.dialog.geometry("960x680")
    real_root.update()
    button = manager.quick_button
    assert button.winfo_ismapped()
    assert button.winfo_width() >= button.winfo_reqwidth() - 2
    assert button.winfo_rooty() + button.winfo_height() <= manager.dialog.winfo_rooty() + 680


def test_script_scope_preserves_catalog_selection(real_root, tmp_path, monkeypatch):
    script = b"var n: Integer; begin n := n+1; SetField(fieldNumber, IntToStr(n+10)); end."
    window, dialog = _script_manager(
        real_root,
        tmp_path,
        monkeypatch,
        {"numbers.ifs": script},
        [Movie(title="Moon"), Movie(title="Third")],
    )
    dialog.destroy()
    window.table.selection_set("1", "3")
    window.table.focus("3")
    window._set_options(script_scope="all", script_close=False)
    manager = ScriptManager(window)
    title = manager.dialog.title()
    captions = []
    preview = manager.preview_movie

    def track(*args):
        captions.append(manager.dialog.title())
        return preview(*args)

    monkeypatch.setattr(manager, "preview_movie", track)
    manager.run_saved()
    assert captions == [f"{title} ({n}/3)" for n in range(1, 4)]
    assert manager.dialog.title() == title
    with patch("tkinter.messagebox.showinfo"):
        manager.apply()
    assert window.table.selection() == ("11", "13")
    assert window.table.focus() == "13"
    assert manager.scope() == "all"


def test_compact_preview_preserves_manual_checks(real_root, tmp_path, monkeypatch):
    script = b"begin SetField(fieldComments, 'One'); SetField(fieldDirector, 'Two'); end."
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": script})
    dialog.destroy()
    window._set_options(script_show_results=False)
    manager = ScriptManager(window)
    manager.run_saved()
    manager.choices.checked[1].remove(0)
    with patch("tkinter.messagebox.askyesno", return_value=True) as confirm:
        manager.quick_run()
        confirm.assert_not_called()
    assert manager.choices.checked[1] == {1}
    assert "Review this batch" in manager.results.get("1.0", "end")


def test_file_shortcuts_on_script_list(real_root, tmp_path, monkeypatch):
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"sample.ifs": SCRIPT})
    dialog.destroy()
    with (
        patch.object(ScriptManager, "new_script") as new,
        patch.object(ScriptManager, "open_script") as opened,
    ):
        manager = ScriptManager(window)
        _press_key(real_root, manager.script_choice, "<Control-n>")
        _press_key(real_root, manager.script_choice, "<Control-o>")
        manager.preview_running = True
        _press_key(real_root, manager.script_choice, "<Control-n>")
        _press_key(real_root, manager.script_choice, "<Control-o>")
        manager.preview_running = False
        new.assert_called_once_with()
        opened.assert_called_once_with()
