import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import pytest
import test_gui_display as display
from test_gui_display import _buttons, _comboboxes, _descendants, _labeled_widget, _toplevels

from amc.csv_export import CsvLayout
from amc.gui_export import ColumnsDialog, CsvControls, ExportDialog
from amc.gui_export_html import HtmlTemplateDialog
from amc.gui_import import ColumnMapDialog, CsvReading, ImportReview
from amc.gui_saved_choices import remember_map
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import csv_headers, load
from amc.supplementary import supplementary_rows

real_root = display.real_root


@pytest.fixture
def window(real_root, tmp_path):
    window = display._open_window(real_root, tmp_path)
    extras = {"native_supplementary_records": [{"title": "Clip", "picture_path": ""}]}
    window.service.add(Movie(title="Moon", year=2009, extras=extras))
    window.service.add(Movie(title="Aliens", year=1986, director="Cameron"))
    window.refresh()
    with (
        patch("tkinter.messagebox.showinfo"),
        patch("tkinter.messagebox.showerror") as window.errors,
    ):
        yield window


def _box(dialog: tk.Misc, first: str) -> ttk.Combobox:
    return next(box for box in _comboboxes(dialog) if first in box.cget("values"))


def _choose(box: ttk.Combobox, text: str) -> None:
    box.set(text)
    box.event_generate("<<ComboboxSelected>>")
    box.update()


def _export(window, path: Path, kind: str = "csv") -> ExportDialog:
    return ExportDialog(window, str(path), kind, destination_exists=False)


def test_last_choices_come_back_without_the_file(window, tmp_path):
    dialog = _export(window, tmp_path / "one.csv")
    dialog.sort.set_text("year:desc,title")
    dialog.scope.set("visible")
    dialog.details.layout = CsvLayout(("title", "extra:title"), "|", quote="'")
    dialog.accept()
    assert (tmp_path / "one.csv").read_text("utf-8-sig").splitlines() == [
        *("title|ETitle", "Moon|Clip", "Aliens|", "Alien|"),
    ]
    text = window.preferences_path.read_text(encoding="utf-8")
    assert "one.csv" not in text and str(tmp_path) not in text.replace(str(window.service.path), "")

    window._preferences = load_preferences(window.preferences_path)
    again = _export(window, tmp_path / "two.csv")
    assert again.sort.text() == "year:desc,title" and again.scope.get() == "visible"
    assert again.details.layout == CsvLayout(("title", "extra:title"), "|", quote="'")
    assert not again.open_after.get()
    # Other kinds of export have their own choices.
    other = _export(window, tmp_path / "three.xml", "xml")
    assert other.sort.text() == "" and other.scope.get() == "all"
    _choose(again.saved.box, "Standard settings")
    assert again.sort.text() == "" and again.details.layout is None
    again.accept()
    window.service.export(tmp_path / "plain.csv", format="csv")
    assert (tmp_path / "two.csv").read_bytes() == (tmp_path / "plain.csv").read_bytes()
    window.errors.assert_not_called()


def test_named_settings_can_be_saved_renamed_replaced_and_deleted(window, tmp_path):
    dialog = _export(window, tmp_path / "one.sql", "sql")
    buttons = _buttons(dialog.saved.frame)
    assert buttons["Rename..."].instate(["disabled"])
    dialog.details.date_format.set("dd/mm/yyyy")
    ask = "tkinter.simpledialog.askstring"
    with patch(ask, return_value="Site"):
        buttons["Save..."].invoke()
    dialog.details.date_format.set("wrong")
    with patch(ask, return_value="Bad") as name:
        buttons["Save..."].invoke()
        name.assert_not_called()
    assert window.errors.call_count == 1
    dialog.details.date_format.set("yyyy")
    with (
        patch(ask, return_value="site"),
        patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as question,
    ):
        buttons["Save..."].invoke()
        assert dict(dialog.saved.items()[0].values)["date_format"] == "dd/mm/yyyy"
        buttons["Save..."].invoke()
        assert question.call_count == 2
    (item,) = dialog.saved.items()
    assert item.name == "site" and dict(item.values)["date_format"] == "yyyy"
    with patch(ask, return_value="Web site"):
        buttons["Rename..."].invoke()
    _choose(dialog.saved.box, "Standard settings")
    assert dialog.details.date_format.get() == "yyyy-mm-dd"
    _choose(dialog.saved.box, "Web site")
    assert dialog.details.date_format.get() == "yyyy"
    stored = load_preferences(window.preferences_path).export_settings
    assert [(entry.kind, entry.name) for entry in stored] == [("sql", "Web site")]
    with patch("tkinter.messagebox.askyesno", return_value=True):
        buttons["Delete"].invoke()
    assert load_preferences(window.preferences_path).export_settings == ()
    assert dialog.saved.box.get() == "Standard settings"


def test_settings_of_another_catalog_leave_out_unknown_fields(window, tmp_path):
    dialog = _export(window, tmp_path / "one.csv")
    values = {"columns": "title,custom:Shelf", "sort": "custom:Shelf,year"}
    assert dialog.apply({**dialog.saved.standard, **values}) == ["custom:Shelf", "custom:Shelf"]
    assert dialog.details.layout.columns == ("title",) and dialog.sort.text() == "year"


def test_open_the_exported_file_is_off_until_chosen(window, tmp_path):
    for name, choose, calls in (("a.csv", False, 0), ("b.csv", True, 1)):
        with patch("amc.gui_export.open_with_default") as opened:
            dialog = _export(window, tmp_path / name)
            dialog.open_after.set(choose)
            dialog.accept()
            assert opened.call_count == calls
    assert opened.call_args.args == ((tmp_path / "b.csv").resolve(),)


def test_columns_dialog_checks_characters_and_adds_extras(window, tmp_path, real_root):
    def use():
        dialog = next(item for item in _toplevels(real_root) if item.title() == "CSV Columns")
        _buttons(dialog)["Check Extras"].invoke()
        separator = _labeled_widget(dialog, "Separator")
        separator.set('"')
        _buttons(dialog)["Apply"].invoke()
        assert window.errors.call_count == 1 and dialog.winfo_exists()
        separator.set("Tab")
        _labeled_widget(dialog, "Between Extras").set("<&>")
        for box in _descendants(dialog):
            if isinstance(box, ttk.Checkbutton) and "formulas" in box.cget("text"):
                box.invoke()
        _buttons(dialog)["Apply"].invoke()

    parent = tk.Toplevel(window)
    real_root.after(50, use)
    layout = ColumnsDialog(window, parent, None).result
    assert layout.separator == "\t" and layout.extra_separator == "<&>"
    assert layout.columns[0] == "number" and layout.columns[-1] == "extra:picture"
    assert layout.protect_formulas
    controls = CsvControls(window, parent, ttk.Frame(parent), 0)
    controls.layout = layout
    stored = controls.values()
    controls.layout = None
    controls.apply(stored)
    assert controls.layout == layout
    target = tmp_path / "out.csv"
    window.service.export(target, format="csv", csv_layout=layout)
    read = load(target, csv_delimiter="\t", csv_format=layout.reading)
    assert [row.title for row in supplementary_rows(read.get(2))] == ["Clip"]


def test_template_choices_keep_no_folder_and_skip_missing_templates(window, tmp_path):
    template = tmp_path / "full.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_FORMATTEDTITLE $$ITEM_END")
    dialog = HtmlTemplateDialog(window, str(tmp_path / "out.html"))
    dialog.full_template.set(str(template))
    dialog.individual_dir.set(str(tmp_path / "pages"))
    dialog.sort.set_text("title:desc")
    dialog.open_after.set(True)
    with patch("amc.gui_export.open_with_default") as opened:
        dialog.accept()
    opened.assert_called_once()
    assert (tmp_path / "out.html").read_text().split() == ["Moon", "Aliens", "Alien"]
    assert "pages" not in window.preferences_path.read_text()
    again = HtmlTemplateDialog(window, str(tmp_path / "out.html"))
    assert again.full_template.get() == str(template) and again.individual_dir.get() == ""
    again.dialog.destroy()
    template.unlink()
    last = HtmlTemplateDialog(window, str(tmp_path / "out.html"))
    assert last.full_template.get() == "" and str(template) in last.saved.note.cget("text")


def test_picture_export_remembers_its_names(window):
    from amc.gui_picture_files import PictureExporter

    first = PictureExporter(window)
    first.names.zeros.set(True)
    first.names.prefix_separator.delete(0, "end")
    first.names.prefix_separator.insert(0, "-")
    first.saved.remember()
    again = PictureExporter(window)
    assert again.names.zeros.get() and again.names.prefix_separator.get() == "-"


def test_a_saved_column_map_is_suggested_for_the_same_headings(window, tmp_path):
    source = tmp_path / "films.csv"
    source.write_text("title,Spielleiter\nSolaris,Tarkovsky\n", encoding="utf-8")

    def review() -> ImportReview:
        incoming = load(source)
        headers = csv_headers(source, encoding="utf-8", delimiter=",")
        return ImportReview(
            window,
            incoming,
            headers=headers,
            reload=lambda columns: load(source, csv_columns=columns),
        )

    first = review()
    assert "Use saved columns" not in _buttons(first.dialog)

    def change():
        dialog = next(item for item in _toplevels(window) if item.title() == "CSV Columns")
        if not dialog.winfo_viewable():
            window.after(20, change)
            return
        _labeled_widget(dialog, "Spielleiter").set("Director")
        with patch("tkinter.simpledialog.askstring", return_value="German list"):
            _buttons(dialog)["Save..."].invoke()
        _buttons(dialog)["Apply"].invoke()

    window.after(50, change)
    ColumnMapDialog(first)
    first.apply()
    assert window.service.catalog.get(4).director == "Tarkovsky"

    window._preferences = load_preferences(window.preferences_path)
    second = review()
    labels = [item.cget("text") for item in _descendants(second.dialog) if type(item) is ttk.Label]
    assert "Saved columns fit this file: German list" in labels
    assert second.headers["Spielleiter"] != "director"  # Nothing changes until it is chosen.
    _buttons(second.dialog)["Use saved columns"].invoke()
    assert second.headers["Spielleiter"] == "director"
    assert "Use saved columns" not in _buttons(second.dialog)
    remember_map(window, {"Other": "title"})
    assert len(window._preferences.column_maps) == 3


def test_csv_reading_choices_are_remembered(window, real_root):
    from amc.csv_format import CsvFormat
    from amc.gui_import import ask_csv_reading

    chosen = CsvReading("|", "cp1252", CsvFormat("'", "<&>", "<br>"))
    chosen.remember(window)
    window._preferences = load_preferences(window.preferences_path)
    real_root.after(
        50,
        lambda: _buttons(
            next(item for item in _toplevels(real_root) if item.title() == "CSV import")
        )["Continue"].invoke(),
    )
    assert ask_csv_reading(window, "films.csv") == chosen


def test_printing_sorts_by_several_fields(window, real_root):
    window.print_preview()
    dialog = _toplevels(real_root)[-1]
    # Report columns and grouping also offer Year. Only sort rows have a direction.
    sort_boxes = [
        box
        for box in _comboboxes(dialog)
        if "Year" in box.cget("values") and not isinstance(box.master, ttk.LabelFrame)
    ]
    assert len(sort_boxes) == 3


def test_suggest_last_successful_export(window, tmp_path):
    window._set_options(remember_export_name=True)
    dialog = _export(window, tmp_path / "picks.csv")
    dialog.accept()
    assert load_preferences(window.preferences_path).options.last_export_name == "picks.csv"
    with patch("tkinter.filedialog.asksaveasfilename", return_value="") as choose:
        window.export_catalog()
        assert choose.call_args.kwargs["initialfile"] == "picks.csv"
        window._set_options(remember_export_name=False)
        window.export_catalog()
        assert "initialfile" not in choose.call_args.kwargs


def test_page_extension_follows_export(window, tmp_path):
    dialog = HtmlTemplateDialog(window, str(tmp_path / "index.htm"))
    dialog.individual_filename.set("movie-{number:03d}")
    assert dialog.pattern() == "movie-{number:03d}.htm"
    dialog.individual_filename.set("movie-{number}.html")
    assert dialog.pattern() == "movie-{number}.html"
