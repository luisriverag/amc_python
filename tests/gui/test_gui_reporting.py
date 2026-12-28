"""Desktop report design, source editing and contextual help."""

import tkinter as tk
from unittest.mock import patch

from test_gui_display import (  # noqa:F401
    _buttons,
    _descendants,
    _labeled_widget,
    _open_window,
    _toplevels,
    real_root,
)

from amc.gui_common import _TOPICS, bind_context_help
from amc.preferences import load_preferences
from amc.template_editor import TemplateEditor


def test_desktop_report_design_and_rtf(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _labeled_widget(dialog, "Page header").insert(0, "Movies {2026}")
    _labeled_widget(dialog, "Typeface").set("Georgia")
    _buttons(dialog)["Add"].invoke()
    selected = next(
        c
        for c in _descendants(dialog)
        if isinstance(c, tk.Listbox) and c.size() and c.get(0) == "Title"
    )
    assert selected.size() == 1
    with patch("tkinter.simpledialog.askstring", return_value="Screening"):
        _buttons(dialog)["Save Print Preset"].invoke()
    assert (
        dict(load_preferences(w.preferences_path).print_presets[0].design)["header"]
        == "Movies {2026}"
    )
    dialog.destroy()
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    box = _labeled_widget(dialog, "Print preset")
    box.set("Screening")
    box.event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert _labeled_widget(dialog, "Typeface").get() == "Georgia"
    target = tmp_path / "report.rtf"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Export to RTF"].invoke()
        error.assert_not_called()
    report = target.read_text()
    assert report.startswith(r"{\rtf") and r"Movies \{2026\}" in report and "Georgia" in report


def test_editor_find_replace_and_undo(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    editor = TemplateEditor(w, w.service.catalog.get(1))
    editor.show_search()
    editor.needle.insert(0, "formattedtitle")
    editor.find_next()
    assert editor.source.tag_ranges("match")
    editor.substitute.insert(0, "YEAR")
    editor.replace_match()
    assert "$$ITEM_YEAR" in editor.text()
    editor.source.edit_undo()
    assert editor.text() == editor.saved
    editor.highlight()
    assert editor.source.tag_ranges("amc_field")
    editor.close_search()
    editor.close()


def test_dialog_topics_and_existing_f1(real_root):  # noqa:F811
    for topic, hint in _TOPICS.items():
        dialog = tk.Toplevel(real_root)
        dialog.title(topic)
        bind_context_help(dialog)
        before = dialog.bind("<F1>")
        bind_context_help(dialog)
        assert before and before == dialog.bind("<F1>")
        dialog.update()
        dialog.focus_force()
        with patch("tkinter.messagebox.showinfo") as show:
            dialog.event_generate("<F1>")
            assert show.call_args.args[1] == hint
        dialog.destroy()


def test_help_buttons_do_not_depend_on_keyboard_focus(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    for open_dialog, topic in (
        (window.print_preview, "Print Preview"),
        (window.edit_html_template, "HTML Template Editor"),
        (window.show_about, "About AMC Python"),
    ):
        open_dialog()
        dialog = _toplevels(real_root)[0]
        # Keyboard events can be lost when Windows hasn't given the dialog focus.
        with patch.object(dialog, "event_generate"), patch("tkinter.messagebox.showinfo") as show:
            _buttons(dialog)["Help"].invoke()
            show.assert_called_once_with("Help · " + topic, _TOPICS[topic], parent=dialog)
        dialog.destroy()
