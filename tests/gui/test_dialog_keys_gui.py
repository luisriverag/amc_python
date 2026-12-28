"""Escape, Return, Tab, F1 and first focus in the desktop windows."""

import time
import tkinter as tk
from tkinter import messagebox, ttk

import pytest
from test_gui_display import real_root

from amc.catalog import Catalog
from amc.dialog_keys import ask_before_close, children, descendants, field_label, keep_tab
from amc.gui import CatalogWindow
from amc.gui_common import translate_choices
from amc.gui_export import ExportDialog
from amc.model import Movie
from amc.storage import save

__all__ = ["real_root"]


@pytest.fixture
def window(real_root, tmp_path):
    path = tmp_path / "films.json"
    save(Catalog([Movie(number=1, title="Alien"), Movie(number=2, title="Heat")]), path)
    found = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    real_root.update()
    return found


def opened(root) -> tk.Toplevel:
    root.update()
    return [child for child in all_windows(root) if child.winfo_viewable()][-1]


def all_windows(widget):
    found = []
    for child in children(widget):
        if isinstance(child, tk.Toplevel):
            found.append(child)
        found += all_windows(child)
    return found


def press(root, widget, key):
    root.update()
    widget.focus_force()
    root.update()
    widget.event_generate(key)
    root.update()


def test_a_plain_window_gets_focus_escape_return_and_tab(real_root, window):
    dialog = tk.Toplevel(real_root)
    done = []
    ttk.Label(dialog, text="Notes").pack()
    text = tk.Text(dialog, height=2, width=20)
    text.pack()
    entry = ttk.Entry(dialog)
    entry.pack()
    ttk.Button(dialog, text="OK", default="active", command=lambda: done.append(1)).pack()
    cancel = ttk.Button(dialog, text="Cancel", command=lambda: done.append(2))
    cancel.pack()
    real_root.update()
    dialog.focus_force()
    real_root.update()
    press(real_root, text, "<Tab>")
    assert dialog.focus_get() is entry
    assert text.get("1.0", "end-1c") == ""
    press(real_root, entry, "<Shift-Tab>")
    assert dialog.focus_get() is text
    press(real_root, entry, "<Return>")
    press(real_root, cancel, "<Return>")
    press(real_root, text, "<Return>")
    assert done == [1, 2]
    keep_tab(text)
    press(real_root, text, "<Tab>")
    assert "\t" in text.get("1.0", "end-1c")
    press(real_root, entry, "<Escape>")
    assert not dialog.winfo_exists()


def test_the_first_control_has_the_focus(real_root, window):
    dialog = tk.Toplevel(real_root)
    entry = ttk.Entry(dialog)
    entry.pack()
    real_root.update()
    real_root.after(20, real_root.quit)
    real_root.mainloop()
    dialog.focus_force()
    real_root.update()
    assert dialog.focus_get() in (entry, dialog)
    assert dialog.focus_lastfor() in (entry, dialog)
    dialog.destroy()


def test_a_changed_window_asks_before_it_closes(real_root, window, monkeypatch):
    answers = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *_a, **_k: answers.pop())
    dialog = tk.Toplevel(real_root)
    entry = ttk.Entry(dialog)
    entry.pack()
    ask_before_close(window, dialog)
    entry.insert(0, "new")
    answers.append(False)
    press(real_root, entry, "<Escape>")
    assert dialog.winfo_exists() and not answers
    entry.delete(0, "end")  # Back to the first value: no question.
    press(real_root, entry, "<Escape>")
    assert not dialog.winfo_exists()


@pytest.mark.parametrize(
    "opener", ["edit_catalog_properties", "open_preferences", "edit_new_record_defaults"]
)
def test_escape_keeps_changes_until_the_answer(real_root, window, monkeypatch, opener):
    questions = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **_k: questions.append(a) or False)
    getattr(window, opener)()
    dialog = opened(real_root)
    entries = [
        child
        for child in descendants(dialog)
        if isinstance(child, ttk.Entry) and str(child.cget("state")) == "normal"
    ]
    entries[0].insert("end", "9")
    press(real_root, dialog, "<Escape>")
    assert dialog.winfo_exists() and questions[0][0] == "Discard changes?"
    dialog.destroy()


def test_fields_have_names(real_root, window, monkeypatch):
    shown = []
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **_k: shown.append(a[1]))
    window.edit_catalog_properties()
    dialog = opened(real_root)
    fields = [c for c in descendants(dialog) if isinstance(c, (ttk.Entry, tk.Text))]
    assert [field_label(field) for field in fields[:4]] == [
        "Owner",
        "Email",
        "Website",
        "Description",
    ]
    press(real_root, fields[1], "<F1>")
    assert shown == ["Email"]
    dialog.destroy()


def test_a_child_without_a_name_does_not_repeat_the_main_window(real_root, monkeypatch):
    dialog = tk.Toplevel(real_root)
    frame = ttk.Frame(dialog)
    entry = ttk.Entry(frame)
    monkeypatch.setattr(frame, "winfo_children", lambda: [real_root.nametowidget(""), entry])
    assert frame.winfo_children()[0] is real_root
    assert descendants(dialog) == [frame, entry]
    dialog.destroy()


def test_control_a_selects_the_text_of_a_field(real_root, window):
    dialog = tk.Toplevel(real_root)
    entry = ttk.Entry(dialog)
    entry.insert(0, "Alien")
    text = tk.Text(dialog, height=2)
    text.insert("1.0", "Heat")
    for field in (entry, text):
        field.pack()
    press(real_root, entry, "<<SelectAll>>")
    assert entry.selection_get() == "Alien"
    if real_root.tk.call("tk", "windowingsystem") == "x11":
        press(real_root, entry, "<Home>")
        assert not entry.selection_present()
        press(real_root, entry, "<Control-a>")
        assert entry.selection_present()
        press(real_root, text, "<Control-a>")
        assert text.get("sel.first", "sel.last").strip() == "Heat"
    dialog.destroy()


@pytest.mark.parametrize("language, caption", [("es", "Tabla"), ("fr", "Tableau")])
def test_translated_choices_keep_their_english_value(real_root, window, language, caption):
    from dataclasses import replace

    window._preferences = replace(window._preferences, language=language)
    chosen = tk.StringVar(real_root, value="Details")
    box = ttk.Combobox(real_root, textvariable=chosen, values=("Table", "Details"))
    translate_choices(window, box, chosen)
    real_root.update()
    assert box["values"][0] == caption
    box.current(0)
    assert (chosen.get(), box.get(), box.shown_choice.get()) == ("Table", "Table", caption)
    chosen.set("Details")
    assert box.shown_choice.get() != "Details" and box.get() == "Details"
    box.destroy()
    chosen.set("Table")  # The variable can outlive the box.


def test_a_window_with_large_text_stays_inside_the_screen(real_root, window):
    dialog = tk.Toplevel(real_root)
    dialog.columnconfigure(1, weight=1)
    ttk.Label(dialog, text="Name").grid(row=0, column=0)
    ttk.Entry(dialog, width=900).grid(row=0, column=1, sticky="ew")
    button = ttk.Button(dialog, text="Save")
    button.grid(row=1, column=1, sticky="e")
    real_root.update()
    real_root.update()
    assert dialog.winfo_width() <= dialog.winfo_screenwidth()
    assert button.winfo_x() + button.winfo_width() <= dialog.winfo_width()
    dialog.destroy()


def test_the_about_link_opens_with_a_key(real_root, window, monkeypatch):
    opened = []
    monkeypatch.setattr("amc.gui.webbrowser.open", opened.append)
    window.show_about()
    real_root.update()
    dialog = [c for c in window.winfo_children() if isinstance(c, tk.Toplevel)][-1]
    link = next(c for c in dialog.winfo_children() if "github.com" in str(c.cget("text")))
    press(real_root, link, "<Return>")
    assert opened == ["https://github.com/luisriverag/amc_python"] and dialog.winfo_exists()
    press(real_root, link, "<Escape>")
    assert not dialog.winfo_exists()


def test_export_options_take_the_focus_and_close_with_escape(real_root, window, tmp_path):
    seen = []

    def look():
        dialog = [c for c in window.winfo_children() if isinstance(c, tk.Toplevel)][-1]
        focus = dialog.focus_get()
        seen.append(focus.winfo_class())
        press(real_root, focus, "<Escape>")
        seen.append(dialog.winfo_exists())

    real_root.update()
    real_root.focus_force()
    real_root.update()
    ExportDialog(window, str(tmp_path / "out.csv"), "csv", destination_exists=False)
    real_root.after(400, look)
    end = time.monotonic() + 5
    while len(seen) < 2 and time.monotonic() < end:
        real_root.update()
        time.sleep(0.01)
    assert seen == ["TRadiobutton", 0]


def test_a_closed_window_leaves_no_timer(real_root, window):
    before = set(real_root.tk.splitlist(real_root.tk.call("after", "info")))
    dialog = tk.Toplevel(real_root)  # It has no control that can take the focus.
    dialog.wait_visibility()
    real_root.update_idletasks()
    dialog.destroy()
    names = set(real_root.tk.splitlist(real_root.tk.call("after", "info"))) - before
    assert names
    for name in names:
        script = real_root.tk.splitlist(real_root.tk.call("after", "info", name))[0]
        command = real_root.tk.splitlist(script)[0]
        assert real_root.tk.call("info", "commands", command), "the command name is free again"
    real_root.update()


def test_initial_focus_skips_embedded_html_and_nested_windows(real_root, window, monkeypatch):
    from tkinterweb import HtmlFrame

    from amc.dialog_keys import _first_control, focus_first

    def unexpected(*args):
        pytest.fail("Native focus traversal or inspection of HTML internals")

    dialog = tk.Toplevel(real_root)
    monkeypatch.setattr(dialog, "tk_focusNext", unexpected)
    preview = HtmlFrame(dialog, messages_enabled=False)
    preview.pack()
    nested = tk.Toplevel(dialog)
    ttk.Entry(nested).pack()
    ttk.Entry(dialog, state="disabled").pack()
    ttk.Entry(dialog, takefocus=False).pack()
    ttk.Entry(dialog)
    panel = ttk.Frame(dialog)
    panel.pack()
    entry = ttk.Entry(panel)
    entry.pack()
    real_root.update()
    monkeypatch.setattr(preview, "winfo_children", unexpected)
    assert _first_control(dialog) is entry
    with monkeypatch.context() as m:
        m.setattr(dialog, "focus_get", lambda: None)
        called = []
        m.setattr(entry, "focus_set", lambda: called.append(entry))
        focus_first(dialog)
        assert called == [entry]
    dialog.destroy()
