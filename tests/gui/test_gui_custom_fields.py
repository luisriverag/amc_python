"""Custom field windows: options, files, clearing and the movie editor."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _descendants,
    _labeled_entry,
    _labeled_widget,
    _open_window,
    _toplevels,
    _treeviews,
    real_root,
)

from amc.custom_fields import custom_field_definitions, editable_custom_fields, with_custom_values
from amc.field_definitions import export_definitions
from amc.gui_custom_values import ValuesDialog
from amc.gui_field_options import FieldDefinitionsDialog
from amc.model import Movie
from amc.storage import load

__all__ = ["real_root"]


def _add_field(window, tag="Shelf", kind="ftList"):
    window.service.add_custom_field_definition(
        namespace="native", tag=tag, label=tag, field_type=kind
    )


def _check(dialog, text):
    return next(
        item
        for item in _descendants(dialog)
        if isinstance(item, ttk.Checkbutton) and item.cget("text") == text
    )


def _values(window, number=1):
    movie = window.service.catalog.get(number)
    fields = editable_custom_fields(movie, window.service.catalog.metadata)
    return {item.tag: item.value for item in fields}


def _set(entry, text):
    entry.delete(0, tk.END)
    entry.insert(0, text)


def test_custom_field_options_are_saved_as_one_undo(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window)
    window.edit_custom_field_definitions()
    [dialog] = _toplevels(real_root)
    separator = next(
        item
        for item in _descendants(dialog)
        if isinstance(item, ttk.Combobox) and ";" in item.cget("values")
    )
    assert str(separator.cget("state")) == "disabled"
    _check(dialog, "Several values").invoke()
    assert str(separator.cget("state")) == "normal"
    separator.set(";")
    _check(dialog, "Remove text in parentheses").invoke()
    _check(dialog, "Sort the list").invoke()
    _set(_labeled_entry(dialog, "Text after the value"), "cm")
    _labeled_widget(dialog, "Fill from media file").set("Folder name")
    choices = _labeled_widget(dialog, "List choices\n(one per line)")
    choices.insert("1.0", "B\nA")
    use_catalog = _check(dialog, "Use the values in the catalog instead of this list")
    use_catalog.invoke()
    assert str(choices.cget("state")) == "disabled"
    use_catalog.invoke()
    before = window.path.read_bytes()
    _buttons(dialog)["Save"].invoke()
    [field] = custom_field_definitions(load(window.path).metadata)
    options = field.options
    assert field.choices == ("B", "A")
    assert (options.multi_values, options.multi_value_separator, options.extension) == (
        (True, ";", "cm")
    )
    assert options.remove_parentheses and options.list_sort and options.media_info == "Folder"
    window.undo()
    assert window.path.read_bytes() == before


def test_custom_field_dialog_reports_a_bad_option_and_keeps_edits(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window, kind="ftInteger")
    _add_field(window, "Row", "ftString")
    dialog = FieldDefinitionsDialog(window)
    assert str(_check(dialog.dialog, "Several values").cget("state")) == "disabled"
    _set(dialog.default, "many")
    with patch("amc.gui_field_options.messagebox.showerror") as shown:
        dialog.save()
    assert "number" in shown.call_args.args[1] and dialog.dialog.winfo_exists()
    dialog.picker.current(1)
    with patch("amc.gui_field_options.messagebox.askyesno", return_value=False):
        dialog.select()
    assert dialog.picker.current() == 0 and dialog.default.get() == "many"
    with patch("amc.gui_field_options.messagebox.showinfo") as shown:
        dialog.structure()
        dialog.clear()
    assert shown.call_count == 2


def test_custom_field_files_and_clear_are_reviewed(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window, kind="ftString")
    exported = tmp_path / "CustomFields.xml"
    dialog = FieldDefinitionsDialog(window)
    with patch("amc.gui_field_options.filedialog.asksaveasfilename", return_value=str(exported)):
        dialog.export_file()
    assert b'Tag="Shelf"' in exported.read_bytes()
    with (
        patch("amc.gui_field_options.filedialog.askopenfilename", return_value=str(exported)),
        patch("amc.gui_field_options.messagebox.showinfo") as shown,
    ):
        dialog.import_file()
    assert "already" in shown.call_args.args[1]
    service = window.service
    movie = with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Shelf": "A1"})
    service.replace(1, movie)
    dialog.dialog.destroy()

    dialog = FieldDefinitionsDialog(window)
    before = window.path.read_bytes()
    dialog.clear()
    review = next(d for d in _toplevels(real_root) if d.title() == "Delete all custom fields")
    [table] = _treeviews(review)
    assert table.item(table.get_children()[0], "values")[:5] == (
        ("Remove", "Shelf [Shelf]", "1", "0", "1")
    )
    apply = _buttons(review)["Apply changes"]
    assert str(apply.cget("state")) == "disabled"
    apply.invoke()
    assert window.path.read_bytes() == before
    _check(review, "Delete these values").invoke()
    apply.invoke()
    assert not custom_field_definitions(load(window.path).metadata)
    assert not _toplevels(real_root)
    window.undo()
    assert _values(window) == {"Shelf": "A1"}
    window.redo()

    # A catalog without fields can still import a file.
    dialog = FieldDefinitionsDialog(window)
    with patch("amc.gui_field_options.filedialog.askopenfilename", return_value=str(exported)):
        dialog.import_file()
    review = next(d for d in _toplevels(real_root) if d.title() == "Import field definitions")
    _buttons(review)["Apply changes"].invoke()
    assert [f.tag for f in custom_field_definitions(load(window.path).metadata)] == ["Shelf"]


def _open_editor(window, real_root):
    window.table.selection_set("1")
    window.edit()
    return next(item for item in _toplevels(real_root) if item.title() == "Edit movie")


def _set_options(window, tag="Shelf", choices=None, **changes):
    from dataclasses import replace

    field = next(
        f for f in custom_field_definitions(window.service.catalog.metadata) if f.tag == tag
    )
    window.service.edit_custom_field_definition(
        field,
        label=field.label,
        choices=field.choices if choices is None else choices,
        options=replace(field.options, **changes),
    )


def test_editor_edits_several_custom_values_and_learns_new_ones(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window)
    _add_field(window, "Both", "ftVirtual")
    _set_options(
        window, choices=("Blue", "Red"), multi_values=True, list_auto_add=True, extension="cm"
    )
    _set_options(window, "Both", default_value="[Shelf] [Director]")
    editor = _open_editor(window, real_root)
    box = _labeled_widget(editor, "Shelf")
    assert isinstance(box, ttk.Combobox) and str(box.cget("state")) != "readonly"
    assert box.cget("values") == ("", "Blue", "Red")
    assert any(
        isinstance(item, ttk.Label) and "Scott" in str(item.cget("text"))
        for item in _descendants(editor)
    )
    _buttons(editor)["Values…"].invoke()
    dialog = next(item for item in _toplevels(editor) if item.title() == "Shelf")
    lines = next(item for item in _descendants(dialog) if isinstance(item, tk.Text))
    lines.insert("1.0", "New\n\nnew")
    known = next(item for item in _descendants(dialog) if isinstance(item, tk.Listbox))
    known.selection_set(0)
    _buttons(dialog)["Add to the values"].invoke()
    assert lines.get("1.0", "end-1c") == "New\nBlue"
    lines.insert("1.0", "a,b\n")
    with patch("amc.gui_custom_values.messagebox.showerror") as shown:
        _buttons(dialog)["OK"].invoke()
    assert "separator" in shown.call_args.args[1]
    lines.delete("1.0", "2.0")
    _buttons(dialog)["OK"].invoke()
    assert box.get() == "New, Blue"
    # Choosing from the list adds to the values.
    box.tk.call(box.cget("postcommand"))
    box.set("Red")
    box.event_generate("<<ComboboxSelected>>")
    assert box.get() == "New, Blue, Red"
    _buttons(editor)["Save"].invoke()
    assert _values(window) == {"Shelf": "New, Blue, Red"}
    field = custom_field_definitions(load(window.path).metadata)[0]
    assert field.choices == ("Blue", "Red", "New")
    window.undo()
    assert _values(window) == {"Shelf": ""}
    assert custom_field_definitions(window.service.catalog.metadata)[0].choices == ("Blue", "Red")


def test_editor_completes_custom_list_values(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window)
    _set_options(window, choices=("Blue", "Red"), list_auto_complete=True)
    editor = _open_editor(window, real_root)
    editor.focus_force()
    real_root.update()
    box = _labeled_widget(editor, "Shelf")
    box.focus_force()
    real_root.update()
    box.event_generate("<KeyPress>", keysym="b")
    box.event_generate("<KeyRelease>", keysym="b")
    real_root.update()
    assert box.get() == "blue" and box.selection_get() == "lue"
    box.event_generate("<KeyPress>", keysym="BackSpace")
    box.event_generate("<KeyRelease>", keysym="BackSpace")
    real_root.update()
    assert box.get() == "b"
    box.event_generate("<KeyPress>", keysym="l")
    box.event_generate("<KeyRelease>", keysym="l")
    real_root.update()
    assert box.get() == "blue"
    _buttons(editor)["Save"].invoke()
    assert _values(window) == {"Shelf": "blue"}


@pytest.mark.parametrize("value", ["a,b", "a , b "])
def test_unchanged_custom_values_keep_their_text(real_root, tmp_path, value):
    window = _open_window(real_root, tmp_path)
    _add_field(window, kind="ftString")
    _set_options(window, multi_values=True)
    metadata = window.service.catalog.metadata
    movie = with_custom_values(Movie(title="x"), metadata, {"Shelf": value})
    [field] = editable_custom_fields(movie, metadata)
    written = []
    parent = tk.Toplevel(real_root)
    dialog = ValuesDialog(parent, field, value, (), written.append)
    dialog.accept()
    assert written == [value]
    export_definitions(window.service.catalog, tmp_path / "x.xml")


def test_import_review_maps_columns_to_custom_fields(real_root, tmp_path):

    from amc.csv_format import STANDARD_CSV
    from amc.export_settings import make_map
    from amc.gui_import import ColumnMapDialog, CsvReading, CsvSource, ImportReview, fitted_columns
    from amc.storage import csv_headers

    window = _open_window(real_root, tmp_path)
    _add_field(window, kind="ftString")
    source = tmp_path / "in.csv"
    source.write_text("number,title,Shelf,Place\n1,Alien,A1,B2\n", encoding="utf-8")
    reading = CsvReading(",", "utf-8", STANDARD_CSV)
    metadata = window.service.catalog.metadata
    headers = csv_headers(source, encoding="utf-8", delimiter=",", metadata=metadata)
    assert headers["Shelf"] == "custom:Shelf" and headers["Place"] == "extras"
    reload = CsvSource(window, str(source), reading)
    review = ImportReview(window, reload(headers), headers, reload)
    assert "Shelf [Shelf]" in review.fields.get(0, "end")

    def choose(dialog, focus=None):
        boxes = [item for item in _descendants(dialog) if isinstance(item, ttk.Combobox)]
        assert any("Shelf [Shelf]" in box.cget("values") for box in boxes)

    with (
        patch("amc.gui_import.make_modal", side_effect=choose),
        patch.object(review.dialog, "wait_window"),
    ):
        columns = ColumnMapDialog(review)
    columns.boxes["Shelf"].set("Do not import")
    columns.boxes["Place"].set("Shelf [Shelf]")
    columns.accept()
    review.policy.set("Update existing movies only")
    with patch("amc.gui_import.messagebox.showinfo"):
        review.apply()
    assert _values(window) == {"Shelf": "B2"}
    # A saved map can name a field that another catalog does not have.
    saved = make_map("", {"Place": "custom:Gone"})
    assert fitted_columns(saved.columns, {"Place": "title"}, metadata) == {"Place": "extras"}


def test_structure_reviews_values_before_delete(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    _add_field(window, kind="ftString")
    service = window.service
    service.replace(
        1, with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Shelf": "A1"})
    )
    service.add(Movie(title="Empty"))
    owner = FieldDefinitionsDialog(window)
    owner.structure()
    [dialog] = _toplevels(owner.dialog)
    _check(dialog, "Delete field and all values").invoke()
    before = window.path.read_bytes()
    _buttons(dialog)["Review movies"].invoke()
    [review] = _toplevels(dialog)
    [grid] = _treeviews(review)
    [row] = grid.get_children()
    assert grid.item(row, "values") == ("#1  Alien", "A1", "")
    _buttons(review)["Close"].invoke()
    assert window.path.read_bytes() == before and window.grab_current() is dialog
    with patch("tkinter.messagebox.askokcancel", return_value=True) as confirm:
        _buttons(dialog)["Preview…"].invoke()
    assert "Values that will be deleted: 1." in confirm.call_args.args[1]
    assert not _values(window)
    service.undo()
    assert _values(window) == {"Shelf": "A1"}
