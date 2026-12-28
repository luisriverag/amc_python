"""Desktop lookup filters and a debugger that follows AMC shared units."""

import tkinter as tk
from unittest.mock import patch

from test_gui_display import _buttons, _script_manager, _toplevels, real_root

from amc.dialog_keys import descendants
from amc.gui_script_windows import ScriptEditor
from amc.gui_scripts import ScriptManager

__all__ = ["real_root"]


def test_manager_and_lookup_remember_their_own_files(real_root, tmp_path, monkeypatch):
    folder = tmp_path / "Scripts"
    window, dialog = _script_manager(
        real_root,
        tmp_path,
        monkeypatch,
        {
            "a.ifs": b"(*\n[Infos]\nGetInfo=0\n*)\nbegin end.",
            "b.ifs": b"begin end.",
            "c.ifs": b"begin end.",
        },
    )
    dialog.destroy()
    manager = ScriptManager(window)
    manager.scope_choice.current(3)
    manager.choose_scope()
    manager.script_choice.current(0)
    manager.cancel_or_close()
    lookup = ScriptManager(window, lookup=True)
    assert lookup.scope() == "selected"
    assert lookup.listed == [folder / "b.ifs", folder / "c.ifs"]
    lookup.script_choice.current(1)
    lookup.cancel_or_close()
    manager = ScriptManager(window)
    assert manager.scope() == "all" and manager.selected_path() == folder / "a.ifs"
    manager.cancel_or_close()
    window._set_options(run_last_script=True)
    with patch.object(ScriptManager, "preview_script") as preview:
        lookup = ScriptManager(window, lookup=True)
        real_root.update()
        assert lookup.selected_path() == folder / "c.ifs"
        preview.assert_called_once_with()
        (folder / "c.ifs").unlink()
        (folder / "b.ifs").unlink()
        lookup.reload_scripts()
        assert lookup.selected_path() is None
        (folder / "new.ifs").write_text("begin end.")
        lookup.reload_scripts()
        assert lookup.selected_path() == folder / "new.ifs"
        preview.assert_called_once_with()


def test_debug_into_unit_and_inspect_result(real_root, tmp_path, monkeypatch):
    source = b"uses Helper;\nbegin\n  SetField(fieldComments, Found);\n  SetField(fieldDirector, Found);\nend."
    unit = b"unit Helper;\nfunction Found: string;\nbegin\n  Result := 'Loaded';\n  Result := Result + '!';\nend;\nend."
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"sample.ifs": source, "helper.pas": unit}
    )
    dialog.destroy()
    manager = ScriptManager(window)
    hits = []

    def pause(dialog, variable):
        buttons = _buttons(dialog)
        code = next(c for c in descendants(dialog) if isinstance(c, tk.Text))
        hits.append((code.index("insert"), code.get("1.7", "1.end")))
        if len(hits) == 1:
            buttons["Step"].invoke()
        elif len(hits) == 2:
            code.mark_set("insert", "5.9")
            buttons["Breakpoint  F5"].invoke()
            buttons["Run to cursor  F4"].invoke()
        elif len(hits) == 3:
            code.mark_set("insert", "5.11")
            code.focus_force()
            real_root.update()
            code.event_generate("<Control-F7>")
            memo = _toplevels(dialog)[0]
            text = next(c for c in descendants(memo) if isinstance(c, tk.Text))
            assert text.get("1.0", "end-1c") == "Loaded"
            _buttons(memo)["Close"].invoke()
            buttons["Step over  F8"].invoke()
        else:
            buttons["Run  F9"].invoke()

    with patch.object(tk.Toplevel, "wait_variable", pause):
        manager.run_saved(step=True)
    assert hits == [
        ("3.7", "uses Helper;"),
        ("4.7", "unit Helper;"),
        ("5.7", "unit Helper;"),
        ("4.7", "uses Helper;"),
        ("5.7", "unit Helper;"),
    ]
    assert manager.current_previews[0].movie.comments == "Loaded!"
    assert not window.service.catalog.get(1).comments
    editor = ScriptEditor(manager, tmp_path / "Scripts" / "sample.ifs")
    real_root.update()
    editor.gutter.event_generate("<Button-1>", x=5, y=editor.code.dlineinfo("3.0")[1] + 1)
    assert editor.stops == {3}
    editor.clear_stops()
    assert not editor.stops and not manager.unit_stops
